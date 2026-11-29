"""AppForge 1.1 的统一存储布局与 1.0.0 数据迁移。

默认目录（Termux / Android）：
    /storage/emulated/0/1503Dev/appforge/
        config.json
        apps/            # 生成的项目
        logs/            # 会话日志、构建日志
        material/        # 每次 new/improve/chat 发给 DeepSeek 的参考资料
        cache/           # android.jar 等缓存
        debug.keystore

1.0.0 的数据在：
    ~/.config/appforge/config.json
    ~/appforge/apps/
    ~/.cache/appforge/
    ~/.config/appforge/debug.keystore
迁移只复制，不删除旧数据，方便回滚。
"""

import json
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import AUTHOR
from .errors import ConfigError
from .utils import ensure_dir, now_iso, read_json, slugify, write_json

ANDROID_STORAGE_ROOT = Path("/storage/emulated/0/1503Dev/appforge")
STORAGE_VERSION = 2
MIGRATION_MARKER = ".migrated-1.0.0.json"


def _env_path(name):
    value = os.environ.get(name)
    if value:
        return Path(value).expanduser().resolve()
    return None


def is_termux():
    prefix = os.environ.get("PREFIX", "")
    if "com.termux" in prefix:
        return True
    return Path("/data/data/com.termux/files/usr").exists()


def storage_root():
    """默认使用 Android 共享存储；电脑上回退到 ~/1503Dev/appforge 方便开发。"""
    override = _env_path("APPFORGE_STORAGE")
    if override:
        return override
    if is_termux():
        return ANDROID_STORAGE_ROOT
    return (Path.home() / "1503Dev" / "appforge").resolve()


def config_dir():
    override = _env_path("APPFORGE_CONFIG_DIR")
    return override if override else storage_root()


def config_path():
    return config_dir() / "config.json"


def projects_dir():
    override = _env_path("APPFORGE_PROJECTS_DIR")
    return override if override else storage_root() / "apps"


def default_projects_dir():
    """兼容 1.0.0 的命名。"""
    return projects_dir()


def cache_dir():
    override = _env_path("APPFORGE_CACHE_DIR")
    return override if override else storage_root() / "cache"


def log_dir():
    override = _env_path("APPFORGE_LOG_DIR")
    return override if override else storage_root() / "logs"


def material_dir():
    override = _env_path("APPFORGE_MATERIAL_DIR")
    return override if override else storage_root() / "material"


def keystore_path():
    override = _env_path("APPFORGE_KEYSTORE")
    return override if override else storage_root() / "debug.keystore"


def ensure_storage_layout():
    """创建所有默认目录；失败时给出 Termux 存储权限提示。"""
    paths = {
        "root": storage_root(),
        "config_dir": config_dir(),
        "projects": projects_dir(),
        "logs": log_dir(),
        "material": material_dir(),
        "cache": cache_dir(),
        "keystore_parent": keystore_path().parent,
    }
    for label, path in paths.items():
        try:
            ensure_dir(path)
        except OSError as exc:
            hint = ""
            if is_termux():
                hint = (
                    "\n请在 Termux 运行 `termux-setup-storage` 并在系统弹窗中允许存储权限；"
                    "\n或设置 APPFORGE_STORAGE 到可写目录，例如："
                    "\nexport APPFORGE_STORAGE=\"$HOME/1503Dev/appforge\""
                )
            raise ConfigError("无法创建 AppForge 目录（%s）：%s%s" % (label, path, hint))
    return paths


def _legacy_home():
    override = _env_path("APPFORGE_LEGACY_HOME")
    return override if override else Path.home().resolve()


def legacy_paths():
    home = _legacy_home()
    return {
        "home": home,
        "config": home / ".config" / "appforge" / "config.json",
        "projects": home / "appforge" / "apps",
        "cache": home / ".cache" / "appforge",
        "keystore": home / ".config" / "appforge" / "debug.keystore",
    }


