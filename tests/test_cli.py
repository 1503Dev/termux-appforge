import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.cli import main
from tests.fake_server import FakeDeepSeekServer, minimal_app_actions
from tests.support import cleanup, make_temp


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp("appforge-cli-")
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.project = self.tmp / "myapp"
        self.env = {
            "APPFORGE_STORAGE": str(self.tmp / "storage"),
            "APPFORGE_CONFIG_DIR": str(self.home / "config"),
            "APPFORGE_PROJECTS_DIR": str(self.home / "apps"),
            "APPFORGE_NO_MIGRATE": "1",
            "DEEPSEEK_API_KEY": "sk-test",
            "DEEPSEEK_MODEL": "deepseek-flash",
        }
        self.patcher = mock.patch.dict(os.environ, self.env, clear=False)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        cleanup(self.tmp)

    def test_demo_validate_export(self):
        code = main(["demo", "--dir", str(self.project)])
        self.assertEqual(code, 0)
        self.assertTrue((self.project / "index.html").exists())
        self.assertEqual(main(["validate", str(self.project)]), 0)
        self.assertEqual(main(["export", str(self.project)]), 0)
        self.assertTrue(list((self.project / "dist").glob("*.zip")))

    def test_new_with_fake_api(self):
        server = FakeDeepSeekServer(minimal_app_actions())
        with server:
            os.environ["DEEPSEEK_BASE_URL"] = server.base_url
            code = main(["new", "做一个最小测试应用", "--dir", str(self.project), "--no-apk"])
        self.assertEqual(code, 0)
        self.assertTrue((self.project / "index.html").exists())
        self.assertTrue((self.project / "app.js").exists())
        self.assertTrue((self.project / "BUILD_REPORT.md").exists())

    def test_main_auto_migrates_1_0_data(self):
        legacy = self.tmp / "legacy"
        old_config_dir = legacy / ".config" / "appforge"
        old_config_dir.mkdir(parents=True)
        old_projects = legacy / "appforge" / "apps" / "oldapp"
        old_projects.mkdir(parents=True)
        (old_projects / "app.json").write_text('{"title":"Old"}\n', encoding="utf-8")
        (old_config_dir / "config.json").write_text(
            '{"api_key":"sk-old","projects_dir":"%s"}' % str(legacy / "appforge" / "apps").replace("\\", "/"),
            encoding="utf-8",
        )
        with mock.patch.dict(
            os.environ,
            {"APPFORGE_NO_MIGRATE": "0", "APPFORGE_LEGACY_HOME": str(legacy)},
            clear=False,
        ):
            self.assertEqual(main(["paths"]), 0)
        self.assertTrue((self.home / "config" / "config.json").exists())
        self.assertTrue((self.home / "apps" / "oldapp" / "app.json").exists())


if __name__ == "__main__":
    unittest.main()
