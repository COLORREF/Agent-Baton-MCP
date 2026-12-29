"""Configuration and integration rules can be tested without a Tk display."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from baton_settings import config
from baton_settings.services import codebuddy, dsh, storage


class Configuration(unittest.TestCase):
    def test_services_import_without_tk_and_resolve_install_root(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(config.ROOT, root)
        self.assertEqual(storage.default_root(), root / ".agent-baton")
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-I", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
from baton_settings import config
from baton_settings.services import runtime, storage, codebuddy, dsh, codex
assert str(config.ROOT) == sys.argv[1]
assert config.resolve("src/server.mjs").is_file()
assert "tkinter" not in sys.modules
""", str(root)], cwd=tmp, check=True)

    def test_create_save_and_refuse_external_edits(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(config, "CONFIG", Path(tmp) / "package.json"):
            raw, doc = config.load_document()
            self.assertEqual(raw, config.TEMPLATE.read_bytes())
            doc["baton"]["extra"] = "用户扩展"
            saved = config.save_document(config.CONFIG, raw, doc)
            self.assertEqual(config.saved_settings(), doc["baton"])
            other = json.dumps({"baton": {"external": True}}).encode()
            config.CONFIG.write_bytes(other)
            with self.assertRaisesRegex(ValueError, "其他程序"):
                config.save_document(config.CONFIG, saved, doc)
            self.assertEqual(config.CONFIG.read_bytes(), other)
            self.assertEqual(list(Path(tmp).iterdir()), [config.CONFIG])

    def test_wait_modes_and_legacy_progress(self):
        fields = dict(minutes="59", progressMinutes="7", autoRenew=True, duringApproval=True)
        for mode, interval in (("silent", 0), ("periodic", 7), ("supervised", 7), ("background", 0)):
            settings = {"waiting": {"extra": 1}}
            config.apply_waiting(settings, mode, fields)
            self.assertEqual(config.wait_mode(settings["waiting"]), mode)
            self.assertEqual(settings["waiting"]["progressMinutes"], interval)
            self.assertEqual(settings["waiting"]["extra"], 1)
        config.apply_waiting(settings, "periodic", fields)
        settings["waiting"]["background"] = True
        config.apply_waiting(settings, "background", dict(fields, progressMinutes="0"))
        self.assertEqual(settings["waiting"]["progressMinutes"], 7)
        for key in ("minutes", "progressMinutes"):
            for invalid in ("", "0", "-1", "60"):
                with self.assertRaises(ValueError):
                    config.apply_waiting({}, "periodic", {**fields, key: invalid})

    def test_codebuddy_credential_sources_and_context(self):
        original = {"passwordEnv": "TEST_NAME", "passwordFile": "fallback.txt"}
        fields = codebuddy.password_fields(original, "passwordEnv", "TEST_NAME")
        self.assertEqual(fields["passwordFile"], "fallback.txt")
        self.assertFalse(any(codebuddy.password_fields(original, "random", "").values()))
        with self.assertRaises(ValueError):
            codebuddy.password_fields(original, "passwordEnv", "invalid-name")
        with self.assertRaises(ValueError):
            codebuddy.password_fields(original, "password", "short")
        self.assertEqual(codebuddy.context_window(" 1M "), "1m")
        with self.assertRaises(ValueError):
            codebuddy.context_window("1MB")

    def test_dsh_automatic_launcher_preserves_desktop_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = Path(tmp) / "dsh.cmd"
            cmd.touch()
            data = {"dsh": {"desktop": {"connectTimeoutMs": 25000}}}
            with patch.object(dsh, "desktop_path", return_value=str(cmd)):
                dsh.apply_settings(data, enabled=True, mode=dsh.Launcher.AUTO, node_path="",
                                   acp=dsh.Preferences(model="acp-model"), auto_launch=False,
                                   desktop=dsh.Preferences(model="desktop-model"), dialogs=True)
            self.assertEqual(data["dsh"]["entry"], "")
            self.assertEqual(data["dsh"]["defaultModel"], "acp-model")
            self.assertEqual(data["dsh"]["desktop"]["defaultModel"], "desktop-model")
            self.assertEqual(data["dsh"]["desktop"]["connectTimeoutMs"], 25000)
            with self.assertRaises(ValueError):
                dsh.launch_options(dsh.Launcher.DESKTOP, str(cmd), "", True, True)
