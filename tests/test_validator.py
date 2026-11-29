import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.assets import ensure_pwa_icons
from appforge.validator import validate_project
from tests.support import cleanup, make_temp


DEMO = ROOT / "appforge" / "templates" / "demo"


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp("appforge-validator-")
        self.project = self.tmp / "app"
        shutil.copytree(str(DEMO), str(self.project))

    def tearDown(self):
        cleanup(self.tmp)

    def test_demo_valid(self):
        report = validate_project(self.project)
        self.assertTrue(report.ok, report.text())
        self.assertGreater(report.stats["files"], 5)

    def test_missing_ref(self):
        html = (self.project / "index.html").read_text(encoding="utf-8")
        (self.project / "index.html").write_text(html.replace("styles.css", "missing.css"), encoding="utf-8")
        report = validate_project(self.project)
        self.assertFalse(report.ok)
        self.assertTrue(any("missing.css" in e for e in report.errors))

    def test_external_script(self):
        html = (self.project / "index.html").read_text(encoding="utf-8")
        (self.project / "index.html").write_text(
            html.replace('<script src="app.js" defer></script>', '<script src="https://cdn.example.com/x.js"></script>'),
            encoding="utf-8",
        )
        report = validate_project(self.project)
        self.assertFalse(report.ok)

    def test_es_module_rejected(self):
        (self.project / "app.js").write_text("import x from 'x';\n" + (self.project / "app.js").read_text(encoding="utf-8"), encoding="utf-8")
        report = validate_project(self.project)
        self.assertFalse(report.ok)
        self.assertTrue(any("ES module" in e for e in report.errors))

    def test_bad_package(self):
        data = json.loads((self.project / "app.json").read_text(encoding="utf-8"))
        data["package"] = "not a package"
        (self.project / "app.json").write_text(json.dumps(data), encoding="utf-8")
        report = validate_project(self.project)
        self.assertFalse(report.ok)

    def test_generated_icons(self):
        made = ensure_pwa_icons(self.project)
        self.assertIn("icon-192.png", made)
        self.assertIn("icon-512.png", made)
        report = validate_project(self.project)
        self.assertTrue(report.ok, report.text())


if __name__ == "__main__":
    unittest.main()
