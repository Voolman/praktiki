#!/usr/bin/env sh
set -eu
BASE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PYTHONPATH="$BASE_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH
exec python3 "$BASE_DIR/src/main.py" "$@"
