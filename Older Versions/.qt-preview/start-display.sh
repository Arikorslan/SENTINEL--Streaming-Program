#!/usr/bin/env bash
set -euo pipefail
exec Xvfb :99 -screen 0 1440x960x24 -nolisten tcp -auth /home/user/.qt-preview/Xauthority
