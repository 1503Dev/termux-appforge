"""Agent 可调用的工具：文件读写、搜索、受限命令、校验、完成。"""

import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ToolError
from .utils import (
    atomic_write_text,
    human_bytes,
    is_relative_to,
    read_text,
    truncate,
    which,
)
from .validator import format_for_tool, validate_project

MAX_FILE_BYTES = 300 * 1024
MAX_READ_BYTES = 160 * 1024
MAX_TOOL_OUTPUT = 14000
PROTECTED_PARTS = {".appforge", ".git", ".hg", ".svn"}

ALLOWED_COMMANDS = {
    "python", "python3",
    "node", "nodejs",
    "ls", "find", "grep", "cat", "head", "tail", "wc",
    "mkdir", "cp", "mv", "rm", "touch", "stat", "file", "du",
    "diff", "sort", "uniq", "tr", "cut",
    "basename", "dirname", "realpath", "pwd", "echo", "printf", "true", "false", "test",
}

DENIED_SUBSTRINGS = (
    "pip install", "pip3 install", "python -m pip", "python3 -m pip",
    "npm install", "npm i ", "npx ", "yarn add", "pnpm add",
    "git clone", "git push", "git remote", "git config --global",
    "curl ", "wget ", "ssh ", "scp ", "adb ",
)

SHELL_METACHARS = (";", "&&", "||", "|", ">", "<", "`", "$(", "\n", "\r")


@dataclass
class ToolContext:
    project: Path
    config: object
    target: str = "web"
    console: object = None
    allow_shell: bool = True
    finished: bool = False
    summary: str = ""
    notes: str = ""
    finish_attempts: int = 0
    log_event: object = None
    stats: dict = field(default_factory=dict)

    def __post_init__(self):
        self.project = Path(self.project).resolve()

    @property
    def forge_dir(self):
        return self.project / ".appforge"


# ---------------------------------------------------------------------------
# 工具 schema
# ---------------------------------------------------------------------------

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "列出项目目录。可递归。路径必须是项目内相对路径。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对路径，默认 ."},
                    "recursive": {"type": "boolean", "description": "是否递归，默认 false"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "读取项目内的文本文件，返回带行号的内容。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对路径"},
                    "start_line": {"type": "integer", "description": "起始行，从 1 开始", "default": 1},
                    "max_lines": {"type": "integer", "description": "最多读取行数，默认 400", "default": 400},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "创建或覆盖项目内的文本文件（自动建目录，覆盖前会备份）。内容必须是完整文件内容，不要用 Markdown 代码围栏包裹。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对路径，例如 index.html"},
                    "content": {"type": "string", "description": "完整 UTF-8 文本内容"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "append_file",
            "description": "向项目内文件追加文本（文件不存在则创建）。适合分段写大文件。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "在文件中把一段旧文本精确替换成新文本。旧文本必须唯一，除非 replace_all=true。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_text": {"type": "string"},
                    "new_text": {"type": "string"},
                    "replace_all": {"type": "boolean", "default": False},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_path",
            "description": "删除项目内的文件或目录（目录需 recursive=true）。请谨慎使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "recursive": {"type": "boolean", "default": False},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_text",
            "description": "在项目文本文件中搜索字符串，返回文件名、行号和内容。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "要搜索的文本"},
                    "include": {"type": "string", "description": "文件名 glob，例如 *.js", "default": "*"},
                    "case_sensitive": {"type": "boolean", "default": False},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "在项目目录运行一个开发命令（不经过 shell，禁止安装软件/联网命令）。例如 `node --check app.js`、`python3 -m json.tool app.json`、`ls -la`。",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "完整命令，例如 node --check app.js"},
                    "timeout": {"type": "integer", "description": "超时秒数，1-120", "default": 60},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_project",
            "description": "运行内置校验器，检查缺文件、坏引用、外链、WebView 兼容性等问题。返回 JSON。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_project_info",
            "description": "查看项目元数据、文件树和校验摘要。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "完成应用。只有在校验器没有错误时才会真正结束；如果仍有错误，会返回错误清单让你继续修复。",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "给用户的完成说明：做了什么、怎么用、关键功能。"},
                    "notes": {"type": "string", "description": "可选：已知限制或后续建议。"},
                },
                "required": ["summary"],
            },
        },
    },
]


