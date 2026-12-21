"""Agent Baton settings. Standard library only. Double-click on Windows."""
import copy
import baton_codex as codex
import http.client
import secrets
import socket
import time
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess as sp
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "package.json"
HIDDEN = getattr(sp, "CREATE_NO_WINDOW", 0)

BLUE, INK, MUTED, PAPER = "#185ac6", "#162943", "#536782", "#f3f6fb"
FONT = "Microsoft YaHei UI"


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
    folder = Path.home() / ".agent-baton" / "cli-setup"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def cli_env(directory=None):
    env = {**os.environ, "DISABLE_AUTOUPDATER": "1",
           "CODEBUDDY_FORCE_LITE_WB_BUNDLE": "1" if directory else "0"}
    if directory:
        env.update(CODEBUDDY_CONFIG_DIR=str(directory), WORKBUDDY_CONFIG_DIR=str(directory))
    return env


def query_models(command, directory=None, selected=""):
    response = sp.run([command[0], str(ROOT / "src/model-info.mjs"), command[1], str(workspace()), selected],
                      env=cli_env(directory), cwd=ROOT, creationflags=HIDDEN,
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


def account_request(command, action, method, cancel, *, directory=None):
    """Use the official loopback account endpoints, never the interactive TUI."""
    if directory and action not in ("status", "login", "logout"):
        raise ValueError("内置 CLI 仅支持检测、登录和退出。")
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
                    env={**cli_env(directory), "SERVER__HOST": host,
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


def check_icons(root):
    size = max(22, round(root.winfo_fpixels("1i") * .22))
    icons = []
    for selected in (False, True):
        icon = tk.PhotoImage(master=root, width=size+9, height=size)
        icon.put(BLUE if selected else "#8496ab", to=(0, 0, size, size))
        if selected:
            for x in range(size):
                for y in range(size):
                    u, v = x/size, y/size
                    if (.15 <= u <= .42 and abs(v-u-.31) < .085 or
                            .39 <= u <= .85 and abs(v+u-1.12) < .085):
                        icon.put("white", (x, y))
        else:
            icon.put("white", to=(2, 2, size-2, size-2))
        icons.append(icon)
    return icons


def label(parent, text, hint=False):
    return ttk.Label(parent, text=text, style="Hint.TLabel" if hint else "TLabel")


class ModelOptions(ttk.Frame):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.info = {}
        page.effort = tk.StringVar(page, "default")
        page.window = tk.StringVar(page, "default")
        row = ttk.Frame(self)
        row.pack(fill="x")
        label(row, "思考等级  ").pack(side="left")
        self.level = ttk.Combobox(row, textvariable=page.effort, width=13, state="readonly")
        self.level.pack(side="left")
        label(row, "    上下文  ").pack(side="left")
        self.size = ttk.Combobox(row, textvariable=page.window, width=14)
        self.size.pack(side="left")
        label(row, "  default 原生 · highest 最高 · lowest 最低", True).pack(side="left")
        self.hint = label(self, "", True)
        self.hint.pack(anchor="w")
        page.model.trace_add("write", self.refresh)
        self.refresh()

    def refresh(self, *_):
        selected = self.page.model.get().strip() or self.info.get("current")
        model = next((m for m in self.info.get("models", []) if m["id"] == selected), {})
        caps = self.info.get("capabilities", {}) if selected == self.info.get("selected") else {}
        levels = caps.get("efforts", model.get("efforts") or [])
        windows = caps.get("context_windows", [])
        base = ["default", "highest", "lowest"]
        self.level.configure(values=base + levels)
        self.size.configure(values=base + [str(n) for n in windows])
        limit = model.get("max_input_tokens") or "未知"
        current = caps.get("context_window") or "未确认"
        suffix = "请重新选择思考等级" if self.page.effort.get() not in base + levels else "可输入 1M，发送前校验"
        self.hint.configure(text=f"标称输入上限 {limit} · 探测窗口 {current} · {suffix}")

    def update_models(self, result):
        self.info = result
        ids = [m["id"] for m in result["models"]]
        self.page.models.configure(values=["", *ids])
        self.refresh()
        self.page.app.status.set(f"已获取 {len(ids)} 个模型。选择后再次查询可核对会话档位。")

    def load(self, cfg):
        self.info = {}
        self.page.effort.set(cfg.get("defaultEffort", "default"))
        self.page.window.set(cfg.get("defaultContextWindow", "default"))
        self.refresh()

    def apply(self, data):
        value = self.page.window.get().strip().lower() or "default"
        if value not in ("default", "lowest", "highest") and not re.fullmatch(r"[1-9][0-9]*(?:[.][0-9]+)?[km]?", value):
            raise ValueError("上下文请填写 default、highest、lowest、1M、200K 或正整数。")
        data.update(defaultEffort=self.page.effort.get(), defaultContextWindow=value)


class CodeBuddyPage(ttk.Frame):
    key, title = "codebuddy", "CodeBuddy Code"
    modes = ("随机密码", "密码文件", "环境变量", "固定密码（JSON）")

    def __init__(self, app):
        super().__init__(app.tabs, padding=(22, 16))
        self.app = app
        self.columnconfigure(1, weight=1)
        self.enabled = tk.BooleanVar(self)
        self.entry = tk.StringVar(self)
        self.model = tk.StringVar(self)
        self.mode = tk.StringVar(self)
        self.web = tk.BooleanVar(self)
        self.console = tk.BooleanVar(self)
        self.refs = {mode: tk.StringVar(self) for mode in self.modes}
        top = ttk.Frame(self)
        top.grid(row=0, column=0, columnspan=3, sticky="ew")
        ttk.Checkbutton(top, text="启用 CodeBuddy Code", variable=self.enabled).pack(side="left")
        ttk.Button(top, text="退出账号", command=self.sign_out).pack(side="right")
        ttk.Button(top, text="切换账号", command=lambda: self.sign_out(True)).pack(side="right", padx=8)
        ttk.Button(top, text="登录", command=lambda: self.account("login")).pack(side="right")
        bar = ttk.Frame(self)
        bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(12, 2))
        self.account_text = label(bar, "账号状态待刷新")
        self.account_text.pack(side="left")
        self.site = ttk.Combobox(bar, values=("中国站", "国际站"), state="readonly", width=9)
        self.site.current(0)
        self.entry.trace_add("write", lambda *_: self.account_text.configure(text="账号状态待刷新"))
        self.site.pack(side="right")
        ttk.Button(bar, text="刷新状态", command=self.account).pack(side="right", padx=8)
        self.cancel = None
        self.cancel_btn = ttk.Button(bar, text="取消等待", command=lambda: self.cancel.set())
        label(self, "CLI 入口").grid(row=2, column=0, sticky="w", padx=(0, 18))
        ttk.Entry(self, textvariable=self.entry).grid(row=2, column=1, sticky="ew", pady=(17, 4))
        ttk.Button(self, text="浏览…", command=self.browse).grid(row=2, column=2, padx=(12, 0), sticky="e")
        label(self, "选择官方完整版的 bin/codebuddy 文件。请只使用可信来源。", True).grid(row=3, column=1, columnspan=2, sticky="w")
        label(self, "默认模型").grid(row=4, column=0, sticky="w")
        self.models = ttk.Combobox(self, textvariable=self.model)
        self.models.grid(row=4, column=1, sticky="ew", pady=(15, 4))
        self.refresh = ttk.Button(self, text="获取模型", command=self.fetch)
        self.refresh.grid(row=4, column=2, sticky="e")
        label(self, "留空沿用原生模型。查询时禁用会话持久化，不发送消息。", True).grid(row=5, column=1, columnspan=2, sticky="w")
        self.options = ModelOptions(self)
        self.options.grid(row=6, column=0, columnspan=3, sticky="ew", pady=8)
        label(self, "启动选项").grid(row=7, column=0, sticky="w")
        opts = ttk.Frame(self)
        opts.grid(row=7, column=1, columnspan=2, sticky="w")
        ttk.Checkbutton(opts, text="自动打开网页", variable=self.web).pack(side="left")
        ttk.Checkbutton(opts, text="显示状态控制台（不显示密码）", variable=self.console).pack(side="left", padx=24)
        label(self, "网页密码").grid(row=8, column=0, sticky="w")
        mode = ttk.Combobox(self, values=self.modes, textvariable=self.mode, state="readonly", width=16)
        mode.grid(row=8, column=1, sticky="w", pady=(15, 8))
        mode.bind("<<ComboboxSelected>>", self.sync)
        self.create = ttk.Button(self, text="新建密码文件", command=self.new_password)
        self.create.grid(row=8, column=2, sticky="e")
        self.ref = ttk.Entry(self, exportselection=False)
        self.ref.grid(row=9, column=1, sticky="ew")
        self.pick = ttk.Button(self, text="选择文件…", command=self.password_file)
        self.pick.grid(row=9, column=2, sticky="e")
        self.hint = label(self, "", True)
        self.hint.grid(row=10, column=1, columnspan=2, sticky="w", pady=6)

    def sync(self, event=None):
        idx = self.modes.index(self.mode.get())
        self.ref.configure(textvariable=self.refs[self.mode.get()], state="normal" if idx else "disabled",
                           show="●" if idx == 3 else "")
        self.pick.configure(text="显示密码" if idx == 3 else "选择文件…",
                            command=self.toggle_password if idx == 3 else self.password_file)
        self.create.grid() if idx == 1 else self.create.grid_remove()
        self.pick.grid() if idx in (1, 3) else self.pick.grid_remove()
        self.ref.grid() if idx else self.ref.grid_remove()
        self.hint.configure(text=("临时密码由服务生成。请用自动打开的页面或 baton_open 登录。",
                                  "选择已有的单行密码文件。只保存路径，不读取内容。",
                                  "只填环境变量名，例如 BATON_WEB_PASSWORD，不要填密码。",
                                  "16–256 位，明文存入 package.json。请勿提交或分享此文件。")[idx])

    def toggle_password(self):
        masked = bool(self.ref.cget("show"))
        self.ref.configure(show="" if masked else "●")
        self.pick.configure(text="隐藏密码" if masked else "显示密码")

    def browse(self):
        value = filedialog.askopenfilename(parent=self.app, title="选择 CodeBuddy 完整版入口")
        if value:
            path = Path(value)
            self.entry.set(path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path))
            self.models.configure(values=())

    def password_file(self):
        value = filedialog.askopenfilename(parent=self.app, title="选择本机私有密码文件")
        if value:
            self.refs[self.modes[1]].set(value)

    def new_password(self):
        value = simpledialog.askstring("设置 Web UI 密码",
            "请输入 16–256 位独立密码（字母、数字或 ._~+/=-）。\n"
            "密码将以明文保存在个人目录 .agent-baton 下，请勿使用账号密码。",
            parent=self.app, show="*")
        if value is None:
            return
        if not re.fullmatch(r"[-A-Za-z0-9._~+/=]{16,256}", value):
            raise ValueError("密码长度或字符不符合要求。")
        folder = Path.home() / ".agent-baton"
        folder.mkdir(mode=0o700, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", delete=False,
                                         prefix="web-", suffix=".txt", dir=folder) as f:
            f.write(value)
        self.refs[self.modes[1]].set(f.name)
        self.app.status.set("已新建密码文件。请保存配置以使用该文件。")

    def load(self, data):
        c = data.get(self.key, {})
        self.enabled.set(c.get("enabled", False))
        entry = c.get("entry", "runtime/codebuddy/bin/codebuddy")
        if self.entry.get() != entry:
            self.entry.set(entry)
        self.model.set(c.get("defaultModel", ""))
        self.options.load(c)
        self.web.set(c.get("openWeb", True))
        self.console.set(c.get("showConsole", False))
        self.refs[self.modes[1]].set(c.get("passwordFile", ""))
        self.refs[self.modes[2]].set(c.get("passwordEnv", ""))
        self.refs[self.modes[3]].set(c.get("password", ""))
        self.mode.set(self.modes[3 if c.get("password") else 2 if c.get("passwordEnv") else 1 if c.get("passwordFile") else 0])
        self.original_mode = self.mode.get()
        self.sync()

    def command(self):
        entry = resolve(self.entry.get().strip())
        if not entry.is_file() or entry.name.lower() != "codebuddy":
            raise ValueError("请选择官方完整版的 bin/codebuddy 文件。")
        return [node(self.app.node_path.get().strip()), str(entry)]

    def apply(self, data):
        if self.enabled.get():
            self.command()
        idx = self.modes.index(self.mode.get())
        ref = self.refs[self.mode.get()].get().strip()
        if idx == 1 and not resolve(ref).is_file():
            raise ValueError("请选择存在的密码文件。")
        if idx == 2 and not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", ref):
            raise ValueError("请输入有效的环境变量名。")
        if idx == 3 and not re.fullmatch(r"[-A-Za-z0-9._~+/=]{16,256}", self.refs[self.mode.get()].get()):
            raise ValueError("网页密码应为 16–256 位字母、数字或 ._~+/=-，请勿使用账号密码。")
        existing = data.setdefault(self.key, {})
        self.options.apply(existing)
        fallback = existing.get("passwordFile", "") if idx == 2 and self.mode.get() == self.original_mode else ""
        existing.update(enabled=self.enabled.get(), entry=self.entry.get().strip(),
            defaultModel=self.model.get().strip(), openWeb=self.web.get(), showConsole=self.console.get(),
            passwordFile=ref if idx == 1 else fallback, passwordEnv=ref if idx == 2 else "",
            password=ref if idx == 3 else "")

    def account(self, action="status"):
        if self.app.busy:
            return
        command = self.command()
        method = "external" if self.site.current() == 1 else "internal"
        self.cancel = threading.Event()
        self.account_text.configure(text="正在检查账号…" if action == "status" else "正在处理账号请求…")
        if action in ("login", "switch"):
            self.cancel_btn.pack(side="right", padx=8)
        def finish():
            self.cancel_btn.pack_forget()
            self.account_text.configure(text="账号状态待刷新")
        def done(state):
            finish()
            if state is None or self.cancel.is_set():
                self.app.status.set("已取消等待。可刷新账号状态。")
                return
            if self.entry.get().strip() != saved_entry:
                self.app.status.set("入口已改变，请重新刷新。")
                return
            if not state["authenticated"]:
                self.account_text.configure(text="未登录")
                self.models.configure(values=())
                self.app.status.set("点击登录，在浏览器完成官方授权。")
                return
            account = state.get("account") or {}
            name = account.get("userName") or "CodeBuddy"
            self.account_text.configure(text="已登录  ·  " + str(name)[:24])
            if action in ("login", "switch"):
                self.models.configure(values=())
                self.fetch()
            else:
                self.app.status.set("当前账号可用。")
        saved_entry = self.entry.get().strip()
        text = {"login": "请在浏览器中授权，已登录则直接刷新模型。",
                "switch": "正在切换账号，请在浏览器中登录新账号。",
                "logout": "正在退出当前账号。", "status": "正在检测 CodeBuddy 登录状态…"}
        self.app.run(text[action], lambda: account_request(command, action, method, self.cancel),
                     done, on_error=finish, quiet=action == "status")

    def sign_out(self, switch=False):
        if self.app.busy:
            return
        action = "切换账号" if switch else "退出账号"
        if messagebox.askyesno(action, "将停止当前配置的空闲服务并退出 CodeBuddy CLI 账号。\n"
                               "使用同一登录状态的其他窗口也可能受影响。"
                               + ("\n退出后请在浏览器中授权另一个账号。" if switch else "")
                               + "\n确定继续？", parent=self.app, default="no"):
            self.account("switch" if switch else "logout")

    def fetch(self):
        command = self.command()
        def done(result):
            if command != self.command():
                self.app.status.set("CLI 路径已更改，请重新查询。")
                return
            self.options.update_models(result)
        selected = self.model.get().strip()
        self.app.run("正在查询可用模型…", lambda: query_models(command, selected=selected), done)


