"""Manage the local Agent Baton stdio registration and optional user skill."""
import copy
import json
import os
import re
import tempfile
from pathlib import Path

try:
    import tomllib
except ImportError:
    tomllib = None


def config_path():
    return Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "config.toml"


def skill_path():
    return Path.home() / ".agents" / "skills" / "agent-baton" / "SKILL.md"


def registration(exe, server):
    return {"command": str(exe), "args": [str(server)], "tool_timeout_sec": 3600}


def snippet(name, fields):
    return f"[mcp_servers.{name}]\n" + "".join(
        f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in fields.items())


def inspect(raw):
    if not tomllib:
        raise ValueError("检测与更新需要 Python 3.11+，仍可手动复制配置。")
    doc = tomllib.loads(raw.decode("utf-8-sig"))
    servers = doc.get("mcp_servers", {})
    names = [n for n in ("agent-baton", "agent_baton") if n in servers]
    if len(names) > 1:
        raise ValueError("存在两个 Agent Baton 注册项，请先手动合并。")
    name = names[0] if names else "agent_baton"
    current = servers.get(name)
    if current is not None and (not isinstance(current, dict) or "url" in current):
        raise ValueError("此名称已用于其他类型的服务，请先检查 Codex 配置。")
    return doc, name, current


def patch(raw, fields):
    doc, name, current = inspect(raw)
    text = raw.decode("utf-8-sig")
    if current is None:
        text += ("\n\n" if text else "") + snippet(name, fields)
    else:
        header = re.search(r"(?m)^[ \t]*\[mcp_servers\." + name + r"\][ \t]*(?:#.*)?\r?$", text)
        if not header:
            raise ValueError("仅自动更新标准独立表，请手动检查 TOML。")
        start = header.end()
        end = re.search(r"(?m)^[ \t]*\[", text[start:])
        stop = start + end.start() if end else len(text)
        section = text[start:stop]
        for key, value in fields.items():
            line = f"{key} = {json.dumps(value, ensure_ascii=False)}"
            if key in current:
                section, count = re.subn(r"(?m)^[ \t]*" + key + r"[ \t]*=.*$", lambda _: line, section)
                if count != 1:
                    raise ValueError("无法定位配置项，请手动更新。")
            else:
                section = section.rstrip("\r\n") + "\n" + line + "\n"
        text = text[:start] + section + text[stop:]
    expected = copy.deepcopy(doc)
    expected.setdefault("mcp_servers", {}).setdefault(name, {}).update(fields)
    if tomllib.loads(text) != expected:
        raise ValueError("无法保留其他配置，已停止写入。")
    return text.encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")


def install(path, baseline, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or (path.read_bytes() if path.exists() else None) != baseline:
        raise ValueError("配置已变化或为符号链接，请重新检查。")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(payload)
        if baseline is not None:
            backup = path.with_name(path.name + ".agent-baton.bak")
            if backup.is_symlink():
                raise ValueError("备份路径为符号链接，请先检查。")
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as b:
                b.write(baseline)
            os.replace(b.name, backup)
            if path.read_bytes() != baseline:
                raise ValueError("配置已被其他程序修改，请重新检查。")
            os.replace(tmp, path)
        elif os.name == "nt":
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
