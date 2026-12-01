#!/bin/sh
set -eu
if [ "$(uname -s)" != Darwin ]; then
  echo '首次安装目前仅支持 macOS。' >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
  echo '需要 Python 3.10 或更新版本才能启动配置向导。'
  echo '可从 Python 官方 macOS 安装包安装，安装完后重新运行此脚本。'
  printf '是否打开官方安装页面？输入 yes 打开 [no]: '
  read -r PYTHON_INSTALL_REPLY
  if [ "$PYTHON_INSTALL_REPLY" = yes ]; then
    open 'https://www.python.org/downloads/macos/'
  fi
  exit 1
fi
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec sh "$SCRIPT_DIR/cloud-download" setup "$@"
