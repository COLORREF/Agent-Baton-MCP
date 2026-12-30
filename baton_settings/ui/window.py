"""Shared Tk shell: navigation, scrollable content, header and action bar."""
import tkinter as tk
from tkinter import ttk

from .theme import apply_theme
from .widgets import Hint


class SettingsWindow(tk.Tk):
    def __init__(self, version):
        super().__init__()
        self.withdraw()
        self.title(f"Agent Baton MCP  v{version}  ·  配置")
        self.icons = apply_theme(self)
        head = ttk.Frame(self, style="Shell.TFrame")
        head.pack(fill="x", padx=22, pady=(18, 12))
        ttk.Label(head, text="Agent Baton", style="Title.TLabel").pack(side="left")
        ttk.Label(head, text="MCP 配置", style="Subtitle.TLabel").pack(side="left", padx=12)
        self.dirty = ttk.Label(head, style="Shell.Hint.TLabel")
        self.dirty.pack(side="right")
        self.status = tk.StringVar(self)
        self.body = ttk.Frame(self, style="Shell.TFrame")
        self.body.pack(fill="both", expand=True, padx=22)
        self.sidebar = ttk.Frame(self.body, style="Shell.TFrame")
        self.sidebar.pack(side="left", fill="y", padx=(0, 16))
        viewport = ttk.Frame(self.body)
        viewport.pack(side="left", fill="both", expand=True)
        viewport.rowconfigure(0, weight=1)
        viewport.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(viewport, bg=ttk.Style(self).lookup("TFrame", "background"),
                                highlightthickness=0, width=1, height=1)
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

    def display(self):
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        scale = self.winfo_fpixels("1i") / 96
        w, h = min(sw-32, round(1060*scale)), min(sh-88, round(780*scale))
        self.minsize(min(820, w), min(570, h))
        self.geometry(f"{w}x{h}+{max(0,(sw-w)//2)}+{max(0,(sh-h-45)//2)}")
        self.deiconify()

    def set_dirty(self, changed):
        self.dirty.configure(text="有未保存的更改" if changed else "无待保存的更改",
                             style="Dirty.Shell.Hint.TLabel" if changed else "Shell.Hint.TLabel")

    def group(self, name, pages):
        ttk.Label(self.sidebar, text=name, style="Shell.Hint.TLabel").pack(anchor="w", padx=10, pady=(8, 3))
        for title, page in pages:
            button = ttk.Button(self.sidebar, text=title, style="Nav.TButton", command=lambda p=page: self.show(p))
            button.pack(fill="x", pady=2)
            self.nav[page] = button

    def show(self, page):
        if self.active:
            if hasattr(self.active, "on_hide"):
                self.active.on_hide()
            self.active.pack_forget()
            self.nav[self.active].configure(style="Nav.TButton")
        self.active = page
        self.nav[page].configure(style="Active.TButton")
        if hasattr(page, "on_show"):
            page.on_show()
        page.pack(fill="both", expand=True)
        self.canvas.yview_moveto(0)
        self.canvas.xview_moveto(0)
        self.schedule_layout()

    def schedule_layout(self, *_):
        if self.layout_job is not None:
            self.after_cancel(self.layout_job)
        self.layout_job = self.after_idle(self.resize_page)

    def destroy(self):
        if self.layout_job is not None:
            self.after_cancel(self.layout_job)
            self.layout_job = None
        super().destroy()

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
        if not isinstance(event.widget, (ttk.Treeview, ttk.Combobox, ttk.Spinbox, tk.Text)):
            self.canvas.yview_scroll(-int(event.delta / 120), "units")

    def build_footer(self, save, reload):
        bottom = ttk.Frame(self, style="Shell.TFrame")
        bottom.pack(fill="x", padx=22, pady=16, before=self.body)
        self.save_btn = ttk.Button(bottom, text="保存配置", style="Save.TButton", command=save)
        self.save_btn.pack(side="right")
        ttk.Button(bottom, text="重新加载", command=reload).pack(side="right", padx=10)
        self.status_hint = Hint(bottom, style="Shell.Hint.TLabel")
        self.status_hint.pack(side="left", fill="x", expand=True)
        self.status.trace_add("write", lambda *_: self.status_hint.set_text(self.status.get()))
