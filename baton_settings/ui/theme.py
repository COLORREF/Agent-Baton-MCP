"""Application palette, fonts, DPI-scaled checkbox images and ttk styles."""
import tkinter as tk
from tkinter import ttk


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


def apply_theme(root):
    """Keep the returned image handles alive for the lifetime of the window."""
    root.configure(bg=PAPER)
    root.option_add("*Font", (FONT, 12))
    s = ttk.Style(root)
    s.theme_use("clam")
    for name in ("TFrame", "TLabel", "TCheckbutton"):
        s.configure(name, background="white", foreground=INK, font=(FONT, 12))
    icons = check_icons(root)
    s.element_create("Baton.indicator", "image", icons[0], ("selected", icons[1]))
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
    s.configure("Treeview", font=(FONT, 10), rowheight=round(root.winfo_fpixels("1i") * .32),
                background="white", fieldbackground="white", foreground=INK)
    s.configure("Treeview.Heading", font=(FONT, 10, "bold"), padding=6, background=PAPER, foreground=MUTED)
    s.map("Treeview", background=[("selected", "#e1edff")], foreground=[("selected", "#123d80")])
    for name, bg, fg in [("Nav.TButton", PAPER, INK), ("Active.TButton", "#dceaff", BLUE)]:
        s.configure(name, padding=(12, 10), anchor="w", font=(FONT, 11, "bold"), background=bg, foreground=fg)
    s.configure("Warning.Hint.TLabel", foreground="#995000")
    s.configure("Shell.TFrame", background=PAPER)
    s.configure("Title.TLabel", background=PAPER, font=(FONT, 21, "bold"))
    s.configure("Subtitle.TLabel", background=PAPER, foreground=BLUE)
    s.configure("Shell.Hint.TLabel", background=PAPER)
    s.configure("Dirty.Shell.Hint.TLabel", foreground=BLUE)
    return icons
