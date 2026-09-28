#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo 'Run bash setup.sh first.' >&2
  exit 1
fi
umask 077
exec "$ROOT/.venv/bin/python" "$ROOT/scripts/manage.py" desktop "$@"
