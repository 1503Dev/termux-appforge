import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.assets import make_icon_png, write_android_icons
from appforge.apk import _write_wrapper
from tests.support import cleanup, make_temp


class AssetTests(unittest.TestCase):
    def test_png_header_and_size(self):
        data = make_icon_png(48, "#0F766E", supersample=1)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (48, 48))

    def test_android_icons(self):
        tmp = make_temp("appforge-icons-")
        try:
            made = write_android_icons(tmp, "#0F766E")
            self.assertEqual(len(made), 10)
            for rel in made:
                self.assertTrue((tmp / rel).exists())
        finally:
            cleanup(tmp)


class WrapperTests(unittest.TestCase):
    def test_wrapper_files(self):
        tmp = make_temp("appforge-wrapper-")
        try:
            build = tmp
            meta = {
                "title": "测试 & 应用",
                "package": "com.appforge.example",
                "theme_color": "#0F766E",
                "background_color": "#F8FAFC",
                "version": "1.2.3",
                "entry": "index.html",
            }
            package, version = _write_wrapper(build, meta)
            self.assertEqual(package, "com.appforge.example")
            self.assertEqual(version, "1.2.3")
            self.assertTrue((build / "AndroidManifest.xml").exists())
            self.assertTrue((build / "src/com/appforge/example/MainActivity.java").exists())
            manifest = (build / "AndroidManifest.xml").read_text(encoding="utf-8")
            self.assertIn('android:minSdkVersion="26"', manifest)
            self.assertIn('android:targetSdkVersion="33"', manifest)
            self.assertIn('android:exported="true"', manifest)
            java = (build / "src/com/appforge/example/MainActivity.java").read_text(encoding="utf-8")
            self.assertIn("file:///android_asset/www/index.html", java)
            self.assertIn("setJavaScriptEnabled(true)", java)
        finally:
            cleanup(tmp)


if __name__ == "__main__":
    unittest.main()
