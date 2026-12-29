"""Native CLI account, model and web settings pages."""
import os
from pathlib import Path
import re
import tempfile
import threading
import tkinter as tk
from baton_widgets import Hint
from tkinter import filedialog, messagebox, simpledialog, ttk

from baton_cli import ROOT, resolve, node, query_models, account_request, query_dsh, desktop_plugin, desktop_plugin_mode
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


class DeepSeekPage(ttk.Frame):
    key, title = "dsh", "DeepSeek Harness"
    DESKTOP, AUTO, CMD, CUSTOM = range(4)

    def __init__(self, app):
        super().__init__(app.tabs, padding=22)
        self.app = app
        self.enabled = tk.BooleanVar(self)
        self.entry = tk.StringVar(self)
        self.node_path = tk.StringVar(self)
        self.model = tk.StringVar(self)
        self.effort = tk.StringVar(self)
        self.dialogs = tk.BooleanVar(self)
        self.mode = tk.StringVar(self)
        self.auto_launch = tk.BooleanVar(self, True)
        self.native = False
        self.saved_acp = tk.Variable(self)
        self.saved_desktop = tk.Variable(self)
        self.choices = {}
        ttk.Checkbutton(self, text="启用 DeepSeek Harness", variable=self.enabled).pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(14, 6))
        label(row, "启动方式  ").pack(side="left")
        self.modes = ttk.Combobox(row, state="readonly", textvariable=self.mode, width=32,
            values=("桌面版 · 原生会话与审批（推荐）", "ACP · 自动检测 dsh.cmd", "ACP · 指定 dsh.cmd", "ACP · 自定义 JS / EXE"))
        self.modes.pack(side="left")
        self.sync_warning = Hint(self, "ACP 无法将对话实时同步到桌面版，也不会按工作区自动分类。"
                                 "重启桌面版后，历史对话可能出现在“未分组”中。", foreground="#995000")
        self.info = Hint(self)
        self.info.pack(fill="x")
        self.entry_row = ttk.Frame(self)
        self.entry_row.pack(fill="x", pady=6)
        self.entry_box = ttk.Entry(self.entry_row, textvariable=self.entry)
        self.entry_box.pack(side="left", fill="x", expand=True)
        self.pick = ttk.Button(self.entry_row, text="浏览…", command=self.browse)
        self.pick.pack(side="left", padx=6)
        self.runtime_row = ttk.Frame(self)
        label(self.runtime_row, "专用 Node.js  ").pack(side="left")
        ttk.Entry(self.runtime_row, textvariable=self.node_path).pack(side="left", fill="x", expand=True)
        ttk.Button(self.runtime_row, text="浏览…", command=self.browse_node).pack(side="left", padx=6)
        self.model_row = ttk.Frame(self)
        self.model_row.pack(fill="x", pady=(12, 6))
        self.model_label = label(self.model_row, "默认模型  ")
        self.model_label.pack(side="left")
        self.models = ttk.Combobox(self.model_row, textvariable=self.model)
        self.models.pack(side="left", fill="x", expand=True)
        ttk.Button(self.model_row, text="获取模型", command=self.fetch).pack(side="left", padx=6)
        self.model_hint = Hint(self)
        self.model_hint.pack(fill="x")
        self.modes.bind("<<ComboboxSelected>>", self.sync)
        for var in (self.entry, self.node_path):
            var.trace_add("write", self.invalidate)
        label(self, "思考等级").pack(anchor="w", pady=(16, 6))
        ttk.Combobox(self, textvariable=self.effort, state="readonly",
                     values=("default", "off", "lowest", "highest", "minimal", "low", "medium", "high", "xhigh", "max")).pack(anchor="w")
        ttk.Separator(self).pack(fill="x", pady=18)
        self.acp_row = ttk.Frame(self)
        label(self.acp_row, "会话权限 · 由 DSH 管理").pack(anchor="w")
        Hint(self.acp_row, "ACP 不提供权限模式切换。收到审批请求时由你逐项批准或拒绝。").pack(fill="x", pady=6)
        ttk.Checkbutton(self.acp_row, variable=self.dialogs, text="需要确认时弹窗，关闭后使用 approve.cmd").pack(anchor="w")
        self.bridge = ttk.Frame(self)
        ttk.Checkbutton(self.bridge, variable=self.auto_launch, text="委派或获取模型时自动启动桌面版").pack(anchor="w")
        self.plugin_panel = ttk.Frame(self)
        row = ttk.Frame(self.plugin_panel)
        row.pack(fill="x", pady=(6, 4))
        label(row, "插件安装  ").pack(side="left")
        self.install_modes = ttk.Combobox(row, state="readonly", width=11, values=("link（推荐）", "file"))
        self.install_modes.current(1 if desktop_plugin_mode() == "file" else 0)
        self.install_modes.pack(side="left")
        self.install_button = ttk.Button(row, text="一键安装插件", width=-1, style="Save.TButton",
                                         command=lambda: self.manage("install"))
        self.install_button.pack(side="left", padx=6)
        ttk.Button(row, text="检查安装", width=-1, command=lambda: self.manage("status")).pack(side="left")
        ttk.Button(row, text="卸载", width=-1, command=lambda: self.manage("uninstall")).pack(side="left", padx=6)
        Hint(self.plugin_panel, "link 链接到本项目，更新后重启 DSH 即可，需保留原目录。\n"
             "file 安装独立副本，可移动本项目，插件更新后需重新安装。").pack(fill="x")
        Hint(self.plugin_panel, "安装或卸载前请完全退出 DSH。选择另一模式再安装即可切换，无需保存配置。",
             foreground="#995000").pack(fill="x", pady=(4, 0))

    def manage(self, action):
        if self.app.busy:
            return
        if action == "uninstall" and not messagebox.askokcancel("卸载桌面桥接插件",
                "请先完全退出 DSH。将备份桌面插件清单并移除当前插件链接或副本。继续卸载？", parent=self):
            return
        mode = "file" if self.install_modes.current() == 1 else "link"
        runtime = node(self.app.node_path.get().strip())
        text = {"install": f"正在安装桌面插件（{mode}）…", "status": "正在检查桌面插件…", "uninstall": "正在卸载桌面插件…"}
        self.app.run(text[action], lambda: desktop_plugin(runtime, action, mode), self.app.status.set)

    def browse_node(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Node.js", "node.exe")])
        if path:
            self.node_path.set(path)

    @staticmethod
    def desktop(native=False):
        for key, sub in (("LOCALAPPDATA", "Programs"), ("ProgramFiles", "")):
            if os.getenv(key):
                path = Path(os.environ[key]) / sub / "DeepSeek Harness" / (
                    "DeepSeek Harness.exe" if native else "resources/runtime/cli/bin/dsh.cmd")
                if path.is_file():
                    return str(path)
        return ""

    def model_id(self):
        text = self.model.get().strip()
        return self.choices.get(text, text)

    def invalidate(self, *_):
        if self.choices:
            self.model.set(self.model_id())
            self.choices.clear()
            self.models.configure(values=())

    def sync(self, event=None):
        mode = self.modes.current()
        self.invalidate()
        native = mode == self.DESKTOP
        switched = native != self.native
        if event and switched:
            self.remember()
            self.restore(native)
        self.native = native
        self.previous_mode = mode
        self.bridge.pack_forget()
        self.acp_row.pack_forget()
        (self.bridge if native else self.acp_row).pack(fill="x")
        self.plugin_panel.pack_forget()
        if native:
            self.plugin_panel.pack(fill="x", before=self.model_row)
        self.model_label.configure(text="桌面版模型  " if native else "ACP 模型  ")
        self.model_hint.set_text("使用桌面版的供应商与自定义名称。留空沿用桌面默认模型，审批和提问在 Harness 内处理。"
                                 if native else "ACP 使用独立配置，可能额外列出当前模型。要使用桌面自定义名称，请切换到桌面版。")
        if native:
            self.sync_warning.pack_forget()
        else:
            self.sync_warning.pack(fill="x", before=self.info, pady=(0, 5))
        self.runtime_row.pack_forget()
        if mode == self.CUSTOM:
            self.runtime_row.pack(fill="x", before=self.model_row, pady=4)
        self.entry_box.configure(state="readonly" if mode == self.AUTO else "normal")
        self.pick.configure(state="disabled" if mode == self.AUTO else "normal")
        if mode == self.AUTO:
            self.entry.set(self.desktop())
        elif event and not native and (not switched or mode != self.acp_mode):
            self.entry.set(self.desktop() if mode == self.CMD else "")
        self.info.set_text([
            "在桌面版实时查看对话，按工作区归类。首次使用请安装桥接插件。可指定 DeepSeek Harness.exe 或留空自动检测。",
            "使用桌面版自带的 dsh.cmd，无需另选 Node.js。" if self.entry.get() else "未检测到桌面版，请手动指定入口。",
            "选择可信的桌面版 dsh.cmd，使用桌面运行环境。",
            "选择 lib/bin.js 或 dsh.exe。JS 未指定专用 Node.js 时沿用 MCP 的运行环境。"
        ][mode])

    def browse(self):
        types = "*.exe" if self.native else "*.cmd" if self.modes.current() == self.CMD else "*.exe *.js *.mjs *.cjs"
        path = filedialog.askopenfilename(parent=self, filetypes=[("DSH", types)])
        if path:
            self.entry.set(path)

    def launch(self, validate):
        mode = self.modes.current()
        entry = self.entry.get().strip()
        path = resolve(entry)
        if mode == self.DESKTOP:
            if validate and entry and (not Path(entry).is_absolute() or not path.is_file()
                                       or path.name.lower() != "deepseek harness.exe"):
                raise ValueError("请指定 DeepSeek Harness.exe 的完整路径，或留空自动检测。")
            return entry, "", "desktop", str(self.auto_launch.get()).lower()
        runtime = self.node_path.get().strip() if mode == self.CUSTOM and path.suffix.lower() != ".exe" else ""
        if validate:
            valid = path.name.lower() == "dsh.cmd" if mode != self.CUSTOM else path.suffix.lower() in (".js", ".mjs", ".cjs", ".exe")
            if not valid or not path.is_file():
                raise ValueError("未找到有效的 DSH 入口，请检查启动方式和路径。")
            if runtime and (not Path(runtime).is_absolute() or not Path(runtime).is_file() or Path(runtime).name.lower() != "node.exe"):
                raise ValueError("请选择有效的 DSH 专用 node.exe。")
        return ("" if mode == self.AUTO else entry, runtime, "acp", "false")

    def fetch(self):
        launch = self.launch(True)
        runtime = node(self.app.node_path.get().strip())

        def done(result):
            if launch != self.launch(False):
                self.app.status.set("入口已变更，请重新获取模型。")
                return
            self.populate(result)

        source = "桌面版" if self.native else "ACP"
        self.app.run(f"正在查询 DSH {source} 的供应商和模型…", lambda: query_dsh(runtime, *launch), done)

    def populate(self, result):
        selected = self.model_id()
        self.choices = {}
        groups = set()
        for item in result["models"]:
            provider = item.get("providerName") or item.get("provider") or "DSH"
            groups.add(item.get("provider") or provider)
            name = f"{provider}  /  {item['name']}"
            if name in self.choices:
                name += f"  ·  {item['id']}"
            self.choices[name] = item["id"]
        self.models.configure(values=["", *self.choices])
        self.model.set(next((k for k, v in self.choices.items() if v == selected), selected))
        count = len(groups)
        source = "桌面版" if self.native else "ACP"
        self.app.status.set(f"已从 DSH {source} 获取 {count} 个供应商的 {len(self.choices)} 个模型。请选择后保存配置。")

    def remember(self):
        if self.native:
            self.saved_desktop.set((self.entry.get().strip(), self.model_id(), self.effort.get()))
        else:
            self.acp_mode = self.previous_mode
            self.saved_acp.set(("" if self.acp_mode == self.AUTO else self.entry.get().strip(), self.model_id(), self.effort.get()))

    def values_for(self, native):
        return self.tk.splitlist((self.saved_desktop if native else self.saved_acp).get())

    def restore(self, native):
        entry, model, effort = self.values_for(native)
        self.entry.set(entry)
        self.model.set(model)
        self.effort.set(effort)

    def load(self, data):
        cfg = data.get(self.key, {})
        desktop = cfg.get("desktop", {})
        catalog = self.choices.copy()
        previous = self.launch(False) if self.modes.current() >= 0 else None
        self.invalidate()
        self.enabled.set(cfg.get("enabled", False))
        entry = cfg.get("entry", "")
        self.acp_mode = self.AUTO if not entry else self.CMD if entry.lower().endswith(".cmd") else self.CUSTOM
        self.saved_acp.set((entry, cfg.get("defaultModel", ""), cfg.get("defaultEffort", "default")))
        self.saved_desktop.set((desktop.get("exe", ""), desktop.get("defaultModel", ""), desktop.get("defaultEffort", "default")))
        self.auto_launch.set(desktop.get("autoLaunch", True))
        # Existing pre-0.9 DSH settings without a backend use ACP.
        native = not cfg or cfg.get("backend") == "desktop"
        self.modes.current(self.DESKTOP if native else self.acp_mode)
        self.node_path.set(cfg.get("nodePath", ""))
        self.restore(native)
        self.sync()
        if previous != self.launch(False):
            catalog.clear()
        self.choices = catalog
        self.models.configure(values=["", *catalog])
        selected = self.model.get()
        self.model.set(next((k for k, v in catalog.items() if v == selected), selected))
        self.dialogs.set(cfg.get("approvalDialog", True))

    def apply(self, data):
        _, runtime, backend, _ = self.launch(self.enabled.get())
        self.remember()
        entry, model, effort = self.values_for(False)
        cfg = data.setdefault(self.key, {})
        cfg.update(enabled=self.enabled.get(), backend=backend, entry=entry,
                   nodePath=self.node_path.get().strip() if self.native else runtime,
                   defaultModel=model, defaultEffort=effort, approvalDialog=self.dialogs.get())
        exe, model, effort = self.values_for(True)
        cfg.setdefault("desktop", {}).update(exe=exe, autoLaunch=self.auto_launch.get(),
                                              defaultModel=model, defaultEffort=effort)


ADAPTERS = (CodeBuddyPage, DeepSeekPage)
