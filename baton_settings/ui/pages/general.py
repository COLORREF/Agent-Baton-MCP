"""Codex registration, user skill installation and local runtime controls."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ... import config
from ...services import codex, runtime
from ..widgets import Hint, label


class GeneralPage(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.tabs, padding=24)
        self.app = app
        self.node_path = app.node_path
        self.idle = tk.StringVar(self)
        ttk.Label(self, text="Codex 接入", style="Heading.TLabel").pack(anchor="w")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=8)
        label(row, "Node.js  ").pack(side="left")
        ttk.Entry(row, textvariable=self.node_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="浏览…", command=self.browse_node).pack(side="left", padx=6)
        label(self, "Codex、CLI 和配置工具共用此设置。留空时依次查找本地 runtime 和 PATH，BATON_NODE 优先。"
                    "更新为统一入口后，换版本只需保存并重启 MCP。", True).pack(fill="x")
        self.registration = label(self, "", True)
        self.registration.pack(fill="x", pady=6)
        paths = ttk.Frame(self)
        paths.pack(fill="x")
        paths.columnconfigure(1, weight=1)
        self.path_rows = paths
        self.paths = []
        for i, title in enumerate(("本地 Node.js", "Codex 命令", "入口")):
            ttk.Label(paths, text=title, style="Hint.TLabel").grid(row=i, column=0, sticky="nw", padx=(0, 12))
            value = Hint(paths)
            value.grid(row=i, column=1, sticky="ew")
            self.paths.append(value)
        row = ttk.Frame(self)
        row.pack(anchor="w")
        for title, action in [("检测接入", self.detect), ("更新 Codex 接入", self.install), ("复制接入配置", self.copy_toml)]:
            ttk.Button(row, text=title, command=action).pack(side="left", padx=4)
        ttk.Separator(self).pack(fill="x", pady=12)
        label(self, "可选技能 · 使用 MCP 无需安装。安装后可在其他项目中按名称选用 agent-baton。", True).pack(fill="x")
        ttk.Button(self, text="安装或更新用户技能", command=self.install_skill).pack(anchor="w", pady=6)
        ttk.Separator(self).pack(fill="x", pady=12)
        label(self, "空闲退出时间（分钟）").pack(anchor="w")
        ttk.Spinbox(self, textvariable=self.idle, from_=1, to=525600, width=12).pack(anchor="w", pady=8)
        label(self, "从上次调用结束计时。执行中或待审批时不会退出。网页操作不重置计时。", True).pack(fill="x")
        ttk.Button(self, text="停止空闲服务", command=self.stop).pack(anchor="w", pady=12)

    def load(self, settings):
        selected = settings.get("nodePath", "")
        if self.node_path.get() != selected:
            self.node_path.set(selected)
        self.idle.set(settings.get("idleMinutes", 90))
        self.detect()

    def snapshot(self):
        return self.node_path.get(), self.idle.get()

    def apply(self, settings):
        config.apply_general(settings, self.idle.get(), self.node_path.get())

    def browse_node(self):
        path = filedialog.askopenfilename(parent=self, title="选择 Node.js", filetypes=[("Node.js", "node.exe")])
        if path:
            self.node_path.set(path)

    def detect(self):
        try:
            text, values = codex.registration_status(self.node_path.get())
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            text, values = f"检测失败，{exc}", []
        self.registration.set_text(text)
        for widget in self.path_rows.winfo_children():
            widget.grid() if values else widget.grid_remove()
        for field, value in zip(self.paths, values):
            field.set_text(str(value))

    def install(self):
        if self.app.busy or self.app.has_changes():
            raise ValueError("请先保存本地配置并等待当前操作结束。")
        path, old, payload, name, snippet = codex.prepare_registration(self.node_path.get())
        prompt = (f"将更新 {path} 中的 {name}，替换启动命令、参数和工具超时。\n"
                  f"{snippet}\n已有配置会备份到 config.toml.agent-baton.bak。继续吗？")
        if messagebox.askyesno("更新 Codex 接入", prompt, parent=self):
            codex.install(path, old, payload)
            self.detect()
            self.app.status.set("接入已更新。请先处理已有任务，再重启 Codex。")

    def copy_toml(self):
        text = codex.registration_snippet()
        self.clipboard_clear()
        self.clipboard_append(text)
        self.app.status.set("已复制 Codex 配置。")

    def install_skill(self):
        path, old, content = codex.prepare_skill()
        if old == content:
            self.app.status.set("用户技能已与当前安装目录一致。")
            return
        prompt = f"将写入用户技能，供所有项目使用。\n{path}\n只复制 SKILL.md，不修改 MCP 或 Codex 配置。"
        if old is not None:
            prompt += "\n将覆盖已有技能，并把当前内容备份到 SKILL.md.agent-baton.bak。"
        if messagebox.askyesno("安装 Agent Baton 技能", prompt, parent=self):
            codex.install(path, old, content)
            self.app.status.set("用户技能已保存。若技能列表未刷新，请重启 Codex。")

    def stop(self):
        self.app.run("正在检查已保存配置的服务…", runtime.stop_host,
                     lambda _: self.app.status.set("已请求停止空闲服务，或当前服务未运行。"))
