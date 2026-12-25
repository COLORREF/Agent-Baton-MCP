import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


from baton_widgets import wrap_text


class Wrapping(unittest.TestCase):
    def test_punctuation_and_words(self):
        self.assertEqual(wrap_text("请选择目录。", 5, len), "请选择目\n录。")
        self.assertEqual(wrap_text("更新后重启 Codex。", 9, len), "更新后重启\nCodex。")
        self.assertEqual(wrap_text("第一行\n第二行", 10, len), "第一行\n第二行")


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
                app.status.set("接入已更新。请先处理已有任务，再重启 Codex。")
                app.update()
                self.assertEqual(app.status_hint.cget("text"), app.status.get())
                for page, button in app.nav.items():
                    button.invoke()
                    app.update()
                    self.assertTrue(page.winfo_viewable(), button.cget("text"))
                    self.assertGreater(page.winfo_width(), 1)
                    if page is app.pages[0]:
                        self.assertEqual(page.options.hint.winfo_rootx(), page.models.winfo_rootx())
                code, dsh = app.pages
                self.assertEqual(set(code.permissions), {"default", "plan", "auto", "dontAsk", "acceptEdits", "bypassPermissions"})
                app.show(dsh)
                dsh.populate({"models": [{"id": "a1", "provider": "A", "name": "Pro"},
                                         {"id": "b1", "provider": "B", "name": "Pro"}]})
                self.assertEqual(dsh.modes.current(), 0)
                dsh.models.current(2)
                self.assertEqual(dsh.model_id(), "b1")
                code.dialogs.set(False)
                dsh.dialogs.set(True)
                code.permission.current(list(code.permissions).index("plan"))
                app.save()
                self.assertEqual(app.doc["baton"]["codebuddy"]["permissionMode"], "plan")
                self.assertFalse(app.doc["baton"]["codebuddy"]["approvalDialog"])
                self.assertTrue(app.doc["baton"]["dsh"]["approvalDialog"])
                self.assertEqual(app.doc["baton"]["dsh"]["defaultModel"], "b1")
                self.assertEqual(dsh.model.get(), "B  /  Pro")
                dsh.modes.current(1)
                dsh.sync(True)
                self.assertFalse(dsh.choices)
                self.assertEqual(dsh.model_id(), "b1")
                app.show(app.data)
                app.update()
                self.assertEqual(app.data.hint.cget("text"), app.data.hint.source)
                app.geometry("820x570")
                app.update()
                self.assertTrue(app.active.winfo_viewable())
                self.assertTrue(app.vertical.winfo_ismapped())
            finally:
                app.destroy()
