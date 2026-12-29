"""Width-aware explanatory text for the settings window."""
import re
from tkinter import font, ttk


def wrap_text(text, width, measure):
    lines = []
    for line in text.split("\n"):
        while len(line) > 1 and measure(line) > width:
            lo, hi = 1, len(line)
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if measure(line[:mid]) <= width:
                    lo = mid
                else:
                    hi = mid
            # Keep short Latin words and version numbers together.
            word = re.search(r"[A-Za-z0-9._-]+$", line[:lo])
            if word and word.start() > lo // 2 and re.match(r"[A-Za-z0-9]", line[lo]):
                lo = word.start()
            while lo > 1 and (line[lo] in "。，、：；！？）】》,.)" or line[lo-1] in "（【《("):
                lo -= 1
            lines.append(line[:lo].rstrip())
            line = line[lo:].lstrip()
        lines.append(line)
    return "\n".join(lines)


class Hint(ttk.Label):
    def __init__(self, parent, text="", style="Hint.TLabel", **options):
        super().__init__(parent, style=style, width=1, anchor="w", justify="left", **options)
        self.face = font.Font(root=self, font=ttk.Style(self).lookup(style, "font"))
        self.source = text
        self.bind("<Configure>", self.reflow)
        self.bind("<Map>", self.reflow)

    def set_text(self, text):
        self.source = text
        self.reflow()

    def reflow(self, *_):
        width = self.winfo_width() - 6
        if width < 32:
            return
        rendered = wrap_text(self.source, width, self.face.measure)
        if rendered != self.cget("text"):
            self.configure(text=rendered)
            self.winfo_toplevel().schedule_layout()


def label(parent, text, hint=False):
    return Hint(parent, text) if hint else ttk.Label(parent, text=text)
