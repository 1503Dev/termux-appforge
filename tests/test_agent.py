import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.agent import run_agent
from appforge.config import Config
from appforge.errors import AgentError
from appforge.ui import Console
from tests.fake_server import FakeDeepSeekServer, minimal_app_actions
from tests.support import cleanup, make_temp


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp("appforge-agent-")
        self.project = self.tmp / "app"
        self.project.mkdir()
        self.console = Console(color=False)
        self.cfg = Config(api_key="sk-test", max_steps=30, auto_apk=False, projects_dir=str(self.tmp))
        self.env = mock.patch.dict(
            os.environ,
            {
                "APPFORGE_STORAGE": str(self.tmp / "storage"),
                "APPFORGE_LOG_DIR": str(self.tmp / "logs"),
                "APPFORGE_MATERIAL_DIR": str(self.tmp / "material"),
                "APPFORGE_NO_MIGRATE": "1",
            },
            clear=False,
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        cleanup(self.tmp)

    def test_full_agent_loop(self):
        server = FakeDeepSeekServer(minimal_app_actions())
        with server:
            self.cfg.base_url = server.base_url
            result = run_agent(self.project, "做一个最小测试应用", self.cfg, console=self.console)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.files_written, 8)
        self.assertEqual(result.finish_attempts, 1)
        self.assertTrue((self.project / "index.html").exists())
        self.assertTrue((self.project / "app.js").exists())
        self.assertTrue(result.session_log.exists())
        self.assertTrue(str(result.session_log).startswith(str(self.tmp / "logs")))
        self.assertTrue((self.project / "BUILD_REPORT.md").exists())
        self.assertTrue(result.validation.ok)

    def test_material_is_sent_to_deepseek(self):
        material = self.tmp / "material"
        material.mkdir()
        (material / "brand.md").write_text("品牌色是深青色，应用叫微光。", encoding="utf-8")
        server = FakeDeepSeekServer(minimal_app_actions())
        with server:
            self.cfg.base_url = server.base_url
            result = run_agent(self.project, "做一个最小测试应用", self.cfg, console=self.console)
        self.assertTrue(result.ok, result.error)
        content = server.requests[0]["messages"][1]["content"]
        self.assertIn("品牌色是深青色", content)
        self.assertIn("material", content)

    def test_no_api_key(self):
        self.cfg.api_key = ""
        with self.assertRaises(AgentError):
            run_agent(self.project, "x", self.cfg, console=self.console)


if __name__ == "__main__":
    unittest.main()