@dataclass
class MigrationReport:
    legacy: dict = field(default_factory=dict)
    target: dict = field(default_factory=dict)
    dry_run: bool = False
    copied_config: bool = False
    copied_keystore: bool = False
    copied_android_jar: bool = False
    copied_projects: list = field(default_factory=list)
    skipped_projects: list = field(default_factory=list)
    copied_logs: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def did_something(self):
        return bool(
            self.copied_config
            or self.copied_keystore
            or self.copied_android_jar
            or self.copied_projects
            or self.copied_logs
        )

    def text(self):
        lines = []
        if self.dry_run:
            lines.append("迁移预演（不会写入任何文件）：")
        elif self.did_something:
            lines.append("已从 AppForge 1.0.0 迁移数据（旧数据保留）：")
        else:
            lines.append("没有发现需要迁移的 1.0.0 数据。")
        if self.copied_config:
            lines.append("  ✓ 配置 → %s" % self.target.get("config", ""))
        if self.copied_keystore:
            lines.append("  ✓ 调试签名 → %s" % self.target.get("keystore", ""))
        if self.copied_android_jar:
            lines.append("  ✓ android.jar → %s" % self.target.get("android_jar", ""))
        for name in self.copied_projects:
            lines.append("  ✓ 项目 %s → %s" % (name, self.target.get("projects", "")))
        for name in self.skipped_projects:
            lines.append("  - 跳过已存在的项目：%s" % name)
        for name in self.copied_logs:
            lines.append("  ✓ 旧会话日志 → %s" % name)
        for warning in self.warnings:
            lines.append("  ! " + warning)
        for error in self.errors:
            lines.append("  ✗ " + error)
        if self.legacy.get("home"):
            lines.append("旧数据仍保留在：%s" % self.legacy["home"])
        return "\n".join(lines)


def _ignore_project_build(path, names):
    return [name for name in names if name in ("build", "dist", "__pycache__", ".venv", "node_modules")]


def _copy_file(src, dst):
    dst = Path(dst)
    ensure_dir(dst.parent)
    shutil.copy2(str(src), str(dst))
    return dst