def workbuddy_entry(exe):
    folder = exe.parent
    if exe.name.lower() == "workbuddy.exe":
        versions = folder / "versions"
        folders = [v for v in versions.glob("*") if re.fullmatch(r"\d+(?:\.\d+)+", v.name)]
        folders.sort(key=lambda v: tuple(map(int, v.name.split("."))), reverse=True)
        folders.append(folder)
    else:
        folders = [folder]
    for version in folders:
        cli = version / "resources/app.asar.unpacked/cli"
        if (cli / "bin/codebuddy").is_file() and (cli / "dist/codebuddy-lite-wb.mjs").is_file():
            return cli / "bin/codebuddy"
    raise ValueError("未找到内置精简版 CLI，请选择实际版本目录的 WorkBuddy-app.exe。")


class WorkBuddyPage(ttk.Frame):
    key, title = "workbuddy", "WorkBuddy"

    def __init__(self, app):
        super().__init__(app.tabs, padding=22)
        self.app = app
        self.enabled = tk.BooleanVar(self)
        self.directory = tk.StringVar(self)
        self.model = tk.StringVar(self)
        ttk.Checkbutton(self, text="启用 WorkBuddy 内置 CLI", variable=self.enabled).pack(anchor="w", pady=(0, 8))
        self.exe = tk.StringVar(self)
        self.cancel = threading.Event()
        label(self, "WorkBuddy 桌面程序").pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=8)
        ttk.Entry(row, textvariable=self.exe).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="浏览…", command=self.browse).pack(side="left", padx=6)
        self.path_label = label(self, "", True)
        self.path_label.configure(wraplength=800)
        self.path_label.pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(12, 0))
        label(row, "CLI 配置目录  ").pack(side="left")
        ttk.Combobox(row, textvariable=self.directory, values=[str(Path.home()/v) for v in (".workbuddy", ".codebuddy")]).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="浏览…", command=self.browse_dir).pack(side="left", padx=6)
        label(self, "登录、模型查询和会话存储共用此目录。委派项目由调用时的 cwd 指定。", True).pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(12, 0))
        label(row, "默认模型 ID   ").pack(side="left")
        self.models = ttk.Combobox(row, textvariable=self.model)
        self.models.pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="查询模型", command=self.fetch).pack(side="left", padx=6)
        self.options = ModelOptions(self)
        self.options.pack(fill="x", pady=(8, 0))
        self.state_label = label(self, "内置 CLI 状态待检测")
        self.state_label.pack(anchor="w", pady=14)
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="刷新状态", command=self.check).pack(side="left")
        self.site = ttk.Combobox(bar, values=("中国站", "国际站"), state="readonly", width=9)
        self.site.current(0)
        self.site.pack(side="left", padx=8)
        ttk.Button(bar, text="内置 CLI 登录", command=lambda: self.check("login")).pack(side="left")
        ttk.Button(bar, text="退出内置 CLI 账号", command=lambda: self.check("logout")).pack(side="left", padx=6)
        self.cancel_btn = ttk.Button(bar, text="取消等待", command=self.cancel.set)
        ttk.Button(bar, text="桌面端登录说明", command=self.instructions).pack(side="right")
        label(self, "若显示已登录但委派提示认证失败，请先退出内置 CLI 账号，再重新登录。", True).pack(anchor="w", pady=(16, 4))
        label(self, "CLI 可能与 CodeBuddy 共享账号。默认模型留空沿用原生设置，暂不支持桌面同步。", True).pack(anchor="w")
        self.directory.trace_add("write", self.refresh_path)
        self.exe.trace_add("write", self.refresh_path)
        app.node_path.trace_add("write", self.refresh_path)

    def instructions(self):
        messagebox.showinfo("桌面端登录", "请手动打开 WorkBuddy，完成登录后在桌面端确认账号。此处的刷新仅查询内置 CLI。", parent=self)

    def browse(self):
        path = filedialog.askopenfilename(parent=self, title="选择 WorkBuddy.exe 或 WorkBuddy-app.exe",
                                          filetypes=[("WorkBuddy", "*.exe")])
        if path:
            self.exe.set(path)

    def browse_dir(self):
        path = filedialog.askdirectory(parent=self, mustexist=True)
        if path:
            self.directory.set(path)

    def config_dir(self):
        path = Path(self.directory.get().strip())
        if not path.is_absolute() or not path.is_dir():
            raise ValueError("请选择已存在的 CLI 配置目录。")
        return path

    def command(self):
        return [node(self.app.node_path.get().strip()), str(self.entry())]

    def fetch(self):
        command, directory = self.command(), self.config_dir()
        def done(result):
            if command == self.command() and directory == self.config_dir():
                self.options.update_models(result)
        selected = self.model.get().strip()
        self.app.run("正在查询内置 CLI 模型…", lambda: query_models(command, directory, selected), done)

    def refresh_path(self, *_):
        self.models.configure(values=())
        self.state_label.configure(text="内置 CLI 状态待检测")
        try:
            text = str(self.entry())
        except ValueError as exc:
            text = str(exc)
        self.path_label.configure(text=text)

    def entry(self):
        exe = Path(self.exe.get().strip())
        if not exe.is_absolute() or exe.name.lower() not in ("workbuddy.exe", "workbuddy-app.exe") or not exe.is_file():
            raise ValueError("请选择 WorkBuddy.exe 或 WorkBuddy-app.exe。")
        return workbuddy_entry(exe)

    def load(self, data):
        default = Path(os.getenv("ProgramFiles", "C:/Program Files")) / "WorkBuddy/WorkBuddy.exe"
        cfg = data.get(self.key, {})
        self.exe.set(cfg.get("exe") or (str(default) if default.is_file() else ""))
        self.enabled.set(cfg.get("enabled", False))
        self.directory.set(cfg.get("configDir") or str(Path.home()/".workbuddy"))
        self.model.set(cfg.get("defaultModel", ""))
        self.options.load(cfg)
        self.initial = self.snapshot()

    def snapshot(self):
        return self.enabled.get(), self.exe.get().strip(), self.directory.get().strip(), self.model.get().strip()

    def apply(self, data):
        enabled, exe, directory, model = self.snapshot()
        if enabled:
            self.command()
            self.config_dir()
        self.options.apply(data.setdefault(self.key, {}))
        if self.initial != self.snapshot():
            data.setdefault(self.key, {}).update(enabled=enabled, exe=exe, configDir=directory, defaultModel=model)

    def check(self, action="status"):
        if self.app.busy:
            return
        command, directory = self.command(), self.config_dir()
        if action == "logout" and not messagebox.askyesno(
            "退出内置 CLI 账号",
            "将先停止当前配置的空闲服务，再通过 WorkBuddy 内置 CLI 退出账号。\n"
            "这可能同时退出共享登录状态的 CodeBuddy。正在执行委派时会取消退出。\n\n确定继续？",
            parent=self, default="no"
        ):
            return
        method = "external" if self.site.current() == 1 else "internal"
        self.cancel.clear()
        self.state_label.configure(text="正在查询内置 CLI…")
        if action == "login":
            self.cancel_btn.pack(side="left", padx=6)

        def finish():
            self.cancel_btn.pack_forget()
            self.state_label.configure(text="内置 CLI 状态未确认")

        def done(state):
            finish()
            if state is None or self.cancel.is_set():
                self.app.status.set("已取消等待。")
                return
            if command != self.command() or directory != self.config_dir():
                self.app.status.set("路径已变更，请刷新。")
                return
            status = "已登录" if state["authenticated"] else "未登录"
            self.state_label.configure(text="内置 CLI 报告" + status)
            if action == "logout":
                self.models.configure(values=())
                self.app.status.set("内置 CLI 已确认未登录，可重新登录。")
            elif state["authenticated"]:
                self.app.status.set("若委派提示认证失败，请退出内置 CLI 账号后重新登录。")
            else:
                self.app.status.set("请点击内置 CLI 登录。")

        progress = "正在退出内置 CLI 账号并复核状态…" if action == "logout" else "正在查询内置 CLI 账号…"
        self.app.run(progress,
                     lambda: account_request(command, action, method, self.cancel, directory=directory), done, on_error=finish)


