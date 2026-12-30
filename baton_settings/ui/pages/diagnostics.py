"""On-demand diagnostics. This page never participates in configuration edits."""
import tkinter as tk
from tkinter import messagebox, ttk

from ...services import diagnostics
from ..widgets import Hint


class DiagnosticsPage(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.tabs, padding=22)
        self.app = app
        self.rows = []
        self.online = tk.BooleanVar(self)
        ttk.Label(self, text="环境诊断", style="Heading.TLabel").pack(anchor="w")
        Hint(self, "检查已保存的配置，默认仅在本机探测，不启动助手、不创建会话。选中一行查看本机路径和处理建议。").pack(fill="x", pady=6)
        ttk.Checkbutton(self, text="附加查询 CodeBuddy 账号与模型、已连接的 DSH 桌面模型（可能联网，不发送对话）",
                        variable=self.online).pack(anchor="w", pady=(0, 10))
        actions = ttk.Frame(self)
        actions.pack(fill="x")
        self.start = ttk.Button(actions, text="一键诊断", command=self.run, style="Save.TButton")
        self.start.pack(side="left")
        self.copy_button = ttk.Button(actions, text="复制脱敏报告", command=self.copy, state="disabled")
        self.copy_button.pack(side="left", padx=8)
        ttk.Button(actions, text="复核中断任务", command=self.recover).pack(side="right")
        self.summary = Hint(self, "尚未检测。复制报告会排除本机路径、模型名、账号、消息和任务编号。")
        self.summary.pack(fill="x", pady=10)
        box = ttk.Frame(self)
        box.pack(fill="both", expand=True)
        self.table = ttk.Treeview(box, columns=("state", "title", "message"),
                                  show="headings", selectmode="browse", height=11)
        for key, title, width in (("state", "状态", 65), ("title", "检查项", 146), ("message", "检查结果", 360)):
            self.table.heading(key, text=title, anchor="w")
            self.table.column(key, width=width, stretch=key == "message", anchor="w")
        for state, color in (("正常", "#15704c"), ("异常", "#a32724"), ("建议", "#945200"), ("信息", "#536782")):
            self.table.tag_configure(state, foreground=color)
        scroll = ttk.Scrollbar(box, command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.select)
        self.table.bind("<Double-1>", self.locate)
        self.detail = Hint(self, "")
        self.detail.pack(fill="x", pady=8)
        footer = ttk.Frame(self)
        footer.pack(fill="x")
        self.go = ttk.Button(footer, text="查看相关设置", command=self.locate, state="disabled")
        self.go.pack(side="left")
        self.update_codex = ttk.Button(footer, text="更新 Codex 接入…", command=app.general.install)

    def run(self):
        if self.app.busy:
            return
        online = self.online.get()
        self.app.run("正在检查已保存的配置和本机连接…", lambda: diagnostics.diagnose(online), self.display)

    def invalidate(self):
        if self.rows:
            self.rows = []
            self.table.delete(*self.table.get_children())
            self.summary.set_text("已重新加载设置，请再次诊断。")
            self.detail.set_text("")
            self.copy_button.state(["disabled"])
            self.go.state(["disabled"])
            self.update_codex.pack_forget()

    def display(self, rows):
        self.table.delete(*self.table.get_children())
        self.rows = rows
        for i, row in enumerate(rows):
            self.table.insert("", "end", iid=str(i), values=(row.state, row.title, row.message), tags=(row.state,))
        self.summary.set_text("    ·    ".join(f"{key} {sum(r.state == key for r in rows)}"
                                             for key in ("正常", "建议", "异常", "信息")))
        self.copy_button.state(["!disabled"])
        target = min(range(len(rows)), key=lambda i: ("异常", "建议", "信息", "正常").index(rows[i].state))
        self.table.selection_set(str(target))
        self.table.see(str(target))
        self.select()
        self.app.status.set("诊断完成，报告只包含已保存的设置。" if self.app.has_changes() else "诊断完成。")

    def selected(self):
        selection = self.table.selection()
        return self.rows[int(selection[0])] if selection else None

    def select(self, *_):
        row = self.selected()
        if row:
            self.detail.set_text(row.message + ("\n" + row.local if row.local else ""))
            self.go.state(["!disabled"])
            if row.title == "Codex 接入" and row.state != "正常":
                self.update_codex.pack(side="left", padx=8)
            else:
                self.update_codex.pack_forget()

    def locate(self, *_):
        row = self.selected()
        if row:
            pages = {"general": self.app.general, "data": self.app.data, **{p.key: p for p in self.app.pages}}
            self.app.show(pages[row.page])

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(diagnostics.report(self.rows))
        self.app.status.set("已复制脱敏报告，不含路径、账号、模型名或会话内容。")

    def recover(self):
        if self.app.busy:
            return
        if not messagebox.askokcancel("复核中断任务", "按已保存的配置连接或启动 Baton 后台服务，恢复原有等待，"
                "并复核最近 10 条可核对的桌面中断任务。\n\n请先启动 DSH 并启用插件。"
                "不会发送新消息、代为审批或取消任务。已断开的 ACP 任务需人工核对。", parent=self):
            return

        def done(result):
            message, rows = result
            self.display(rows)
            self.app.status.set(message)
        self.app.run("正在核对原有任务，不重发消息…", lambda: (diagnostics.recover(), diagnostics.diagnose()), done)
