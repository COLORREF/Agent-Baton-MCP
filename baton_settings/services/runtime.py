"""Node selection, CLI scratch directory and local host lifecycle."""
import os
from pathlib import Path
import shutil
import subprocess as sp

from .. import config
from .storage import check_folder, data_root


HIDDEN = getattr(sp, "CREATE_NO_WINDOW", 0)


def dedicated_node(value, assistant):
    path = Path(value.strip())
    if not path.is_absolute() or path.name.lower() != "node.exe" or not path.is_file():
        raise ValueError(f"请选择有效的 {assistant} 专用 node.exe，或留空沿用公共版本。")
    return str(path.resolve())


def node(selected=None):
    if selected is None:
        selected = config.saved_settings().get("nodePath", "")
    candidate = os.getenv("BATON_NODE") or selected or config.ROOT / "runtime/node.exe"
    if not selected and not os.getenv("BATON_NODE") and not Path(candidate).is_file():
        candidate = shutil.which("node.exe") or candidate
    if not Path(candidate).is_absolute() or Path(candidate).name.lower() != "node.exe" or not Path(candidate).is_file():
        raise ValueError("请在常规与接入中选择 node.exe，或检查 BATON_NODE。")
    return str(Path(candidate).resolve())


def workspace():
    settings = config.saved_settings()
    folder = data_root(settings.get("dataDir", "")) / "cli-setup"
    check_folder(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def stop_host():
    # Use the MCP's authenticated transport, without invoking any .cmd or .ps1.
    source = """import {call} from './src/client.mjs';
    try {await call('shutdown',{},undefined,false)}
    catch(e){process.exitCode=e.message==='Still running'?2:1}"""
    result = sp.run([node(), "--input-type=module", "-e", source], cwd=config.ROOT,
                    env={**os.environ, "BATON_CONFIG": str(config.CONFIG)}, timeout=12,
                    creationflags=HIDDEN, capture_output=True)
    if result.returncode == 2:
        raise ValueError("有进行中的任务，请在任务结束后重试。")
    if result.returncode:
        raise ValueError("停止失败，请检查 Node.js 路径与宿主状态。")
