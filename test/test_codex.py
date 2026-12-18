import tempfile
import unittest
from pathlib import Path

import baton_codex as codex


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
