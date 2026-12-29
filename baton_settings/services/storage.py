"""Inventory and reversible cleanup of Agent Baton host state. No recursive deletes."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat

from ..config import ROOT
from .recycle import recycle


TAG = re.compile(r"[0-9a-f]{24}")
TITLES = {"backups": "升级备份 · 可能含密码", "credentials": "网页密码文件",
             "cli-setup": "登录和模型查询"}


def default_root():
    return ROOT / ".agent-baton"


def legacy_root():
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

    @property
    def movable(self):
        return self.status == "可清理"


def inspect_item(path, active, host=False):
    try:
        plain(path)
        name = path.name
        title = TITLES.get(name, name)
        if path.parent.name in ("credentials", "backups"):
            title = TITLES[path.parent.name]
        status = "可清理"
        count = 0
        if host:
            title = "通信密钥 · 无任务"
            if active is None or name in active:
                status = "请先停止服务"
            check_folder(path)
            journal = path / "runs.json"
            if journal.exists():
                title = "任务历史"
                info = plain(journal)
                if stat.S_ISREG(info.st_mode) and info.st_size <= 16 * 1024 * 1024:
                    try:
                        runs = json.loads(journal.read_text("utf-8"))
                        if isinstance(runs, list) and all(isinstance(r, dict) for r in runs):
                            count = len(runs)
                            projects = {Path(r["cwd"]).name for r in runs if isinstance(r.get("cwd"), str)}
                            project = next(iter(projects)) if len(projects) == 1 else "任务历史"
                            title = f"{project[:15]} · {count} 条"
                    except (ValueError, RecursionError):
                        title = "历史记录异常"
        elif name.startswith("pending-"):
            title = "审批定位"
            if active or active is None:
                status = "请先停止服务"
        elif name.startswith("web-") and name.endswith(".txt"):
            title = "网页密码文件"
        elif name == "trash":
            title = "旧版回收站"

        stamp = []
        def collect(file):
            info = plain(file)
            directory = stat.S_ISDIR(info.st_mode)
            if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
                raise ValueError("特殊文件")
            stamp.append((str(file.relative_to(path)), info.st_ino, info.st_mtime_ns, 0 if directory else info.st_size))
            if directory:
                for child in sorted(file.iterdir()):
                    collect(child)
        collect(path)
        return Item(path, title, status, count, sum(s[-1] for s in stamp), tuple(stamp))
    except (OSError, ValueError, RecursionError):
        return Item(path, "链接或无法读取")


def inventory(root):
    check_folder(root)
    if not root.exists():
        return []
    active = active_hosts()
    items = []
    dedicated = root in (default_root(), legacy_root())
    for path in root.iterdir():
        name = path.name
        if name in ("credentials", "backups"):
            try:
                check_folder(path)
                children = list(path.iterdir())
                if children:
                    items.extend(inspect_item(child, active) for child in children)
                else:
                    items.append(inspect_item(path, active))
            except (OSError, ValueError):
                items.append(Item(path, "无法检查目录"))
        elif name == "hosts":
            try:
                check_folder(path)
                for child in path.iterdir():
                    if TAG.fullmatch(child.name):
                        items.append(inspect_item(child, active, True))
                    elif dedicated:
                        items.append(inspect_item(child, active))
            except (OSError, ValueError):
                items.append(Item(path, "无法检查宿主目录"))
        elif dedicated or name in TITLES or name == "trash" or re.fullmatch(r"pending-[a-f0-9]{64}", name):
            items.append(inspect_item(path, active, bool(TAG.fullmatch(name))))
    return sorted(items, key=lambda x: max((s[2] for s in x.stamp), default=0), reverse=True)


def clean(root, selected):
    check_folder(root)
    if not selected.movable or selected.path.parent not in (root, root / "hosts", root / "credentials", root / "backups"):
        raise ValueError("请先停止服务或检查目录。")
    check_folder(selected.path.parent)
    host = selected.path.parent in (root, root / "hosts") and bool(TAG.fullmatch(selected.path.name))
    current = inspect_item(selected.path, active_hosts(), host)
    if current != selected:
        raise ValueError("数据或服务状态已变化，请刷新。")
    recycle(selected.path)


def has_legacy_data(original):
    return legacy_root().is_dir() and original != str(legacy_root())


def apply_location(settings, target):
    check_folder(target)
    value = "" if target == default_root() else str(target)
    if value != settings.get("dataDir", ""):
        settings["dataDir"] = value


def open_folder(folder):
    if not folder.is_dir():
        raise ValueError("尚未创建数据目录。首次使用时会自动创建。")
    os.startfile(folder)


def clean_selected(root, items):
    errors = []
    for item in items:
        try:
            clean(root, item)
        except (OSError, ValueError) as exc:
            errors.append(f"{item.path.name} · {exc}")
    return errors
