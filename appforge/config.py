"""配置与项目元数据。"""

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .errors import ConfigError
from .storage import (
    AUTHOR,
    STORAGE_VERSION,
    cache_dir,
    config_dir,
    config_path,
    default_projects_dir,
    is_termux,
    keystore_path,
    log_dir,
    material_dir,
    projects_dir,
    storage_root,
)
from .utils import (
    ensure_dir,
    now_iso,
    parse_hex_color,
    read_json,
    safe_package_name,
    slugify,
    write_json,
)

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
APP_META_FILE = "app.json"


def _as_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on", "y", "是"):
        return True
    if text in ("0", "false", "no", "off", "n", "否"):
        return False
    return default


def _as_int(value, default, minimum=None, maximum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if minimum is not None and number < minimum:
        return minimum
    if maximum is not None and number > maximum:
        return maximum
    return number


@dataclass
class Config:
    api_key: str = ""
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    thinking: bool = False
    max_steps: int = 60
    max_tokens: int = 16384
    timeout: int = 180
    projects_dir: str = ""
    android_jar: str = ""
    auto_apk: bool = True
    allow_shell: bool = True
    storage_version: int = STORAGE_VERSION

    def __post_init__(self):
        if not self.projects_dir:
            self.projects_dir = str(default_projects_dir())
        self.base_url = normalize_base_url(self.base_url)
        self.api_key = (self.api_key or "").strip()
        self.model = (self.model or DEFAULT_MODEL).strip()
        self.projects_dir = str(Path(self.projects_dir).expanduser())
        self.android_jar = str(Path(self.android_jar).expanduser()) if self.android_jar else ""
        self.max_steps = _as_int(self.max_steps, 60, 5, 300)
        self.max_tokens = _as_int(self.max_tokens, 16384, 512, 131072)
        self.timeout = _as_int(self.timeout, 180, 20, 900)
        self.thinking = _as_bool(self.thinking, False)
        self.auto_apk = _as_bool(self.auto_apk, True)
        self.allow_shell = _as_bool(self.allow_shell, True)
        self.storage_version = _as_int(self.storage_version, STORAGE_VERSION, 1, 99)

    def projects_path(self):
        return Path(self.projects_dir).expanduser().resolve()

    def masked_key(self):
        from .utils import mask_secret

        return mask_secret(self.api_key)

    def to_dict(self):
        return asdict(self)


def normalize_base_url(value):
    value = (value or DEFAULT_BASE_URL).strip()
    if not value:
        value = DEFAULT_BASE_URL
    if "://" not in value:
        value = "https://" + value
    return value.rstrip("/")


def load_config(path=None):
    path = Path(path) if path else config_path()
    data = {}
    if path.exists():
        try:
            raw = path.read_text(encoding="utf-8-sig")
            data = json.loads(raw) if raw.strip() else {}
        except (OSError, ValueError) as exc:
            raise ConfigError("配置文件损坏：%s（%s）" % (path, exc))
        if not isinstance(data, dict):
            raise ConfigError("配置文件格式错误：%s 的顶层必须是 JSON 对象" % path)

    cfg = Config()
    for key in cfg.to_dict():
        if key in data and data[key] is not None:
            setattr(cfg, key, data[key])

    # 环境变量优先级最高
    if os.environ.get("DEEPSEEK_API_KEY"):
        cfg.api_key = os.environ["DEEPSEEK_API_KEY"].strip()
    if os.environ.get("DEEPSEEK_BASE_URL"):
        cfg.base_url = os.environ["DEEPSEEK_BASE_URL"].strip()
    if os.environ.get("DEEPSEEK_MODEL"):
        cfg.model = os.environ["DEEPSEEK_MODEL"].strip()
    if os.environ.get("APPFORGE_THINKING") is not None:
        cfg.thinking = _as_bool(os.environ.get("APPFORGE_THINKING"), cfg.thinking)
    if os.environ.get("APPFORGE_AUTO_APK") is not None:
        cfg.auto_apk = _as_bool(os.environ.get("APPFORGE_AUTO_APK"), cfg.auto_apk)
    if os.environ.get("APPFORGE_ALLOW_SHELL") is not None:
        cfg.allow_shell = _as_bool(os.environ.get("APPFORGE_ALLOW_SHELL"), cfg.allow_shell)
    if os.environ.get("APPFORGE_ANDROID_JAR"):
        cfg.android_jar = os.environ["APPFORGE_ANDROID_JAR"].strip()
    if os.environ.get("APPFORGE_PROJECTS_DIR"):
        cfg.projects_dir = os.environ["APPFORGE_PROJECTS_DIR"].strip()

    # 重新归一化
    cfg.base_url = normalize_base_url(cfg.base_url)
    if not cfg.projects_dir:
        cfg.projects_dir = str(default_projects_dir())
    cfg.projects_dir = str(Path(cfg.projects_dir).expanduser())
    cfg.max_steps = _as_int(cfg.max_steps, 60, 5, 300)
    cfg.max_tokens = _as_int(cfg.max_tokens, 16384, 512, 131072)
    cfg.timeout = _as_int(cfg.timeout, 180, 20, 900)
    cfg.thinking = _as_bool(cfg.thinking, False)
    cfg.auto_apk = _as_bool(cfg.auto_apk, True)
    cfg.allow_shell = _as_bool(cfg.allow_shell, True)
    cfg.storage_version = _as_int(cfg.storage_version, STORAGE_VERSION, 1, 99)
    return cfg


def save_config(cfg, path=None):
    path = Path(path) if path else config_path()
    ensure_dir(path.parent)
    try:
        os.chmod(str(path.parent), 0o700)
    except OSError:
        pass
    write_json(path, cfg.to_dict())
    try:
        os.chmod(str(path), 0o600)
    except OSError:
        pass
    return path


def project_meta_defaults(project, title=None, target="web"):
    project = Path(project).resolve()
    slug = slugify(project.name, "app")
    title = title or project.name
    return {
        "title": title,
        "slug": slug,
        "description": "",
        "target": target,
        "package": safe_package_name(slug),
        "version": "1.0.0",
        "theme_color": "#0F766E",
        "background_color": "#F8FAFC",
        "entry": "index.html" if target == "web" else "main.py",
        "icon": "icon.svg" if target == "web" else "",
        "created_at": now_iso(),
        "generator": "AppForge 1.1.2",
        "author": AUTHOR,
    }


def load_app_meta(project, create=False):
    project = Path(project).resolve()
    meta_path = project / APP_META_FILE
    data = read_json(meta_path, default=None)
    if not isinstance(data, dict):
        if not create:
            return project_meta_defaults(project)
        data = project_meta_defaults(project)
    merged = project_meta_defaults(project)
    merged.update({k: v for k, v in data.items() if v is not None})
    merged["title"] = str(merged.get("title") or project.name).strip()[:80]
    merged["target"] = "python" if str(merged.get("target", "web")).lower() == "python" else "web"
    merged["slug"] = slugify(str(merged.get("slug") or project.name), "app")
    merged["package"] = str(merged.get("package") or safe_package_name(merged["slug"])).strip()
    merged["theme_color"] = parse_hex_color(merged.get("theme_color"), "#0F766E")
    merged["background_color"] = parse_hex_color(merged.get("background_color"), "#F8FAFC")
    merged["version"] = str(merged.get("version") or "1.0.0")[:24]
    merged["entry"] = str(merged.get("entry") or ("main.py" if merged["target"] == "python" else "index.html"))
    merged["description"] = str(merged.get("description") or "")[:500]
    merged["author"] = str(merged.get("author") or AUTHOR)[:80]
    return merged


def save_app_meta(project, meta):
    return write_json(Path(project).resolve() / APP_META_FILE, meta)


def find_project(value=".", must_exist=True, projects_dir=None):
    """把用户给的路径/项目名解析成项目目录。"""
    path = Path(value).expanduser()
    search_dir = Path(projects_dir).expanduser() if projects_dir else default_projects_dir()
    candidates = []
    if path.is_absolute():
        candidates.append(path)
    else:
        candidates.append(Path.cwd() / path)
        if search_dir.exists():
            candidates.append(search_dir / path)
            # 允许只输入项目名
            for child in search_dir.iterdir():
                if child.is_dir() and child.name == path.name:
                    candidates.append(child)
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
        except OSError:
            continue
        if candidate.is_dir():
            if (candidate / APP_META_FILE).exists() or (candidate / "index.html").exists() or (candidate / "main.py").exists():
                return candidate
        elif candidate.is_file() and candidate.name == APP_META_FILE:
            return candidate.parent
    if must_exist:
        raise ConfigError("找不到项目：%s" % value)
    return (Path.cwd() / path).resolve()


def is_valid_package(package):
    return bool(re.match(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$", package or ""))


def is_safe_project_name(name):
    return bool(re.match(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$", name or ""))
