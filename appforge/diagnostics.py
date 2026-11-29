"""环境诊断：appforge doctor。"""

import platform
import shutil
import sys
from pathlib import Path

from . import __version__
from .api import DeepSeekClient
from .apk import android_jar_path, keystore_path, toolchain_status
from .config import config_path
from .material import load_materials
from .storage import (
    AUTHOR,
    cache_dir,
    ensure_storage_layout,
    is_termux,
    log_dir,
    material_dir,
    migration_status,
    projects_dir,
    storage_root,
)
from .utils import (
    get_android_info,
    human_bytes,
    local_ip,
    which,
)


def run_doctor(cfg, console):
    ok = True
    console.section("运行环境")
    console.detail("AppForge 版本：%s" % __version__, indent=2)
    console.detail("开发组：%s" % AUTHOR, indent=2)
    console.detail("Python：%s（%s）" % (sys.version.split()[0], sys.executable), indent=2)
    console.detail("平台：%s / %s" % (platform.system(), platform.machine()), indent=2)
    if sys.version_info < (3, 8):
        console.error("Python 版本过低，需要 3.8+")
        ok = False
    else:
        console.ok("Python 版本满足要求")

    android = get_android_info()
    if android["is_termux"]:
        console.detail(
            "Termux：是 · Android %s（SDK %s）· %s" % (
                android.get("android_release") or "?",
                android.get("sdk") or "?",
                android.get("model") or "?",
            ),
            indent=2,
        )
        try:
            sdk = int(android.get("sdk") or 0)
            if sdk and sdk < 27:
                console.warn("Android 版本低于 8.1（SDK 27），部分行为可能不同。")
        except ValueError:
            pass
    else:
        console.warn("当前不在 Termux 中；APK 构建仅能在 Termux 里运行。")

    try:
        usage = shutil.disk_usage(str(Path.home()))
        console.detail("可用空间：%s / %s" % (human_bytes(usage.free), human_bytes(usage.total)), indent=2)
        if usage.free < 500 * 1024 * 1024:
            console.warn("可用空间不足 500MB，下载 android.jar / 构建 APK 可能失败。")
    except OSError:
        pass
    if android["is_termux"] and not (Path.home() / "storage" / "shared").exists():
        console.warn("未看到 ~/storage/shared；如需从文件管理器安装 APK，运行 termux-setup-storage。")

    console.section("存储（1.1.2）")
    console.detail("存储根目录：%s" % storage_root(), indent=2)
    console.detail("配置文件：%s" % config_path(), indent=2)
    console.detail("项目目录：%s" % projects_dir(), indent=2)
    console.detail("日志目录：%s" % log_dir(), indent=2)
    console.detail("material：%s" % material_dir(), indent=2)
    console.detail("缓存：%s" % cache_dir(), indent=2)
    try:
        ensure_storage_layout()
        console.ok("存储目录已就绪")
    except Exception as exc:
        console.error("存储目录不可用：%s" % exc)
        ok = False
    try:
        bundle = load_materials()
        console.detail("material：%d 个文件" % bundle.count, indent=2)
        if bundle.count:
            console.detail(bundle.summary(), indent=2)
        if bundle.skipped:
            console.warn("material 中有 %d 个文件不会发送：" % len(bundle.skipped))
            for item in bundle.skipped[:6]:
                console.detail("- " + item, indent=4)
        if bundle.warnings:
            for item in bundle.warnings[:6]:
                console.warn(item)
    except Exception as exc:
        console.warn("material 检查失败：%s" % exc)
    status = migration_status()
    console.detail("1.0.0 迁移：%s" % ("已完成" if status["migrated"] else "未执行/不需要"), indent=2)
    if is_termux() and str(storage_root()).startswith("/storage/emulated/0"):
        console.detail("Android 共享存储路径；如无法写入，请运行 termux-setup-storage。", indent=2)

    console.section("配置")
    console.detail("配置文件：%s" % config_path(), indent=2)
    console.detail("API Key：%s" % cfg.masked_key(), indent=2)
    console.detail("Base URL：%s" % cfg.base_url, indent=2)
    console.detail("模型：%s" % cfg.model, indent=2)
    console.detail("思考模式：%s" % ("开启" if cfg.thinking else "关闭"), indent=2)
    console.detail("默认最大步数：%d" % cfg.max_steps, indent=2)
    console.detail("项目目录：%s" % cfg.projects_dir, indent=2)
    if not cfg.api_key:
        console.warn("尚未配置 API Key：运行 appforge setup，或设置 DEEPSEEK_API_KEY。")
    else:
        console.info("测试 API 连接（GET /models，不消耗 token）…")
        client = DeepSeekClient(
            cfg.api_key, cfg.base_url, cfg.model,
            thinking=cfg.thinking, timeout=min(20, cfg.timeout),
        )
        connected, message = client.check_connection()
        if connected:
            console.ok(message)
        else:
            console.error(message)
            ok = False

    console.section("APK 构建工具")
    status = toolchain_status(cfg)
    for name in ("aapt2", "javac", "dx", "apksigner", "keytool", "zipalign"):
        path = status.available.get(name) or ""
        if path:
            console.detail("✓ %-10s %s" % (name, path), indent=2)
        else:
            console.detail("✗ %-10s 未安装" % name, indent=2)
    if status.missing:
        console.warn("缺少：%s" % ", ".join(status.missing))
        console.detail("在 Termux 运行：pkg install -y openjdk-17 aapt2 apksigner dx zipalign", indent=2)
        console.detail("或运行：appforge setup-apk", indent=2)
    if status.optional_missing:
        console.detail("可选：%s 未安装（不影响安装，但建议补上）" % ", ".join(status.optional_missing), indent=2)
    jar = android_jar_path(cfg)
    if status.android_jar:
        console.ok("android.jar：%s" % jar)
    else:
        console.warn("android.jar 未就绪：%s（首次构建会自动下载，约 60MB）" % jar)
    ks = keystore_path()
    if ks.exists():
        console.detail("调试签名：%s" % ks, indent=2)
    else:
        console.detail("调试签名：尚未生成（首次构建时自动生成）", indent=2)

    console.section("网络")
    console.detail("本机 IP：%s" % local_ip(), indent=2)
    console.detail("termux-open-url：%s" % (which("termux-open-url") or "未安装（不影响核心功能）"), indent=2)
    console.detail("pkg：%s" % (which("pkg") or "未找到"), indent=2)

    console.section("项目")
    projects = Path(cfg.projects_dir)
    if projects.exists():
        count = 0
        for child in projects.iterdir():
            if child.is_dir() and (child / "app.json").exists():
                count += 1
        console.detail("已有项目：%d 个（%s）" % (count, projects), indent=2)
    else:
        console.detail("项目目录尚未创建：%s" % projects, indent=2)

    if ok:
        console.print("\n" + console.green("诊断完成。") )
    else:
        console.print("\n" + console.yellow("诊断完成，但存在需要处理的问题。"))
    return 0 if ok else 1