def migrate_legacy(dry_run=False):
    """把 1.0.0 默认位置的数据复制到 1.1 新目录，幂等。"""
    report = MigrationReport()
    report.dry_run = bool(dry_run)
    old = legacy_paths()
    report.legacy = {key: str(value) for key, value in old.items()}

    if (storage_root() / MIGRATION_MARKER).exists() and not dry_run:
        report.warnings.append("检测到 1.0.0 迁移标记，跳过自动迁移。需要重新检查请删除该标记。")
        report.target = {
            "root": str(storage_root()),
            "config": str(config_path()),
            "projects": str(projects_dir()),
            "logs": str(log_dir()),
            "material": str(material_dir()),
            "cache": str(cache_dir()),
            "keystore": str(keystore_path()),
            "android_jar": str(cache_dir() / "android" / "android.jar"),
        }
        return report

    if dry_run:
        target = {
            "root": storage_root(),
            "config_dir": config_dir(),
            "projects": projects_dir(),
            "logs": log_dir(),
            "material": material_dir(),
            "cache": cache_dir(),
            "keystore_parent": keystore_path().parent,
        }
    else:
        try:
            target = ensure_storage_layout()
        except ConfigError as exc:
            report.errors.append(str(exc))
            return report
    report.target = {key: str(value) for key, value in target.items()}
    report.target["config"] = str(config_path())
    report.target["keystore"] = str(keystore_path())
    report.target["android_jar"] = str(cache_dir() / "android" / "android.jar")

    # 1) 配置：仅当新配置不存在时复制
    if old["config"].exists() and not config_path().exists():
        report.copied_config = True
        if not dry_run:
            try:
                data = read_json(old["config"], default={})
                if not isinstance(data, dict):
                    data = {}
                old_projects = Path(str(data.get("projects_dir") or old["projects"])).expanduser()
                new_projects = projects_dir()
                if not data.get("projects_dir") or _same_path(old_projects, old["projects"]):
                    data["projects_dir"] = str(new_projects)
                else:
                    report.warnings.append("保留旧配置中的自定义项目目录：%s" % old_projects)
                old_jar = str(data.get("android_jar") or "")
                if old_jar and _is_under(Path(old_jar), old["cache"]):
                    data["android_jar"] = str(cache_dir() / "android" / "android.jar")
                data["storage_version"] = STORAGE_VERSION
                _copy_file(old["config"], config_path())
                write_json(config_path(), data)
                try:
                    os.chmod(str(config_path()), 0o600)
                except OSError:
                    pass
            except (OSError, ValueError) as exc:
                report.copied_config = False
                report.errors.append("迁移配置失败：%s" % exc)

    # 2) 项目：只复制不存在的项目；跳过可重新生成的 build/dist
    if old["projects"].exists() and not _same_path(old["projects"], projects_dir()):
        try:
            if not dry_run:
                ensure_dir(projects_dir())
            for child in sorted(old["projects"].iterdir()):
                if not child.is_dir() or child.name.startswith("."):
                    continue
                dest = projects_dir() / child.name
                if dest.exists():
                    report.skipped_projects.append(child.name)
                    continue
                report.copied_projects.append(child.name)
                if not dry_run:
                    shutil.copytree(str(child), str(dest), ignore=_ignore_project_build)
                    _copy_session_log(child, report)
        except OSError as exc:
            report.errors.append("迁移项目失败：%s" % exc)
    elif old["projects"].exists() and _same_path(old["projects"], projects_dir()):
        for child in sorted(old["projects"].iterdir()):
            if child.is_dir() and not child.name.startswith("."):
                _copy_session_log(child, report, dry_run)

    # 3) 调试签名
    if old["keystore"].exists() and not keystore_path().exists():
        report.copied_keystore = True
        if not dry_run:
            try:
                _copy_file(old["keystore"], keystore_path())
                try:
                    os.chmod(str(keystore_path()), 0o600)
                except OSError:
                    pass
            except OSError as exc:
                report.copied_keystore = False
                report.errors.append("迁移调试签名失败：%s" % exc)

    # 4) android.jar（约 60MB；只复制一次）
    old_jar_candidates = [
        old["cache"] / "android" / "android.jar",
        old["cache"] / "android.jar",
    ]
    old_jar = next((path for path in old_jar_candidates if path.exists()), None)
    new_jar = cache_dir() / "android" / "android.jar"
    if old_jar is not None and not new_jar.exists():
        report.copied_android_jar = True
        if not dry_run:
            try:
                _copy_file(old_jar, new_jar)
            except OSError as exc:
                report.copied_android_jar = False
                report.errors.append("迁移 android.jar 失败：%s" % exc)

    # 5) 旧项目里的会话日志汇总到新 logs/
    if not report.copied_logs and old["projects"].exists():
        for child in sorted(old["projects"].iterdir()):
            if child.is_dir() and not child.name.startswith("."):
                _copy_session_log(child, report, dry_run)

    if not dry_run and report.did_something:
        try:
            ensure_dir(log_dir())
            migration_log = log_dir() / ("migration-%s.log" % time.strftime("%Y%m%d-%H%M%S"))
            migration_log.write_text(report.text() + "\n", encoding="utf-8")
        except OSError as exc:
            report.warnings.append("无法写入迁移日志：%s" % exc)
        try:
            write_json(
                storage_root() / MIGRATION_MARKER,
                {
                    "migrated_at": now_iso(),
                    "from_version": "1.0.0",
                    "to_version": "1.1.2",
                    "report": {
                        "config": report.copied_config,
                        "projects": report.copied_projects,
                        "keystore": report.copied_keystore,
                        "android_jar": report.copied_android_jar,
                        "logs": report.copied_logs,
                    },
                    "legacy_home": str(old["home"]),
                },
            )
        except OSError as exc:
            report.warnings.append("无法写入迁移标记：%s" % exc)

    return report


def _copy_session_log(project, report, dry_run=False):
    source = Path(project) / ".appforge" / "session.jsonl"
    if not source.exists():
        return
    name = "legacy-%s-session-%s.jsonl" % (
        slugify(Path(project).name, "project"),
        time.strftime("%Y%m%d-%H%M%S"),
    )
    dest = log_dir() / name
    if dest.exists():
        return
    report.copied_logs.append(str(dest))
    if dry_run:
        return
    try:
        _copy_file(source, dest)
    except OSError as exc:
        report.copied_logs.pop()
        report.warnings.append("复制旧会话日志失败：%s" % exc)


def _same_path(a, b):
    try:
        return Path(a).expanduser().resolve() == Path(b).expanduser().resolve()
    except OSError:
        return False


def _is_under(path, parent):
    try:
        path = Path(path).expanduser().resolve()
        parent = Path(parent).expanduser().resolve()
        path.relative_to(parent)
        return True
    except (OSError, ValueError):
        return False


def migration_status():
    marker = storage_root() / MIGRATION_MARKER
    data = read_json(marker, default=None)
    return {
        "storage_root": str(storage_root()),
        "marker": str(marker),
        "migrated": marker.exists(),
        "details": data if isinstance(data, dict) else None,
    }
