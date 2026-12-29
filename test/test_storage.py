import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from baton_settings import config as settings_config
from baton_settings.services import runtime, storage as store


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
        for mock in (patch.object(store, "default_root", return_value=self.home / ".agent-baton"),
                     patch.object(Path, "home", return_value=self.home),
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
        with patch.object(settings_config, "CONFIG", config):
            self.assertEqual(runtime.workspace(), custom / "cli-setup")
        self.assertFalse(self.root.exists())
        self.root = custom
        self.host(1, legacy=True)
        self.host(2)
        items = store.inventory(custom)
        self.assertEqual({i.path.name for i in items}, {"cli-setup", f"{2:024x}"})
        self.assertTrue(all(i.movable for i in items))

    def test_unified_inventory_and_recycle(self):
        self.host(1, "turn_ended")
        self.host(2, legacy=True)
        for name in ("credentials", "backups", "cli-setup", "trash"):
            (self.root / name).mkdir()
        (self.root / "credentials/web-one.txt").touch()
        (self.root / "credentials/web-two.txt").touch()
        (self.root / "web-test.txt").touch()
        items = store.inventory(self.root)
        self.assertEqual(len(items), 8)
        with patch.object(store, "recycle") as recycle:
            for item in items:
                store.clean(self.root, item)
                recycle.assert_called_with(item.path)
            self.assertEqual(recycle.call_count, 8)

    def test_revalidate(self):
        path = self.host(1, legacy=True)
        item, = store.inventory(self.root)
        with patch.object(store, "active_hosts", return_value={path.name}):
            with self.assertRaises(ValueError):
                store.clean(self.root, item)
        with patch.object(store, "active_hosts", return_value=None):
            self.assertFalse(store.inventory(self.root)[0].movable)
        (path / "extra").touch()
        with self.assertRaises(ValueError):
            store.clean(self.root, item)
        self.assertTrue((path / "key").exists())

    def test_links_are_not_followed(self):
        key = self.host(7) / "key"
        try:
            (self.home / "outside").hardlink_to(key)
        except PermissionError:
            self.skipTest("Current sandbox does not permit hard links")
        self.assertFalse(store.inventory(self.root)[0].movable)
