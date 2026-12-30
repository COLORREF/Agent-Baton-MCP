"""CodeBuddy account flow, model queries and local configuration rules."""
import http.client
import json
from pathlib import Path
import os
import re
import secrets
import socket
import subprocess as sp
import tempfile
import time

from ..config import ROOT, resolve
from .runtime import HIDDEN, dedicated_node, node, stop_host, workspace
from .storage import check_folder


PASSWORD = re.compile(r"[-A-Za-z0-9._~+/=]{16,256}")


def available(entry):
    return resolve(entry).is_file()


def entry_path(value):
    path = Path(value)
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def command(entry, selected, override=""):
    path = resolve(entry.strip())
    if not path.is_file() or path.name.lower() != "codebuddy":
        raise ValueError("请选择官方完整版的 bin/codebuddy 文件。")
    runtime = dedicated_node(override, "CodeBuddy") if override.strip() else node(selected.strip())
    return [runtime, str(path)]


def create_password(folder, value):
    if not PASSWORD.fullmatch(value):
        raise ValueError("密码长度或字符不符合要求。")
    check_folder(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", delete=False,
                                     prefix="web-", suffix=".txt", dir=folder) as f:
        f.write(value)
    return f.name


def password_source(cfg):
    return next((key for key in ("password", "passwordEnv", "passwordFile") if cfg.get(key)), "random")


def password_fields(existing, source, value):
    ref = value.strip()
    if source == "passwordFile" and not resolve(ref).is_file():
        raise ValueError("请选择存在的密码文件。")
    if source == "passwordEnv" and not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", ref):
        raise ValueError("请输入有效的环境变量名。")
    if source == "password" and not PASSWORD.fullmatch(value):
        raise ValueError("网页密码应为 16–256 位字母、数字或 ._~+/=-，请勿使用账号密码。")
    fields = {"password": "", "passwordFile": "", "passwordEnv": ""}
    if source == "passwordEnv" and password_source(existing) == source:
        fields["passwordFile"] = existing.get("passwordFile", "")
    if source != "random":
        fields[source] = ref
    return fields


def context_window(text):
    value = text.strip().lower() or "default"
    if value not in ("default", "lowest", "highest") and not re.fullmatch(r"[1-9][0-9]*(?:[.][0-9]+)?[km]?", value):
        raise ValueError("上下文请填写 default、highest、lowest、1M、200K 或正整数。")
    return value


def model_options(info, selected):
    selected = selected.strip() or info.get("current")
    model = next((m for m in info.get("models", []) if m["id"] == selected), {})
    caps = info.get("capabilities", {}) if selected == info.get("selected") else {}
    base = ["default", "highest", "lowest"]
    levels = base + caps.get("efforts", model.get("efforts") or [])
    windows = base + [str(n) for n in caps.get("context_windows", [])]
    return levels, windows, model.get("max_input_tokens"), caps.get("context_window")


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
