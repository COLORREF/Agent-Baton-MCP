import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.name == "nt", "Windows Tk layout")
class SettingsLayout(unittest.TestCase):
    def test_initial_map_and_navigation_without_resize(self):
        script = Path(__file__).resolve().parents[1] / "AgentBaton.pyw"
        settings = runpy.run_path(str(script))["Settings"]

        def transparent(window):
            # Map the real window without interrupting the user's desktop.
            window.attributes("-alpha", 0)
            window.wm_deiconify()

        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)), \
                patch.dict(os.environ, CODEX_HOME=tmp), patch.object(settings, "deiconify", transparent), \
                patch.dict(settings.__init__.__globals__, CONFIG=Path(tmp) / "package.json"):
            app = settings()
            try:
                app.update()
                self.assertTrue(app.active.winfo_viewable())
                for page, button in app.nav.items():
                    button.invoke()
                    app.update()
                    self.assertTrue(page.winfo_viewable(), button.cget("text"))
                    self.assertGreater(page.winfo_width(), 1)
                app.geometry("820x570")
                app.update()
                self.assertTrue(app.active.winfo_viewable())
                self.assertTrue(app.vertical.winfo_ismapped())
            finally:
                app.destroy()
