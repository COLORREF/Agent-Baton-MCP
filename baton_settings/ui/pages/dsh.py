"""DeepSeek Harness controls for launcher, bridge and model selection."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ...services import dsh
from ...services.runtime import node
from ..widgets import Hint, label


class DeepSeekPage(ttk.Frame):
    key, title = "dsh", "DeepSeek Harness"
    DESKTOP, AUTO, CMD, CUSTOM = dsh.Launcher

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
        self.saved_acp = dsh.Preferences()
        self.saved_desktop = dsh.Preferences()
        self.choices = {}
        ttk.Checkbutton(self, text="启用 DeepSeek Harness", variable=self.enabled).pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(14, 6))
        label(row, "启动方式  ").pack(side="left")
        self.modes = ttk.Combobox(row, state="readonly", textvariable=self.mode, width=32,
            values=("桌面版 · 原生会话与审批（推荐）", "ACP · 自动检测 dsh.cmd", "ACP · 指定 dsh.cmd", "ACP · 自定义 JS / EXE"))
        self.modes.pack(side="left")
        self.sync_warning = Hint(self, "ACP 无法将对话实时同步到桌面版，也不会按工作区自动分类。"
                                 "重启桌面版后，历史对话可能出现在“未分组”中。", style="Warning.Hint.TLabel")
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
        for var in (self.entry, self.node_path, self.app.node_path):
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
        self.install_modes.current(1 if dsh.desktop_plugin_mode() == "file" else 0)
        self.install_modes.pack(side="left")
        self.install_button = ttk.Button(row, text="一键安装插件", width=-1, style="Save.TButton",
                                         command=lambda: self.manage("install"))
        self.install_button.pack(side="left", padx=6)
        ttk.Button(row, text="检查安装与连接", width=-1, command=lambda: self.manage("status")).pack(side="left")
        Hint(self.plugin_panel, "link 链接到本项目，更新后重启 DSH 即可，需保留原目录。\n"
             "file 安装独立副本，可移动本项目，插件更新后需重新安装。").pack(fill="x")
        self.plugin_report = {}
        self.plugin_info = Hint(self.plugin_panel, "检查安装与连接可查看来源、版本和启用状态，不启动桌面版。")
        self.plugin_info.pack(fill="x", pady=6)
        actions = ttk.Frame(self.plugin_panel)
        actions.pack(fill="x")
        self.plugin_buttons = {}
        for key, title in (("enable", "启用"), ("disable", "停用"), ("update", "更新副本"),
                           ("rebind", "改绑到本目录…"), ("uninstall", "卸载…")):
            button = self.plugin_buttons[key] = ttk.Button(actions, text=title, width=-1, state="disabled",
                                                          command=lambda action=key: self.manage(action))
            button.pack(side="left", padx=(0, 6))
        Hint(self.plugin_panel, "修改前请完全退出 DSH。切换模式请重新安装。操作立即生效，无需保存配置。",
             style="Warning.Hint.TLabel").pack(fill="x", pady=(4, 0))

    def manage(self, action):
        if self.app.busy:
            return
        mode = "file" if self.install_modes.current() == 1 else "link"
        info = self.plugin_report.get("plugin", {})
        source = info.get("source")
        if action == "rebind" and not info.get("canRebind"):
            self.app.status.set("请先检查并核对原链接。")
            return
        confirmation = {
            "uninstall": "将移除受管插件链接或副本，保留原项目、会话和模型配置。",
            "disable": "将从桌面加载清单移除插件，保留安装文件。",
            "enable": "将把已安装的插件加入桌面加载清单。",
            "update": "将用本目录的插件替换受管 file 副本，保留当前启用状态。",
            "rebind": f"原链接  {source}\n新链接  {self.plugin_report.get('local')}\n仅切换链接，保留原目录和启用状态。"
        }.get(action)
        if confirmation and not messagebox.askokcancel("管理桌面桥接插件",
                f"{confirmation}\n\n请完全退出 DSH。操作会备份桌面插件清单。继续？", parent=self, default="cancel"):
            return
        runtime = node(self.app.node_path.get().strip())
        text = "正在检查桌面插件和实时连接…" if action == "status" else "正在更新本机桌面插件设置…"
        self.app.run(text, lambda: dsh.manage_plugin(runtime, action, mode, source),
                     lambda report: self.display_plugin(report, action))

    def display_plugin(self, report, action):
        self.plugin_report = report
        self.plugin_info.set_text(report["detail"])
        self.app.status.set(report["message"])
        info = report["plugin"]
        offline = report["bridge"].get("error") == "offline"
        state = info["state"]
        allowed = set()
        if state in ("enabled", "disabled"):
            allowed.add("disable" if info["enabled"] else "enable")
            if info.get("outdated"):
                allowed.add("update")
        if info.get("canRebind"):
            allowed.add("rebind")
        if state in ("enabled", "disabled", "incomplete"):
            allowed.add("uninstall")
        for key, button in self.plugin_buttons.items():
            button.state(["!disabled" if offline and key in allowed else "disabled"])
        self.install_button.state(["!disabled" if offline and state in ("enabled", "disabled", "incomplete", "missing") else "disabled"])
        if action != "status" and info.get("mode") in ("link", "file"):
            self.install_modes.current(int(info["mode"] == "file"))
        if action != "status":
            self.invalidate()

    def browse_node(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Node.js", "node.exe")])
        if path:
            self.node_path.set(path)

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
        if event and mode == self.previous_mode:
            return
        self.invalidate()
        native = mode == self.DESKTOP
        switched = native != self.native
        if event and self.previous_mode in (self.CMD, self.CUSTOM):
            self.entries[self.previous_mode] = self.entry.get()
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
            self.entry.set(dsh.desktop_path())
        elif event and not native:
            if mode not in self.entries:
                self.entries[mode] = dsh.desktop_path() if mode == self.CMD else ""
            self.entry.set(self.entries[mode])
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
        return dsh.launch_options(self.modes.current(), self.entry.get(), self.node_path.get(),
                                  self.auto_launch.get(), validate)

    def fetch(self):
        launch = self.launch(True)
        selected_node = self.app.node_path.get().strip()
        runtime = node(selected_node)

        def done(result):
            if selected_node != self.app.node_path.get().strip() or launch != self.launch(False):
                self.app.status.set("入口已变更，请重新获取模型。")
                return
            self.populate(result)

        source = "桌面版" if self.native else "ACP"
        self.app.run(f"正在查询 DSH {source} 的供应商和模型…", lambda: dsh.query_dsh(runtime, *launch), done)

    def populate(self, result):
        selected = self.model_id()
        self.choices, count = dsh.model_choices(result)
        self.models.configure(values=["", *self.choices])
        self.display_model(selected)
        source = "桌面版" if self.native else "ACP"
        self.app.status.set(f"已从 DSH {source} 获取 {count} 个供应商的 {len(self.choices)} 个模型。")

    def display_model(self, selected):
        # Catalog refreshes can rename the same model or omit it altogether.
        label = next((name for name, model_id in self.choices.items() if model_id == selected), selected)
        self.model.set(label)

    def preferences(self, mode):
        entry = "" if mode == self.AUTO else self.entry.get().strip()
        return dsh.Preferences(entry, self.model_id(), self.effort.get())

    def remember(self):
        if self.native:
            self.saved_desktop = self.preferences(self.DESKTOP)
        else:
            self.saved_acp = self.preferences(self.previous_mode)

    def restore(self, native):
        saved = self.saved_desktop if native else self.saved_acp
        self.entry.set(saved.entry)
        self.model.set(saved.model)
        self.effort.set(saved.effort)

    def load(self, data):
        cfg = data.get(self.key, {})
        desktop = cfg.get("desktop", {})
        catalog = self.choices.copy()
        previous = self.launch(False) if self.modes.current() >= 0 else None
        self.invalidate()
        self.enabled.set(cfg.get("enabled", False))
        self.saved_acp = dsh.Preferences.from_config(cfg, "entry")
        self.saved_desktop = dsh.Preferences.from_config(desktop, "exe")
        self.entries = {dsh.acp_launcher(self.saved_acp.entry): self.saved_acp.entry}
        self.auto_launch.set(desktop.get("autoLaunch", True))
        mode = dsh.launcher(cfg)
        self.modes.current(mode)
        self.node_path.set(cfg.get("nodePath", ""))
        self.restore(mode == self.DESKTOP)
        self.sync()
        if previous != self.launch(False):
            catalog.clear()
        self.choices = catalog
        self.models.configure(values=["", *catalog])
        self.display_model(self.model.get())
        self.dialogs.set(cfg.get("approvalDialog", True))

    def snapshot(self):
        mode = self.modes.current()
        active = self.preferences(mode)
        return dict(enabled=self.enabled.get(), mode=mode, dialogs=self.dialogs.get(),
                    node_path=self.node_path.get(), auto_launch=self.auto_launch.get(),
                    acp=self.saved_acp if self.native else active,
                    desktop=active if self.native else self.saved_desktop)

    def apply(self, data):
        dsh.apply_settings(data, **self.snapshot())
