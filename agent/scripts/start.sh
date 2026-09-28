#!/usr/bin/env sh
set -eu
umask 077
DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
CONFIG=${1:-"$DIR/config.json"}
exec "$DIR/.venv/bin/python" "$DIR/run.py" --config "$CONFIG"
