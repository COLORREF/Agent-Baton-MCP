from contextlib import ExitStack
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from baton_settings import config
from baton_settings.services import dsh as harness
from baton_settings.ui.widgets import wrap_text


class Wrapping(unittest.TestCase):
    def test_punctuation_and_words(self):
        self.assertEqual(wrap_text("请选择目录。", 5, len), "请选择目\n录。")
        self.assertEqual(wrap_text("更新后重启 Codex。", 9, len), "更新后重启\nCodex。")
        self.assertEqual(wrap_text("第一行\n第二行", 10, len), "第一行\n第二行")


class ModelSource(unittest.TestCase):
    def test_desktop_rejects_acp_catalog(self):
        with patch.object(harness, "workspace", return_value=Path.cwd()), patch.object(harness.sp, "run") as run:
            run.return_value.stdout = b'{"backend":"acp","models":[{"id":"other"}]}'
            with self.assertRaisesRegex(ValueError, "模型来源"):
                harness.query_dsh("node", "", "", "desktop", "false")


@unittest.skipUnless(os.name == "nt", "Windows Tk layout")
class SettingsLayout(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        tmp = stack.enter_context(tempfile.TemporaryDirectory())
        self.home = Path(tmp)
        settings = runpy.run_path(str(config.ROOT / "AgentBaton.pyw"))["Settings"]

        def transparent(window):
            window.attributes("-alpha", 0)
            window.wm_deiconify()

        stack.enter_context(patch.object(Path, "home", return_value=self.home))
        stack.enter_context(patch.dict(os.environ, CODEX_HOME=tmp, DSH_HOME=tmp))
        stack.enter_context(patch.object(settings, "deiconify", transparent))
        stack.enter_context(patch.object(config, "CONFIG", self.home / "package.json"))
        self.app = settings()
        stack.callback(self.app.destroy)
        self.app.update()

    def test_task_filters_offline_and_confirm_cancel(self):
        app = self.app
        page = app.tasks
        row = dict(harness="dsh", model="flash", active=True, state="running", phase="awaiting_approval",
                   run_id="r1", session_id="session", cwd="Project A")
        page.data = dict(host="abc", online=True, supported=True, current=True, rows=[
            dict(row, run_id="r2", cwd="other", active=False),
            dict(row, run_id="r3", state="turn_ended", active=False, summary="done", duration_ms=4100),
            row])
        page.render()
        self.assertEqual(page.current()["run_id"], "r1")
        self.assertEqual(page.table.set("r1", "状态"), "待审批")
        self.assertEqual(page.table.set("r2", "状态"), "待核对")
        self.assertEqual(page.table.set("r3", "耗时"), "00:00:04")
        with patch("tkinter.messagebox.askyesno", return_value=False) as confirm, patch.object(app, "run") as run:
            page.stop.invoke()
            run.assert_not_called()
            confirm.return_value = True
            page.stop.invoke()
            with patch("baton_settings.services.tasks.request") as request:
                run.call_args.args[1]()
                request.assert_called_once_with("cancel", "abc", "r1")
        page.search.set("OTHER")
        self.assertEqual(list(page.rows), ["r2"])
        self.assertTrue(page.stop.instate(["disabled"]))
        page.search.set("")
        page.status.set("待验收")
        self.assertIn("done", page.detail.get("1.0", "end"))
        page.assistant.set("codebuddy")
        self.assertFalse(page.rows)
        self.assertFalse(app.has_changes())

    def test_initial_map_and_navigation_without_resize(self):
        app = self.app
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
        app.show(app.data)
        app.update()
        self.assertEqual(app.data.hint.cget("text"), app.data.hint.source)
        app.geometry("820x570")
        app.update()
        self.assertTrue(app.active.winfo_viewable())
        self.assertTrue(app.vertical.winfo_ismapped())

    def test_plugin_actions_are_independent_of_saving(self):
        app = self.app
        dsh = app.pages[1]
        app.show(dsh)
        profile = self.home / "profiles/desktop"
        profile.mkdir(parents=True)
        (profile / "package.json").write_text(json.dumps({
            "dsh": {"profile": {"bundles": ["@deepseek-ai/dsh-desktop-host"]}}
        }), encoding="utf-8")
        before_install = app.snapshot()
        with patch.object(app, "run", side_effect=lambda text, work, done: done(work())), \
                patch("tkinter.messagebox.showerror") as errors, \
                patch("tkinter.messagebox.askokcancel", return_value=True) as confirm:
            for index, mode in ((0, "link"), (1, "file")):
                dsh.install_modes.current(index)
                dsh.install_button.invoke()
                errors.assert_not_called()
                self.assertIn(f"已安装（{mode}）", app.status.get())
                self.assertEqual(harness.desktop_plugin_mode(), mode)
                dsh.manage("status")
                self.assertIn(f"已安装（{mode}）", app.status.get())
            confirm.assert_not_called()
            self.assertIn("未连接", dsh.plugin_info.source)
            self.assertIn("MCP v", dsh.plugin_info.source)
            dsh.plugin_buttons["disable"].invoke()
            self.assertIn("已停用", app.status.get())
            self.assertTrue(dsh.plugin_buttons["disable"].instate(["disabled"]))
            dsh.plugin_buttons["enable"].invoke()
            self.assertIn("已启用", app.status.get())
            confirm.reset_mock()
            dsh.manage("uninstall")
            confirm.assert_called_once()
            self.assertIn("已卸载", app.status.get())
        self.assertEqual(app.snapshot(), before_install)

    def test_backends_keep_separate_preferences(self):
        app = self.app
        code, dsh = app.pages
        app.show(dsh)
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

    def test_legacy_launchers(self):
        dsh = self.app.pages[1]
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

    def test_refresh_keeps_model_identity_and_unrelated_changes(self):
        app = self.app
        code, dsh = app.pages
        for backend, model_id in (("desktop", "p/flash"), ("acp", '["p","flash"]')):
            with self.subTest(backend=backend):
                doc = json.loads(config.TEMPLATE.read_text("utf-8-sig"))
                doc["baton"]["codebuddy"]["defaultModel"] = "cb-1"
                cfg = doc["baton"]["dsh"]
                cfg["backend"] = backend
                (cfg["desktop"] if backend == "desktop" else cfg)["defaultModel"] = model_id
                config.CONFIG.write_text(json.dumps(doc), encoding="utf-8")
                app.read()
                app.show(code)
                code.options.update_models({"models": [{"id": "cb-1"}, {"id": "cb-2"}]})
                self.assertFalse(app.has_changes())
                code.models.current(2)
                self.assertTrue(app.has_changes())
                code.models.current(1)
                self.assertFalse(app.has_changes())

                app.show(dsh)
                flash = {"id": model_id, "provider": "p", "name": "Flash"}
                pro = {"id": "p/pro", "provider": "p", "name": "Pro"}
                with patch("tkinter.messagebox.askyesno", return_value=False) as prompt:
                    for models in ([flash, pro], [pro, dict(flash, name="Alias")], [pro], [flash, pro]):
                        dsh.populate({"models": models})
                        self.assertEqual(dsh.model_id(), model_id)
                        self.assertTrue(app.discard())
                    prompt.assert_not_called()
                    self.assertEqual(dsh.model.get(), "p  /  Flash")
                    dsh.models.current(2)
                    self.assertFalse(app.discard())
                    prompt.assert_called_once()
                    dsh.models.current(1)
                    self.assertFalse(app.has_changes())

                app.general.idle.set("30")
                dsh.populate({"models": [flash, pro]})
                self.assertTrue(app.has_changes())
                self.assertEqual(app.raw, config.CONFIG.read_bytes())
                app.general.idle.set("90")
                self.assertFalse(app.has_changes())
                dsh.models.current(2)
                app.save()
                saved = app.doc["baton"]["dsh"]
                self.assertEqual((saved["desktop"] if backend == "desktop" else saved)["defaultModel"], "p/pro")
                self.assertFalse(app.has_changes())

    def test_delegation_and_validation(self):
        app = self.app
        app.routing.order.current(1)
        app.waiting.wait_mode.set("periodic")
        app.waiting.wait_fields["progressMinutes"].set("60")
        with self.assertRaises(ValueError):
            app.save()
        self.assertEqual(config.CONFIG.read_bytes(), app.raw)
        app.waiting.wait_fields["progressMinutes"].set("5")
        app.save()
        self.assertEqual(app.doc["baton"]["routing"]["priority"], ["dsh", "codebuddy"])
        self.assertEqual(app.doc["baton"]["waiting"]["progressMinutes"], 5)
        self.assertEqual(app.waiting.wait_mode.get(), "periodic")
        self.assertFalse(app.has_changes())

    def test_repeat_and_switch_launchers_retain_manual_paths(self):
        app = self.app
        dsh = app.pages[1]
        app.show(dsh)

        def select(mode):
            dsh.modes.current(mode)
            dsh.modes.event_generate("<<ComboboxSelected>>")
            app.update()

        paths = {dsh.CMD: "D:/Local Tools/dsh.cmd", dsh.CUSTOM: "D:/Other Tools/bin.js"}
        for mode, path in paths.items():
            select(mode)
            dsh.entry.set(path)
            select(mode)
            self.assertEqual(dsh.entry.get(), path)
        for mode in (dsh.DESKTOP, dsh.CMD, dsh.AUTO, dsh.CUSTOM):
            select(mode)
            if mode in paths:
                self.assertEqual(dsh.entry.get(), paths[mode])
        app.save()
        self.assertEqual(app.doc["baton"]["dsh"]["entry"], paths[dsh.CUSTOM])
        select(dsh.CUSTOM)
        self.assertFalse(app.has_changes())

    def test_diagnostics_is_transient_and_recovery_requires_confirmation(self):
        from baton_settings.services import diagnostics
        app = self.app
        page = app.diagnostics
        app.show(page)
        rows = [diagnostics.Finding("DSH", "建议", "检查插件", "private-path", "dsh")]
        with patch.object(app, "run", side_effect=lambda text, work, done: done(work())), \
                patch.object(diagnostics, "diagnose", return_value=rows) as check, \
                patch.object(diagnostics, "recover") as recover, \
                patch("tkinter.messagebox.askokcancel", return_value=False):
            page.start.invoke()
            app.update()
            check.assert_called_once_with(False)
            self.assertIn("private-path", page.detail.source)
            with patch.object(page, "clipboard_clear"), patch.object(page, "clipboard_append") as copy:
                page.copy()
                self.assertNotIn("private-path", copy.call_args.args[0])
            page.recover()
            recover.assert_not_called()
            page.go.invoke()
            self.assertIs(app.active, app.pages[1])
            self.assertFalse(app.has_changes())
            app.read()
            self.assertFalse(page.rows)

    def test_codebuddy_runtime_is_optional_and_does_not_replace_global(self):
        app = self.app
        code = app.pages[0]
        entry = self.home / "codebuddy"
        entry.touch()
        code.entry.set(str(entry))
        global_node = self.home / "node.exe"
        global_node.touch()
        dedicated = self.home / "new" / "node.exe"
        dedicated.parent.mkdir()
        dedicated.touch()
        app.node_path.set(str(global_node))
        code.node_path.set(str(dedicated))
        with patch.dict(os.environ, BATON_NODE=str(global_node)):
            self.assertEqual(code.command()[0], str(dedicated))
            app.save()
            self.assertEqual(app.doc["baton"]["codebuddy"]["nodePath"], str(dedicated))
            self.assertEqual(app.doc["baton"]["nodePath"], str(global_node))
            self.assertFalse(app.has_changes())
            code.options.update_models({"models": [{"id": "test"}]})
            code.node_path.set(str(self.home / "missing/node.exe"))
            self.assertFalse(code.models["values"])
            with self.assertRaisesRegex(ValueError, "CodeBuddy"):
                code.command()
            code.node_path.set("")
            self.assertTrue(app.has_changes())
            self.assertEqual(code.command()[0], str(global_node))

    def test_cli_change_invalidates_stale_results_and_keeps_preferences(self):
        app = self.app
        code, dsh = app.pages
        code.model.set("cb")
        code.options.update_models({"models": [{"id": "cb", "efforts": ["low"]}]})
        with patch.object(app, "run") as run, patch.object(code, "command", return_value=["node", "codebuddy"]):
            code.fetch()
            done = run.call_args.args[2]
            code.entry.set("D:/new/codebuddy")
            done({"models": [{"id": "old"}]})
        self.assertFalse(code.models["values"])
        self.assertFalse(code.options.info)
        self.assertEqual(code.model.get(), "cb")
        self.assertIn("重新查询", app.status.get())

        catalog = {"models": [{"id": "p/flash", "name": "Flash"}]}
        dsh.model.set("p/flash")
        dsh.populate(catalog)
        with patch.object(app, "run") as run, patch("baton_settings.ui.pages.dsh.node", return_value="node"):
            dsh.fetch()
            done = run.call_args.args[2]
            app.node_path.set("D:/changed/node.exe")
            done(catalog)
        self.assertFalse(dsh.choices)
        self.assertEqual(dsh.model_id(), "p/flash")
        self.assertIn("重新获取", app.status.get())
