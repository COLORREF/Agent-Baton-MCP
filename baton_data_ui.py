"""Data location, inventory and explicit cleanup actions for the settings window."""
from datetime import datetime
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import baton_storage as storage


def size_text(n):
    if n < 1024:
        return f"{n} B"
    return f"{n / 1024:.1f} KiB" if n < 1048576 else f"{n / 1048576:.1f} MiB"


class DataPage(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.tabs, padding=(22, 16))
        self.app = app
        self.location = tk.StringVar(self)
        self.location.trace_add("write", self.describe)
        self.root = storage.default_root()
        self.items = []
        self.visible = {}
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="数据目录", style="Heading.TLabel").pack(side="left")
        ttk.Button(row, text="恢复默认路径", command=lambda: self.location.set(str(storage.default_root()))).pack(side="right")
        ttk.Button(row, text="选择目录…", command=self.choose).pack(side="right", padx=6)
        ttk.Entry(self, textvariable=self.location).pack(fill="x", pady=(8, 4))
        self.hint = ttk.Label(self, style="Hint.TLabel", wraplength=710)
        self.hint.pack(anchor="w")
        self.show_default = tk.BooleanVar(self)
        self.default_toggle = ttk.Checkbutton(self, text="查看默认目录中的旧数据（不改变配置）",
                                              variable=self.show_default, command=self.refresh)
        self.divider = ttk.Separator(self)
        self.divider.pack(fill="x", pady=12)
        row = ttk.Frame(self)
        row.pack(fill="x")
        self.view = ttk.Combobox(row, state="readonly", values=("运行记录", "回收站", "受保护的文件"), width=14)
        self.view.current(0)
        self.view.bind("<<ComboboxSelected>>", self.render)
        self.view.pack(side="left")
        self.summary = ttk.Label(row, style="Hint.TLabel")
        self.summary.pack(side="left", padx=10)
        ttk.Button(row, text="刷新", command=self.refresh).pack(side="right")
        ttk.Button(row, text="打开目录", command=self.open_root).pack(side="right", padx=6)
        box = ttk.Frame(self)
        box.pack(fill="both", expand=True, pady=(10, 5))
        self.table = ttk.Treeview(box, show="headings", columns=("title", "date", "size", "status"), height=5)
        for key, title, width in [("title", "用途", 220), ("date", "最近写入", 145),
                                  ("size", "大小", 85), ("status", "状态", 152)]:
            self.table.heading(key, text=title, anchor="w")
            self.table.column(key, width=width, anchor="w")
        scroll = ttk.Scrollbar(box, command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.selection)
        self.detail = ttk.Label(self, style="Hint.TLabel", wraplength=710, justify="left")
        self.detail.pack(anchor="w", pady=4)
        self.actions = ttk.Frame(self)
        self.actions.pack(fill="x", pady=5)
        self.empty = ttk.Button(self.actions, text="选中无任务记录", command=self.select_empty)
        self.archive = ttk.Button(self.actions, text="移入回收站…", command=lambda: self.confirm("archive"))
        self.restore = ttk.Button(self.actions, text="恢复选中项…", command=lambda: self.confirm("restore"))
        self.purge = ttk.Button(self.actions, text="永久删除选中项…", command=lambda: self.confirm("purge"))
        self.note = ttk.Label(self, style="Hint.TLabel", wraplength=710, justify="left")
        self.note.pack(anchor="w", pady=(4, 0))

    def load(self, settings):
        self.original = settings.get("dataDir", "")
        self.show_default.set(False)
        self.default_toggle.pack_forget()
        if self.original:
            self.default_toggle.pack(anchor="w", before=self.divider, pady=(6, 0))
        self.location.set(self.original or str(storage.default_root()))
        self.items = []
        if self.app.active is self:
            self.refresh()

    def target(self):
        return storage.data_root(self.location.get().strip())

    def apply(self, settings):
        target = self.target()
        storage.check_folder(target)
        value = "" if target == storage.default_root() else str(target)
        if value != self.original:
            settings["dataDir"] = value

    def describe(self, *_):
        try:
            changed = self.target() != storage.data_root(self.original)
        except ValueError:
            changed = True
        text = ("路径待保存 · 下方清理范围不随输入改变。切换后历史分开存放，不迁移旧文件。"
                if changed else "存放通信密钥、任务历史、CLI 查询目录和新建密码文件。请选项目之外的个人专用目录。")
        self.hint.configure(text=text)

    def choose(self):
        path = filedialog.askdirectory(parent=self, title="选择个人专用的数据目录")
        if path:
            self.location.set(path)

    def open_root(self):
        if not self.root.is_dir():
            raise ValueError("尚未创建数据目录。首次使用时会自动创建。")
        os.startfile(self.root)

    def refresh(self):
        self.items = []
        try:
            self.root = storage.default_root() if self.show_default.get() else storage.data_root(self.original)
            self.items = storage.inventory(self.root)
        except (OSError, ValueError) as exc:
            self.render()
            self.detail.configure(text=f"无法检查目录 · {exc}")
            return
        self.render()

    def render(self, *_):
        mode = self.view.current()
        self.visible = {}
        self.table.delete(*self.table.get_children())
        for item in self.items:
            if (2 if not item.stamp else int(item.archived)) != mode:
                continue
            date = datetime.fromtimestamp(max(s[2] for s in item.stamp) / 1e9).strftime("%Y-%m-%d %H:%M") if item.stamp else "—"
            iid = self.table.insert("", "end", values=(item.title, date, size_text(item.size) if item.stamp else "—", item.status))
            self.visible[iid] = item
        total = sum(i.size for i in self.visible.values())
        self.summary.configure(text=f"{len(self.visible)} 项" + (f"   ·   {size_text(total)}" if mode != 2 else "   ·   仅列出用途"))
        for w in self.actions.winfo_children():
            w.pack_forget()
        for w in ((self.empty, self.archive), (self.restore, self.purge), ())[mode]:
            w.pack(side="left", padx=(0, 8))
        self.note.configure(text=[
            "密钥用于本机通信，可重新生成。每组配置独立保存历史。按 Ctrl 多选，移入回收站后 MCP 将看不到这些历史。",
            "回收站位于本目录的 trash 下，仍占用磁盘。恢复不会覆盖新记录。永久删除后无法撤销。",
            "密码、备份、审批定位、异常和未知文件均不参与清理。CLI 账号、项目源码和 Codex 配置由各自管理。"
        ][mode])
        self.selection()

    def selected(self):
        return [self.visible[k] for k in self.table.selection() if k in self.visible]

    def selection(self, *_):
        items = self.selected()
        enabled = bool(items) and all(i.movable for i in items)
        for button in (self.archive, self.restore, self.purge):
            button.configure(state="normal" if enabled else "disabled")
        self.empty.configure(state="normal" if self.empty_ids() else "disabled")
        text = str(self.root) if self.visible else f"暂无此类数据 · {self.root}"
        if len(items) == 1:
            text = str(items[0].path)
        elif items:
            text = f"{self.root}  ·  已选 {len(items)} 项 · {sum(i.count for i in items)} 条任务 · {size_text(sum(i.size for i in items))}"
        self.detail.configure(text=text)

    def empty_ids(self):
        return [key for key, i in self.visible.items() if i.movable and not i.count and not i.archived]

    def select_empty(self):
        self.table.selection_set(self.empty_ids())

    def confirm(self, action):
        items = self.selected()
        if self.app.busy or not items or not all(i.movable for i in items):
            return
        title, tip = {
            "archive": ("移入回收站", "仅移动通信密钥和对应历史，之后可以恢复。"),
            "restore": ("恢复记录", "恢复到原位置，遇到同名记录将跳过。"),
            "purge": ("永久删除", "将从磁盘永久删除这些密钥和历史，无法撤销。"),
        }[action]
        names = "\n".join(str(i.path.relative_to(self.root)) for i in items[:8])
        if len(items) > 8:
            names += f"\n另有 {len(items)-8} 项"
        text = (f"{self.root}\n\n{names}\n\n共 {len(items)} 项，包含 {sum(i.count for i in items)} 条任务历史，"
                f"{size_text(sum(i.size for i in items))}。\n{tip}\n确认{title}？")
        if not messagebox.askyesno(title, text, default="no", parent=self):
            return
        errors = []
        for item in items:
            try:
                storage.change(self.root, item, action)
            except (OSError, ValueError) as exc:
                errors.append(f"{item.path.name} · {exc}")
        self.refresh()
        self.app.status.set(f"{title}完成 {len(items)-len(errors)} 项，跳过 {len(errors)} 项。")
        if errors:
            messagebox.showwarning("部分操作未完成", "\n".join(errors[:5]), parent=self)
