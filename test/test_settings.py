import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


from baton_cli import desktop_plugin_mode, query_dsh
from baton_widgets import wrap_text


class Wrapping(unittest.TestCase):
    def test_punctuation_and_words(self):
        self.assertEqual(wrap_text("请选择目录。", 5, len), "请选择目\n录。")
        self.assertEqual(wrap_text("更新后重启 Codex。", 9, len), "更新后重启\nCodex。")
        self.assertEqual(wrap_text("第一行\n第二行", 10, len), "第一行\n第二行")


class ModelSource(unittest.TestCase):
    def test_desktop_rejects_acp_catalog(self):
        with patch("baton_cli.workspace", return_value=Path.cwd()), patch("baton_cli.sp.run") as run:
            run.return_value.stdout = b'{"backend":"acp","models":[{"id":"other"}]}'
            with self.assertRaisesRegex(ValueError, "模型来源"):
                query_dsh("node", "", "", "desktop", "false")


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
                patch.dict(os.environ, CODEX_HOME=tmp, DSH_HOME=tmp), patch.object(settings, "deiconify", transparent), \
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
                app.update()
                self.assertEqual(app.doc["baton"]["dsh"]["backend"], "desktop")
                self.assertEqual(dsh.modes.current(), 0)
                self.assertIn("推荐", dsh.mode.get())
                self.assertEqual(dsh.launch(True), ("", "", "desktop", "true"))
                self.assertFalse(dsh.sync_warning.winfo_ismapped())
                self.assertTrue(dsh.plugin_panel.winfo_ismapped())
                self.assertIn("link（推荐）", dsh.install_modes.get())
                profile = Path(tmp) / "profiles/desktop"
                profile.mkdir(parents=True)
                (profile / "package.json").write_text(json.dumps({
                    "dsh": {"profile": {"bundles": ["@deepseek-ai/dsh-desktop-host"]}}
                }), encoding="utf-8")
                before_install = app.snapshot()
                with patch.object(app, "run", side_effect=lambda text, work, done: done(work())), \
                        patch("baton_adapters.messagebox.showerror") as errors, \
                        patch("baton_adapters.messagebox.askokcancel", return_value=True) as confirm:
                    for index, mode in ((0, "link"), (1, "file")):
                        dsh.install_modes.current(index)
                        dsh.install_button.invoke()
                        errors.assert_not_called()
                        self.assertIn(f"已安装（{mode}）", app.status.get())
                        self.assertEqual(desktop_plugin_mode(), mode)
                        dsh.manage("status")
                        self.assertIn(f"已安装（{mode}）", app.status.get())
                    confirm.assert_not_called()
                    dsh.manage("uninstall")
                    confirm.assert_called_once()
                    self.assertIn("已卸载", app.status.get())
                self.assertEqual(app.snapshot(), before_install)
                for mode in (dsh.CMD, dsh.CUSTOM, dsh.AUTO):
                    dsh.modes.current(mode)
                    dsh.modes.event_generate("<<ComboboxSelected>>")
                    app.update()
                    self.assertEqual(dsh.launch(False)[2], "acp")
                    self.assertTrue(dsh.sync_warning.winfo_ismapped())
                    self.assertFalse(dsh.plugin_panel.winfo_ismapped())
                    warning = dsh.sync_warning.cget("text").replace("\n", "")
                    self.assertIn("无法将对话实时同步", warning)
                    self.assertIn("不会按工作区自动分类", warning)
                    self.assertEqual(bool(dsh.runtime_row.winfo_ismapped()), mode == dsh.CUSTOM)
                dsh.populate({"models": [{"id": "a1", "provider": "A", "name": "Pro"},
                                         {"id": "b1", "provider": "B", "name": "Pro"}]})
                self.assertIn("DSH ACP", app.status.get())
                self.assertEqual(dsh.modes.current(), dsh.AUTO)
                dsh.models.current(2)
                self.assertEqual(dsh.model_id(), "b1")
                code.dialogs.set(False)
                dsh.dialogs.set(True)
                code.permission.current(list(code.permissions).index("plan"))
                app.save()
                self.assertEqual(app.doc["baton"]["codebuddy"]["permissionMode"], "plan")
                self.assertFalse(app.doc["baton"]["codebuddy"]["approvalDialog"])
                self.assertTrue(app.doc["baton"]["dsh"]["approvalDialog"])
                self.assertEqual(app.doc["baton"]["dsh"]["backend"], "acp")
                self.assertEqual(app.doc["baton"]["dsh"]["entry"], "")
                self.assertEqual(app.doc["baton"]["dsh"]["defaultModel"], "b1")
                self.assertEqual(dsh.model.get(), "B  /  Pro")
                dsh.modes.current(dsh.CMD)
                dsh.sync(True)
                self.assertFalse(dsh.choices)
                self.assertEqual(dsh.model_id(), "b1")
                dsh.modes.current(dsh.DESKTOP)
                dsh.sync(True)
                app.update()
                self.assertFalse(dsh.sync_warning.winfo_ismapped())
                self.assertEqual(dsh.model_id(), "")
                self.assertFalse(dsh.choices)
                self.assertIn("桌面版", dsh.model_label.cget("text"))
                dsh.populate({"models": [
                    {"id": "p/flash", "provider": "p", "providerName": "DeepSeek API", "name": "Demo-Flash"},
                    {"id": "p/pro", "provider": "p", "providerName": "DeepSeek API", "name": "Demo-Pro"}
                ]})
                self.assertIn("桌面版", app.status.get())
                self.assertEqual(list(dsh.choices), ["DeepSeek API  /  Demo-Flash", "DeepSeek API  /  Demo-Pro"])
                dsh.models.current(1)
                self.assertEqual(dsh.model_id(), "p/flash")
                dsh.model.set("custom/model with space")
                dsh.auto_launch.set(False)
                app.save()
                saved = app.doc["baton"]["dsh"]
                self.assertEqual(saved["backend"], "desktop")
                self.assertEqual(saved["defaultModel"], "b1")
                self.assertFalse(saved["desktop"]["autoLaunch"])
                self.assertEqual(saved["desktop"]["defaultModel"], "custom/model with space")
                dsh.modes.current(dsh.AUTO)
                dsh.sync(True)
                self.assertEqual(dsh.model_id(), "b1")
                dsh.modes.current(dsh.DESKTOP)
                dsh.sync(True)
                self.assertEqual(dsh.model_id(), "custom/model with space")
                for mode, entry in ((dsh.AUTO, ""), (dsh.CMD, "tools/dsh.cmd"), (dsh.CUSTOM, "tools/bin.js")):
                    with self.subTest(legacy=entry):
                        original = {"dsh": {"entry": entry, "defaultModel": "legacy/model"}}
                        dsh.load(original)
                        self.assertEqual(dsh.modes.current(), mode)
                        dsh.apply(original)
                        self.assertEqual(original["dsh"]["backend"], "acp")
                        self.assertEqual(original["dsh"]["entry"], entry)
                        self.assertEqual(original["dsh"]["defaultModel"], "legacy/model")
                dsh.load({})
                self.assertEqual(dsh.modes.current(), dsh.DESKTOP)
                app.show(app.data)
                app.update()
                self.assertEqual(app.data.hint.cget("text"), app.data.hint.source)
                app.geometry("820x570")
                app.update()
                self.assertTrue(app.active.winfo_viewable())
                self.assertTrue(app.vertical.winfo_ismapped())
            finally:
                app.destroy()
