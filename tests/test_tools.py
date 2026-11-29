import shutil
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.errors import ToolError
from appforge.tools import (
    ToolContext,
    execute_tool,
    resolve_project_path,
    tool_delete_path,
    tool_edit_file,
    tool_finish,
    tool_read_file,
    tool_run_command,
    tool_search_text,
    tool_write_file,
)
from tests.support import cleanup, make_temp


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp("appforge-tools-")
        self.project = self.tmp / "project"
        self.project.mkdir()
        (self.project / "app.json").write_text(
            '{"title":"t","slug":"t","package":"com.appforge.t","target":"web"}\n', encoding="utf-8"
        )
        self.ctx = ToolContext(
            project=self.project,
            config=SimpleNamespace(),
            target="web",
            console=None,
            allow_shell=True,
        )

    def tearDown(self):
        cleanup(self.tmp)

    def test_write_read_edit(self):
        tool_write_file(self.ctx, {"path": "notes/a.txt", "content": "hello\nworld\n"})
        out = tool_read_file(self.ctx, {"path": "notes/a.txt"})
        self.assertIn("1| hello", out)
        print(tool_edit_file(self.ctx, {"path": "notes/a.txt", "old_text": "world", "new_text": "Termux"}))
        self.assertIn("Termux", (self.project / "notes/a.txt").read_text(encoding="utf-8"))
        self.assertEqual(len(list((self.project / ".appforge" / "backups").iterdir())), 1)

    def test_edit_not_unique(self):
        tool_write_file(self.ctx, {"path": "a.txt", "content": "x x"})
        with self.assertRaises(ToolError):
            tool_edit_file(self.ctx, {"path": "a.txt", "old_text": "x", "new_text": "y"})
        tool_edit_file(self.ctx, {"path": "a.txt", "old_text": "x", "new_text": "y", "replace_all": True})
        self.assertEqual((self.project / "a.txt").read_text(encoding="utf-8"), "y y")

    def test_path_traversal_blocked(self):
        with self.assertRaises(ToolError):
            resolve_project_path(self.ctx, "../outside.txt")
        with self.assertRaises(ToolError):
            resolve_project_path(self.ctx, "/etc/passwd")
        with self.assertRaises(ToolError):
            resolve_project_path(self.ctx, ".appforge/session.jsonl")

    def test_delete_and_search(self):
        tool_write_file(self.ctx, {"path": "a.txt", "content": "alpha\nbeta\n"})
        result = tool_search_text(self.ctx, {"query": "beta"})
        self.assertIn("a.txt:2", result)
        tool_delete_path(self.ctx, {"path": "a.txt"})
        self.assertFalse((self.project / "a.txt").exists())

    def test_run_command_simple(self):
        code = "print('hello')"
        result = tool_run_command(self.ctx, {"command": 'python -c "%s"' % code})
        self.assertIn("hello", result)

    def test_run_command_blocks_shell_and_rm_root(self):
        with self.assertRaises(ToolError):
            tool_run_command(self.ctx, {"command": "bash -lc 'echo hi'"})
        with self.assertRaises(ToolError):
            tool_run_command(self.ctx, {"command": "rm -rf ."})
        with self.assertRaises(ToolError):
            tool_run_command(self.ctx, {"command": "find . -delete"})

    def test_finish_blocks_on_validation_errors(self):
        # 没有任何页面文件，finish 应返回 ok=false
        output = execute_tool(self.ctx, "finish", {"summary": "done"})
        self.assertIn('"ok": false', output)
        self.assertFalse(self.ctx.finished)


if __name__ == "__main__":
    unittest.main()
