"""AppForge 命令行入口。"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from . import APP_NAME, APP_NAME_CN, __version__
from .agent import run_agent
from .apk import build_apk, ensure_android_jar, setup_apk, toolchain_status
from .assets import ensure_pwa_icons
from .config import (
    config_path,
    find_project,
    load_app_meta,
    load_config,
    project_meta_defaults,
    save_app_meta,
    save_config,
)
from .diagnostics import run_doctor
from .errors import AgentError, ApiError, AppForgeError, BuildError, ConfigError, MaterialError
from .material import load_materials
from .server import serve
from .storage import (
    AUTHOR,
    cache_dir,
    config_dir,
    ensure_storage_layout,
    keystore_path,
    log_dir,
    material_dir,
    migrate_legacy,
    migration_status,
    projects_dir,
    storage_root,
)
from .ui import Console, ensure_utf8_stdio
from .utils import (
    ensure_dir,
    human_bytes,
    human_duration,
    slugify,
    truncate,
    which,
)
from .validator import format_for_tool, validate_project


# ---------------------------------------------------------------------------
# 参数解析
# ---------------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(
        prog="appforge",
        description="%s · %s — 在 Android/Termux 上用 DeepSeek Agent 自动制作应用" % (APP_NAME, APP_NAME_CN),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "常用：\n"
            "  appforge setup                         配置 API Key\n"
            "  appforge demo                          生成内置演示应用\n"
            "  appforge new \"一个记账应用\"            让 Agent 从零制作\n"
            "  appforge serve 我的应用                本机预览\n"
            "  appforge apk 我的应用                  打包 Android APK\n"
            "  appforge paths                         查看 1.1.2 存储目录\n"
            "  appforge material                      查看会发送给 DeepSeek 的资料\n"
            "  appforge doctor                        检查环境\n"
        ),
    )
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    parser.add_argument("--no-color", action="store_true", help="禁用彩色输出")
    parser.add_argument("--verbose", action="store_true", help="显示更多日志")
    sub = parser.add_subparsers(dest="command", metavar="命令")

    p = sub.add_parser("setup", help="交互式配置 DeepSeek API")
    p.add_argument("--api-key", help="直接提供 API Key（不推荐在命令历史中留下）")
    p.add_argument("--base-url", help="API 地址，默认 https://api.deepseek.com")
    p.add_argument("--model", help="模型，默认 deepseek-flash")
    p.add_argument("--thinking", action="store_true", help="开启思考模式（更慢、更贵）")
    p.add_argument("--no-test", action="store_true", help="保存后不测试连接")

    p = sub.add_parser("config", help="查看或修改配置")
    p.add_argument("--api-key", help="设置 API Key")
    p.add_argument("--clear-key", action="store_true", help="清除 API Key")
    p.add_argument("--base-url")
    p.add_argument("--model")
    p.add_argument("--projects-dir")
    p.add_argument("--max-steps", type=int)
    p.add_argument("--timeout", type=int)
    p.add_argument("--android-jar", help="自定义 android.jar 路径")
    p.add_argument("--thinking", dest="thinking", action="store_true", default=None)
    p.add_argument("--no-thinking", dest="thinking", action="store_false")
    p.add_argument("--auto-apk", dest="auto_apk", action="store_true", default=None)
    p.add_argument("--no-auto-apk", dest="auto_apk", action="store_false")
    p.add_argument("--allow-shell", dest="allow_shell", action="store_true", default=None)
    p.add_argument("--no-shell", dest="allow_shell", action="store_false")
    p.add_argument("--json", action="store_true", help="以 JSON 输出（Key 会脱敏）")
    p.add_argument("--path", action="store_true", help="只打印配置文件路径")

    p = sub.add_parser("new", aliases=["make"], help="用 Agent 从零制作一个应用")
    p.add_argument("idea", nargs="*", help="应用想法，例如：一个离线记账应用")
    p.add_argument("--name", help="应用名称（默认取想法前几个字）")
    p.add_argument("--dir", help="项目目录（默认 <存储根>/apps/<slug>）")
    p.add_argument("--target", choices=["web", "python"], default="web", help="web 可打包 APK；python 是 Termux 终端应用")
    p.add_argument("--model", help="本次使用的模型")
    p.add_argument("--max-steps", type=int, help="Agent 最大步数")
    p.add_argument("--think", action="store_true", help="开启思考模式")
    p.add_argument("--no-shell", action="store_true", help="禁止 Agent 执行命令")
    p.add_argument("--apk", dest="apk", action="store_true", default=None, help="生成后强制打包 APK")
    p.add_argument("--no-apk", dest="apk", action="store_false", help="不自动打包 APK")
    p.add_argument("--open", action="store_true", help="生成后启动本地预览")
    p.add_argument("--force", action="store_true", help="目录非空时仍然继续")
    p.add_argument("--yes", action="store_true", help="不询问，直接开始")

    p = sub.add_parser("improve", help="让 Agent 修改已有项目")
    p.add_argument("project", help="项目目录或目录名")
    p.add_argument("request", nargs="+", help="修改需求")
    p.add_argument("--max-steps", type=int)
    p.add_argument("--think", action="store_true")
    p.add_argument("--no-shell", action="store_true")
    p.add_argument("--apk", dest="apk", action="store_true", default=None)
    p.add_argument("--no-apk", dest="apk", action="store_false")
    p.add_argument("--open", action="store_true")

    p = sub.add_parser("chat", help="在项目里与 Agent 连续对话")
    p.add_argument("project", nargs="?", default=".", help="项目目录")
    p.add_argument("--max-steps", type=int)
    p.add_argument("--think", action="store_true")
    p.add_argument("--no-shell", action="store_true")

    p = sub.add_parser("validate", help="校验项目")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--json", action="store_true")
    p.add_argument("--checks", action="store_true", help="显示通过的检查项")

    p = sub.add_parser("serve", help="启动本地预览服务器")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 可供同 Wi-Fi 设备访问")
    p.add_argument("--no-open", action="store_true", help="不要自动打开浏览器")

    p = sub.add_parser("apk", help="把 Web 项目打包成 Android APK")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--output", help="APK 文件名")
    p.add_argument("--android-jar", help="手动指定 android.jar")

    p = sub.add_parser("setup-apk", help="安装 Termux APK 构建工具链")
    p.add_argument("--yes", action="store_true", help="跳过确认")
    p.add_argument("--download-only", action="store_true", help="只下载 android.jar，不安装 pkg")

    p = sub.add_parser("install", help="构建并安装 APK 到本机")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--no-build", action="store_true", help="直接使用已有 dist/*.apk")
    p.add_argument("--android-jar")

    p = sub.add_parser("export", help="导出项目源码 zip")
    p.add_argument("project", nargs="?", default=".")
    p.add_argument("--output", help="输出 zip 路径")

    p = sub.add_parser("demo", help="生成内置演示应用（不调用 API）")
    p.add_argument("--dir", help="输出目录（默认 <存储根>/apps/demo-ledger）")
    p.add_argument("--apk", action="store_true", help="同时打包 APK")
    p.add_argument("--open", action="store_true", help="生成后启动本地预览")
    p.add_argument("--force", action="store_true", help="目标目录已存在时覆盖演示文件")

    p = sub.add_parser("list", help="列出项目")
    p.add_argument("--all", action="store_true", help="同时扫描当前目录")

    p = sub.add_parser("material", help="查看 material 资料（new/improve/chat 会自动发送）")
    p.add_argument("--json", action="store_true", help="输出 JSON")

    p = sub.add_parser("migrate", help="把 AppForge 1.0.0 数据迁移到 1.1.2 新目录")
    p.add_argument("--dry-run", action="store_true", help="只显示将迁移什么，不写文件")
    p.add_argument("--status", action="store_true", help="显示存储路径和迁移状态")

    sub.add_parser("paths", help="显示 AppForge 1.1.2 的存储目录")
    sub.add_parser("doctor", help="检查 Termux、网络、API 和构建工具")
    sub.add_parser("version", help="显示版本")

    return parser


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------

def _print_banner(console, subtitle=None):
    console.banner(subtitle)


def _prepare_storage(console):
    """创建 1.1 目录，并自动复制 1.0.0 的默认数据。"""
    ensure_storage_layout()
    report = migrate_legacy()
    if report.did_something or report.errors:
        console.section("存储迁移")
        console.detail(report.text(), indent=2)
    elif report.warnings:
        for warning in report.warnings:
            if "迁移标记" not in warning:
                console.detail(warning, indent=2)
    return report


def _require_api(cfg, console):
    if cfg.api_key:
        return True
    console.error("尚未配置 DeepSeek API Key。")
    console.detail("运行：appforge setup", indent=2)
    console.detail("或设置环境变量：export DEEPSEEK_API_KEY='sk-...'", indent=2)
    return False


def _get_idea(args, console):
    idea = " ".join(args.idea).strip()
    if idea:
        return idea
    if not sys.stdin.isatty():
        raise AppForgeError("请提供应用想法，例如：appforge new \"一个离线记账应用\"")
    console.print("")
    console.print("用一两句话描述你想做的应用。越具体越好，例如：")
    console.detail("一个离线记账应用，支持分类、月度统计和数据导出。")
    try:
        idea = input("\n应用想法> ").strip()
    except EOFError:
        idea = ""
    if not idea:
        raise AppForgeError("没有输入应用想法。")
    return idea


def _project_from_args(args, cfg, console, fallback_title=None):
    if getattr(args, "dir", None):
        project = Path(args.dir).expanduser()
        if not project.is_absolute():
            project = Path.cwd() / project
        return project.resolve()
    title = args.name or " ".join(getattr(args, "idea", []) or []) or (fallback_title or "")
    slug = slugify(title or "app", "app")
    return (cfg.projects_path() / slug).resolve()


def _prepare_new_project(project, title, target, force, console):
    project = Path(project).resolve()
    if project.exists() and any(project.iterdir()):
        if not force:
            raise AppForgeError(
                "目录已存在且非空：%s\n如果要做新项目，请换一个 --dir；如果要修改现有项目，用 appforge improve。" % project
            )
        console.warn("目标目录非空，--force 将继续并在现有文件上生成。")
    ensure_dir(project)
    meta = project_meta_defaults(project, title=title, target=target)
    existing = project / "app.json"
    if existing.exists() and not force:
        meta = load_app_meta(project, create=False)
    save_app_meta(project, meta)
    return meta


def _finalize_web(project, meta, console):
    project = Path(project).resolve()
    if meta.get("target") != "web":
        return
    try:
        made = ensure_pwa_icons(project, meta)
        if made:
            console.detail("已补齐 PWA 图标：%s" % ", ".join(made), indent=2)
    except OSError as exc:
        console.warn("生成 PWA 图标失败：%s" % exc)


def _maybe_apk(project, cfg, console, explicit=None):
    meta = load_app_meta(project, create=False)
    if meta.get("target") == "python":
        if explicit:
            console.warn("Python 目标不能打包 APK；直接运行 python3 main.py。")
        return None
    if explicit is False:
        return None
    should = cfg.auto_apk if explicit is None else bool(explicit)
    if not should:
        return None
    status = toolchain_status(cfg)
    if status.missing:
        if explicit:
            console.error("缺少 APK 工具：%s" % ", ".join(status.missing))
            console.detail("运行：appforge setup-apk", indent=2)
        else:
            console.warn("APK 工具链未就绪，已跳过自动打包。")
            console.detail("需要时运行：appforge setup-apk", indent=2)
        return None
    try:
        return build_apk(project, cfg, console)
    except BuildError as exc:
        if explicit:
            raise
        console.warn("自动打包 APK 失败：%s" % truncate(str(exc), 500, "…"))
        console.detail("可单独运行：appforge apk %s" % project, indent=2)
        return None


def _print_result(result, cfg, console, apk_result=None):
    console.section("完成")
    if result.summary:
        console.detail(result.summary, indent=2)
    if result.notes:
        console.detail("备注：" + result.notes, indent=2)
    console.print("")
    console.detail("项目：%s" % result.project, indent=2)
    console.detail("校验：%s（%d 错误 / %d 警告）" % (
        "通过" if result.validation and result.validation.ok else "未通过",
        len(result.validation.errors) if result.validation else 0,
        len(result.validation.warnings) if result.validation else 0,
    ), indent=2)
    console.detail("步数：%d · 耗时：%s · Token：%s" % (
        result.steps,
        human_duration(result.elapsed),
        result.usage.get("total_tokens", 0),
    ), indent=2)
    if result.material_summary and "为空" not in result.material_summary:
        console.detail("资料：%s" % result.material_summary, indent=2)
    console.detail("会话日志：%s" % result.session_log, indent=2)
    if apk_result:
        console.ok("APK：%s（%s）" % (apk_result.path, human_bytes(apk_result.size)))
        console.detail("安装：appforge install %s" % result.project, indent=2)
    console.print("")
    console.detail("继续修改：appforge improve %s \"要改什么\"" % result.project, indent=2)
    console.detail("本机预览：appforge serve %s" % result.project, indent=2)
    if result.validation and result.validation.errors:
        console.section("未通过项")
        for item in result.validation.errors[:10]:
            console.error(item)


def _load_cfg_for_args(args):
    cfg = load_config()
    if getattr(args, "model", None):
        cfg.model = args.model
    if getattr(args, "max_steps", None):
        cfg.max_steps = max(5, min(300, int(args.max_steps)))
    if getattr(args, "think", False):
        cfg.thinking = True
    if getattr(args, "no_shell", False):
        cfg.allow_shell = False
    if getattr(args, "android_jar", None):
        cfg.android_jar = str(Path(args.android_jar).expanduser())
    return cfg


def _refresh_after_finalize(result, project, console):
    if result.validation and result.validation.ok:
        meta = load_app_meta(project, create=False)
        if meta.get("target") == "web":
            _finalize_web(project, meta, console)
            result.validation = validate_project(project)
            result.ok = bool(result.validation.ok)
            if not result.ok:
                result.error = "补全 PWA 图标后校验未通过：%s" % "; ".join(result.validation.errors[:3])
    return result


def _run_agent_command(project, idea, cfg, console, existing, args):
    _print_banner(console, "Agent 正在工作")
    console.detail("模型：%s · 思考模式：%s · 最大步数：%d" % (
        cfg.model, "开" if cfg.thinking else "关", cfg.max_steps,
    ), indent=2)
    console.detail("项目：%s" % project, indent=2)
    console.print("")
    result = run_agent(
        project,
        idea,
        cfg,
        target=None if existing else getattr(args, "target", "web"),
        console=console,
        max_steps=cfg.max_steps,
        existing=existing,
    )
    return _refresh_after_finalize(result, project, console)


# ---------------------------------------------------------------------------
# 命令实现
# ---------------------------------------------------------------------------

def cmd_setup(args, cfg, console):
    _print_banner(console, "配置 DeepSeek API")
    console.detail("API Key 只保存在本机配置文件中（权限 600）。", indent=2)
    key = args.api_key
    if key is None:
        key = cfg.api_key
        if key:
            console.detail("当前 Key：%s" % cfg.masked_key(), indent=2)
            key = console.ask_secret("API Key（直接回车保留）", default=key)
        else:
            key = console.ask_secret("API Key")
    if not key:
        console.error("API Key 不能为空。")
        return 1
    base_url = args.base_url or console.ask("Base URL", default=cfg.base_url)
    model = args.model or console.ask("模型", default=cfg.model)
    thinking = args.thinking
    if not args.thinking:
        thinking = console.confirm("开启思考模式？更慢但更擅长复杂任务", default=cfg.thinking)
    cfg.api_key = key.strip()
    cfg.base_url = base_url.strip()
    cfg.model = model.strip()
    cfg.thinking = bool(thinking)
    save_config(cfg)
    console.ok("配置已保存：%s" % config_path())
    if args.no_test:
        return 0
    console.info("测试 API 连接（不消耗 token）…")
    from .api import DeepSeekClient

    client = DeepSeekClient(cfg.api_key, cfg.base_url, cfg.model, thinking=cfg.thinking, timeout=20)
    ok, message = client.check_connection()
    if ok:
        console.ok(message)
        console.print("")
        console.detail("下一步：appforge demo 或 appforge new \"你的应用想法\"", indent=2)
        return 0
    console.error(message)
    return 1


def cmd_config(args, cfg, console):
    if args.path:
        console.print(str(config_path()))
        return 0
    changed = False
    if args.clear_key:
        cfg.api_key = ""
        changed = True
    if args.api_key is not None:
        cfg.api_key = args.api_key.strip()
        changed = True
    if args.base_url is not None:
        cfg.base_url = args.base_url.strip()
        changed = True
    if args.model is not None:
        cfg.model = args.model.strip()
        changed = True
    if args.projects_dir is not None:
        cfg.projects_dir = str(Path(args.projects_dir).expanduser())
        changed = True
    if args.max_steps is not None:
        cfg.max_steps = max(5, min(300, args.max_steps))
        changed = True
    if args.timeout is not None:
        cfg.timeout = max(20, min(900, args.timeout))
        changed = True
    if args.android_jar is not None:
        cfg.android_jar = str(Path(args.android_jar).expanduser())
        changed = True
    if args.thinking is not None:
        cfg.thinking = args.thinking
        changed = True
    if args.auto_apk is not None:
        cfg.auto_apk = args.auto_apk
        changed = True
    if args.allow_shell is not None:
        cfg.allow_shell = args.allow_shell
        changed = True
    if changed:
        save_config(cfg)
        console.ok("配置已更新：%s" % config_path())
    data = cfg.to_dict()
    data["api_key"] = cfg.masked_key()
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    console.section("当前配置")
    for key, value in data.items():
        console.detail("%-14s %s" % (key, value), indent=2)
    console.detail("配置文件       %s" % config_path(), indent=2)
    return 0


def cmd_new(args, cfg, console):
    if not _require_api(cfg, console):
        return 1
    idea = _get_idea(args, console)
    title = args.name or idea.strip().splitlines()[0][:30] or "未命名应用"
    project = _project_from_args(args, cfg, console, fallback_title=title)
    _prepare_new_project(project, title, args.target, args.force, console)
    console.section("开始制作")
    console.detail("名称：%s" % title, indent=2)
    console.detail("目录：%s" % project, indent=2)
    result = _run_agent_command(project, idea, cfg, console, existing=False, args=args)
    apk_result = _maybe_apk(project, cfg, console, explicit=args.apk)
    _print_result(result, cfg, console, apk_result)
    if args.open and result.validation and result.validation.ok:
        serve(project, console=console, open_browser=True)
    return 0 if result.ok else 1


def cmd_improve(args, cfg, console):
    if not _require_api(cfg, console):
        return 1
    project = find_project(args.project, projects_dir=cfg.projects_path())
    request = " ".join(args.request).strip()
    if not request:
        raise AppForgeError("请提供修改需求。")
    _print_banner(console, "Agent 正在改进项目")
    console.detail("项目：%s" % project, indent=2)
    result = run_agent(
        project,
        request,
        cfg,
        console=console,
        max_steps=cfg.max_steps,
        existing=True,
    )
    result = _refresh_after_finalize(result, project, console)
    apk_result = _maybe_apk(project, cfg, console, explicit=args.apk)
    _print_result(result, cfg, console, apk_result)
    if args.open and result.validation and result.validation.ok:
        serve(project, console=console, open_browser=True)
    return 0 if result.ok else 1


def cmd_chat(args, cfg, console):
    if not _require_api(cfg, console):
        return 1
    project = find_project(args.project, projects_dir=cfg.projects_path())
    _print_banner(console, "连续对话模式")
    console.detail("项目：%s" % project, indent=2)
    console.detail("输入需求让 Agent 修改；/exit 退出，/validate 校验，/apk 打包，/serve 预览。", indent=2)
    while True:
        try:
            text = input("\n你> ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n再见。")
            return 0
        if not text:
            continue
        if text in ("/exit", "/quit", "exit", "quit"):
            return 0
        if text == "/validate":
            report = validate_project(project)
            console.print(report.text(include_checks=True))
            continue
        if text == "/apk":
            try:
                result = build_apk(project, cfg, console)
                console.ok("APK：%s" % result.path)
            except BuildError as exc:
                console.error(str(exc))
            continue
        if text == "/serve":
            serve(project, console=console, open_browser=True)
            continue
        if text == "/help":
            console.detail("直接输入修改需求；/exit /validate /apk /serve", indent=2)
            continue
        try:
            result = run_agent(
                project, text, cfg, console=console,
                max_steps=cfg.max_steps, existing=True,
            )
            result = _refresh_after_finalize(result, project, console)
            _print_result(result, cfg, console)
        except AgentError as exc:
            console.error(str(exc))


def cmd_validate(args, cfg, console):
    project = find_project(args.project, projects_dir=cfg.projects_path())
    report = validate_project(project)
    if args.json:
        print(format_for_tool(report))
    else:
        console.section("校验 · %s" % load_app_meta(project, create=False).get("title", project.name))
        for line in report.text(include_checks=args.checks).splitlines():
            if line.strip().startswith("[错误]"):
                console.error(line.strip()[4:].strip())
            elif line.strip().startswith("[警告]"):
                console.warn(line.strip()[4:].strip())
            elif line.strip().startswith("[通过]"):
                console.detail("✓ " + line.strip()[4:].strip(), indent=2)
            else:
                console.detail(line, indent=0)
    return 0 if report.ok else 1


def cmd_serve(args, cfg, console):
    project = find_project(args.project, projects_dir=cfg.projects_path())
    return serve(project, host=args.host, port=args.port, open_browser=not args.no_open, console=console)


def cmd_apk(args, cfg, console):
    project = find_project(args.project, projects_dir=cfg.projects_path())
    _print_banner(console, "打包 Android APK")
    console.detail("项目：%s" % project, indent=2)
    try:
        result = build_apk(project, cfg, console, output_name=args.output)
    except BuildError as exc:
        console.error(str(exc))
        console.detail("首次使用先运行：appforge setup-apk", indent=2)
        return 1
    console.section("APK 就绪")
    console.detail("文件：%s" % result.path, indent=2)
    console.detail("大小：%s" % human_bytes(result.size), indent=2)
    console.detail("包名：%s · 版本：%s" % (result.package, result.version), indent=2)
    console.detail("SHA256：%s" % result.sha256, indent=2)
    if result.log_path:
        console.detail("构建日志：%s" % result.log_path, indent=2)
    console.detail("安装：appforge install %s" % project, indent=2)
    return 0


def cmd_setup_apk(args, cfg, console):
    _print_banner(console, "安装 APK 构建工具链")
    if args.download_only:
        jar = ensure_android_jar(cfg, console=console)
        console.ok("android.jar：%s" % jar)
        return 0
    try:
        setup_apk(cfg, console=console, assume_yes=args.yes)
    except BuildError as exc:
        console.error(str(exc))
        return 1
    return 0


def cmd_install(args, cfg, console):
    project = find_project(args.project, projects_dir=cfg.projects_path())
    apk = None
    if not args.no_build:
        try:
            result = build_apk(project, cfg, console)
            apk = result.path
        except BuildError as exc:
            console.error(str(exc))
            return 1
    else:
        dist = project / "dist"
        candidates = sorted(dist.glob("*.apk"), key=lambda p: p.stat().st_mtime, reverse=True) if dist.exists() else []
        if not candidates:
            console.error("dist 中没有 APK；先运行 appforge apk %s" % project)
            return 1
        apk = candidates[0]
    opener = which("termux-open")
    if opener:
        open_path = apk
        shared = Path.home() / "storage" / "shared"
        if shared.exists():
            try:
                dest = shared / "Download" / apk.name
                ensure_dir(dest.parent)
                shutil.copy2(str(apk), str(dest))
                open_path = dest
            except OSError:
                open_path = apk
        try:
            proc = subprocess.run(
                [opener, "--content-type", "application/vnd.android.package-archive", str(open_path)],
                capture_output=True, text=True, timeout=60,
            )
            code = proc.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            console.warn("调用 termux-open 失败：%s" % exc)
            code = 1
        if code == 0:
            console.ok("已打开系统安装器：%s" % open_path)
            console.detail("如果被拦截，请在系统设置中允许 Termux 安装未知应用。", indent=2)
            return 0
        console.warn("termux-open 返回 %s，请手动安装：%s" % (code, open_path))
        return 0
    console.info("当前环境没有 termux-open。APK 路径：%s" % apk)
    if which("adb"):
        console.detail("可运行：adb install -r %s" % apk, indent=2)
    return 0


def cmd_export(args, cfg, console):
    project = find_project(args.project, projects_dir=cfg.projects_path())
    meta = load_app_meta(project, create=False)
    slug = meta.get("slug") or slugify(project.name)
    out = Path(args.output).expanduser() if args.output else project / "dist" / ("%s-source.zip" % slug)
    if not out.is_absolute():
        out = Path.cwd() / out
    ensure_dir(out.parent)
    skip_dirs = {".appforge", ".git", "build", "dist", "node_modules", "__pycache__", ".venv"}
    count = 0
    with zipfile.ZipFile(str(out), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(project.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(project)
            if any(part in skip_dirs for part in rel.parts):
                continue
            if path.name.startswith(".appforge-"):
                continue
            zf.write(str(path), str(Path(slug) / rel))
            count += 1
    console.ok("已导出 %d 个文件：%s（%s）" % (count, out, human_bytes(out.stat().st_size)))
    return 0


def cmd_demo(args, cfg, console):
    target = Path(args.dir).expanduser() if args.dir else cfg.projects_path() / "demo-ledger"
    if not target.is_absolute():
        target = Path.cwd() / target
    target = target.resolve()
    template = Path(__file__).resolve().parent / "templates" / "demo"
    if not template.exists():
        console.error("找不到内置演示模板：%s" % template)
        return 1
    if target.exists() and any(target.iterdir()):
        if not args.force:
            console.error("目标目录已存在且非空：%s（使用 --force 覆盖演示文件）" % target)
            return 1
        console.warn("--force：将覆盖同名演示文件，其他文件保留。")
    ensure_dir(target)
    shutil.copytree(str(template), str(target), dirs_exist_ok=True)
    meta = load_app_meta(target, create=False)
    _finalize_web(target, meta, console)
    report = validate_project(target)
    console.section("演示应用已生成")
    console.detail("项目：%s" % target, indent=2)
    console.detail("校验：%s" % report.text(), indent=2)
    if not report.ok:
        return 1
    if args.apk:
        try:
            result = build_apk(target, cfg, console)
            console.ok("APK：%s（%s）" % (result.path, human_bytes(result.size)))
        except BuildError as exc:
            console.error(str(exc))
            return 1
    if args.open:
        serve(target, console=console, open_browser=True)
    else:
        console.print("")
        console.detail("预览：appforge serve %s" % target, indent=2)
        console.detail("打包：appforge apk %s" % target, indent=2)
    return 0


def cmd_list(args, cfg, console):
    roots = [cfg.projects_path()]
    if args.all:
        roots.append(Path.cwd())
    projects = {}
    for root in roots:
        if not root.exists():
            continue
        try:
            for meta_path in root.glob("*/app.json"):
                project = meta_path.parent
                if project in projects:
                    continue
                projects[project] = load_app_meta(project, create=False)
        except OSError:
            continue
    if not projects:
        console.info("还没有项目。运行 appforge demo 或 appforge new \"你的想法\"。")
        return 0
    console.section("项目")
    rows = []
    for project, meta in projects.items():
        try:
            mtime = max((p.stat().st_mtime for p in project.rglob("*") if p.is_file()), default=0)
        except OSError:
            mtime = 0
        rows.append((mtime, meta.get("title") or project.name, meta.get("target", "web"), project))
    for _, title, target, project in sorted(rows, reverse=True):
        console.print("  %-18s %-6s %s" % (truncate(title, 18, "…"), target, project))
    return 0


def cmd_material(args, cfg, console):
    try:
        bundle = load_materials()
    except MaterialError as exc:
        console.error(str(exc))
        return 1
    if args.json:
        print(json.dumps(bundle.to_dict(), ensure_ascii=False, indent=2))
        return 0
    console.section("material 资料")
    console.detail("目录：%s" % bundle.directory, indent=2)
    console.detail(bundle.summary(), indent=2)
    if bundle.files:
        for name in bundle.files:
            console.print("  - %s" % name)
    if bundle.skipped:
        console.warn("以下文件不会发送：")
        for name in bundle.skipped:
            console.detail("- " + name, indent=4)
    if bundle.warnings:
        console.warn("material 解析提示：")
        for name in bundle.warnings:
            console.detail("- " + name, indent=4)
    console.print("")
    console.detail("new / improve / chat 会自动读取并发送这里的文本、Word 文档和图片。", indent=2)
    console.detail("文本/文档提取后 ≤ %s，总量 ≤ %s；文档原文件 ≤ %s；图片 ≤ %d 张、单张 ≤ %s。" % (
        human_bytes(256 * 1024), human_bytes(1024 * 1024), human_bytes(50 * 1024 * 1024),
        8, human_bytes(3 * 1024 * 1024)
    ), indent=2)
    return 0


def cmd_paths(args, cfg, console):
    console.section("AppForge 1.1.2 存储目录")
    for label, path in (
        ("存储根目录", storage_root()),
        ("配置文件", config_path()),
        ("项目目录", projects_dir()),
        ("日志目录", log_dir()),
        ("material", material_dir()),
        ("缓存", cache_dir()),
        ("调试签名", keystore_path()),
    ):
        console.detail("%-10s %s" % (label, path), indent=2)
    return 0


def cmd_migrate(args, cfg, console):
    if args.status:
        status = migration_status()
        console.section("迁移状态")
        console.detail("存储根目录：%s" % status["storage_root"], indent=2)
        console.detail("迁移标记：%s" % ("已存在" if status["migrated"] else "不存在"), indent=2)
        if status.get("details"):
            console.detail(json.dumps(status["details"], ensure_ascii=False, indent=2), indent=2)
        return 0
    report = migrate_legacy(dry_run=args.dry_run)
    console.section("AppForge 1.0.0 → 1.1.2 迁移")
    console.detail(report.text(), indent=2)
    return 0 if not report.errors else 1


def cmd_doctor(args, cfg, console):
    return run_doctor(cfg, console)


def cmd_version(args, cfg, console):
    console.print("%s %s" % (APP_NAME, __version__))
    console.print("开发组：%s" % AUTHOR)
    console.print("Python %s · %s" % (sys.version.split()[0], sys.platform))
    return 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None):
    ensure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    console = Console(color=False if args.no_color else None, verbose=args.verbose)
    if not args.command:
        console.banner()
        console.print("")
        parser.print_help()
        return 0

    # 1.0.0 迁移放到任何实际命令前；version 不碰存储，migrate 自己处理。
    try:
        if args.command not in ("version", "migrate"):
            if os.environ.get("APPFORGE_NO_MIGRATE", "").lower() not in ("1", "true", "yes"):
                _prepare_storage(console)
            else:
                ensure_storage_layout()
    except ConfigError as exc:
        console.error(str(exc))
        return 2

    try:
        cfg = load_config()
    except ConfigError as exc:
        console.error(str(exc))
        return 2

    handlers = {
        "setup": cmd_setup,
        "config": cmd_config,
        "new": cmd_new,
        "make": cmd_new,
        "improve": cmd_improve,
        "chat": cmd_chat,
        "validate": cmd_validate,
        "serve": cmd_serve,
        "apk": cmd_apk,
        "setup-apk": cmd_setup_apk,
        "install": cmd_install,
        "export": cmd_export,
        "demo": cmd_demo,
        "list": cmd_list,
        "material": cmd_material,
        "migrate": cmd_migrate,
        "paths": cmd_paths,
        "doctor": cmd_doctor,
        "version": cmd_version,
    }
    handler = handlers.get(args.command)
    if not handler:
        parser.error("未知命令：%s" % args.command)
    try:
        cfg = _load_cfg_for_args(args)
        return handler(args, cfg, console) or 0
    except KeyboardInterrupt:
        console.print("\n已中断。项目文件已保留。")
        return 130
    except ApiError as exc:
        console.error(str(exc))
        return 1
    except AgentError as exc:
        console.error(str(exc))
        console.detail("项目文件已保留；修复问题后可用 appforge improve 继续。", indent=2)
        return 1
    except BuildError as exc:
        console.error(str(exc))
        return 1
    except AppForgeError as exc:
        console.error(str(exc))
        return 1
    except BrokenPipeError:
        return 0
    except Exception as exc:  # 未预期错误：不要给手机用户扔一整屏 traceback
        console.error("未预期错误：%s: %s" % (type(exc).__name__, exc))
        if getattr(args, "verbose", False):
            import traceback

            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