# ---------------------------------------------------------------------------
# 路径与备份
# ---------------------------------------------------------------------------

def _path_error(message):
    raise ToolError(message)


def resolve_project_path(ctx, value, allow_root=False):
    if not isinstance(value, str) or not value.strip():
        _path_error("路径不能为空。")
    if "\x00" in value:
        _path_error("路径包含非法字符。")
    raw = Path(value)
    if raw.is_absolute():
        _path_error("只能使用项目内的相对路径，不能使用绝对路径：%s" % value)
    root = ctx.project
    target = (root / raw).resolve()
    if not is_relative_to(target, root):
        _path_error("路径超出项目目录：%s" % value)
    if target == root and not allow_root:
        _path_error("请指定项目内的具体文件或子目录。")
    rel_parts = target.relative_to(root).parts
    if any(part in PROTECTED_PARTS for part in rel_parts):
        _path_error("不能访问 AppForge 的受保护目录：%s" % value)
    return target


def _rel(ctx, path):
    try:
        return str(Path(path).resolve().relative_to(ctx.project))
    except ValueError:
        return str(path)


def _backup(ctx, path):
    path = Path(path)
    if not path.exists() or not path.is_file():
        return
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return
        backup_dir = ctx.forge_dir / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        name = _rel(ctx, path).replace("/", "__").replace("\\", "__")
        dest = backup_dir / ("%s-%s" % (stamp, name))
        shutil.copy2(str(path), str(dest))
        backups = sorted(backup_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in backups[30:]:
            try:
                old.unlink()
            except OSError:
                pass
    except OSError:
        pass


# ---------------------------------------------------------------------------
# 各工具实现
# ---------------------------------------------------------------------------

def tool_list_files(ctx, args):
    path = args.get("path", ".")
    recursive = bool(args.get("recursive", False))
    target = resolve_project_path(ctx, str(path), allow_root=True)
    if not target.exists():
        raise ToolError("路径不存在：%s" % path)
    lines = []
    if target.is_file():
        lines.append("%s (%s)" % (_rel(ctx, target), human_bytes(target.stat().st_size)))
    else:
        iterator = target.rglob("*") if recursive else target.iterdir()
        entries = []
        for item in iterator:
            try:
                rel_parts = item.relative_to(ctx.project).parts
            except ValueError:
                continue
            if any(part in PROTECTED_PARTS for part in rel_parts):
                continue
            if item.is_dir():
                continue
            try:
                size = item.stat().st_size
            except OSError:
                size = 0
            entries.append((str(item.relative_to(ctx.project)).replace("\\", "/"), size))
            if len(entries) >= 500:
                break
        for name, size in sorted(entries):
            lines.append("%s (%s)" % (name, human_bytes(size)))
        if len(entries) >= 500:
            lines.append("…（只显示前 500 个文件）")
    if not lines:
        lines.append("(空目录)")
    return "\n".join(lines)


def tool_read_file(ctx, args):
    path = args.get("path")
    target = resolve_project_path(ctx, str(path))
    if not target.exists():
        raise ToolError("文件不存在：%s。先用 list_files 查看目录。" % path)
    if target.is_dir():
        raise ToolError("%s 是目录，请用 list_files。" % path)
    data = target.read_bytes()
    if b"\x00" in data[:2048]:
        raise ToolError("%s 看起来是二进制文件，无法读取。" % path)
    text = data[:MAX_READ_BYTES].decode("utf-8", errors="replace")
    start = max(1, int(args.get("start_line", 1) or 1))
    max_lines = max(1, min(800, int(args.get("max_lines", 400) or 400)))
    all_lines = text.splitlines()
    selected = all_lines[start - 1:start - 1 + max_lines]
    width = len(str(start + len(selected)))
    out = []
    for offset, line in enumerate(selected, start=start):
        out.append(("%*d| %s" % (width, offset, line))[:2000])
    header = "文件：%s（共 %d 行%s）\n" % (
        _rel(ctx, target),
        len(all_lines),
        "，已截断" if len(data) > MAX_READ_BYTES else "",
    )
    if not selected:
        return header + "（该范围内没有内容）"
    return header + "\n".join(out)


def tool_write_file(ctx, args):
    path = args.get("path")
    content = args.get("content")
    if not isinstance(content, str):
        raise ToolError("content 必须是字符串。")
    target = resolve_project_path(ctx, str(path))
    if target.is_dir():
        raise ToolError("%s 是目录。" % path)
    encoded = content.encode("utf-8")
    if len(encoded) > MAX_FILE_BYTES:
        raise ToolError(
            "文件 %s 有 %s，超过单次写入上限 %s。请拆分成多个文件，或分多次 append_file。"
            % (path, human_bytes(len(encoded)), human_bytes(MAX_FILE_BYTES))
        )
    _backup(ctx, target)
    atomic_write_text(target, content)
    ctx.stats["files_written"] = ctx.stats.get("files_written", 0) + 1
    return "已写入 %s（%s，%d 行）。" % (_rel(ctx, target), human_bytes(len(encoded)), content.count("\n") + 1)


def tool_append_file(ctx, args):
    path = args.get("path")
    content = args.get("content")
    if not isinstance(content, str):
        raise ToolError("content 必须是字符串。")
    target = resolve_project_path(ctx, str(path))
    if target.is_dir():
        raise ToolError("%s 是目录。" % path)
    _backup(ctx, target)
    if target.exists():
        existing = read_text(target, max_bytes=MAX_FILE_BYTES)
        combined = existing + content
    else:
        combined = content
    if len(combined.encode("utf-8")) > MAX_FILE_BYTES:
        raise ToolError("追加后文件超过 %s，请拆分成多个文件。" % human_bytes(MAX_FILE_BYTES))
    atomic_write_text(target, combined)
    return "已追加到 %s（现在 %s）。" % (_rel(ctx, target), human_bytes(len(combined.encode("utf-8"))))


def tool_edit_file(ctx, args):
    path = args.get("path")
    old_text = args.get("old_text")
    new_text = args.get("new_text")
    replace_all = bool(args.get("replace_all", False))
    if not isinstance(old_text, str) or not isinstance(new_text, str):
        raise ToolError("old_text 和 new_text 必须是字符串。")
    if not old_text:
        raise ToolError("old_text 不能为空。")
    target = resolve_project_path(ctx, str(path))
    if not target.exists():
        raise ToolError("文件不存在：%s" % path)
    if target.is_dir():
        raise ToolError("%s 是目录。" % path)
    content = read_text(target, max_bytes=MAX_FILE_BYTES)
    count = content.count(old_text)
    if count == 0:
        raise ToolError("在 %s 中没有找到 old_text。请先 read_file 确认原文（注意空格和换行）。" % path)
    if count > 1 and not replace_all:
        raise ToolError("old_text 在 %s 中出现 %d 次，不唯一。请提供更长的上下文，或设置 replace_all=true。" % (path, count))
    _backup(ctx, target)
    updated = content.replace(old_text, new_text, 1 if not replace_all else -1)
    atomic_write_text(target, updated)
    return "已修改 %s（替换 %d 处）。" % (_rel(ctx, target), count if replace_all else 1)


def tool_delete_path(ctx, args):
    path = args.get("path")
    recursive = bool(args.get("recursive", False))
    target = resolve_project_path(ctx, str(path))
    if not target.exists():
        raise ToolError("路径不存在：%s" % path)
    if target.is_dir():
        if not recursive:
            raise ToolError("%s 是目录；如确认删除请设置 recursive=true。" % path)
        try:
            shutil.rmtree(str(target))
        except OSError as exc:
            raise ToolError("删除目录失败：%s" % exc)
    else:
        _backup(ctx, target)
        try:
            target.unlink()
        except OSError as exc:
            raise ToolError("删除文件失败：%s" % exc)
    return "已删除 %s。" % _rel(ctx, target)


def tool_search_text(ctx, args):
    query = args.get("query")
    include = args.get("include", "*") or "*"
    case_sensitive = bool(args.get("case_sensitive", False))
    if not isinstance(query, str) or not query:
        raise ToolError("query 不能为空。")
    needle = query if case_sensitive else query.lower()
    results = []
    scanned = 0
    for item in sorted(ctx.project.rglob("*")):
        if item.is_dir() or not item.is_file():
            continue
        rel_parts = item.relative_to(ctx.project).parts
        if any(part in PROTECTED_PARTS for part in rel_parts):
            continue
        if not fnmatch.fnmatch(item.name, include):
            continue
        if item.stat().st_size > 300 * 1024:
            continue
        scanned += 1
        try:
            text = item.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if b"\x00" in text[:100].encode("utf-8", errors="ignore"):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            haystack = line if case_sensitive else line.lower()
            if needle in haystack:
                results.append("%s:%d: %s" % (str(item.relative_to(ctx.project)).replace("\\", "/"), lineno, line.strip()[:240]))
                if len(results) >= 100:
                    break
        if len(results) >= 100:
            break
    if not results:
        return "没有找到 %r（扫描了 %d 个文件）。" % (query, scanned)
    header = "找到 %d 处（最多显示 100 处）：\n" % len(results)
    return header + "\n".join(results)


def _resolve_executable(ctx, name):
    if any(sep in name for sep in ("/", "\\")):
        candidate = Path(name)
        if not candidate.is_absolute():
            candidate = ctx.project / candidate
        candidate = candidate.resolve()
        if not is_relative_to(candidate, ctx.project):
            raise ToolError("不能执行项目外的程序：%s" % name)
        if candidate.suffix.lower() not in (".py", ".js"):
            raise ToolError("只能直接执行项目内的 .py 或 .js 脚本；其他请用 python3/node 命令。")
        if not candidate.exists():
            raise ToolError("脚本不存在：%s" % name)
        if candidate.suffix.lower() == ".py":
            return which("python3") or which("python") or "python3"
        return which("node") or which("nodejs") or "node"
    base = Path(name).name
    if base not in ALLOWED_COMMANDS:
        raise ToolError("命令 %s 不在允许列表中。允许：%s" % (base, ", ".join(sorted(ALLOWED_COMMANDS))))
    resolved = which(name)
    if not resolved:
        raise ToolError("找不到命令 %s；请先在 Termux 安装它（pkg install ...）。" % name)
    return resolved


def _check_args(ctx, args):
    """拒绝明显的 shell 注入和越界路径。不经过 shell，因此这些字符只会是普通参数。"""
    for arg in args:
        if any(ch in arg for ch in ("\n", "\r", "\x00")):
            raise ToolError("命令参数包含换行或空字符。")
        if arg in ("/", "~", "$HOME", "${HOME}"):
            raise ToolError("命令参数不能指向项目外：%s" % arg)
        if arg.startswith("--no-preserve-root"):
            raise ToolError("不允许使用 --no-preserve-root。")
        if arg in ("-delete", "-exec", "-execdir", "-ok", "-okdir"):
            raise ToolError("命令不允许使用会删除文件或执行子进程的选项：%s" % arg)
        if ".." in arg and ("/" in arg or "\\" in arg):
            candidate = (ctx.project / arg).resolve()
            if not is_relative_to(candidate, ctx.project):
                raise ToolError("命令参数越过项目目录：%s" % arg)


def _check_file_command(ctx, base, args):
    if base not in ("rm", "mv", "cp", "mkdir", "touch", "sed", "awk", "find", "grep", "ls", "cat", "head", "tail", "stat", "du", "file", "diff", "sort", "uniq"):
        return
    for arg in args:
        if not arg or arg.startswith("-"):
            continue
        if re.match(r"^\d+[a-zA-Z]?$", arg):
            continue
        candidate = Path(arg)
        if not candidate.is_absolute():
            candidate = ctx.project / candidate
        try:
            candidate = candidate.resolve()
        except OSError:
            continue
        if not is_relative_to(candidate, ctx.project):
            raise ToolError("文件命令参数越过项目目录：%s" % arg)
        if base == "rm" and candidate == ctx.project.resolve():
            raise ToolError("不允许删除项目根目录。")


def _capture_process(args, cwd, timeout, env, limit=200 * 1024):
    """运行子进程并限制捕获量，避免死循环输出把手机内存打爆。"""
    proc = subprocess.Popen(
        args,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        shell=False,
    )

    def drain(stream):
        data = bytearray()
        while True:
            chunk = stream.read(8192)
            if not chunk:
                break
            if len(data) < limit:
                data.extend(chunk[:limit - len(data)])
        return bytes(data).decode("utf-8", errors="replace")

    out_chunks = []
    err_chunks = []

    def read_out():
        out_chunks.append(drain(proc.stdout))

    def read_err():
        err_chunks.append(drain(proc.stderr))

    threads = [threading.Thread(target=read_out, daemon=True), threading.Thread(target=read_err, daemon=True)]
    for thread in threads:
        thread.start()
    timed_out = False
    try:
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        try:
            code = proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            code = 124
    for thread in threads:
        thread.join(timeout=2)
    for stream in (proc.stdout, proc.stderr):
        try:
            stream.close()
        except (AttributeError, OSError):
            pass
    return code, (out_chunks[0] if out_chunks else ""), (err_chunks[0] if err_chunks else ""), timed_out


def tool_run_command(ctx, args):
    if not ctx.allow_shell:
        raise ToolError("本次运行禁用了命令执行（--no-shell）。请只用文件工具。")
    command = args.get("command")
    if not isinstance(command, str) or not command.strip():
        raise ToolError("command 不能为空。")
    lowered = command.lower()
    for bad in DENIED_SUBSTRINGS:
        if bad in lowered:
            raise ToolError("命令包含被禁止的操作：%s。AppForge 不允许安装依赖或访问外部网络。" % bad.strip())
    try:
        parts = shlex.split(command, posix=True)
    except ValueError as exc:
        raise ToolError("命令无法解析：%s" % exc)
    if not parts:
        raise ToolError("命令为空。")
    base = Path(parts[0]).name
    if base in ("sh", "bash", "zsh", "fish", "dash", "su", "sudo", "doas"):
        raise ToolError("不允许启动 shell；请直接运行具体命令。")
    executable = _resolve_executable(ctx, parts[0])
    rest = parts[1:]
    # 允许直接执行项目内的脚本：把脚本路径补成解释器参数
    if Path(parts[0]).suffix.lower() in (".py", ".js") and (("/" in parts[0]) or ("\\" in parts[0])):
        script = (ctx.project / parts[0]).resolve()
        rest = [str(script)] + rest
    _check_args(ctx, rest)
    _check_file_command(ctx, base, rest)
    timeout = args.get("timeout", 60)
    try:
        timeout = max(1, min(120, int(timeout)))
    except (TypeError, ValueError):
        timeout = 60

    # 以项目为 cwd，使用受控环境变量
    env = os.environ.copy()
    env["APPFORGE_PROJECT"] = str(ctx.project)
    env["PYTHONIOENCODING"] = "utf-8"
    env["NO_COLOR"] = "1"
    env.pop("DEEPSEEK_API_KEY", None)
    started = time.time()
    try:
        code, stdout, stderr, timed_out = _capture_process(
            [executable] + rest, ctx.project, timeout, env
        )
    except FileNotFoundError:
        raise ToolError("找不到命令：%s" % parts[0])
    except OSError as exc:
        raise ToolError("无法执行命令：%s" % exc)
    elapsed = time.time() - started
    if timed_out:
        return "命令超时（%ss，已终止）。\nstdout:\n%s\nstderr:\n%s" % (
            timeout,
            truncate(stdout, 6000),
            truncate(stderr, 3000),
        )
    out = "退出码：%d（%.1fs）\n" % (code, elapsed)
    if stdout:
        out += "stdout:\n" + truncate(stdout, 7000) + "\n"
    if stderr:
        out += "stderr:\n" + truncate(stderr, 5000) + "\n"
    if not stdout and not stderr:
        out += "（无输出）"
    return out.strip()


def tool_validate_project(ctx, args):
    report = validate_project(ctx.project)
    return format_for_tool(report)


def tool_get_project_info(ctx, args):
    from .config import load_app_meta

    meta = load_app_meta(ctx.project, create=False)
    report = validate_project(ctx.project)
    files = []
    for item in sorted(ctx.project.rglob("*")):
        if item.is_dir():
            continue
        rel_parts = item.relative_to(ctx.project).parts
        if any(part in PROTECTED_PARTS for part in rel_parts):
            continue
        files.append(str(item.relative_to(ctx.project)).replace("\\", "/"))
        if len(files) >= 100:
            break
    data = {
        "project": str(ctx.project),
        "target": ctx.target,
        "meta": meta,
        "files": files,
        "validation": {
            "ok": report.ok,
            "errors": len(report.errors),
            "warnings": len(report.warnings),
            "summary": report.text(),
        },
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def tool_finish(ctx, args):
    summary = args.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ToolError("summary 不能为空。")
    notes = args.get("notes") or ""
    ctx.finish_attempts += 1
    report = validate_project(ctx.project)
    if not report.ok:
        payload = {
            "ok": False,
            "message": "校验未通过，不能结束。请修复下面的错误，然后再次调用 finish。",
            "errors": report.errors[:30],
            "warnings": report.warnings[:15],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
    ctx.finished = True
    ctx.summary = summary.strip()[:4000]
    ctx.notes = str(notes).strip()[:2000]
    data = {
        "ok": True,
        "message": "校验通过，应用完成。",
        "summary": ctx.summary,
        "notes": str(notes).strip(),
        "warnings": report.warnings[:20],
    }
    try:
        ctx.forge_dir.mkdir(parents=True, exist_ok=True)
        (ctx.forge_dir / "FINISH.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    except OSError:
        pass
    return json.dumps(data, ensure_ascii=False, indent=2)


TOOL_FUNCTIONS = {
    "list_files": tool_list_files,
    "read_file": tool_read_file,
    "write_file": tool_write_file,
    "append_file": tool_append_file,
    "edit_file": tool_edit_file,
    "delete_path": tool_delete_path,
    "search_text": tool_search_text,
    "run_command": tool_run_command,
    "validate_project": tool_validate_project,
    "get_project_info": tool_get_project_info,
    "finish": tool_finish,
}


def execute_tool(ctx, name, arguments):
    """执行工具，返回给模型的文本。异常会变成可读错误，让模型自我修复。"""
    handler = TOOL_FUNCTIONS.get(name)
    if handler is None:
        return "错误：未知工具 %s。可用工具：%s" % (name, ", ".join(sorted(TOOL_FUNCTIONS)))
    if arguments is None:
        arguments = {}
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError as exc:
            return "错误：工具参数不是有效 JSON（%s）。请重新调用，并确保 arguments 是 JSON 对象。原始参数：%s" % (
                exc,
                truncate(arguments, 500),
            )
    if not isinstance(arguments, dict):
        return "错误：工具参数必须是 JSON 对象。"
    try:
        result = handler(ctx, arguments)
        if ctx.log_event:
            try:
                ctx.log_event("tool", {"name": name, "arguments": arguments, "result": str(result)[:2000]})
            except Exception:
                pass
        return str(result)
    except ToolError as exc:
        message = "错误：%s" % exc
        if ctx.log_event:
            try:
                ctx.log_event("tool_error", {"name": name, "arguments": arguments, "error": str(exc)})
            except Exception:
                pass
        return message
    except Exception as exc:  # 工具内部 bug 不应中断整个 Agent
        message = "工具执行异常：%s: %s" % (type(exc).__name__, exc)
        if ctx.log_event:
            try:
                ctx.log_event("tool_exception", {"name": name, "error": message})
            except Exception:
                pass
        return message
