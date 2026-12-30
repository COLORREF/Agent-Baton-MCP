"""Connect the pages to a shared document and dispatch work off the Tk thread."""
import copy
import queue
import threading
import tkinter as tk
from tkinter import messagebox

from .. import config
from ..services import storage
from .pages import ADAPTERS, DataPage, DiagnosticsPage, GeneralPage, RoutingPage, WaitingPage
from .window import SettingsWindow
from .pages.tasks import TasksPage


class Settings(SettingsWindow):
    def __init__(self):
        super().__init__(config.version())
        self.jobs = queue.Queue()
        self.poll_job = None
        self.busy = False
        self.node_path = tk.StringVar(self)
        self.general = GeneralPage(self)
        self.data = DataPage(self)
        self.diagnostics = DiagnosticsPage(self)
        self.tasks = TasksPage(self)
        self.pages = [cls(self) for cls in ADAPTERS]
        self.routing = RoutingPage(self)
        self.waiting = WaitingPage(self)
        self.forms = (self.general, self.routing, self.waiting, *self.pages, self.data)
        self.group("环境", [("常规与接入", self.general), ("环境诊断", self.diagnostics), ("数据与清理", self.data)])
        self.group("助手", [(p.title, p) for p in self.pages])
        self.group("委派", [("任务管理", self.tasks), ("委派路由", self.routing), ("等待与汇报", self.waiting)])
        self.build_footer(self.save, self.reload)
        self.bind("<Control-s>", lambda e: self.save())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.read()
        self.show(self.general)
        self.poll_job = self.after(100, self.poll)
        self.display()
        self.check_account()

    def check_account(self):
        for page in self.pages:
            if hasattr(page, "check_account"):
                try:
                    page.check_account()
                except ValueError as exc:
                    self.status.set(str(exc))

    def report_callback_exception(self, exc, value, tb):
        messagebox.showerror("操作未完成", str(value), parent=self)

    def read(self):
        raw, doc = config.load_document()
        settings = doc.get("baton", {})
        for page in self.forms:
            page.load(settings)
        self.raw, self.doc = raw, doc
        self.diagnostics.invalidate()
        self.tasks.invalidate()
        self.status.set("已加载本地配置。保存后请重启 MCP。")
        self.baseline = self.snapshot()

    def snapshot(self):
        # Each page supplies its persistent fields. Display labels, query results
        # and other transient widget state have no place in the save prompt.
        return tuple(page.snapshot() for page in self.forms)

    def has_changes(self):
        return self.snapshot() != self.baseline

    def discard(self):
        return not self.has_changes() or messagebox.askyesno("尚未保存", "放弃未保存的修改？", parent=self)

    def close(self):
        if self.busy:
            self.status.set("请等当前操作完成再关闭。")
        elif self.discard():
            self.destroy()

    def destroy(self):
        if self.poll_job is not None:
            self.after_cancel(self.poll_job)
            self.poll_job = None
        super().destroy()

    def reload(self):
        if not self.busy and self.discard():
            self.read()
            self.check_account()

    def save(self):
        if self.busy:
            return
        doc = copy.deepcopy(self.doc)
        data = doc.setdefault("baton", {})
        for page in self.forms:
            page.apply(data)
        if data.get("dataDir", "") != self.data.original:
            old = self.data.original or str(storage.default_root())
            new = self.data.target()
            if not messagebox.askyesno("切换数据目录", f"原目录  {old}\n新目录  {new}\n\n"
                    "请先结束已有任务。重启 MCP 后使用新目录，原目录中的历史、备份和密码不会移动或删除。"
                    "已有密码文件仍按原路径使用。\n\n确认保存？", parent=self, default="no"):
                return
        config.save_document(config.CONFIG, self.raw, doc)
        self.read()
        self.status.set("已保存。旧服务仍用原密码。请先处理已有任务，再重启 MCP，使用新网页地址。")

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
        self.poll_job = self.after(250, self.poll)
        self.set_dirty(self.has_changes())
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
