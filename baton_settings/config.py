"""Installation paths, configuration documents and shared settings rules."""
import json
import os
from pathlib import Path
import tempfile


# All runtime paths are relative to the installation, never the current directory.
ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "package.json"
TEMPLATE = ROOT / "package.example.json"


def resolve(value):
    return (ROOT / value).resolve()


def version():
    return json.loads(TEMPLATE.read_text("utf-8-sig"))["version"]


def load_document():
    if not CONFIG.exists():
        with CONFIG.open("xb") as config:
            config.write(TEMPLATE.read_bytes())
    raw = CONFIG.read_bytes()
    return raw, json.loads(raw.decode("utf-8-sig"))


def saved_settings():
    return json.loads(CONFIG.read_text("utf-8-sig")).get("baton", {})


def save_document(path, baseline, document):
    # Do not overwrite concurrent edits or truncate a valid JSON file on failure.
    payload = (json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        if path.read_bytes() != baseline:
            raise ValueError("文件已被其他程序修改。请重新加载后再编辑。")
        os.replace(temp, path)
        return payload
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def apply_general(settings, idle, selected):
    value = idle.strip()
    if not value.isdecimal() or not 1 <= int(value) <= 525600:
        raise ValueError("空闲退出时间应为 1 至 525600 分钟的整数。")
    settings["idleMinutes"] = int(value)
    if selected.strip():
        path = Path(selected.strip())
        if not path.is_absolute() or not path.is_file() or path.name.lower() != "node.exe":
            raise ValueError("请选择 node.exe 的完整路径。")
        settings["nodePath"] = str(path)
    else:
        settings.pop("nodePath", None)


def wait_mode(waiting):
    if waiting.get("background"):
        return "background"
    if waiting.get("supervise"):
        return "supervised"
    return "periodic" if waiting.get("progressMinutes") else "silent"


def apply_waiting(settings, mode, fields):
    previous = settings.get("waiting", {})
    waiting = {**previous, **fields, "background": mode == "background", "supervise": mode == "supervised"}
    reports = mode in ("periodic", "supervised")
    if not reports:
        waiting["progressMinutes"] = "0"
    for key in ("minutes", "progressMinutes"):
        minimum = 0 if key == "progressMinutes" and not reports else 1
        value = str(waiting[key])
        if not value.isdecimal() or not minimum <= int(value) <= 59:
            raise ValueError("请选择 1–59 分钟的等待时间和汇报间隔。")
        waiting[key] = int(value)
    # Older configurations may request progress on later explicit background waits.
    if waiting["background"] and previous.get("background"):
        waiting["progressMinutes"] = previous.get("progressMinutes", 0)
    settings["waiting"] = waiting
