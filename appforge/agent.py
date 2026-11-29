"""DeepSeek Agent 主循环。"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .api import DeepSeekClient
from .config import load_app_meta, save_app_meta
from .errors import AgentError, ApiError
from .material import build_user_content, load_materials, strip_images_from_content
from .prompts import (
    continuation_message,
    initial_message,
    repair_message,
    system_prompt,
    truncation_message,
)
from .storage import AUTHOR, log_dir
from .tools import TOOL_SCHEMAS, ToolContext, execute_tool
from .ui import Console, Spinner
from .utils import atomic_write_text, ensure_dir, human_duration, now_iso, slugify, truncate
from .validator import validate_project


@dataclass
class AgentResult:
    ok: bool
    project: Path
    summary: str = ""
    notes: str = ""
    steps: int = 0
    usage: dict = field(default_factory=dict)
    validation: object = None
    error: str = ""
    session_log: Path = None
    files_written: int = 0
    finish_attempts: int = 0
    elapsed: float = 0.0
    model: str = ""
    material_summary: str = ""

    @property
    def total_tokens(self):
        return int(self.usage.get("total_tokens", 0) or 0)


class SessionLogger:
    def __init__(self, project):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        unique = time.time_ns() % 1000000
        name = "session-%s-%s-%06d.jsonl" % (slugify(Path(project).name, "project"), stamp, unique)
        self.path = log_dir() / name
        try:
            ensure_dir(self.path.parent)
            self.path.touch(exist_ok=True)
            self.path.chmod(0o600)
        except OSError as exc:
            raise AgentError("无法写入会话日志目录：%s（%s）" % (self.path.parent, exc))

    def event(self, kind, data=None):
        payload = {"ts": now_iso(), "type": kind, "data": self._clean(data)}
        try:
            with self.path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except OSError:
            pass

    @staticmethod
    def _clean(value, depth=0):
        if depth > 4:
            return "…"
        if isinstance(value, str):
            if len(value) > 4000:
                return value[:4000] + "…（%d 字符）" % len(value)
            return value
        if isinstance(value, dict):
            out = {}
            for key, item in value.items():
                if key in ("content", "arguments") and isinstance(item, str) and len(item) > 1200:
                    out[key] = "<%d 字符已省略>" % len(item)
                else:
                    out[key] = SessionLogger._clean(item, depth + 1)
            return out
        if isinstance(value, (list, tuple)):
            return [SessionLogger._clean(item, depth + 1) for item in value[:60]]
        return value


def _add_usage(total, usage):
    for key in (
        "prompt_tokens", "completion_tokens", "total_tokens",
        "prompt_cache_hit_tokens", "prompt_cache_miss_tokens",
    ):
        try:
            total[key] = int(total.get(key, 0)) + int(usage.get(key, 0) or 0)
        except (TypeError, ValueError):
            pass
    if not total.get("total_tokens"):
        total["total_tokens"] = int(total.get("prompt_tokens", 0)) + int(total.get("completion_tokens", 0))
    return total


def _assistant_message(result):
    message = {"role": "assistant", "content": result.content or ""}
    if result.tool_calls:
        message["tool_calls"] = result.tool_calls
    reasoning = result.message.get("reasoning_content")
    if reasoning:
        message["reasoning_content"] = reasoning
    return message


def _tool_label(name, arguments):
    if not isinstance(arguments, dict):
        return name
    if name in ("write_file", "append_file", "read_file", "edit_file", "delete_path"):
        return "%s · %s" % (name, arguments.get("path", "?"))
    if name == "run_command":
        return "run_command · %s" % truncate(str(arguments.get("command", "")), 80, "…")
    if name == "search_text":
        return "search_text · %r" % truncate(str(arguments.get("query", "")), 40, "…")
    if name == "finish":
        return "finish · 提交完成"
    if name == "validate_project":
        return "validate_project · 运行校验"
    if name == "get_project_info":
        return "get_project_info · 查看项目"
    return name


def _print_tool_result(console, name, output):
    text = str(output or "")
    if text.startswith("错误"):
        console.error(truncate(text.splitlines()[0], 260, "…"))
        return
    if name == "validate_project" or name == "finish":
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                if data.get("ok") is False:
                    errs = data.get("errors") or []
                    console.warn("校验未通过：%d 个错误" % len(errs))
                    for item in errs[:3]:
                        console.detail("✗ " + truncate(str(item), 200, "…"), indent=4)
                    return
                if data.get("ok") is True:
                    console.ok("校验通过")
                    for item in (data.get("warnings") or [])[:2]:
                        console.detail("! " + truncate(str(item), 180, "…"), indent=4)
                    return
        except ValueError:
            pass
    if name == "write_file":
        console.ok(truncate(text, 220, "…"))
    elif name in ("append_file", "edit_file", "delete_path"):
        console.ok(truncate(text, 220, "…"))
    elif name == "run_command":
        first = text.splitlines()[0] if text else "命令结束"
        console.detail(first, indent=4)
    elif name == "read_file":
        console.detail("已读取（内容发送给模型，不在终端刷屏）", indent=4)
    elif name == "list_files":
        console.detail("已列出目录", indent=4)
    elif name == "search_text":
        console.detail(truncate(text.splitlines()[0], 180, "…"), indent=4)
    elif name == "get_project_info":
        console.detail("已获取项目信息", indent=4)
    else:
        console.detail(truncate(text, 200, "…"), indent=4)


def _compact_messages(messages, logger, console):
    """在保留 tool_call / tool 配对的前提下压缩较早输出。"""
    try:
        size = sum(len(json.dumps(m, ensure_ascii=False)) for m in messages)
    except (TypeError, ValueError):
        size = 0
    if size < 320000 or len(messages) < 20:
        return messages

    keep_last = 24
    head = messages[:2]
    middle = messages[2:-keep_last]
    tail = messages[-keep_last:]
    compacted = []
    compressed_tools = 0
    for message in middle:
        role = message.get("role")
        if role == "tool":
            compacted.append({"role": "tool", "tool_call_id": message.get("tool_call_id", ""), "content": "[较早的工具输出已压缩]"})
            compressed_tools += 1
        elif role == "assistant":
            item = {"role": "assistant", "content": "[较早的说明已省略]"}
            if message.get("tool_calls"):
                item["content"] = ""
                item["tool_calls"] = message["tool_calls"]
            compacted.append(item)
        else:
            item = dict(message)
            content = item.get("content", "")
            if isinstance(content, list):
                content = strip_images_from_content(content)
            item["content"] = truncate(str(content), 1200, "…")
            compacted.append(item)
    note = {
        "role": "user",
        "content": "【上下文压缩】较早的 %d 条工具输出已省略，以节省上下文。当前项目文件才是唯一事实来源；"
        "如需确认内容，请重新 read_file。不要重复已经完成的工作。" % compressed_tools,
    }
    if logger:
        logger.event("compaction", {"before_chars": size, "after_messages": len(head) + 1 + len(compacted) + len(tail)})
    if console:
        console.detail("上下文较大，已压缩较早的工具输出", indent=2)
    return head + [note] + compacted + tail


def _write_build_report(result, cfg, project, meta):
    report_path = Path(project) / "BUILD_REPORT.md"
    usage = result.usage or {}
    lines = [
        "# 构建报告 · %s" % meta.get("title", project.name),
        "",
        "- 生成时间：%s" % now_iso(),
        "- 生成器：AppForge %s" % __version__,
        "- 开发组：%s" % AUTHOR,
        "- 模型：%s" % (result.model or cfg.model),
        "- 项目类型：%s" % meta.get("target", "web"),
        "- material：%s" % (result.material_summary or "无"),
        "- 会话日志：%s" % (result.session_log or ""),
        "- Agent 步数：%d" % result.steps,
        "- 耗时：%s" % human_duration(result.elapsed),
        "- Token：输入 %s / 输出 %s / 合计 %s" % (
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
            usage.get("total_tokens", 0),
        ),
        "- 写入文件次数：%d" % result.files_written,
        "",
        "## 完成说明",
        "",
        result.summary or "（Agent 未提供说明）",
    ]
    if result.notes:
        lines += ["", "## 备注", "", result.notes]
    if result.validation is not None:
        lines += [
            "",
            "## 自动校验",
            "",
            "- 结果：%s" % ("通过" if result.validation.ok else "未通过"),
            "- 错误：%d" % len(result.validation.errors),
            "- 警告：%d" % len(result.validation.warnings),
        ]
        for item in result.validation.errors[:20]:
            lines.append("- [错误] %s" % item)
        for item in result.validation.warnings[:20]:
            lines.append("- [警告] %s" % item)
    lines += [
        "",
        "## 运行",
        "",
        "- 预览 Web：`appforge serve %s`" % project,
        "- 打包 APK：`appforge apk %s`" % project,
        "- 安装到手机：`appforge install %s`" % project,
        "",
        "> 本文件由 AppForge %s（%s）自动生成；APK 使用调试签名，适合自用/侧载，不适合直接上架应用商店。"
        % (__version__, AUTHOR),
        "",
    ]
    try:
        atomic_write_text(report_path, "\n".join(lines))
    except OSError:
        pass
    return report_path


def run_agent(
    project,
    idea,
    cfg,
    target=None,
    console=None,
    max_steps=None,
    existing=False,
    logger=None,
):
    project = Path(project).resolve()
    console = console or Console()
    ensure_dir(project)
    meta = load_app_meta(project, create=True)
    if target:
        meta["target"] = target
        if target == "python" and meta.get("entry") in ("", "index.html"):
            meta["entry"] = "main.py"
        if target == "web" and meta.get("entry") == "main.py":
            meta["entry"] = "index.html"
    target = meta.get("target", "web")
    save_app_meta(project, meta)

    if not cfg.api_key:
        raise AgentError("尚未配置 DeepSeek API Key。运行 `appforge setup`，或设置环境变量 DEEPSEEK_API_KEY。")

    max_steps = int(max_steps or cfg.max_steps)
    logger = logger or SessionLogger(project)
    bundle = load_materials()
    if console and (bundle.count or console.verbose):
        console.detail(bundle.summary(), indent=2)
        for warning in bundle.warnings:
            console.warn(warning)
    logger.event(
        "start",
        {
            "idea": idea,
            "project": str(project),
            "target": target,
            "model": cfg.model,
            "max_steps": max_steps,
            "thinking": cfg.thinking,
            "existing": existing,
            "material": bundle.to_dict(),
        },
    )

    started = time.time()
    usage = {}
    ctx = ToolContext(
        project=project,
        config=cfg,
        target=target,
        console=console,
        allow_shell=cfg.allow_shell,
        log_event=logger.event,
    )
    initial_text = initial_message(idea, project, target, meta, existing=existing)
    user_content = build_user_content(initial_text, bundle)
    messages = [
        {"role": "system", "content": system_prompt(target, project, meta, cfg.allow_shell)},
        {"role": "user", "content": user_content},
    ]
    logger.event(
        "message",
        {
            "role": "user",
            "content": strip_images_from_content(user_content),
            "material_files": list(bundle.files),
            "material_images": [item.get("name") for item in bundle.images],
        },
    )
    images_enabled = bool(bundle.images)

    def on_event(level, message):
        if level == "warn":
            console.warn(message)
        elif level == "error":
            console.error(message)
        elif console.verbose:
            console.detail(message, indent=2)

    client = DeepSeekClient(
        api_key=cfg.api_key,
        base_url=cfg.base_url,
        model=cfg.model,
        thinking=cfg.thinking,
        max_tokens=cfg.max_tokens,
        timeout=cfg.timeout,
        on_event=on_event,
    )

    nudges = 0
    last_content = ""
    model_name = cfg.model
    try:
        for step in range(1, max_steps + 1):
            if ctx.finished:
                break
            messages = _compact_messages(messages, logger, console)
            with Spinner(console, "DeepSeek 思考中（第 %d/%d 步）" % (step, max_steps)):
                try:
                    result = client.chat(messages, tools=TOOL_SCHEMAS, tool_choice="auto")
                except ApiError as exc:
                    if images_enabled and exc.status == 400:
                        images_enabled = False
                        console.warn("当前模型不接受 material 图片，已改为只发送文本资料。")
                        messages[1]["content"] = strip_images_from_content(messages[1].get("content", ""))
                        logger.event("material_images_skipped", {"error": str(exc)})
                        result = client.chat(messages, tools=TOOL_SCHEMAS, tool_choice="auto")
                    else:
                        raise
            model_name = result.model or model_name
            _add_usage(usage, result.usage)
            logger.event(
                "api",
                {
                    "step": step,
                    "finish_reason": result.finish_reason,
                    "usage": result.usage,
                    "tool_calls": [c.get("function", {}).get("name") for c in result.tool_calls],
                    "content": result.content,
                },
            )

            if result.truncated:
                console.warn("模型输出达到长度上限，已要求拆分文件")
                if result.content:
                    messages.append({"role": "assistant", "content": result.content})
                messages.append({"role": "user", "content": truncation_message()})
                logger.event("truncated", {"step": step})
                continue

            if not result.tool_calls:
                last_content = result.content
                messages.append({"role": "assistant", "content": result.content or ""})
                nudges += 1
                if nudges >= 2:
                    report = validate_project(project)
                    if report.ok:
                        console.warn("Agent 未显式 finish，但校验通过；自动收尾。")
                        ctx.finished = True
                        ctx.summary = result.content or "应用已完成。"
                        break
                    messages.append({"role": "user", "content": repair_message(report)})
                    nudges = 0
                else:
                    messages.append({"role": "user", "content": continuation_message()})
                continue

            nudges = 0
            if result.content.strip():
                console.detail("模型：" + truncate(result.content.strip().replace("\n", " "), 180, "…"), indent=2)
            messages.append(_assistant_message(result))

            for call in result.tool_calls:
                name = call.get("function", {}).get("name", "")
                raw_args = call.get("function", {}).get("arguments", "{}")
                try:
                    arguments = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except ValueError:
                    arguments = raw_args
                console.print(
                    "\n%s %s"
                    % (
                        console.magenta("▸"),
                        console.bold("[%d/%d]" % (step, max_steps)),
                    ),
                    end=" ",
                )
                console.print(_tool_label(name, arguments if isinstance(arguments, dict) else {}))
                output = execute_tool(ctx, name, arguments)
                _print_tool_result(console, name, output)
                logger.event("tool", {"name": name, "arguments": arguments, "result": output})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id", ""),
                        "content": truncate(output, 30000, "\n…（工具输出已截断）"),
                    }
                )
                if ctx.finished:
                    break
            if ctx.finished:
                break
    except ApiError as exc:
        logger.event("api_error", {"error": str(exc)})
        raise AgentError(str(exc))
    except KeyboardInterrupt:
        logger.event("interrupted", {"step": "?"})
        raise
    finally:
        elapsed = time.time() - started

    final_report = validate_project(project)
    if not ctx.finished and final_report.ok:
        ctx.finished = True
        if not ctx.summary:
            ctx.summary = last_content or "应用已完成并通过自动校验。"

    result = AgentResult(
        ok=bool(ctx.finished) and final_report.ok,
        project=project,
        summary=ctx.summary or "",
        notes=ctx.notes or "",
        steps=step if "step" in locals() else 0,
        usage=usage,
        validation=final_report,
        session_log=logger.path,
        files_written=int(ctx.stats.get("files_written", 0)),
        finish_attempts=ctx.finish_attempts,
        elapsed=elapsed,
        model=model_name,
        material_summary=bundle.summary(),
    )
    if not result.ok:
        result.error = "完成校验未通过：%s" % ("; ".join(final_report.errors[:5]) or "未调用 finish")
    logger.event(
        "end",
        {
            "ok": result.ok,
            "steps": result.steps,
            "usage": result.usage,
            "errors": final_report.errors,
            "summary": result.summary,
        },
    )
    _write_build_report(result, cfg, project, meta)
    return result
