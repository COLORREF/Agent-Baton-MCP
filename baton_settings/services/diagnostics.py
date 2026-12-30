"""Read-only installation checks and a separate, explicit recovery action."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

from .. import config
from . import codebuddy, codex, dsh, runtime, storage


@dataclass(frozen=True)
class Finding:
    title: str
    state: str
    message: str
    local: str = ""
    page: str = "general"


def report(rows):
    # Only controlled labels, counts and numeric versions may leave the machine.
    return "\n".join(f"[{row.state}] {row.title}  {row.message}" for row in rows)


def version(value):
    return str(value) if re.fullmatch(r"v?\d{1,4}\.\d{1,4}\.\d{1,4}", str(value)) else "未知"


def count(value):
    return value if type(value) is int and value >= 0 else 0


def invoke(command, timeout, data=None):
    result = sp.run(command, cwd=config.ROOT, input=data, capture_output=True, timeout=timeout,
                    creationflags=runtime.HIDDEN, check=True,
                    env={**os.environ, "BATON_CONFIG": str(config.CONFIG)})
    return result.stdout.decode("utf8").strip()


def registration():
    path = codex.config_path()
    _, _, item = codex.inspect(path.read_bytes() if path.exists() else b"")
    if not item:
        return Finding("Codex 接入", "建议", "尚未注册，可在常规页更新接入", str(path))
    detail = f"{path}\n{item.get('command', '')}"
    args = item.get("args") or []
    entry = next((Path(a) for a in args if isinstance(a, str) and
                  Path(a).name.lower() in ("server.mjs", "node.cmd")), None)
    if entry:
        detail += f"\n{entry}"
    if item.get("enabled") is False:
        return Finding("Codex 接入", "建议", "注册已禁用，请核对 Codex 配置", detail)
    if any((item.get("env") or {}).get(k) for k in ("BATON_CONFIG", "BATON_NODE")):
        return Finding("Codex 接入", "建议", "有单独的环境变量覆盖，请核对路径", detail)
    if entry and entry.is_absolute() and entry.parent.parent != config.ROOT:
        return Finding("Codex 接入", "建议", "指向其他安装目录，请核对后再更新接入", detail)
    if any(item.get(k) != v for k, v in codex.desired().items()):
        return Finding("Codex 接入", "异常", "入口或超时不一致，请更新接入并重启 Codex", detail)
    return Finding("Codex 接入", "正常", "统一入口，工具超时 3600 秒", detail)


def handshake():
    # Launch only this installation's trusted entry, never a command read from TOML.
    fields = codex.desired()
    data = b'{"jsonrpc":"2.0","id":1,"method":"initialize"}\n{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
    lines = invoke([fields["command"], *fields["args"]], 10, data)
    replies = {obj["id"]: obj["result"] for obj in map(json.loads, lines.splitlines())}
    server = replies[1]["serverInfo"]
    names = {tool["name"] for tool in replies[2]["tools"]}
    if (server["version"] != config.version() or server["name"] != "agent-baton" or
            names != {"baton_" + k for k in ("models", "send", "wait", "history", "cancel", "open", "result")}):
        raise ValueError()
    return Finding("本地 MCP 握手", "正常", f"版本一致，{len(names)} 个工具可用", str(config.ROOT))


def host_rows(result, exe):
    host, history = result["host"], result["history"]
    if host.get("running"):
        match = (host.get("current") and Path(host["executable"]).resolve() == Path(exe)
                 and host.get("version") == config.version())
        text = (f"活动 {count(host.get('active'))}，待审批 {count(host.get('approvals'))}，"
                f"重连 {count(host.get('reconnecting'))}")
        if not match:
            text += "。运行环境已变化，完成任务后停止旧服务"
        yield Finding("后台服务", "正常" if match else "建议", text,
                      f"MCP {version(host.get('version'))} · Node.js {version(host.get('node'))}\n{host['executable']}")
    elif host.get("error"):
        yield Finding("后台服务", "异常", "未通过服务探测，请核对权限、版本和启动用户")
    else:
        yield Finding("后台服务", "信息", "未运行，首次使用时自动启动")
    if history.get("error"):
        yield Finding("任务记录", "异常", "日志不可读，请保留原文件并检查数据目录", page="data")
        return
    pending = count(history.get("unfinished")) if not host.get("running") else 0
    recoverable = count(history.get("recoverable"))
    text = f"共 {count(history.get('count'))} 条，中断 {count(history.get('interrupted'))} 条"
    if pending or recoverable:
        text += f"，待接管 {pending} 条，可复核 {recoverable} 条"
    yield Finding("任务记录", "建议" if pending or recoverable else "信息", text, page="data")
    if history.get("interrupted"):
        reason = {"host_restarted": "宿主重启，原 ACP 任务无法接管",
                  "connection_lost": "通信连接中断，请核对原会话",
                  "adapter_interrupted": "助手连接中断，请核对原会话",
                  "desktop_unconfirmed": "桌面连接异常，建议复核任务",
                  "desktop_interrupted": "桌面历史显示本轮中断",
                  "request_not_found": "未找到对应请求",
                  "missing_turn_end": "缺少本轮结束记录"}.get(str(history.get("reason")), "原因未知，请核对任务历史")
        yield Finding("最近一次中断", "信息", reason + "。勿自动重发", page="data")


def bridge_rows(result, required):
    plugin, bridge = result["plugin"], result["bridge"]
    mode = plugin.get("mode")
    prefix = mode + " · " if mode in ("link", "file") else ""
    state = plugin.get("state")
    message = {"enabled": "已注册", "disabled": "已安装但未启用，请在桌面启用",
               "missing": "未安装，可在 DSH 页安装", "incomplete": "安装不完整，请重新安装",
               "foreign": "指向其他安装目录，请先核对链接来源",
               "conflict": "插件来源冲突或副本被修改，请检查清单",
               "no_profile": "未找到桌面配置，请完成首次启动"}.get(state, "无法读取插件信息")
    if plugin.get("outdated"):
        message += "，副本过旧，请重新安装"
    if state == "foreign":
        message += "，已注册" if plugin.get("enabled") else "，未启用"
    if plugin.get("version"):
        prefix += "v" + version(plugin["version"]) + " · "
    level = "正常" if state == "enabled" and not plugin.get("outdated") else "建议" if required else "信息"
    yield Finding("桌面插件", level, prefix + message, plugin.get("source") or "", "dsh")
    if bridge.get("error"):
        text = {"offline": "未连接，检查插件并启动桌面版", "denied": "访问被拒绝，请检查用户及管道权限",
                "timeout": "连接超时，请检查桌面进程"}.get(bridge["error"], "握手失败，请检查插件与版本")
        yield Finding("实时连接", "建议" if required else "信息", text if required else "未连接，当前模式无需桌面插件", page="dsh")
    elif bridge.get("protocol") != result["protocol"]:
        yield Finding("实时连接", "异常" if required else "信息", "桥接协议不兼容，请升级插件并重启桌面版", page="dsh")
    else:
        same = bridge.get("version") == config.version() and bridge.get("passiveHistory")
        hint = "支持历史复核" if same else "请核对版本并重启桌面版"
        yield Finding("实时连接", "正常" if same else "建议", f"已连接 · {version(bridge.get('version'))} · {hint}", page="dsh")
    if "catalog" in result:
        info = result["catalog"]
        ok = count(info.get("count")) and not info.get("missing") and not info.get("failed")
        yield Finding("桌面模型", "正常" if ok else "建议", f"共 {count(info.get('count'))} 个" +
                      ("，模型目录可用" if ok else "，检查供应商和默认模型"), page="dsh")


def adapters(settings, online):
    cb, ds = settings.get("codebuddy", {}), settings.get("dsh", {})
    selected = settings.get("nodePath", "")
    if not cb.get("enabled") and not ds.get("enabled"):
        yield Finding("委派助手", "建议", "尚未启用任何助手")
    if cb.get("enabled"):
        try:
            cmd = codebuddy.command(cb.get("entry", "runtime/codebuddy/bin/codebuddy"), selected, cb.get("nodePath", ""))
            detail = "\n".join([*cmd, cb.get("defaultModel") or "原生默认模型"])
            yield Finding("CodeBuddy", "正常", "入口有效，" + ("专用" if cb.get("nodePath") else "公共") + " Node.js", detail, "codebuddy")
            if online:
                models = codebuddy.query_models(cmd)["models"]
                missing = cb.get("defaultModel") and not any(x["id"] == cb["defaultModel"] for x in models)
                yield Finding("CodeBuddy 模型", "建议" if missing else "正常", f"已登录，共 {len(models)} 个模型" +
                              ("，找不到默认模型" if missing else ""), page="codebuddy")
        except (OSError, ValueError, sp.SubprocessError, KeyError):
            yield Finding("CodeBuddy", "异常", "请检查入口、专用 Node.js 或登录状态", page="codebuddy")
    else:
        yield Finding("CodeBuddy", "信息", "未启用", page="codebuddy")
    if not ds.get("enabled"):
        yield Finding("DSH", "信息", "未启用", page="dsh")
        return
    mode = dsh.launcher(ds)
    native = mode == dsh.Launcher.DESKTOP
    cfg = ds.get("desktop", {}) if native else ds
    path = (cfg.get("exe") or dsh.desktop_path(True)) if native else cfg.get("entry", "")
    # AUTO returns an empty entry for persistence. Validate and display the
    # actual launcher without pinning its path in the user's configuration.
    if mode == dsh.Launcher.AUTO:
        path, mode = dsh.desktop_path(), dsh.Launcher.CMD
    try:
        entry, override, _, _ = dsh.launch_options(mode, path, ds.get("nodePath", ""), False, True)
        text = "桌面版" if native else "ACP · " + ("专用 Node.js" if override else "公共 Node.js" if entry.lower().endswith("js") else "独立启动器")
        yield Finding("DSH", "正常" if entry else "建议", text + ("，入口有效" if entry else "，未找到桌面程序"),
                      "\n".join(filter(None, [entry, override, cfg.get("defaultModel") or "原生默认模型"])), "dsh")
    except (OSError, ValueError):
        yield Finding("DSH", "异常", "检查启动方式、入口和专用 Node.js", page="dsh")


def diagnose(online=False):
    settings = config.saved_settings()
    rows = [Finding("环境", "正常", f"Agent Baton {version(config.version())} · Python {sys.version.split()[0]}", str(config.ROOT))]
    for check, title, hint in [(registration, "Codex 接入", "请检查注册文件和 Python 版本"),
                               (handshake, "本地 MCP 握手", "请检查启动脚本、权限和 Node.js")]:
        try:
            rows.append(check())
        except (OSError, ValueError, sp.SubprocessError, KeyError, AttributeError, TypeError):
            rows.append(Finding(title, "异常", hint))
    try:
        folder = storage.data_root(settings.get("dataDir"))
        storage.check_folder(folder)
        rows.append(Finding("数据目录", "信息", "使用自定义目录" if settings.get("dataDir") else "使用默认目录", str(folder), "data"))
    except (OSError, ValueError):
        rows.append(Finding("数据目录", "异常", "路径不可用或存在链接，请检查目录", page="data"))
    rows.extend(adapters(settings, online))
    try:
        exe = runtime.node()
        v = version(invoke([exe, "--version"], 5))
        good = v != "未知" and tuple(map(int, v.lstrip("v").split("."))) >= (22, 15, 0)
        rows.insert(1, Finding("公共 Node.js", "正常" if good else "异常", v +
                    (" · BATON_NODE 优先" if os.getenv("BATON_NODE") else "") +
                    ("" if good else "，需 22.15+"), exe))
    except (OSError, ValueError, sp.SubprocessError):
        rows.insert(1, Finding("公共 Node.js", "异常", "找不到 node.exe，请在常规页指定路径"))
        return rows
    try:
        result = json.loads(invoke([exe, "src/diagnostics.mjs", *(["--catalog"] if online else [])], 20))
        rows.extend(host_rows(result, exe))
        ds = settings.get("dsh", {})
        rows.extend(bridge_rows(result, ds.get("enabled") and ds.get("backend") == "desktop"))
    except (OSError, ValueError, sp.SubprocessError, KeyError, TypeError):
        rows.append(Finding("本机通信", "异常", "无法完成探测，请检查配置、版本和权限"))
    return rows


def recover():
    try:
        data = json.loads(invoke([runtime.node(), "src/cli.mjs", "recover"], 18))
        return (f"已复核 {count(data.get('checked'))} 条，找回 {count(data.get('recovered'))} 条，"
                f"当前活动 {count(data.get('active'))} 条。请用原任务编号等待结果。")
    except (OSError, ValueError, sp.SubprocessError) as exc:
        raise ValueError("无法恢复，请先检查后台服务、任务日志和桌面插件。未重发任务。") from exc
