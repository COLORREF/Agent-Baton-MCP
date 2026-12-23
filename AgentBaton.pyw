"""Agent Baton settings. Standard library only. Double-click on Windows."""
import copy
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from baton_widgets import Hint
from tkinter import filedialog, messagebox, ttk

import baton_codex as codex
from baton_cli import ROOT, CONFIG, resolve, node, save_document, stop_host
from baton_adapters import ADAPTERS, label
from baton_data_ui import DataPage

BLUE, INK, MUTED, PAPER = "#185ac6", "#162943", "#536782", "#f3f6fb"
FONT = "Microsoft YaHei UI"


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
        s.configure("Heading.TLabel", font=(FONT, 14, "bold"))
        s.configure("TRadiobutton", background="white", foreground=INK, font=(FONT, 11))
        s.configure("Treeview", font=(FONT, 10), rowheight=round(self.winfo_fpixels("1i") * .32),
                    background="white", fieldbackground="white", foreground=INK)
        s.configure("Treeview.Heading", font=(FONT, 10, "bold"), padding=6, background=PAPER, foreground=MUTED)
        s.map("Treeview", background=[("selected", "#e1edff")], foreground=[("selected", "#123d80")])
        for name, bg, fg in [("Nav.TButton", PAPER, INK), ("Active.TButton", "#dceaff", BLUE)]:
            s.configure(name, padding=(12, 10), anchor="w", font=(FONT, 11, "bold"), background=bg, foreground=fg)
        head = tk.Frame(self, bg=PAPER)
        head.pack(fill="x", padx=22, pady=(18, 12))
        tk.Label(head, text="Agent Baton", font=(FONT, 21, "bold"), fg=INK, bg=PAPER).pack(side="left")
        tk.Label(head, text="MCP 配置", fg=BLUE, bg=PAPER).pack(side="left", padx=12)
        self.dirty = tk.Label(head, font=(FONT, 10), fg=MUTED, bg=PAPER)
        self.dirty.pack(side="right")
        self.status = tk.StringVar(self)
        self.jobs = queue.Queue()
        self.busy = False
        body = tk.Frame(self, bg=PAPER)
        body.pack(fill="both", expand=True, padx=22)
        self.sidebar = tk.Frame(body, bg=PAPER)
        self.sidebar.pack(side="left", fill="y", padx=(0, 16))
        viewport = ttk.Frame(body)
        viewport.pack(side="left", fill="both", expand=True)
        viewport.rowconfigure(0, weight=1)
        viewport.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(viewport, bg="white", highlightthickness=0, width=1, height=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vertical = ttk.Scrollbar(viewport, command=self.canvas.yview)
        self.horizontal = ttk.Scrollbar(viewport, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vertical.set, xscrollcommand=self.horizontal.set)
        self.tabs = ttk.Frame(self.canvas)
        self.panel = self.canvas.create_window(0, 0, window=self.tabs, anchor="nw")
        # Changing scrollbar geometry inside grid's Configure callback can
        # interrupt the first layout before Tk maps the canvas on Windows.
        self.layout_job = None
        viewport.bind("<Configure>", self.schedule_layout)
        viewport.bind("<Map>", self.schedule_layout)
        self.tabs.bind("<Configure>", self.schedule_layout)
        self.bind("<MouseWheel>", self.scroll)
        self.active = None
        self.nav = {}
        self.node_path = tk.StringVar(self)
        self.pages = [cls(self) for cls in ADAPTERS]
        self.data = DataPage(self)
        general = self.build_general()
        routing = self.build_routing()
        wait = self.build_wait()
        self.group("环境", [("常规与接入", general), ("数据与清理", self.data)])
        self.group("助手", [(p.title, p) for p in self.pages])
        self.group("委派", [("路由与权限", routing), ("等待与汇报", wait)])
        self.build_footer(body)
        self.bind("<Control-s>", lambda e: self.save())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.read()
        self.show(general)
        self.after(100, self.poll)
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        scale = self.winfo_fpixels("1i") / 96
        w, h = min(sw-32, round(1060*scale)), min(sh-88, round(780*scale))
        self.minsize(min(820, w), min(570, h))
        self.geometry(f"{w}x{h}+{max(0,(sw-w)//2)}+{max(0,(sh-h-45)//2)}")
        self.deiconify()
        self.check_account()

    def check_account(self):
        for page in self.pages:
            if hasattr(page, "account") and page.enabled.get() and resolve(page.entry.get()).is_file():
                try:
                    page.account()
                except ValueError as exc:
                    self.status.set(str(exc))

    def group(self, name, pages):
        tk.Label(self.sidebar, text=name, bg=PAPER, fg=MUTED, font=(FONT, 10)).pack(anchor="w", padx=10, pady=(16, 5))
        for title, page in pages:
            button = ttk.Button(self.sidebar, text=title, style="Nav.TButton", command=lambda p=page: self.show(p))
            button.pack(fill="x", pady=2)
            self.nav[page] = button

    def show(self, page):
        if self.active:
            self.active.pack_forget()
            self.nav[self.active].configure(style="Nav.TButton")
        self.active = page
        self.nav[page].configure(style="Active.TButton")
        if page is self.data:
            page.refresh()
        page.pack(fill="both", expand=True)
        self.canvas.yview_moveto(0)
        self.canvas.xview_moveto(0)
        self.schedule_layout()

    def schedule_layout(self, *_):
        if self.layout_job is not None:
            self.after_cancel(self.layout_job)
        self.layout_job = self.after_idle(self.resize_page)

    def resize_page(self):
        self.layout_job = None
        viewport = self.canvas.master
        if not viewport.winfo_ismapped():
            return
        width, height = viewport.winfo_width(), viewport.winfo_height()
        content_w, content_h = self.tabs.winfo_reqwidth(), self.tabs.winfo_reqheight()
        if content_h > height or (content_w > width and content_h > height - self.horizontal.winfo_reqheight()):
            self.vertical.grid(row=0, column=1, sticky="ns")
            width -= self.vertical.winfo_reqwidth()
        else:
            self.vertical.grid_remove()
        if content_w > width:
            self.horizontal.grid(row=1, column=0, sticky="ew")
            height -= self.horizontal.winfo_reqheight()
        else:
            self.horizontal.grid_remove()
        width, height = max(width, content_w), max(height, content_h)
        self.canvas.itemconfigure(self.panel, width=width, height=height)
        self.canvas.configure(scrollregion=(0, 0, width, height))

    def scroll(self, event):
        if not isinstance(event.widget, (ttk.Treeview, ttk.Combobox, ttk.Spinbox)):
            self.canvas.yview_scroll(-int(event.delta / 120), "units")

    def build_routing(self):
        routing = ttk.Frame(self.tabs, padding=24)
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
        label(routing, "仅限未指定助手的新任务。顺延可能使用另一账号及额度。已发送的任务不会重发。", True).pack(fill="x")
        ttk.Separator(routing).pack(fill="x", pady=18)
        label(routing, "模型匹配方式").pack(anchor="w")
        self.match = ttk.Combobox(routing, state="readonly", width=42,
                                  values=("智能匹配（ID、名称、关键词）", "仅接受完整模型 ID"))
        self.match.pack(anchor="w", pady=8)
        label(routing, "匹配到多个模型时").pack(anchor="w")
        self.ambiguity = ttk.Combobox(routing, state="readonly", width=42,
                                      values=("询问用户", "优先匹配的默认模型，否则询问"))
        self.ambiguity.pack(anchor="w", pady=8)
        label(routing, "未指定模型时沿用对应助手的默认设置。续聊保留原助手和会话模型。", True).pack(fill="x")
        ttk.Separator(routing).pack(fill="x", pady=14)
        label(routing, "CodeBuddy 新会话权限").pack(anchor="w")
        self.permissions = {
            "default · 沿用原生常规审批": "default",
            "auto · 由 CodeBuddy 自动审查操作": "auto",
            "acceptEdits · 自动允许编辑，命令仍需检查": "acceptEdits",
        }
        self.permission = ttk.Combobox(routing, values=list(self.permissions), state="readonly", width=46)
        self.permission.pack(anchor="w", pady=6)
        label(routing, "auto 可能自动执行命令和写入文件。仅在可信项目启用，实际行为由 CodeBuddy 决定。", True).pack(fill="x")
        self.dialogs = tk.BooleanVar(self)
        ttk.Checkbutton(routing, text="需要人工确认时弹窗（所有助手，关闭后使用 approve.cmd）",
                        variable=self.dialogs).pack(anchor="w", pady=8)
        return routing

    def build_wait(self):
        wait = ttk.Frame(self.tabs, padding=24)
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
            label(wait, tip, True).pack(fill="x", pady=5)
        return wait

    def build_general(self):
        general = ttk.Frame(self.tabs, padding=24)
        self.idle = tk.StringVar(self)
        ttk.Label(general, text="Codex 接入", style="Heading.TLabel").pack(anchor="w")
        row = ttk.Frame(general)
        row.pack(fill="x", pady=8)
        label(row, "Node.js  ").pack(side="left")
        ttk.Entry(row, textvariable=self.node_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="浏览…", command=self.browse_node).pack(side="left", padx=6)
        label(general, "选择 node.exe，留空时依次查找本地 runtime 和 PATH。环境变量 BATON_NODE 优先。", True).pack(fill="x")
        self.registration = label(general, "", True)
        self.registration.pack(fill="x", pady=6)
        paths = ttk.Frame(general)
        paths.pack(fill="x")
        paths.columnconfigure(1, weight=1)
        self.path_rows = paths
        self.paths = []
        for i, title in enumerate(("Node.js", "入口")):
            ttk.Label(paths, text=title, style="Hint.TLabel").grid(row=i, column=0, sticky="nw", padx=(0, 12))
            value = Hint(paths)
            value.grid(row=i, column=1, sticky="ew")
            self.paths.append(value)
        row = ttk.Frame(general)
        row.pack(anchor="w")
        for title, action in [("检测接入", self.detect), ("更新 Codex 接入", self.install), ("复制接入配置", self.copy_toml)]:
            ttk.Button(row, text=title, command=action).pack(side="left", padx=4)
        ttk.Separator(general).pack(fill="x", pady=12)
        label(general, "可选技能 · 使用 MCP 无需安装。安装后可在其他项目中按名称选用 agent-baton。", True).pack(fill="x")
        ttk.Button(general, text="安装或更新用户技能", command=self.install_skill).pack(anchor="w", pady=6)
        ttk.Separator(general).pack(fill="x", pady=12)
        label(general, "空闲退出时间（分钟）").pack(anchor="w")
        ttk.Spinbox(general, textvariable=self.idle, from_=1, to=525600, width=12).pack(anchor="w", pady=8)
        label(general, "从上次调用结束计时。执行中或待审批时不会退出。网页操作不重置计时。", True).pack(fill="x")
        ttk.Button(general, text="停止空闲服务", command=self.stop).pack(anchor="w", pady=12)
        return general

    def build_footer(self, body):
        bottom = tk.Frame(self, bg=PAPER)
        bottom.pack(fill="x", padx=22, pady=16, before=body)
        self.save_btn = ttk.Button(bottom, text="保存配置", style="Save.TButton", command=self.save)
        self.save_btn.pack(side="right")
        ttk.Button(bottom, text="重新加载", command=self.reload).pack(side="right", padx=10)
        self.status_hint = Hint(bottom, background=PAPER)
        self.status_hint.pack(side="left", fill="x", expand=True)
        self.status.trace_add("write", lambda *_: self.status_hint.set_text(self.status.get()))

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
        self.data.load(settings)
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
        values = [self.data.location.get(), self.idle.get(), self.node_path.get(), self.order.get(),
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
            self.check_account()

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
        self.data.apply(data)
        if data.get("dataDir", "") != self.data.original:
            old = self.data.original or str(Path.home() / ".agent-baton")
            new = self.data.target()
            if not messagebox.askyesno("切换数据目录", f"原目录  {old}\n新目录  {new}\n\n"
                    "请先结束已有任务。重启 MCP 后使用新目录，原目录中的历史、备份和密码不会移动或删除。"
                    "已有密码文件仍按原路径使用。\n\n确认保存？", parent=self, default="no"):
                return
        save_document(CONFIG, self.raw, doc)
        self.read()
        self.status.set("已保存。旧服务仍用原密码。请先处理已有任务，再重启 MCP，使用新网页地址。")

    def desired(self):
        return codex.registration(node(self.node_path.get().strip()), ROOT / "src/server.mjs")

    def detect(self):
        values = []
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
                timeout = item.get("tool_timeout_sec", "未设置")
                text = f"{name} · {state} · tool_timeout_sec = {timeout}"
                if timeout != 3600:
                    text += "（建议 3600）"
                values = [item.get("command") or "未指定", str(args[0] if args else "未指定")
                          + ("  --long-wait" if "--long-wait" in args else "")]
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            text = f"检测失败，{exc}"
        self.registration.set_text(text)
        for widget in self.path_rows.winfo_children():
            widget.grid() if values else widget.grid_remove()
        for field, value in zip(self.paths, values):
            field.set_text(str(value))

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
        self.after(250, self.poll)
        changed = self.snapshot() != self.baseline
        self.dirty.configure(text="有未保存的更改" if changed else "无待保存的更改", fg=BLUE if changed else MUTED)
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
