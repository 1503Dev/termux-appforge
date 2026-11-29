#!/usr/bin/env bash
# AppForge 1.1.2 · 1503Dev 开发组 · Termux 安装脚本
# 用法：bash install.sh [--yes] [--prefix /path/to/prefix]
grep -q $'\r' "$0" 2>/dev/null && sed -i 's/\r$//' "$0" && exec bash "$0" "$@" # crlf-guard
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ASSUME_YES=0
PREFIX_ARG=""

while [ $# -gt 0 ]; do
  case "$1" in
    --yes|-y) ASSUME_YES=1 ;;
    --prefix)
      shift
      PREFIX_ARG="${1:-}"
      ;;
    --prefix=*) PREFIX_ARG="${1#--prefix=}" ;;
    -h|--help)
      echo "用法: bash install.sh [--yes] [--prefix /path/to/prefix]"
      echo "  --yes       自动确认安装 Python（仅 Termux）"
      echo "  --prefix    Termux PREFIX，默认 \$PREFIX 或 ~/.local"
      exit 0
      ;;
    *)
      echo "未知参数: $1" >&2
      exit 2
      ;;
  esac
  shift
done

if [ -n "$PREFIX_ARG" ]; then
  PREFIX="$PREFIX_ARG"
fi
PREFIX="${PREFIX:-$HOME/.local}"
BIN_DIR="${APPFORGE_BIN_DIR:-$PREFIX/bin}"
INSTALL_DIR="${APPFORGE_INSTALL_DIR:-$HOME/.local/share/appforge}"

say() { printf '%s\n' "$*"; }
fail() { printf '错误：%s\n' "$*" >&2; exit 1; }

case "$INSTALL_DIR" in
  ""|"/"|"$HOME") fail "拒绝使用不安全安装目录：$INSTALL_DIR" ;;
esac

if [ ! -d "$ROOT/appforge" ]; then
  echo "错误：找不到 $ROOT/appforge，请在项目根目录运行本脚本。" >&2
  exit 1
fi

say "AppForge 1.1.2 · 1503Dev 开发组"
say "  项目目录: $ROOT"
say "  安装目录: $INSTALL_DIR"
say "  启动器:   $BIN_DIR/appforge"
say "  数据目录: ${APPFORGE_STORAGE:-/storage/emulated/0/1503Dev/appforge}"
say ""

if ! command -v python3 >/dev/null 2>&1; then
  if command -v pkg >/dev/null 2>&1; then
    say "未找到 python3。需要通过 Termux 安装 Python。"
    if [ "$ASSUME_YES" -ne 1 ]; then
      printf "运行 pkg install -y python ca-certificates？[Y/n] "
      read -r answer || true
      case "${answer:-Y}" in
        n|N|no|NO) fail "已取消。请先运行：pkg install -y python ca-certificates" ;;
      esac
    fi
    pkg install -y python ca-certificates
  else
    fail "未找到 python3，请先安装 Python 3.8+。"
  fi
fi

python3 - <<'PY' || fail "Python 版本过低，需要 3.8+。"
import sys
raise SystemExit(0 if sys.version_info >= (3, 8) else 1)
PY

mkdir -p "$INSTALL_DIR" "$BIN_DIR" 2>/dev/null || true
if [ ! -w "$BIN_DIR" ]; then
  BIN_DIR="$HOME/.local/bin"
  mkdir -p "$BIN_DIR"
  say "提示：$PREFIX/bin 不可写，启动器改放到 $BIN_DIR"
fi

rm -rf "$INSTALL_DIR/appforge"
mkdir -p "$INSTALL_DIR"
cp -R "$ROOT/appforge" "$INSTALL_DIR/appforge"
for name in README.md LICENSE CHANGELOG.md; do
  if [ -f "$ROOT/$name" ]; then
    cp "$ROOT/$name" "$INSTALL_DIR/$name"
  fi
done
if [ -d "$ROOT/docs" ]; then
  rm -rf "$INSTALL_DIR/docs"
  cp -R "$ROOT/docs" "$INSTALL_DIR/docs"
fi

# 清除可能由 Python 生成的缓存，避免复制旧字节码
find "$INSTALL_DIR/appforge" -type d -name "__pycache__" -prune -exec rm -rf {} + 2>/dev/null || true

cat > "$BIN_DIR/appforge" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$INSTALL_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m appforge "\$@"
EOF
chmod 755 "$BIN_DIR/appforge"
printf '%s\n' "$BIN_DIR" > "$INSTALL_DIR/.bin-dir"

say ""
say "验证安装..."
PYTHONPATH="$INSTALL_DIR" python3 -m appforge version

OLD_CONFIG="$HOME/.config/appforge/config.json"
OLD_PROJECTS="$HOME/appforge/apps"
if [ -f "$OLD_CONFIG" ] || [ -d "$OLD_PROJECTS" ]; then
  say ""
  say "检测到 AppForge 1.0.0 数据："
  if [ -f "$OLD_CONFIG" ]; then say "  配置: $OLD_CONFIG"; fi
  if [ -d "$OLD_PROJECTS" ]; then say "  项目: $OLD_PROJECTS"; fi
  say ""
  say "1.1.2 默认使用 /storage/emulated/0/1503Dev/appforge。"
  say "首次运行 appforge 会自动复制旧数据；也可以先预演："
  say "  appforge migrate --dry-run"
  say "确认后运行："
  say "  appforge migrate"
  say "旧数据不会被删除，可回滚到 1.0.0。"
fi

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    say ""
    say "注意：$BIN_DIR 不在 PATH 中。把下面一行加入 ~/.bashrc："
    say "  export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac

say ""
say "安装完成。下一步："
say "  appforge setup                 # 配置 DeepSeek API Key"
say "  appforge paths                 # 查看 1.1.2 数据目录"
say "  appforge demo                  # 生成内置示例"
say "  appforge new \"你的应用想法\"    # 让 Agent 自动制作"
say "  appforge doctor                # 检查环境"
say ""
say "在 Termux 中构建 APK 还需要："
say "  appforge setup-apk             # 安装 openjdk/aapt2/dx/apksigner 并下载 android.jar"