ADAPTERS = (CodeBuddyPage, WorkBuddyPage)


class Settings(tk.Tk):
    def __init__(self):
        super().__init__()
        self.withdraw()
        self.title("Agent Baton MCP  ·  配置")
        self.configure(bg=PAPER)
        self.option_add("*Font", (FONT, 12))
        s = ttk.Style(self)
        s.theme_use("clam")
        for name in ("TFrame", "TLabel", "TCheckbutton"):
            s.configure(name, background="white", foreground=INK, font=(FONT, 12))
        self.icons = check_icons(self)
        s.element_create("Baton.indicator", "image", self.icons[0], ("selected", self.icons[1]))
        s.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
            ("Baton.indicator", {"side": "left", "sticky": ""}),
            ("Checkbutton.focus", {"side": "left", "children": [("Checkbutton.label", {"sticky": "nswe"})]})
        ]})])
        s.map("TCheckbutton", background=[("active", "white")])
        s.configure("Hint.TLabel", foreground=MUTED, font=(FONT, 10))
        s.configure("TEntry", padding=8, bordercolor="#cbd6e4")
        s.configure("TCombobox", padding=8, bordercolor="#cbd6e4")
        s.configure("TButton", padding=(15, 8), background="#edf3fe", foreground=BLUE,
                    font=(FONT, 12), borderwidth=0)
        s.map("TButton", background=[("active", "#dce8fb")])
        s.configure("Save.TButton", background=BLUE, foreground="white", padding=(19, 8))
        s.map("Save.TButton", background=[("active", "#104394")])
        s.configure("TNotebook", background=PAPER, borderwidth=0)
        s.configure("TNotebook.Tab", padding=(18, 9), font=(FONT, 12, "bold"))
        s.map("TNotebook.Tab", background=[("selected","white"),("!selected",PAPER)],
              foreground=[("selected",BLUE),("!selected",MUTED)])
        head = tk.Frame(self, bg=PAPER)
        head.pack(fill="x", padx=22, pady=(18, 12))
        tk.Label(head, text="Agent Baton", font=(FONT, 21, "bold"), fg=INK, bg=PAPER).pack(side="left")
        tk.Label(head, text="MCP 配置", fg=BLUE, bg=PAPER).pack(side="left", padx=12)
        tk.Label(head, text="package.json", font=("Consolas", 10), fg=MUTED, bg=PAPER).pack(side="right")
        self.status = tk.StringVar(self)
        self.jobs = queue.Queue()
        self.busy = False
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=22)
        self.node_path = tk.StringVar(self)
        self.pages = [cls(self) for cls in ADAPTERS]
        for page in self.pages:
            self.tabs.add(page, text=page.title)
        routing = ttk.Frame(self.tabs, padding=24)
        self.tabs.add(routing, text="委派设置")
        self.orders = {
            "自动（优先已启用的 CodeBuddy）": [],
            "WorkBuddy → CodeBuddy": ["workbuddy", "codebuddy"],
            "CodeBuddy → WorkBuddy": ["codebuddy", "workbuddy"],
        }
        label(routing, "默认 CLI 与调用顺序").pack(anchor="w")
        self.order = ttk.Combobox(routing, values=list(self.orders), state="readonly", width=42)
        self.order.pack(anchor="w", pady=8)
        self.fallback = tk.BooleanVar(self)
        ttk.Checkbutton(routing, text="默认 CLI 不可用或没有匹配模型时，自动尝试下一项",
                        variable=self.fallback).pack(anchor="w", pady=6)
        label(routing, "仅限未指定助手的新任务。顺延可能使用另一账号及额度。已发送的任务不会重发。", True).pack(anchor="w")
        ttk.Separator(routing).pack(fill="x", pady=18)
        label(routing, "模型匹配方式").pack(anchor="w")
        self.match = ttk.Combobox(routing, state="readonly", width=42,
                                  values=("智能匹配（ID、名称、关键词）", "仅接受完整模型 ID"))
        self.match.pack(anchor="w", pady=8)
        label(routing, "匹配到多个模型时").pack(anchor="w")
        self.ambiguity = ttk.Combobox(routing, state="readonly", width=42,
                                      values=("询问用户", "优先匹配的默认模型，否则询问"))
        self.ambiguity.pack(anchor="w", pady=8)
        label(routing, "未指定模型时沿用对应助手的默认设置。续聊保留原助手和会话模型。", True).pack(anchor="w")
        ttk.Separator(routing).pack(fill="x", pady=14)
        label(routing, "CodeBuddy 新会话权限").pack(anchor="w")
        self.permissions = {
            "default · 沿用原生常规审批": "default",
            "auto · 由 CodeBuddy 自动审查操作": "auto",
            "acceptEdits · 自动允许编辑，命令仍需检查": "acceptEdits",
        }
        self.permission = ttk.Combobox(routing, values=list(self.permissions), state="readonly", width=46)
        self.permission.pack(anchor="w", pady=6)
        label(routing, "auto 可能自动执行命令和写入文件。仅在可信项目启用，实际行为由 CodeBuddy 决定。", True).pack(anchor="w")
        self.dialogs = tk.BooleanVar(self)
        ttk.Checkbutton(routing, text="需要人工确认时弹窗（所有助手，关闭后使用 approve.cmd）",
                        variable=self.dialogs).pack(anchor="w", pady=8)
        wait = ttk.Frame(self.tabs, padding=24)
        self.tabs.add(wait, text="委派等待")
        self.wait_fields = dict(minutes=tk.StringVar(self), progressMinutes=tk.StringVar(self),
                                autoRenew=tk.BooleanVar(self), duringApproval=tk.BooleanVar(self))
        self.wait_mode = tk.StringVar(self)
        label(wait, "MCP 委派等待模式").pack(anchor="w")
        for value, title in [("silent", "静默等待（推荐） · 尽量长时间等待，收到结果后评审"),
                             ("periodic", "定期汇报 · 主助手只汇报 MCP 返回的进度"),
                             ("supervised", "自主监督 · 到达间隔后，主助手可按需只读检查工作成果"),
                             ("background", "后台委派 · 立即返回任务编号")]:
            ttk.Radiobutton(wait, text=title, value=value, variable=self.wait_mode).pack(anchor="w", pady=5)
        for key, title in [("minutes", "单次阻塞等待（分钟，1–59）"),
                           ("progressMinutes", "汇报或监督间隔（分钟，1–59）")]:
            row = ttk.Frame(wait)
            row.pack(anchor="w", pady=10)
            label(row, title).pack(side="left")
            spin = ttk.Spinbox(row, textvariable=self.wait_fields[key], from_=1, to=59, width=8)
            spin.pack(side="left", padx=12)
            if key == "progressMinutes":
                self.progress_spin = spin
        self.wait_mode.trace_add("write", self.sync_wait_mode)
        for key, title in [("autoRenew", "超时后自动续等"), ("duringApproval", "本机弹窗审批期间继续等待")]:
            ttk.Checkbutton(wait, text=title, variable=self.wait_fields[key]).pack(anchor="w", pady=8)
        for tip in ["MCP 单次调用最长 59 分钟。到达上限或汇报进度后，需要主助手继续调用 baton_wait。",
                    "静默模式会建议 Codex 延长外层等待。客户端仍可能提前唤醒主助手。",
                    "请在“常规与接入”检查 Codex 工具超时。空闲退出时间仅影响没有任务的宿主。"]:
            label(wait, tip, True).pack(anchor="w", pady=5)
        general = ttk.Frame(self.tabs, padding=24)
        self.tabs.add(general, text="常规与接入")
        self.idle = tk.StringVar(self)
        label(general, "空闲退出时间（分钟）").pack(anchor="w")
        ttk.Spinbox(general, textvariable=self.idle, from_=1, to=525600, width=12).pack(anchor="w", pady=8)
        label(general, "从上次调用结束计时。执行中或待审批时不会退出。网页操作不重置计时。", True).pack(anchor="w")
        ttk.Button(general, text="停止空闲服务", command=self.stop).pack(anchor="w", pady=12)
        ttk.Separator(general).pack(fill="x", pady=12)
        label(general, "Codex 接入").pack(anchor="w")
        row = ttk.Frame(general)
        row.pack(fill="x", pady=8)
        label(row, "Node.js  ").pack(side="left")
        ttk.Entry(row, textvariable=self.node_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="浏览…", command=self.browse_node).pack(side="left", padx=6)
        label(general, "选择 node.exe，留空时依次查找本地 runtime 和 PATH。环境变量 BATON_NODE 优先。", True).pack(anchor="w")
        self.registration = label(general, "", True)
        self.registration.configure(wraplength=770, justify="left")
        self.registration.pack(anchor="w", pady=6)
        row = ttk.Frame(general)
        row.pack(anchor="w")
        for title, action in [("检测接入", self.detect), ("更新 Codex 接入", self.install), ("复制接入配置", self.copy_toml)]:
            ttk.Button(row, text=title, command=action).pack(side="left", padx=4)
        ttk.Separator(general).pack(fill="x", pady=12)
        label(general, "可选技能 · 使用 MCP 无需安装。安装后可在其他项目中按名称选用 agent-baton。", True).pack(anchor="w")
        ttk.Button(general, text="安装或更新用户技能", command=self.install_skill).pack(anchor="w", pady=6)
        bottom = tk.Frame(self, bg=PAPER)
        bottom.pack(fill="x", padx=22, pady=16)
        self.save_btn = ttk.Button(bottom, text="保存配置", style="Save.TButton", command=self.save)
        self.save_btn.pack(side="right")
        ttk.Button(bottom, text="重新加载", command=self.reload).pack(side="right", padx=10)
        tk.Label(bottom, textvariable=self.status, bg=PAPER, fg=MUTED, font=(FONT, 10),
                 justify="left", wraplength=510).pack(side="left")
        self.bind("<Control-s>", lambda e: self.save())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.read()
        self.after(100, self.poll)
        self.update_idletasks()
        w, h = max(self.winfo_reqwidth()+24, 960), max(self.winfo_reqheight()+30, 705)
        self.minsize(self.winfo_reqwidth(), self.winfo_reqheight())
        self.geometry(f"{w}x{h}+{max(0,(self.winfo_screenwidth()-w)//2)}+{max(0,(self.winfo_screenheight()-h-45)//2)}")
        self.deiconify()
        for page in self.pages:
            if hasattr(page, "account") and page.enabled.get() and resolve(page.entry.get()).is_file():
                try:
                    page.account()
                except ValueError as exc:
                    self.status.set(str(exc))

    def report_callback_exception(self, exc, value, tb):
        messagebox.showerror("操作未完成", str(value), parent=self)

    def browse_node(self):
        path = filedialog.askopenfilename(parent=self, title="选择 Node.js", filetypes=[("Node.js", "node.exe")])
        if path:
            self.node_path.set(path)

    def sync_wait_mode(self, *_):
        enabled = self.wait_mode.get() in ("periodic", "supervised")
        self.progress_spin.configure(state="normal" if enabled else "disabled")
        if enabled and self.wait_fields["progressMinutes"].get() in ("", "0"):
            self.wait_fields["progressMinutes"].set("10")

    def read(self):
        if not CONFIG.exists():
            with CONFIG.open("xb") as config:
                config.write((ROOT / "package.example.json").read_bytes())
        raw = CONFIG.read_bytes()
        doc = json.loads(raw.decode("utf-8-sig"))
        settings = doc.get("baton", {})
        self.node_path.set(settings.get("nodePath", ""))
        policy = settings.get("routing", {})
        priority = policy.get("priority", [])
        first = priority[0] if priority else None
        self.order.current({None: 0, "workbuddy": 1, "codebuddy": 2}[first])
        self.fallback.set(policy.get("autoFallback", False))
        self.match.current(int(policy.get("modelMatch") == "exact"))
        self.ambiguity.current(int(policy.get("ambiguousModel") == "prefer_default"))
        mode = settings.get("codebuddy", {}).get("permissionMode", "default")
        self.permission.current(list(self.permissions.values()).index(mode) if mode in self.permissions.values() else 0)
        self.dialogs.set(settings.get("approvalDialog", True))
        self.idle.set(settings.get("idleMinutes", 90))
        waiting = settings.get("waiting", {})
        for key, default in dict(minutes=59, progressMinutes=0, autoRenew=True, duringApproval=True).items():
            self.wait_fields[key].set(waiting.get(key, default))
        self.wait_mode.set("background" if waiting.get("background") else
                           "supervised" if waiting.get("supervise") else
                           "periodic" if waiting.get("progressMinutes") else "silent")
        self.detect()
        for page in self.pages:
            page.load(settings)
        self.raw, self.doc = raw, doc
        self.status.set("已加载本地配置。保存后请重启 MCP。")
        self.baseline = self.snapshot()

    def snapshot(self):
        values = [self.idle.get(), self.node_path.get(), self.order.get(),
                  self.fallback.get(), self.match.get(), self.ambiguity.get(), self.permission.get(), self.dialogs.get()]
        values.append(self.wait_mode.get())
        values.extend(v.get() for v in self.wait_fields.values())
        for page in self.pages:
            values.extend(v.get() for v in vars(page).values() if isinstance(v, tk.Variable))
            values.extend(v.get() for v in getattr(page, "refs", {}).values())
        return values

    def discard(self):
        return self.snapshot() == self.baseline or messagebox.askyesno("尚未保存", "放弃未保存的修改？", parent=self)

    def close(self):
        if self.busy:
            self.status.set("请等当前操作完成再关闭。")
        elif self.discard():
            self.destroy()

    def reload(self):
        if not self.busy and self.discard():
            self.read()
            for page in self.pages:
                if hasattr(page, "account") and page.enabled.get():
                    page.account()

    def save(self):
        if self.busy:
            return
        doc = copy.deepcopy(self.doc)
        data = doc.setdefault("baton", {})
        value = self.idle.get().strip()
        if not value.isdecimal() or not 1 <= int(value) <= 525600:
            raise ValueError("空闲退出时间应为 1 至 525600 分钟的整数。")
        data["idleMinutes"] = int(value)
        waiting = {k: v.get() for k, v in self.wait_fields.items()}
        mode = self.wait_mode.get()
        waiting.update(background=mode == "background", supervise=mode == "supervised")
        if mode in ("silent", "background"):
            waiting["progressMinutes"] = "0"
        for key in ("minutes", "progressMinutes"):
            minimum = 0 if key == "progressMinutes" and mode in ("silent", "background") else 1
            if not waiting[key].isdecimal() or not minimum <= int(waiting[key]) <= 59:
                raise ValueError("请选择 1–59 分钟的等待时间和汇报间隔。")
            waiting[key] = int(waiting[key])
        # Older configurations could request progress for a later explicit wait on a background run.
        previous = data.get("waiting", {})
        if waiting["background"] and previous.get("background"):
            waiting["progressMinutes"] = previous.get("progressMinutes", 0)
        data["waiting"] = waiting
        data["approvalDialog"] = self.dialogs.get()
        data.setdefault("codebuddy", {})["permissionMode"] = self.permissions[self.permission.get()]
        data.setdefault("routing", {}).update(
            priority=self.orders[self.order.get()], autoFallback=self.fallback.get(),
            modelMatch=("smart", "exact")[self.match.current()],
            ambiguousModel=("ask", "prefer_default")[self.ambiguity.current()])
        selected = self.node_path.get().strip()
        if selected:
            path = Path(selected)
            if not path.is_absolute() or not path.is_file() or path.name.lower() != "node.exe":
                raise ValueError("请选择 node.exe 的完整路径。")
            data["nodePath"] = str(path)
        else:
            data.pop("nodePath", None)
        for page in self.pages:
            page.apply(data)
        save_document(CONFIG, self.raw, doc)
        self.read()
        self.status.set("已保存。旧服务仍用原密码。请先处理已有任务，再重启 MCP，使用新网页地址。")

    def desired(self):
        return codex.registration(node(self.node_path.get().strip()), ROOT / "src/server.mjs")

    def detect(self):
        path = codex.config_path()
        try:
            _, name, item = codex.inspect(path.read_bytes() if path.exists() else b"")
            text = f"{path}\n未注册 Agent Baton"
            if item is not None:
                expected = self.desired()
                diff = [k for k in expected if item.get(k) != expected[k]]
                state = "需要更新 " + ", ".join(diff) if diff else "参数匹配"
                if item.get("enabled") is False:
                    state += "（已禁用）"
                args = item.get("args") or []
                text = (f"{name} · {state} · tool_timeout_sec = {item.get('tool_timeout_sec', '未设置')}（建议 3600）\n"
                        f"Node.js  {item.get('command', '未指定')}\n入口  {args[0] if args else '未指定'}"
                        + ("  --long-wait" if "--long-wait" in args else ""))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            text = f"检测失败，{exc}"
        self.registration.configure(text=text)

    def install(self):
        if self.busy or self.snapshot() != self.baseline:
            raise ValueError("请先保存本地配置并等待当前操作结束。")
        path = codex.config_path()
        old = path.read_bytes() if path.exists() else None
        fields = self.desired()
        _, name, current = codex.inspect(old or b"")
        if current and (current.get("env") or {}).get("BATON_CONFIG"):
            raise ValueError("已有 BATON_CONFIG 自定义路径，请手动核对接入配置。")
        payload = codex.patch(old or b"", fields)
        prompt = (f"将更新 {path} 中的 {name}，替换启动命令、参数和工具超时。\n"
                  f"{codex.snippet(name, fields)}\n已有配置会备份到 config.toml.agent-baton.bak。继续吗？")
        if messagebox.askyesno("更新 Codex 接入", prompt, parent=self):
            codex.install(path, old, payload)
            self.detect()
            self.status.set("接入已更新。请先处理已有任务，再重启 Codex。")

    def copy_toml(self):
        path = codex.config_path()
        name = codex.inspect(path.read_bytes())[1] if path.exists() and codex.tomllib else "agent_baton"
        self.clipboard_clear()
        self.clipboard_append(codex.snippet(name, self.desired()))
        self.status.set("已复制 Codex 配置。")

    def install_skill(self):
        path = codex.skill_path()
        content = (ROOT / "SKILL.md").read_bytes()
        old = path.read_bytes() if path.exists() else None
        if old == content:
            self.status.set("用户技能已与当前安装目录一致。")
            return
        prompt = f"将写入用户技能，供所有项目使用。\n{path}\n只复制 SKILL.md，不修改 MCP 或 Codex 配置。"
        if old is not None:
            prompt += "\n将覆盖已有技能，并把当前内容备份到 SKILL.md.agent-baton.bak。"
        if messagebox.askyesno("安装 Agent Baton 技能", prompt, parent=self):
            codex.install(path, old, content)
            self.status.set("用户技能已保存。若技能列表未刷新，请重启 Codex。")

    def stop(self):
        self.run("正在检查已保存配置的服务…", stop_host,
                 lambda _: self.status.set("已请求停止空闲服务，或当前服务未运行。"))

    def run(self, text, fn, done, on_error=None, quiet=False):
        if self.busy:
            return
        self.busy = True
        self.on_error, self.quiet = on_error, quiet
        self.status.set(text)
        self.save_btn.state(["disabled"])
        def worker():
            try:
                self.jobs.put((done, fn(), None))
            except Exception as exc:
                self.jobs.put((done, None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        self.after(100, self.poll)
        try:
            done, data, error = self.jobs.get_nowait()
        except queue.Empty:
            return
        self.busy = False
        self.save_btn.state(["!disabled"])
        if error:
            if self.on_error:
                self.on_error()
            if self.quiet:
                self.status.set("账号状态查询失败，请检查 CLI 和网络后刷新。")
                return
            self.status.set("操作未完成。")
            messagebox.showerror("操作未完成", error, parent=self)
        else:
            done(data)


if __name__ == "__main__":
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    try:
        Settings().mainloop()
    except Exception as exc:
        messagebox.showerror("无法加载 Agent Baton 配置", str(exc))
