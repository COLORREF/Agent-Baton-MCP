import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from baton_settings import config
from baton_settings.services import diagnostics as diag


class Diagnostics(unittest.TestCase):
    def test_acp_auto_reports_detected_launcher_without_pinning_it(self):
        settings = {"dsh": {"enabled": True, "entry": ""}}
        with tempfile.TemporaryDirectory() as tmp:
            cmd = Path(tmp) / "dsh.cmd"
            cmd.touch()
            with patch.object(diag.dsh, "desktop_path", return_value=str(cmd)):
                result = list(diag.adapters(settings, False))[-1]
                self.assertEqual(result.state, "正常")
                self.assertIn(str(cmd), result.local)
                self.assertNotIn(str(cmd), diag.report([result]))
            with patch.object(diag.dsh, "desktop_path", return_value=""):
                self.assertEqual(list(diag.adapters(settings, False))[-1].state, "异常")
        self.assertEqual(settings, {"dsh": {"enabled": True, "entry": ""}})

    def test_no_paths_credentials_or_arbitrary_messages_in_report(self):
        secret = "secret-private-data"
        data = {"protocol": 1, "host": {"running": True, "current": False,
                "executable": secret, "version": secret, "node": secret, "active": 1},
                "history": {"count": 2, "reason": secret, "interrupted": 1, "recoverable": 1},
                "bridge": {"version": secret, "protocol": 1},
                "plugin": {"mode": "link", "source": secret, "state": "foreign", "version": secret}}
        rows = [*diag.host_rows(data, "local"), *diag.bridge_rows(data, True)]
        self.assertTrue(any(secret in row.local for row in rows))
        text = diag.report(rows)
        self.assertNotIn(secret, text)
        self.assertIn("其他安装目录", text)
        self.assertIn("运行环境已变化", text)
        self.assertIn("可复核 1", text)
        self.assertIn("勿自动重发", text)

    def test_disabled_profile_and_protocol_are_separate(self):
        result = {"plugin": {"state": "disabled", "mode": "file"},
                  "protocol": 1, "bridge": {"protocol": 9}}
        plugin, bridge = diag.bridge_rows(result, True)
        self.assertIn("未启用", plugin.message)
        self.assertEqual(bridge.state, "异常")
        self.assertIn("协议", bridge.message)

    def test_read_only_probe_does_not_launch_assistants_or_create_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            cfg = directory / "package.json"
            entry = directory / "codebuddy"
            entry.touch()
            node = os.getenv("BATON_TEST_PRIMARY") or shutil.which("node.exe") or shutil.which("node")
            if not node or not node.lower().endswith("node.exe"):
                self.skipTest("Windows Node required")
            cfg.write_text(json.dumps({"baton": {"nodePath": node, "codebuddy": {
                "entry": str(entry), "enabled": True, "password": "private-value-must-not-leak",
                "defaultModel": "private-value"}, "dsh": {"enabled": True, "backend": "desktop"}}}), encoding="utf8")
            with patch.object(config, "CONFIG", cfg), patch.dict(os.environ, DSH_HOME=tmp, CODEX_HOME=tmp), \
                    patch.object(diag.codebuddy, "query_models", side_effect=AssertionError("model query")), \
                    patch.object(diag.codebuddy, "account_request", side_effect=AssertionError("account request")):
                text = diag.report(diag.diagnose())
            self.assertIn("未运行", text)
            self.assertIn("任务记录", text)
            self.assertNotIn("private-value", text)
            self.assertNotIn(str(directory), text)
            self.assertEqual(set(directory.iterdir()), {entry, cfg})

    def test_corrupt_journal_and_missing_node_are_actionable(self):
        rows = list(diag.host_rows({"host": {}, "history": {"error": "failed"}}, "node"))
        self.assertEqual(rows[-1].state, "异常")
        self.assertIn("保留", rows[-1].message)
        with patch.object(config, "saved_settings", return_value={}), patch.object(diag, "invoke", side_effect=OSError()), \
                patch.object(diag.runtime, "node", side_effect=ValueError("private-value")), \
                patch.object(diag.codex, "config_path", return_value=Path("does-not-exist")):
            text = diag.report(diag.diagnose())
        self.assertIn("找不到 node.exe", text)
        self.assertNotIn("private-value", text)
