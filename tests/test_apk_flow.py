import shutil
import sys
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.apk import build_apk
from tests.support import cleanup, make_temp


DEMO = ROOT / "appforge" / "templates" / "demo"


class ApkFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp("appforge-apk-")
        self.project = self.tmp / "app"
        shutil.copytree(str(DEMO), str(self.project))

    def tearDown(self):
        cleanup(self.tmp)

    def test_build_apk_orchestration(self):
        calls = []

        def fake_step(args, cwd, label, log, timeout=300):
            calls.append((label, [str(a) for a in args]))
            cwd = Path(cwd)
            if label == "aapt2 compile":
                out = Path(args[args.index("-o") + 1])
                with zipfile.ZipFile(str(out), "w") as zf:
                    zf.writestr("values_strings.arsc.flat", b"x")
            elif label == "aapt2 link":
                out = Path(args[args.index("-o") + 1])
                with zipfile.ZipFile(str(out), "w") as zf:
                    zf.writestr("AndroidManifest.xml", b"manifest")
                gen = cwd / "gen" / "com" / "appforge" / "demo" / "ledger"
                gen.mkdir(parents=True, exist_ok=True)
                (gen / "R.java").write_text(
                    "package com.appforge.demo.ledger; public final class R {"
                    " public static final class layout { public static final int activity_main=1; }"
                    " public static final class id { public static final int webview=2; public static final int progress=3; } }\n",
                    encoding="utf-8",
                )
            elif label == "javac":
                (cwd / "classes").mkdir(parents=True, exist_ok=True)
                (cwd / "classes" / "MainActivity.class").write_bytes(b"fake")
            elif label == "dx":
                (cwd / "classes.dex").write_bytes(b"dex\n035\0fake")
            elif label == "zipalign":
                shutil.copy2(args[-2], args[-1])
            elif label == "apksigner sign":
                shutil.copy2(args[-1], args[args.index("--out") + 1])
            return "", ""

        fake_status = SimpleNamespace(missing=[], optional_missing=[], android_jar="x", keystore="x")
        with mock.patch("appforge.apk.toolchain_status", return_value=fake_status), \
             mock.patch("appforge.apk.ensure_android_jar", return_value=Path("/fake/android.jar")), \
             mock.patch("appforge.apk.ensure_keystore", return_value=Path("/fake/debug.keystore")), \
             mock.patch("appforge.apk._run_build_step", side_effect=fake_step), \
             mock.patch("appforge.apk.which", side_effect=lambda name: "/fake/" + name):
            result = build_apk(self.project)
        self.assertTrue(result.path.exists())
        self.assertTrue(result.path.name.endswith(".apk"))
        self.assertGreater(result.size, 0)
        self.assertEqual(len(result.sha256), 64)
        labels = [label for label, _ in calls]
        self.assertIn("aapt2 compile", labels)
        self.assertIn("aapt2 link", labels)
        self.assertIn("javac", labels)
        self.assertIn("dx", labels)
        self.assertIn("apksigner sign", labels)
        self.assertTrue((self.project / "dist" / "build-info.json").exists())

    def test_python_target_rejected(self):
        data = (self.project / "app.json").read_text(encoding="utf-8")
        (self.project / "app.json").write_text(data.replace('"target": "web"', '"target": "python"'), encoding="utf-8")
        with self.assertRaises(Exception):
            build_apk(self.project)


if __name__ == "__main__":
    unittest.main()
