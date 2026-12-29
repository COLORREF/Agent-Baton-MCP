import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from baton_settings.services import codex


class Registration(unittest.TestCase):
    fields = codex.registration("D:\\路径\\node.exe", "D:\\test\\src\\server.mjs")

    def test_update(self):
        for name in ("agent_baton", "agent-baton"):
            raw = (f"# keep\r\n[mcp_servers.{name}]\r\ncommand = 'old'\r\nargs = ['old']\r\n"
                   "enabled = false\r\ncwd = 'other'\r\n[other]\r\nvalue = 1\r\n").encode()
            result = codex.patch(raw, self.fields)
            doc, actual, item = codex.inspect(result)
            self.assertEqual(actual, name)
            self.assertEqual(item, {**self.fields, "enabled": False, "cwd": "other"})
            self.assertEqual(doc["other"]["value"], 1)
            self.assertIn(b"# keep", result)

    def test_conflict_and_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "config.toml"
            payload = codex.patch(b"", self.fields)
            codex.install(file, None, payload)
            with self.assertRaises(ValueError):
                codex.install(file, b"stale", payload)
            codex.install(file, payload, codex.patch(payload, self.fields))
            self.assertEqual(file.with_name("config.toml.agent-baton.bak").read_bytes(), payload)

    def test_ambiguous(self):
        with self.assertRaises(ValueError):
            codex.patch(b"[mcp_servers.agent_baton]\n[mcp_servers.agent-baton]", self.fields)

    def test_skill_is_independent_of_registration(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(Path, "home", return_value=Path(directory)):
            path = codex.skill_path()
            self.assertEqual(path.relative_to(directory).as_posix(), ".agents/skills/agent-baton/SKILL.md")
            codex.install(path, None, b"previous")
            content = (Path(__file__).resolve().parents[1] / "SKILL.md").read_bytes()
            codex.install(path, b"previous", content)
            self.assertEqual(path.read_bytes(), content)
            self.assertEqual(path.with_name("SKILL.md.agent-baton.bak").read_bytes(), b"previous")
            self.assertFalse(list(Path(directory).rglob("config.toml*")))
