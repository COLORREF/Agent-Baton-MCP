"""CodeBuddy controls, interactive prompts and account status."""
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from ...services import codebuddy
from ..widgets import label


class ModelOptions(ttk.Frame):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.info = {}
        page.effort = tk.StringVar(page, "default")
        page.window = tk.StringVar(page, "default")
        row = ttk.Frame(self)
        row.pack(fill="x")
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
        levels, windows, limit, current = codebuddy.model_options(self.info, self.page.model.get())
        self.level.configure(values=levels)
        self.size.configure(values=windows)
        suffix = "请重新选择思考等级" if self.page.effort.get() not in levels else "可输入 1M，发送前校验"
        self.hint.set_text(f"标称输入上限 {limit or '未知'} · 探测窗口 {current or '未确认'} · {suffix}")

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
    password_labels = {"random": "随机密码", "passwordFile": "密码文件",
                       "passwordEnv": "环境变量", "password": "固定密码（JSON）"}
    modes = tuple(password_labels.values())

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
        self.site.pack(side="right")
        ttk.Button(bar, text="刷新状态", command=self.account).pack(side="right", padx=8)
        self.cancel = None
        self.cancel_btn = ttk.Button(bar, text="取消等待", command=lambda: self.cancel.set())
        label(self, "CLI 入口").grid(row=2, column=0, sticky="w", padx=(0, 18))
        ttk.Entry(self, textvariable=self.entry).grid(row=2, column=1, sticky="ew", pady=(17, 4))
        ttk.Button(self, text="浏览…", command=self.browse).grid(row=2, column=2, padx=(12, 0), sticky="e")
        label(self, "选择官方完整版的 bin/codebuddy 文件。请只使用可信来源。", True).grid(row=3, column=1, columnspan=2, sticky="ew")
        self.node_path = tk.StringVar(self)
        label(self, "专用 Node.js").grid(row=4, column=0, sticky="w", padx=(0, 18))
        ttk.Entry(self, textvariable=self.node_path).grid(row=4, column=1, sticky="ew", pady=(12, 4))
        ttk.Button(self, text="浏览…", command=self.browse_node).grid(row=4, column=2, sticky="e")
        label(self, "留空沿用公共版本。仅影响 CodeBuddy 的账号、模型查询和委派。", True).grid(
            row=5, column=1, columnspan=2, sticky="ew")
        label(self, "默认模型").grid(row=6, column=0, sticky="w")
        self.models = ttk.Combobox(self, textvariable=self.model)
        self.models.grid(row=6, column=1, sticky="ew", pady=(15, 4))
        self.refresh = ttk.Button(self, text="获取模型", command=self.fetch)
        self.refresh.grid(row=6, column=2, sticky="e")
        label(self, "留空沿用原生模型。查询时禁用会话持久化，不发送消息。", True).grid(row=7, column=1, columnspan=2, sticky="ew")
        self.options = ModelOptions(self)
        self.entry.trace_add("write", self.invalidate)
        self.node_path.trace_add("write", self.invalidate)
        self.app.node_path.trace_add("write", self.invalidate)
        label(self, "思考等级").grid(row=8, column=0, sticky="nw", pady=(16, 0))
        self.options.grid(row=8, column=1, columnspan=2, sticky="ew", pady=8)
        label(self, "启动选项").grid(row=9, column=0, sticky="w")
        opts = ttk.Frame(self)
        opts.grid(row=9, column=1, columnspan=2, sticky="ew")
        ttk.Checkbutton(opts, text="自动打开网页", variable=self.web).pack(side="left")
        ttk.Checkbutton(opts, text="显示状态控制台（不显示密码）", variable=self.console).pack(side="left", padx=24)
        label(self, "网页密码").grid(row=10, column=0, sticky="w")
        mode = ttk.Combobox(self, values=self.modes, textvariable=self.mode, state="readonly", width=16)
        mode.grid(row=10, column=1, sticky="w", pady=(15, 8))
        mode.bind("<<ComboboxSelected>>", self.sync)
        self.create = ttk.Button(self, text="新建密码文件", command=self.new_password)
        self.create.grid(row=10, column=2, sticky="e")
        self.ref = ttk.Entry(self, exportselection=False)
        self.ref.grid(row=11, column=1, sticky="ew")
        self.pick = ttk.Button(self, text="选择文件…", command=self.password_file)
        self.pick.grid(row=11, column=2, sticky="e")
        self.hint = label(self, "", True)
        self.hint.grid(row=12, column=1, columnspan=2, sticky="ew", pady=6)

        label(self, "会话权限").grid(row=13, column=0, sticky="w")
        self.mode_id = tk.StringVar(self)
        self.permission = ttk.Combobox(self, state="readonly", textvariable=self.mode_id,
            values=[f"{title}（{key}）" for key, title in self.permissions.items()])
        self.permission.grid(row=13, column=1, columnspan=2, sticky="ew", pady=8)
        self.dialogs = tk.BooleanVar(self)
        ttk.Checkbutton(self, variable=self.dialogs, text="需要确认时弹窗，关闭后使用 approve.cmd").grid(
            row=14, column=1, columnspan=2, sticky="w")

    def invalidate(self, *_):
        self.account_text.configure(text="账号状态待刷新")
        self.models.configure(values=())
        self.options.info = {}
        self.options.refresh()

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
            self.entry.set(codebuddy.entry_path(value))

    def browse_node(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Node.js", "node.exe")])
        if path:
            self.node_path.set(path)

    def password_file(self):
        value = filedialog.askopenfilename(parent=self.app, title="选择本机私有密码文件")
        if value:
            self.refs[self.modes[1]].set(value)

    def new_password(self):
        folder = self.app.data.target() / "credentials"
        value = simpledialog.askstring("设置 Web UI 密码",
            "请输入 16–256 位独立密码（字母、数字或 ._~+/=-）。\n"
            f"会立即写入明文文件，取消配置不会删除它。请勿使用账号密码。\n{folder}",
            parent=self.app, show="*")
        if value is None:
            return
        self.refs[self.modes[1]].set(codebuddy.create_password(folder, value))
        self.app.status.set("已新建密码文件。请保存配置以使用该文件。")

    def load(self, data):
        c = data.get(self.key, {})
        self.dialogs.set(c.get("approvalDialog", data.get("approvalDialog", True)))
        self.permission.current(list(self.permissions).index(c.get("permissionMode", "default")))
        self.enabled.set(c.get("enabled", False))
        entry = c.get("entry", "runtime/codebuddy/bin/codebuddy")
        if self.entry.get() != entry:
            self.entry.set(entry)
        if self.node_path.get() != c.get("nodePath", ""):
            self.node_path.set(c.get("nodePath", ""))
        self.model.set(c.get("defaultModel", ""))
        self.options.load(c)
        self.web.set(c.get("openWeb", True))
        self.console.set(c.get("showConsole", False))
        for source, title in self.password_labels.items():
            self.refs[title].set(c.get(source, "") if source != "random" else "")
        self.mode.set(self.password_labels[codebuddy.password_source(c)])
        self.sync()

    def snapshot(self):
        return (self.enabled.get(), self.entry.get().strip(), self.model.get().strip(), self.web.get(), self.console.get(),
                self.node_path.get().strip(), self.mode_id.get(), self.dialogs.get(), self.effort.get(), self.window.get(),
                self.mode.get(), self.refs[self.mode.get()].get())

    def command(self):
        return codebuddy.command(*self.launch_key())

    def apply(self, data):
        if self.enabled.get():
            self.command()
        cfg = data.setdefault(self.key, {})
        source = next(key for key, title in self.password_labels.items() if title == self.mode.get())
        passwords = codebuddy.password_fields(cfg, source, self.refs[self.mode.get()].get())
        cfg.update(enabled=self.enabled.get(), entry=self.entry.get().strip(), nodePath=self.node_path.get().strip(),
                   defaultModel=self.model.get().strip(), openWeb=self.web.get(), showConsole=self.console.get(),
                   permissionMode=list(self.permissions)[self.permission.current()], approvalDialog=self.dialogs.get(),
                   defaultEffort=self.effort.get(), defaultContextWindow=codebuddy.context_window(self.window.get()),
                   **passwords)

    def check_account(self):
        if self.enabled.get() and codebuddy.available(self.entry.get()):
            self.account()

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
            if self.launch_key() != saved_entry:
                self.app.status.set("入口已改变，请重新刷新。")
                return
            if not state["authenticated"]:
                self.invalidate()
                self.account_text.configure(text="未登录")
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
        saved_entry = self.launch_key()
        text = {"login": "请在浏览器中授权，已登录则直接刷新模型。",
                "switch": "正在切换账号，请在浏览器中登录新账号。",
                "logout": "正在退出当前账号。", "status": "正在检测 CodeBuddy 登录状态…"}
        self.app.run(text[action], lambda: codebuddy.account_request(command, action, method, self.cancel),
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

    def launch_key(self):
        return self.entry.get().strip(), self.app.node_path.get().strip(), self.node_path.get().strip()

    def fetch(self):
        command = self.command()
        key = self.launch_key()

        def done(result):
            if key != self.launch_key():
                self.app.status.set("CLI 路径已更改，请重新查询。")
                return
            self.options.update_models(result)
        selected = self.model.get().strip()
        self.app.run("正在查询可用模型…", lambda: codebuddy.query_models(command, selected=selected), done)
