#!/usr/bin/env bash
# Linux/Raspberry Pi installer. Never run pip against the system Python.
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
PROFILE=full
PYTHON=""
PORT=""
DATA_DIR=""
SERVER_URL=""
ADMIN=admin
SKIP_ADMIN=0
SYSTEM_MODE=ask
usage() {
  cat <<'HELP'
Usage: bash setup.sh [--profile full|server|desktop] [--python /path/to/python3]
  [--install-system-deps | --skip-system-deps] [--skip-admin]
  [--port 8000] [--data-dir /path] [--server-url https://server] [--admin name]
Default: full local installation. Pi/headless server: --profile server.
System package automation supports Debian/Ubuntu/Raspberry Pi OS (apt).
HELP
}
while (($#)); do
  case "$1" in
    --profile|--python|--port|--data-dir|--server-url|--admin)
      [[ $# -ge 2 ]] || { echo "Missing value for $1" >&2; exit 2; }
      case "$1" in
        --profile) PROFILE="$2";; --python) PYTHON="$2";; --port) PORT="$2";;
        --data-dir) DATA_DIR="$2";; --server-url) SERVER_URL="$2";; --admin) ADMIN="$2";;
      esac
      shift 2;;
    --install-system-deps) SYSTEM_MODE=yes; shift;;
    --skip-system-deps) SYSTEM_MODE=no; shift;;
    --skip-admin) SKIP_ADMIN=1; shift;;
    -h|--help) usage; exit 0;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2;;
  esac
done
[[ "$PROFILE" == full || "$PROFILE" == server || "$PROFILE" == desktop ]] || { echo 'Invalid profile' >&2; exit 2; }
trap 'echo "Setup stopped at line $LINENO. Resolve the error above and rerun; existing camera data is not deleted." >&2' ERR
umask 077
printf 'Sentinel 0.1.5 - local setup\nStop the backend/desktop before installing or upgrading.\n'
if [[ "$SYSTEM_MODE" == ask ]]; then
  if command -v apt-get >/dev/null 2>&1 && [[ -t 0 ]]; then
    read -r -p 'Install/verify Python, FFmpeg and required OS libraries using apt? [y/N] ' answer
    [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]] && SYSTEM_MODE=yes || SYSTEM_MODE=no
  else
    SYSTEM_MODE=no
    echo 'System dependencies not installed automatically. Use --install-system-deps on an apt-based host.'
  fi
fi
if [[ "$SYSTEM_MODE" == yes ]]; then
  command -v apt-get >/dev/null 2>&1 || { echo 'Automatic OS dependency installation supports apt only. Install equivalent OS packages manually.' >&2; exit 1; }
  SUDO=()
  if (( EUID != 0 )); then
    command -v sudo >/dev/null 2>&1 || { echo 'sudo is required for apt installation.' >&2; exit 1; }
    SUDO=(sudo)
  fi
  PACKAGES=(python3 python3-venv python3-pip)
  [[ "$PROFILE" == desktop ]] || PACKAGES+=(ffmpeg)
  if [[ "$PROFILE" != server ]]; then
    PACKAGES+=(libegl1 libopengl0 libxkbcommon0 libxkbcommon-x11-0 libdbus-1-3 libpulse0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0 libxcb-xkb1)
  fi
  "${SUDO[@]}" apt-get update
  "${SUDO[@]}" apt-get install -y "${PACKAGES[@]}"
fi
if (( EUID == 0 )); then echo 'WARNING: You are installing as root. Prefer a regular account and sudo only for OS packages.'; fi
supported_python() {
  "$1" -c 'import sys,struct; sys.exit(0 if (3,11)<=sys.version_info[:2]<=(3,13) and struct.calcsize("P")==8 else 1)' >/dev/null 2>&1
}
if [[ -n "$PYTHON" ]]; then
  supported_python "$PYTHON" || { echo 'Selected Python must be 64-bit Python 3.11-3.13.' >&2; exit 1; }
else
  for candidate in python3.13 python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && supported_python "$candidate"; then PYTHON="$(command -v "$candidate")"; break; fi
  done
  [[ -n "$PYTHON" ]] || { echo 'Install a 64-bit Python 3.11-3.13 interpreter and rerun with --python /path/to/python.' >&2; exit 1; }
fi
if [[ ! -x .venv/bin/python ]]; then "$PYTHON" -m venv .venv; fi
VENV="$ROOT/.venv/bin/python"
supported_python "$VENV" || { echo 'Existing .venv uses unsupported Python. Rename .venv (not sentinel-data) and rerun.' >&2; exit 1; }
"$VENV" -m pip install --upgrade pip setuptools wheel
case "$PROFILE" in full) SPEC='.[desktop,ptz]';; server) SPEC='.[ptz]';; desktop) SPEC='.[desktop]';; esac
"$VENV" -m pip install --prefer-binary -e "$SPEC"
ARGS=(scripts/manage.py init --profile "$PROFILE" --admin "$ADMIN")
[[ -z "$PORT" ]] || ARGS+=(--port "$PORT")
[[ -z "$DATA_DIR" ]] || ARGS+=(--data-dir "$DATA_DIR")
[[ -z "$SERVER_URL" ]] || ARGS+=(--server-url "$SERVER_URL")
(( SKIP_ADMIN == 0 )) || ARGS+=(--skip-admin)
"$VENV" "${ARGS[@]}"
"$VENV" scripts/manage.py doctor
printf '\nSetup complete. Use bash start-server.sh, then bash start-desktop.sh (if installed).\n'
printf 'Default local browser URL: http://127.0.0.1:8000\nRemote access needs a separate VPN/HTTPS configuration.\n'
