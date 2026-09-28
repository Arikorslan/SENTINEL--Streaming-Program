#!/usr/bin/env sh
# Installs dependencies only. Does not register a service or start capture.
set -eu
umask 077
DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/python" -m pip install --upgrade pip
"$DIR/.venv/bin/python" -m pip install -r "$DIR/requirements.txt"
printf '\nInstalled. Configure a JSON/INI file and a private device.token before running.\n'
