#!/bin/sh
set -eu
if [ "$(uname -s)" != Linux ]; then
  echo 'This entry point is for Linux.' >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)'; then
  echo 'Install Python 3.10+ using your distribution package manager, then rerun.' >&2
  exit 1
fi
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec sh "$SCRIPT_DIR/cloud-download" setup "$@"
