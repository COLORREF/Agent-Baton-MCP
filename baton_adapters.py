"""Native CLI account, model and web settings pages."""
import os
from pathlib import Path
import re
import tempfile
import threading
import tkinter as tk
from baton_widgets import Hint
from tkinter import filedialog, messagebox, simpledialog, ttk

from baton_cli import ROOT, resolve, node, query_models, account_request
from baton_storage import check_folder


def label(parent, text, hint=False):
    return Hint(parent, text) if hint else ttk.Label(parent, text=text)


class ModelOptions(ttk.Frame):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.info = {}
        page.effort = tk.StringVar(page, "default")
        page.window = tk.StringVar(page, "default")
        row = ttk.Frame(self)
        row.pack(fill="x")
        if page.key != "codebuddy":
            label(row, "思考等级  ").pack(side="left")
        self.level = ttk.Combobox(row, textvariable=page.effort, width=13, state="readonly")
        self.level.pack(side="left")
        label(row, "    上下文  ").pack(side="left")
        self.size = ttk.Combobox(row, textvariable=page.window, width=14)
        self.size.pack(side="left")
        ttk.Label(row, text="  default 原生 · highest 最高 · lowest 最低", style="Hint.TLabel").pack(side="left")
        self.hint = label(self, "", True)
        self.hint.pack(fill="x")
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
        self.hint.set_text(f"标称输入上限 {limit} · 探测窗口 {current} · {suffix}")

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
    permissions = {
        "default": "请求批准 · 按规则询问",
        "plan": "规划模式 · 只读分析",
        "acceptEdits": "允许编辑 · 命令仍需检查",
        "auto": "自动审批 · 由 CodeBuddy 审查操作",
        "dontAsk": "不询问 · 拒绝需要确认的操作",
        "bypassPermissions": "跳过审批 · 高风险，仅用于可信环境",
    }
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
        label(self, "选择官方完整版的 bin/codebuddy 文件。请只使用可信来源。", True).grid(row=3, column=1, columnspan=2, sticky="ew")
        label(self, "默认模型").grid(row=4, column=0, sticky="w")
        self.models = ttk.Combobox(self, textvariable=self.model)
        self.models.grid(row=4, column=1, sticky="ew", pady=(15, 4))
        self.refresh = ttk.Button(self, text="获取模型", command=self.fetch)
        self.refresh.grid(row=4, column=2, sticky="e")
        label(self, "留空沿用原生模型。查询时禁用会话持久化，不发送消息。", True).grid(row=5, column=1, columnspan=2, sticky="ew")
        self.options = ModelOptions(self)
        label(self, "思考等级").grid(row=6, column=0, sticky="nw", pady=(16, 0))
        self.options.grid(row=6, column=1, columnspan=2, sticky="ew", pady=8)
        label(self, "启动选项").grid(row=7, column=0, sticky="w")
        opts = ttk.Frame(self)
        opts.grid(row=7, column=1, columnspan=2, sticky="ew")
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
        self.hint.grid(row=10, column=1, columnspan=2, sticky="ew", pady=6)

        label(self, "会话权限").grid(row=11, column=0, sticky="w")
        self.mode_id = tk.StringVar(self)
        self.permission = ttk.Combobox(self, state="readonly", textvariable=self.mode_id,
            values=[f"{title}（{key}）" for key, title in self.permissions.items()])
        self.permission.grid(row=11, column=1, columnspan=2, sticky="ew", pady=8)
        self.dialogs = tk.BooleanVar(self)
        ttk.Checkbutton(self, variable=self.dialogs, text="需要确认时弹窗，关闭后使用 approve.cmd").grid(
            row=12, column=1, columnspan=2, sticky="w")

    def sync(self, event=None):
        idx = self.modes.index(self.mode.get())
        self.ref.configure(textvariable=self.refs[self.mode.get()], state="normal" if idx else "disabled",
                           show="●" if idx == 3 else "")
        self.pick.configure(text="显示密码" if idx == 3 else "选择文件…",
                            command=self.toggle_password if idx == 3 else self.password_file)
        self.create.grid() if idx == 1 else self.create.grid_remove()
        self.pick.grid() if idx in (1, 3) else self.pick.grid_remove()
        self.ref.grid() if idx else self.ref.grid_remove()
        self.hint.set_text(("临时密码由服务生成。请用自动打开的页面或 baton_open 登录。",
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
        folder = self.app.data.target() / "credentials"
        check_folder(folder)
        value = simpledialog.askstring("设置 Web UI 密码",
            "请输入 16–256 位独立密码（字母、数字或 ._~+/=-）。\n"
            f"会立即写入明文文件，取消配置不会删除它。请勿使用账号密码。\n{folder}",
            parent=self.app, show="*")
        if value is None:
            return
        if not re.fullmatch(r"[-A-Za-z0-9._~+/=]{16,256}", value):
            raise ValueError("密码长度或字符不符合要求。")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", delete=False,
                                         prefix="web-", suffix=".txt", dir=folder) as f:
            f.write(value)
        self.refs[self.modes[1]].set(f.name)
        self.app.status.set("已新建密码文件。请保存配置以使用该文件。")

    def load(self, data):
        c = data.get(self.key, {})
        self.dialogs.set(c.get("approvalDialog", data.get("approvalDialog", True)))
        self.permission.current(list(self.permissions).index(c.get("permissionMode", "default")))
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
        existing.update(permissionMode=list(self.permissions)[self.permission.current()],
                        approvalDialog=self.dialogs.get())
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
        self.path_label.pack(fill="x")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(12, 0))
        label(row, "CLI 配置目录  ").pack(side="left")
        ttk.Combobox(row, textvariable=self.directory, values=[str(Path.home()/v) for v in (".workbuddy", ".codebuddy")]).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="浏览…", command=self.browse_dir).pack(side="left", padx=6)
        label(self, "登录、模型查询和会话存储共用此目录。委派项目由调用时的 cwd 指定。", True).pack(fill="x")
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
        label(self, "若显示已登录但委派提示认证失败，请先退出内置 CLI 账号，再重新登录。", True).pack(fill="x", pady=(16, 4))
        label(self, "CLI 可能与 CodeBuddy 共享账号。默认模型留空沿用原生设置，暂不支持桌面同步。", True).pack(fill="x")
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
        self.path_label.set_text(text)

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
