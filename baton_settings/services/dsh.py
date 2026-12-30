"""DeepSeek Harness launch settings, model catalogue and desktop plugin operations."""
from dataclasses import dataclass
from enum import IntEnum
import json
import os
from pathlib import Path
import subprocess as sp

from ..config import ROOT, resolve
from .runtime import HIDDEN, dedicated_node, workspace


class Launcher(IntEnum):
    DESKTOP = 0
    AUTO = 1
    CMD = 2
    CUSTOM = 3


@dataclass(frozen=True)
class Preferences:
    entry: str = ""
    model: str = ""
    effort: str = "default"

    @classmethod
    def from_config(cls, cfg, key):
        return cls(cfg.get(key, ""), cfg.get("defaultModel", ""), cfg.get("defaultEffort", "default"))


def acp_launcher(entry):
    if not entry:
        return Launcher.AUTO
    return Launcher.CMD if entry.lower().endswith(".cmd") else Launcher.CUSTOM


def launcher(cfg):
    # Existing DSH settings without a backend use ACP. New installations use Desktop.
    if not cfg or cfg.get("backend") == "desktop":
        return Launcher.DESKTOP
    return acp_launcher(cfg.get("entry", ""))


def desktop_path(native=False):
    if native:
        path = Path.home() / "AppData/Local/Programs/DeepSeek Harness/DeepSeek Harness.exe"
        if path.is_file():
            return str(path)
    for key, sub in (("LOCALAPPDATA", "Programs"), ("ProgramFiles", "")):
        if os.getenv(key):
            path = Path(os.environ[key]) / sub / "DeepSeek Harness" / (
                "DeepSeek Harness.exe" if native else "resources/runtime/cli/bin/dsh.cmd")
            if path.is_file():
                return str(path)
    return ""


def launch_options(mode, entry, node_path, auto_launch, validate):
    entry = desktop_path() if mode == Launcher.AUTO and validate else entry.strip()
    path = resolve(entry)
    if mode == Launcher.DESKTOP:
        if validate and entry and (not Path(entry).is_absolute() or not path.is_file()
                                   or path.name.lower() != "deepseek harness.exe"):
            raise ValueError("请指定 DeepSeek Harness.exe 的完整路径，或留空自动检测。")
        return entry, "", "desktop", str(auto_launch).lower()
    runtime = node_path.strip() if mode == Launcher.CUSTOM and path.suffix.lower() != ".exe" else ""
    if validate:
        valid = path.name.lower() == "dsh.cmd" if mode != Launcher.CUSTOM else path.suffix.lower() in (".js", ".mjs", ".cjs", ".exe")
        if not valid or not path.is_file():
            raise ValueError("未找到有效的 DSH 入口，请检查启动方式和路径。")
        if runtime:
            dedicated_node(runtime, "DSH")
    return ("" if mode == Launcher.AUTO else entry, runtime, "acp", "false")


def apply_settings(settings, *, enabled, mode, acp, desktop, node_path, auto_launch, dialogs):
    native = mode == Launcher.DESKTOP
    entry = desktop.entry if native else acp.entry
    _, runtime, backend, _ = launch_options(mode, entry, node_path, auto_launch, enabled)
    cfg = settings.setdefault("dsh", {})
    cfg.update(enabled=enabled, backend=backend, entry="" if mode == Launcher.AUTO else acp.entry,
               nodePath=node_path.strip() if native else runtime, defaultModel=acp.model,
               defaultEffort=acp.effort, approvalDialog=dialogs)
    cfg.setdefault("desktop", {}).update(exe=desktop.entry, autoLaunch=auto_launch,
                                          defaultModel=desktop.model, defaultEffort=desktop.effort)


def model_choices(result):
    choices = {}
    groups = set()
    for item in result["models"]:
        provider = item.get("providerName") or item.get("provider") or "DSH"
        groups.add(item.get("provider") or provider)
        name = f"{provider}  /  {item['name']}"
        if name in choices:
            name += f"  ·  {item['id']}"
        choices[name] = item["id"]
    return choices, len(groups)


