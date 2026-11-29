#!/usr/bin/env bash
# AppForge 1.1.2 · 1503Dev 开发组
# 卸载 AppForge。默认保留配置和项目；--purge 会删除 1.1 数据与旧 1.0.0 数据。
grep -q $'\r' "$0" 2>/dev/null && sed -i 's/\r$//' "$0" && exec bash "$0" "$@" # crlf-guard
set -euo pipefail

INSTALL_DIR="${APPFORGE_INSTALL_DIR:-$HOME/.local/share/appforge}"
if [ -f "$INSTALL_DIR/.bin-dir" ]; then
  IFS= read -r SAVED_BIN_DIR < "$INSTALL_DIR/.bin-dir" || true
fi
BIN_DIR="${APPFORGE_BIN_DIR:-${SAVED_BIN_DIR:-${PREFIX:-$HOME/.local}/bin}}"
STORAGE_ROOT="${APPFORGE_STORAGE:-/storage/emulated/0/1503Dev/appforge}"
PURGE=0
ASSUME_YES=0

case "$INSTALL_DIR" in
  ""|"/"|"$HOME") echo "拒绝使用不安全安装目录：$INSTALL_DIR" >&2; exit 1 ;;
esac
case "$STORAGE_ROOT" in
  ""|"/"|"$HOME") echo "拒绝使用不安全数据目录：$STORAGE_ROOT" >&2; exit 1 ;;
esac

while [ $# -gt 0 ]; do
  case "$1" in
    --purge) PURGE=1 ;;
    --yes|-y) ASSUME_YES=1 ;;
    -h|--help)
      echo "用法: bash uninstall.sh [--yes] [--purge]"
      echo "  --purge  同时删除 AppForge 1.1 数据目录，以及旧 1.0.0 的配置/项目"
      exit 0
      ;;
    *) echo "未知参数: $1" >&2; exit 2 ;;
  esac
  shift
done

if [ "$ASSUME_YES" -ne 1 ]; then
  printf "卸载 AppForge 启动器与程序文件？[y/N] "
  read -r answer || true
  case "${answer:-N}" in
    y|Y|yes|YES) ;;
    *) echo "已取消。"; exit 0 ;;
  esac
fi

rm -f "$BIN_DIR/appforge"
rm -rf "$INSTALL_DIR"
echo "已删除程序文件和启动器。"

if [ "$PURGE" -eq 1 ]; then
  if [ "$ASSUME_YES" -ne 1 ]; then
    printf "同时删除配置和所有项目（不可恢复）？输入 PURGE 确认："
    read -r answer || true
    if [ "$answer" != "PURGE" ]; then
      echo "保留配置与项目。"
      exit 0
    fi
  fi
  rm -rf "$STORAGE_ROOT"
  rm -rf "$HOME/.config/appforge" "$HOME/.cache/appforge" "$HOME/appforge/apps"
  echo "已删除配置、缓存、日志、material 和项目目录。"
else
  echo "程序文件已删除；数据保留在："
  echo "  $STORAGE_ROOT"
  echo "  ~/.config/appforge（旧 1.0.0）"
  echo "  ~/appforge/apps（旧 1.0.0）"
fi
