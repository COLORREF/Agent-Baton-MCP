"""Inventory and reversible cleanup of Agent Baton host state. No recursive deletes."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat

TAG = re.compile(r"[0-9a-f]{24}")
TERMINAL = {"turn_ended", "interrupted", "cancelled", "incomplete"}
PROTECTED = {"backups": "升级备份 · 可能含密码", "credentials": "网页密码文件",
             "cli-setup": "登录和模型查询"}


def default_root():
    return Path.home() / ".agent-baton"


def data_root(value):
    if not value:
        return default_root()
    path = Path(value)
    if (not path.is_absolute() or path == path.parent or ".." in path.parts
            or (os.name == "nt" and not re.fullmatch("[A-Za-z]:", path.drive))):
        raise ValueError("请选择本机专用文件夹的完整路径，不可使用盘符根目录、相对路径或网络路径。")
    return path


def plain(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("链接或重解析点")
    return info


def check_folder(path):
    for folder in [*reversed(path.parents), path]:
        try:
            info = plain(folder)
        except FileNotFoundError:
            return
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"数据目录路径中存在同名文件，请重新选择。\n{folder}")


def active_hosts():
    # Never assume a service is stopped if enumeration isn't available.
    if os.name != "nt":
        return None
    try:
        # AppContainer pipes may be prefixed with Sessions\...\AppContainerNamedObjects\...
        names = (p.rsplit("\\", 1)[-1].lower() for p in os.listdir(r"\\.\pipe"))
        return {name.removeprefix("agent-baton-") for name in names if name.startswith("agent-baton-")}
    except OSError:
        return None


@dataclass(frozen=True)
class Item:
    path: Path
    title: str
    status: str = "受保护"
    count: int = 0
    size: int = 0
    stamp: tuple = ()
    archived: bool = False

    @property
    def movable(self):
        return bool(self.stamp) and self.status in ("可移入回收站", "已回收")


def inspect_host(folder, active, archived=False):
    try:
        info = plain(folder)
        if not stat.S_ISDIR(info.st_mode) or not TAG.fullmatch(folder.name):
            return Item(folder, "无法识别")
        files = {p.name: p for p in folder.iterdir()}
        if set(files) not in ({"key"}, {"key", "runs.json"}):
            return Item(folder, "含其他文件或写入中")
        stamp = []
        for name, file in sorted(files.items()):
            meta = plain(file)
            if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or (name == "key" and meta.st_size != 32):
                return Item(folder, "文件异常")
            stamp.append((name, meta.st_ino, meta.st_mtime_ns, meta.st_size))
        count, title = 0, "通信密钥 · 无任务"
        if "runs.json" in files:
            if files["runs.json"].stat().st_size > 16 * 1024 * 1024:
                return Item(folder, "超大历史 · 请手动检查")
            runs = json.loads(files["runs.json"].read_text("utf-8"))
            if not isinstance(runs, list) or any(not isinstance(r, dict) or not r.get("run_id")
                                                 or r.get("state") not in TERMINAL for r in runs):
                return Item(folder, "任务未结束或记录异常")
            count = len(runs)
            projects = {Path(r["cwd"]).name for r in runs if isinstance(r.get("cwd"), str)}
            project = next(iter(projects)) if len(projects) == 1 else "任务历史"
            title = f"{project[:15]} · {count} 条"
        status = "已回收" if archived else "可移入回收站"
        if active is None:
            status = "无法确认服务状态"
        elif folder.name in active:
            status = "服务运行中"
        return Item(folder, title, status, count, sum(s[-1] for s in stamp), tuple(stamp), archived)
    except (OSError, ValueError, RecursionError, TypeError):
        return Item(folder, "不可读、链接或记录异常")


def inventory(root):
    check_folder(root)
    if not root.exists():
        return []
    active = active_hosts()
    items = []

    def visit(folder, archived=False):
        try:
            if not stat.S_ISDIR(plain(folder).st_mode):
                raise ValueError()
            children = list(folder.iterdir())
        except (OSError, ValueError):
            items.append(Item(folder, "无法检查此目录"))
            return
        for child in children:
            name = child.name
            if folder == root and name in ("hosts", "trash"):
                visit(child, name == "trash")
            elif folder == root / "trash" and (name == "hosts" or name == "legacy" and root == default_root()):
                visit(child, True)
            elif TAG.fullmatch(name) and folder != root / "trash" and (folder != root or root == default_root()):
                items.append(inspect_host(child, active, archived))
            else:
                title = PROTECTED.get(name, "其他文件或目录")
                if name.startswith("pending-"):
                    title = "待审批定位文件"
                if name.startswith("web-") and name.endswith(".txt"):
                    title = "旧版网页密码文件"
                items.append(Item(child, title))
    visit(root)
    return sorted(items, key=lambda x: max((s[2] for s in x.stamp), default=0), reverse=True)


def change(root, item, action):
    """Revalidate a single selection after confirmation. Never replace existing data."""
    if not item.movable or action not in (("restore", "purge") if item.archived else ("archive",)):
        raise ValueError("此项受保护。")
    src = item.path
    name = src.name
    if not TAG.fullmatch(name):
        raise ValueError("无效的记录目录。")
    legacy = src.parent in (root, root / "trash/legacy")
    live = (root if legacy else root / "hosts") / name
    trash = root / "trash" / ("legacy" if legacy else "hosts") / name
    if (legacy and root != default_root()) or src != (trash if item.archived else live):
        raise ValueError("选择的目录已改变，请刷新。")
    dst = live if item.archived else trash
    check_folder(src)
    check_folder(dst.parent)
    if inspect_host(src, active_hosts(), item.archived) != item:
        raise ValueError("记录或服务状态已改变，请刷新。")
    if action == "purge":
        for filename, *_ in item.stamp:
            (src / filename).unlink()
        src.rmdir()
        return
    if action == "restore" and any(os.path.lexists(p) for p in (root / name, root / "hosts" / name)):
        raise ValueError("同一配置已有新记录，已保留两份数据，请手动核对。")
    if os.path.lexists(dst):
        raise ValueError("目标已存在，未覆盖。请先检查回收站。")
    dst.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    src.rename(dst)