def desktop_plugin_mode():
    """Preselect an existing file installation without starting Node or Harness."""
    home = Path(os.getenv("DSH_HOME") or Path.home() / ".dsh")
    try:
        profile = json.loads((home / "profiles/desktop/package.json").read_text("utf-8-sig"))
        spec = profile.get("dependencies", {}).get("@local/agent-baton-dsh", "")
        if isinstance(spec, str) and spec.startswith("file:"):
            return "file"
    except (OSError, ValueError, AttributeError):
        pass  # The installer checks the full profile and reports any errors.
    return "link"


def desktop_plugin(runtime, action, mode="link", source=None):
    args = [runtime, str(ROOT / "src/desktop-plugin.mjs"), action]
    if action == "install":
        args.append(mode)
    if action == "rebind":
        if not source:
            raise ValueError("请先检查并确认旧链接来源。")
        args.append(source)
    result = sp.run(args, cwd=ROOT,
                    creationflags=HIDDEN, capture_output=True, timeout=20)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip())
    return result.stdout.decode("utf-8").strip()


def manage_plugin(runtime, action, mode="link", source=None):
    message = "" if action == "status" else desktop_plugin(runtime, action, mode, source)
    report = json.loads(desktop_plugin(runtime, "report"))
    plugin = report["plugin"]
    if plugin.get("state") in ("enabled", "disabled"):
        state = "已启用" if plugin.get("enabled") else "已停用"
        label = f"已安装（{plugin['mode']}） · v{plugin.get('version', '?')} · {state}"
        if plugin.get("outdated"):
            label += " · 副本与本地版本不同"
    else:
        label = {"missing": "未安装", "incomplete": "安装不完整，可重新安装",
                 "conflict": "来源冲突或文件已修改，请手动核对", "no_profile": "请先初始化桌面版",
                 "foreign": "链接指向其他目录" + (" · 已启用" if plugin.get("enabled") else " · 已停用")
                 }.get(plugin.get("state"), "无法确定安装状态")
    live = report["bridge"]
    if live.get("error"):
        connection = {"offline": "未连接", "timeout": "连接超时"}.get(live["error"], "握手失败，请检查桌面进程")
    else:
        connection = f"已连接 v{live.get('version', '?')} · 协议 {live.get('protocol', '?')}"
        if live.get("protocol") != report["protocol"]:
            connection += " · 协议不兼容"
        elif live.get("version") != report["version"] or not plugin.get("enabled"):
            connection += " · 请核对来源并重启 DSH"
        elif live.get("passiveHistory"):
            connection += " · 支持历史复核"
    report["message"] = message or label
    report["detail"] = (f"MCP v{report['version']} · 随附插件 v{report['bundled']} · 协议 {report['protocol']}    {label}\n"
                        f"连接  {connection}\n来源  {plugin.get('source') or '—'}")
    return report


def query_dsh(runtime, entry, node_path, backend="acp", auto="true"):
    result = sp.run([runtime, str(ROOT / "src/dsh-models.mjs"), str(workspace()), entry, node_path, backend, auto],
                    cwd=ROOT, creationflags=HIDDEN, capture_output=True, timeout=140, check=True)
    catalog = json.loads(result.stdout)
    if backend == "desktop" and not catalog.get("models"):
        raise ValueError(catalog.get("error") or "桌面版没有可用模型，请检查模型设置。")
    if not catalog.get("models"):
        raise ValueError("未获取到模型。请检查 DSH 入口、运行环境及 ACP 配置中的供应商凭据。")
    if catalog.get("backend") != backend:
        raise ValueError("模型来源与所选启动方式不一致。请确认配置工具与 src 来自同一版本，重新打开后再查询。")
    return catalog
