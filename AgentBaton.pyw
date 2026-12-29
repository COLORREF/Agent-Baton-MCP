"""Double-click to open Agent Baton settings on Windows."""
import os
from tkinter import messagebox

from baton_settings.ui.app import Settings


if __name__ == "__main__":
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    try:
        Settings().mainloop()
    except Exception as exc:
        messagebox.showerror("无法加载 Agent Baton 配置", str(exc))
