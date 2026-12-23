import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import baton_storage as store
import baton_cli


class HostDiscovery(unittest.TestCase):
    def test_namespaced_pipes(self):
        with patch.object(store.os, "name", "nt"), patch.object(store.os, "listdir", return_value=[
            r"Sessions\1\AppContainerNamedObjects\abc\agent-baton-123", "AGENT-BATON-456", "other"
        ]):
            self.assertEqual(store.active_hosts(), {"123", "456"})


class Storage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        for mock in (patch.object(Path, "home", return_value=self.home),
                     patch.object(store, "active_hosts", return_value=set())):
            mock.start()
            self.addCleanup(mock.stop)
        self.root = store.default_root()

    def host(self, number, state=None, legacy=False):
        path = (self.root if legacy else self.root / "hosts") / f"{number:024x}"
        path.mkdir(parents=True)
        (path / "key").write_bytes(b"k" * 32)
        if state:
            run = {"run_id": str(number), "state": state, "cwd": str(self.home / "Demo")}
            (path / "runs.json").write_text(json.dumps([run]), "utf-8")
        return path

    def test_custom_folder(self):
        self.assertEqual(store.inventory(self.root), [])
        self.assertFalse(self.root.exists())
        for path in ["relative", str(self.home.anchor), str(self.home / ".." / "bad")]:
            with self.assertRaises(ValueError):
                store.data_root(path)
        config = self.home / "package.json"
        custom = self.home / "自定义"
        config.write_text(json.dumps({"baton": {"dataDir": str(custom)}}))
        with patch.object(baton_cli, "CONFIG", config):
            self.assertEqual(baton_cli.workspace(), custom / "cli-setup")
        self.assertFalse(self.root.exists())
        self.root = custom
        self.host(1, legacy=True)
        self.host(2)
        self.assertEqual(sum(i.movable for i in store.inventory(custom)), 1)

    def test_restore_and_purge(self):
        for legacy in (True, False):
            path = self.host(2, "turn_ended", legacy)
            original = (path / "runs.json").read_bytes()
            item, = store.inventory(self.root)
            self.assertIn("Demo", item.title)
            self.assertEqual(item.count, 1)
            with self.assertRaises(ValueError):
                store.change(self.root, item, "purge")
            store.change(self.root, item, "archive")
            self.assertFalse(path.exists())
            archived, = store.inventory(self.root)
            self.assertTrue(archived.archived)
            store.change(self.root, archived, "restore")
            self.assertEqual((path / "runs.json").read_bytes(), original)
            store.change(self.root, item, "archive")
            store.change(self.root, archived, "purge")
            self.assertEqual(store.inventory(self.root), [])

    def test_protected_and_conflicts(self):
        path = self.host(1, legacy=True)
        item, = store.inventory(self.root)
        self.assertTrue(item.movable)
        with patch.object(store, "active_hosts", return_value={path.name}):
            with self.assertRaises(ValueError):
                store.change(self.root, item, "archive")
        with patch.object(store, "active_hosts", return_value=None):
            self.assertFalse(store.inventory(self.root)[0].movable)
        store.change(self.root, item, "archive")
        archived, = store.inventory(self.root)
        new = self.host(1)
        with self.assertRaises(ValueError):
            store.change(self.root, archived, "restore")
        (new / "key").write_bytes(b"invalid")
        self.host(2, "running")
        self.host(3, "needs_input")
        (self.host(4) / "runs.json").write_bytes(b"broken")
        (self.host(5) / "extra").write_bytes(b"unknown")
        (self.root / "web-private.txt").write_bytes(b"private")
        (self.root / "backups").mkdir()
        (self.root / "pending-test").touch()
        (archived.path / "extra").touch()
        self.assertFalse(any(i.movable for i in store.inventory(self.root)))
        with self.assertRaises(ValueError):
            store.change(self.root, archived, "purge")
        self.assertTrue((archived.path / "key").exists())

    def test_links_are_not_followed(self):
        key = self.host(7) / "key"
        try:
            (self.home / "outside").hardlink_to(key)
        except PermissionError:
            self.skipTest("Current sandbox does not permit hard links")
        self.assertFalse(store.inventory(self.root)[0].movable)
