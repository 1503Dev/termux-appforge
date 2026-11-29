import json
import os
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.assets import make_icon_png
from appforge.errors import MaterialError
from appforge.material import (
    MAX_TEXT_FILE,
    build_user_content,
    load_materials,
    strip_images_from_content,
)
from tests.support import cleanup, make_temp


def _make_docx(path, text):
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>"
    ) % text
    with zipfile.ZipFile(str(path), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", document)
        zf.writestr("[Content_Types].xml", "<Types/>")


class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp("appforge-material-")
        self.material = self.tmp / "material"
        self.material.mkdir()
        self.env = mock.patch.dict(
            os.environ,
            {"APPFORGE_MATERIAL_DIR": str(self.material)},
            clear=False,
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        cleanup(self.tmp)

    def test_text_and_image(self):
        (self.material / "design.md").write_text("# 设计\n\n做一个记账应用。\n", encoding="utf-8")
        (self.material / "logo.png").write_bytes(make_icon_png(32, supersample=1))
        (self.material / "spec.bin").write_bytes(b"\x00\x01\x02")
        bundle = load_materials()
        self.assertEqual(bundle.text_files, 1)
        self.assertEqual(bundle.image_files, 1)
        self.assertIn("做一个记账应用", bundle.text)
        self.assertIn("logo.png", bundle.text)
        self.assertTrue(bundle.skipped)
        content = build_user_content("初始需求", bundle)
        self.assertIsInstance(content, list)
        self.assertEqual(content[0]["type"], "text")
        self.assertIn("初始需求", content[0]["text"])
        self.assertIn("data:image/png;base64,", content[1]["image_url"]["url"])
        self.assertIn("初始需求", strip_images_from_content(content))

    def test_docx_text(self):
        _make_docx(self.material / "需求说明.docx", "这是一个 DOCX 需求文档。")
        bundle = load_materials()
        self.assertEqual(bundle.document_files, 1)
        self.assertIn("DOCX 需求文档", bundle.text)
        self.assertIn("--- 文档: 需求说明.docx", bundle.text)
        self.assertEqual(bundle.skipped, [])

    def test_doc_that_is_actually_docx(self):
        _make_docx(self.material / "改了扩展名.doc", "这是实际为 DOCX 的 .doc。")
        bundle = load_materials()
        self.assertEqual(bundle.document_files, 1)
        self.assertIn("实际为 DOCX", bundle.text)
        self.assertTrue(any("实际是 DOCX" in w for w in bundle.warnings))

    def test_legacy_doc_fallback(self):
        payload = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "旧版 DOC 文档内容测试".encode("utf-16-le")
        (self.material / "旧版.doc").write_bytes(payload)
        with mock.patch("appforge.material._extract_doc_via_tool", return_value=(None, None)):
            bundle = load_materials()
        self.assertEqual(bundle.document_files, 1)
        self.assertIn("旧版 DOC 文档内容测试", bundle.text)
        self.assertTrue(any("启发式" in w for w in bundle.warnings))

    def test_empty(self):
        bundle = load_materials()
        self.assertEqual(bundle.count, 0)
        self.assertEqual(build_user_content("hi", bundle), "hi")

    def test_oversized_text_rejected(self):
        (self.material / "huge.md").write_text("x" * (MAX_TEXT_FILE + 10), encoding="utf-8")
        with self.assertRaises(MaterialError):
            load_materials()


if __name__ == "__main__":
    unittest.main()
