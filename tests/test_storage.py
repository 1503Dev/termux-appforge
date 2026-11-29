import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.storage import (
    config_path,
    ensure_storage_layout,
    keystore_path,
    migrate_legacy,
    projects_dir,
    storage_root,
)
from tests.support import cleanup, make_temp


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp("appforge-storage-")
        self.storage = self.tmp / "storage"
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = mock.patch.dict(
            os.environ,
            {
                "APPFORGE_STORAGE": str(self.storage),
                "APPFORGE_LEGACY_HOME": str(self.home),
            },
            clear=False,
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        cleanup(self.tmp)

    def _make_legacy(self):
        old_config_dir = self.home / ".config" / "appforge"
        old_config_dir.mkdir(parents=True)
        old_projects = self.home / "appforge" / "apps"
        old_app = old_projects / "oldapp"
        old_app.mkdir(parents=True)
        (old_app / "app.json").write_text('{"title":"Old","slug":"old","package":"com.appforge.old"}\n', encoding="utf-8")
        (old_app / "index.html").write_text("<html></html>\n", encoding="utf-8")
        (old_app / ".appforge").mkdir()
        (old_app / ".appforge" / "session.jsonl").write_text('{"type":"start"}\n', encoding="utf-8")
        (old_config_dir / "config.json").write_text(
            json.dumps({"api_key": "sk-old", "projects_dir": str(old_projects)}),
            encoding="utf-8",
        )
        (old_config_dir / "debug.keystore").write_bytes(b"fake-keystore")
        old_cache = self.home / ".cache" / "appforge" / "android"
        old_cache.mkdir(parents=True)
        (old_cache / "android.jar").write_bytes(b"fake-jar")

    def test_layout(self):
        ensure_storage_layout()
        self.assertTrue(storage_root().exists())
        self.assertTrue(projects_dir().exists())
        self.assertTrue(config_path().parent.exists())

    def test_migration_dry_run_and_apply(self):
        self._make_legacy()
        dry = migrate_legacy(dry_run=True)
        self.assertTrue(dry.copied_config)
        self.assertIn("oldapp", dry.copied_projects)
        self.assertFalse(self.storage.exists())

        report = migrate_legacy()
        self.assertTrue(report.copied_config)
        self.assertTrue(report.copied_keystore)
        self.assertTrue(report.copied_android_jar)
        self.assertIn("oldapp", report.copied_projects)
        self.assertTrue(config_path().exists())
        cfg = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertEqual(cfg["api_key"], "sk-old")
        self.assertEqual(cfg["projects_dir"], str(projects_dir()))
        self.assertTrue((projects_dir() / "oldapp" / "index.html").exists())
        self.assertTrue(keystore_path().exists())
        self.assertTrue(any((self.storage / "logs").glob("*.jsonl")))
        self.assertTrue((storage_root() / ".migrated-1.0.0.json").exists())
        # 旧数据不被删除
        self.assertTrue((self.home / "appforge" / "apps" / "oldapp").exists())

        again = migrate_legacy()
        self.assertFalse(again.did_something)
        self.assertTrue(again.warnings)


if __name__ == "__main__":
    unittest.main()
