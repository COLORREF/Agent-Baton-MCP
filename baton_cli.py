"""Configuration persistence and CLI operations shared by the settings pages."""
import http.client
import secrets
import socket
import time
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from baton_storage import data_root, check_folder

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "package.json"
HIDDEN = getattr(sp, "CREATE_NO_WINDOW", 0)

def resolve(value):
    return (ROOT / value).resolve()


def node(selected=None):
    if selected is None:
        selected = json.loads(CONFIG.read_text("utf-8-sig")).get("baton", {}).get("nodePath", "")
    candidate = os.getenv("BATON_NODE") or selected or ROOT / "runtime/node.exe"
    if not selected and not os.getenv("BATON_NODE") and not Path(candidate).is_file():
        candidate = shutil.which("node.exe") or candidate
    if not Path(candidate).is_absolute() or Path(candidate).name.lower() != "node.exe" or not Path(candidate).is_file():
        raise ValueError("请在常规与接入中选择 node.exe，或检查 BATON_NODE。")
    return str(Path(candidate).resolve())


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


def workspace():
    settings = json.loads(CONFIG.read_text("utf-8-sig")).get("baton", {})
    folder = data_root(settings.get("dataDir", "")) / "cli-setup"
    check_folder(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def cli_env():
    return {**os.environ, "DISABLE_AUTOUPDATER": "1"}


def query_models(command, selected=""):
    response = sp.run([command[0], str(ROOT / "src/model-info.mjs"), command[1], str(workspace()), selected],
                      env=cli_env(), cwd=ROOT, creationflags=HIDDEN,
                      capture_output=True, timeout=100, check=True)
    result = json.loads(response.stdout)
    if result.get("error") == "login":
        raise ValueError("请先登录所选 CLI。")
    if not result.get("models"):
        raise ValueError("无法获取模型。若显示已登录但认证失败，请退出 CLI 账号后重新登录。")
    return result


def stop_host():
    # Use the MCP's authenticated transport, without invoking any .cmd or .ps1.
    source = """import {call} from './src/client.mjs';
    try {await call('shutdown',{},undefined,false)}
    catch(e){process.exitCode=e.message==='Still running'?2:1}"""
    result = sp.run([node(), "--input-type=module", "-e", source], cwd=ROOT,
                    env={**os.environ, "BATON_CONFIG": str(CONFIG)}, timeout=12,
                    creationflags=HIDDEN, capture_output=True)
    if result.returncode == 2:
        raise ValueError("有进行中的任务，请在任务结束后重试。")
    if result.returncode:
        raise ValueError("停止失败，请检查 Node.js 路径与宿主状态。")


def account_request(command, action, method, cancel):
    """Use the official loopback account endpoints, never the interactive TUI."""
    if action in ("logout", "switch"):
        stop_host()
    host = "127.0.0.1"
    with socket.socket() as sock:
        sock.bind((host, 0))
        port = sock.getsockname()[1]
    password = secrets.token_hex(32)
    proc = sp.Popen([*command, "--serve", "--host", host, "--port", str(port),
                     "--auth", "password", "--permission-mode", "default",
                     "--no-session-persistence"],
                    cwd=workspace(), creationflags=HIDDEN, stdin=sp.DEVNULL,
                    stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                    env={**cli_env(), "SERVER__HOST": host,
                         "CODEBUDDY_GATEWAY_PASSWORD": password})

    def request(endpoint):
        conn = http.client.HTTPConnection(host, port, timeout=20 if endpoint == "login" else 6)
        try:
            body = json.dumps({"method": method}) if endpoint == "login" else None
            conn.request("GET" if endpoint == "status" else "POST",
                         "/api/v1/auth/account/" + endpoint, body=body,
                         headers={"x-codebuddy-request": "1", "Content-Type": "application/json",
                                  "Authorization": "Bearer " + password})
            r = conn.getresponse()
            if r.status != 200:
                raise ValueError(f"CLI 账号接口返回 HTTP {r.status}，请刷新账号状态。")
            return json.load(r)["data"]
        finally:
            conn.close()

    try:
        deadline = time.monotonic() + 40
        while proc.poll() is None and time.monotonic() < deadline:
            if cancel.is_set():
                return None
            try:
                state = request("status")
                break
            except ConnectionRefusedError:
                cancel.wait(0.3)
        else:
            raise ValueError("启动账号服务失败，请核对 CLI 路径和版本。")
        return account_flow(request, state, action, method, cancel)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def account_flow(request, state, action, method, cancel):
    if not isinstance(state.get("authenticated"), bool):
        raise ValueError("无法确认登录状态，请检查 CLI 版本。")
    if action == "status" or cancel.is_set():
        return state
    if action in ("logout", "switch") and state["authenticated"]:
        if not request("logout").get("success"):
            raise ValueError("未确认退出成功，请刷新账号状态。")
        state = request("status")
        if state.get("authenticated") is not False:
            raise ValueError("账号仍显示已登录，请稍后重试。")
    if action == "logout" or state["authenticated"] or cancel.is_set():
        return state
    methods = [v["id"] for v in state.get("loginMethods", [])]
    if methods and method not in methods:
        raise ValueError("当前 CLI 不支持所选登录站点。")
    # The local CLI launches the authorization page. Opening authUrl again
    # here creates a second tab for the same login attempt.
    if not state.get("loginPending"):
        result = request("login")
        if not result.get("success") or result.get("loginError"):
            raise ValueError("无法启动 CLI 授权，请检查网络与所选站点。")
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        if cancel.wait(1):
            return None
        state = request("status")
        if state.get("authenticated") is True:
            return state
        if state.get("loginError") or not state.get("loginPending"):
            raise ValueError("登录未完成，请重新发起浏览器授权。")
    raise ValueError("等待授权超时，请刷新账号状态或重新登录。")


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


def desktop_plugin(runtime, action, mode="link"):
    args = [runtime, str(ROOT / "src/desktop-plugin.mjs"), action]
    if action == "install":
        args.append(mode)
    result = sp.run(args, cwd=ROOT,
                    creationflags=HIDDEN, capture_output=True, timeout=20)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip())
    return result.stdout.decode("utf-8").strip()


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
