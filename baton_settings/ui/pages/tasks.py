"""Transient task monitor. The only mutating action requires confirmation."""
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import messagebox, ttk

from ...services import tasks
from ..widgets import Hint


def fetch(out):
    try:
        out.put(tasks.request())
    except Exception as exc:
        out.put(str(exc))


class TasksPage(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.tabs, padding=20)
        self.app = app
        self.data = {}
        self.rows = {}
        self.timer = self.pending = None
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="任务管理", style="Heading.TLabel").pack(side="left")
        ttk.Button(top, text="刷新", command=self.refresh).pack(side="right")
        self.auto = tk.BooleanVar(self, True)
        ttk.Checkbutton(top, text="自动刷新", variable=self.auto, command=self.refresh).pack(side="right", padx=12)
        self.info = Hint(self, "读取已保存配置对应的本地记录。")
        self.info.pack(fill="x", pady=8)
        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(0, 8))
        self.search = tk.StringVar(self)
        ttk.Label(filters, text="项目或编号").pack(side="left")
        ttk.Entry(filters, textvariable=self.search, width=20).pack(side="left", fill="x", expand=True, padx=8)
        self.assistant = tk.StringVar(self, "全部助手")
        self.status = tk.StringVar(self, "全部状态")
        for var, options in ((self.assistant, ["全部助手", "codebuddy", "dsh"]),
                             (self.status, ["全部状态", "进行中", *dict.fromkeys(tasks.STATES.values()), "待核对"])):
            ttk.Combobox(filters, textvariable=var, values=options, state="readonly", width=11).pack(side="left", padx=3)
        box = ttk.Frame(self)
        box.pack(fill="both", expand=True)
        columns = (("项目", 125), ("助手", 96), ("模型", 136), ("状态", 80), ("耗时", 86), ("更新", 118))
        self.table = ttk.Treeview(box, columns=[s for s, _ in columns], height=8, selectmode="browse", show="headings")
        for label, width in columns:
            self.table.heading(label, text=label, anchor="w")
            self.table.column(label, width=width, anchor="w")
        self.table.tag_configure("live", foreground="#145bbb")
        self.table.tag_configure("warn", foreground="#995000")
        self.table.bind("<<TreeviewSelect>>", self.select)
        self.scrolled(box, self.table)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=10)
        self.buttons = {}
        for key, title in (("run_id", "复制任务编号"), ("session_id", "复制会话编号")):
            btn = self.buttons[key] = ttk.Button(bar, text=title, command=lambda k=key: self.copy(k), state="disabled")
            btn.pack(side="left", padx=(0, 6))
        self.stop = ttk.Button(bar, text="取消任务…", command=self.cancel, state="disabled")
        self.stop.pack(side="right")
        self.reply = ttk.Button(bar, text="查看长回复", command=self.read_reply, state="disabled")
        self.reply.pack(side="left")
        bottom = ttk.Frame(self)
        bottom.pack(fill="both", expand=True)
        self.detail = tk.Text(bottom, height=7, width=40, wrap="word", state="disabled", relief="flat",
                              font="TkDefaultFont", padx=8, pady=6, background="#f3f6fc")
        self.scrolled(bottom, self.detail)
        Hint(self, "待验收表示本轮已结束。桌面审批请在 DSH 中处理，中断任务可在环境诊断中复核。").pack(fill="x", pady=(8, 0))
        for var in (self.search, self.status, self.assistant):
            var.trace_add("write", self.render)

    @staticmethod
    def scrolled(parent, widget):
        scroll = ttk.Scrollbar(parent, command=widget.yview)
        scroll.pack(side="right", fill="y")
        widget.configure(yscrollcommand=scroll.set)
        widget.pack(fill="both", expand=True)

    def on_show(self):
        self.refresh()

    def on_hide(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None

    def invalidate(self):
        self.pending = None
        self.data = {}
        self.render()
        if self.app.active is self:
            self.refresh()

    def refresh(self):
        self.on_hide()
        if self.pending is None:
            self.pending = Queue()
            Thread(target=fetch, args=(self.pending,), daemon=True).start()
        self.poll()

    def poll(self):
        self.timer = None
        try:
            value = self.pending.get_nowait()
        except Empty:
            self.timer = self.after(100, self.poll)
            return
        self.pending = None
        self.data = value if isinstance(value, dict) else {"error": value}
        self.render()
        if self.auto.get():
            self.timer = self.after(3500, self.refresh)

    def render(self, *_):
        old = self.table.selection()
        self.rows = {}
        term = self.search.get().strip().casefold()
        for r in sorted(self.data.get("rows", []), key=lambda item: not item["active"]):
            if term and not any(term in str(r.get(k, "")).casefold() for k in ("cwd", "run_id", "session_id")):
                continue
            if self.assistant.get() not in ("全部助手", r["harness"]):
                continue
            if self.status.get() not in ("全部状态", tasks.state(r)) and not (self.status.get() == "进行中" and r["active"]):
                continue
            self.rows[r["run_id"]] = r
        for iid in self.table.get_children():
            if iid not in self.rows:
                self.table.delete(iid)
        for i, (iid, row) in enumerate(self.rows.items()):
            label = tasks.state(row)
            stamp = row.get("updated")
            when = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M") if stamp else "—"
            values = (Path(row.get("cwd", "")).name, row["harness"], row.get("model", ""), label, tasks.elapsed(row), when)
            tag = "warn" if label in ("待审批", "已中断", "待核对", "未完成") else "live" if row["active"] else ""
            if self.table.exists(iid):
                self.table.item(iid, values=values, tags=(tag,))
                self.table.move(iid, "", i)
            else:
                self.table.insert("", "end", iid=iid, values=values, tags=(tag,))
        if self.rows and not (old and old[0] in self.rows):
            self.table.selection_set(next(iter(self.rows)))
        self.select()
        status = "离线 · 仅读取记录"
        if self.data.get("online"):
            status = f"在线 v{self.data.get('version')}"
            if not self.data.get("supported"):
                status += " · 请重启旧服务"
            elif not self.data.get("current"):
                status += " · 沿用旧配置"
        self.info.set_text(self.data.get("error") or f"后台 {self.data.get('host', '')}  {status}    匹配 {len(self.rows)} 条")

    def current(self):
        selection = self.table.selection()
        return self.rows.get(selection[0], {}) if selection else {}

    def select(self, *_):
        row = self.current()
        for key, button in self.buttons.items():
            button.state(["!disabled" if row.get(key) else "disabled"])
        self.stop.state(["!disabled" if row.get("active") else "disabled"])
        self.reply.state(["!disabled" if row.get("summary_truncated") and row.get("reply_available") else "disabled"])
        text = tasks.details(row) if row else "没有匹配的任务。"
        if self.detail.get("1.0", "end-1c") != text:
            self.detail.configure(state="normal")
            self.detail.delete("1.0", "end")
            self.detail.insert("1.0", text)
            self.detail.configure(state="disabled")

    def copy(self, key):
        if value := self.current().get(key):
            self.clipboard_clear()
            self.clipboard_append(value)
            self.app.status.set("已复制编号。")

    def read_reply(self):
        owner, rid = self.data["host"], self.current()["run_id"]

        def display(result):
            window = tk.Toplevel(self)
            coverage = "仅保留尾部" if result["partial"] else "已保存回复"
            window.title(f"{coverage} · {rid}")
            text = tk.Text(window, wrap="word", padx=12, pady=12, font="TkDefaultFont")
            self.scrolled(window, text)
            text.insert("1.0", result["text"])
            text.configure(state="disabled")
            self.app.status.set("已读取本地回复。")

        self.app.run("正在读取本地回复…", lambda: tasks.request("reply", owner, rid), display)

    def cancel(self):
        row = self.current()
        if self.app.busy or not row.get("active"):
            return
        owner, rid = self.data["host"], row["run_id"]
        if messagebox.askyesno("取消任务", f"{row['cwd']}\n{row['harness']}  {rid}\n\n确认请求取消这项任务？已写入的文件不会回滚。",
                               parent=self.app, default="no"):
            self.app.run("正在请求取消…", lambda: tasks.request("cancel", owner, rid), self.cancelled)

    def cancelled(self, result):
        self.app.status.set(f"取消请求返回 {result['state']}，请核对最终状态。")
        if self.app.active is self:
            self.refresh()
