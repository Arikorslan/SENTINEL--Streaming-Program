# Backend/desktop installation and maintenance tooling

## Maintenance scripts
`manage.py` is the shared implementation behind the root `.bat`, `.ps1` and `.sh` wrappers. Keep those entry points and quote paths that contain spaces correctly (including Windows user names). Profile setup, dependency checks, backend/desktop launch and admin bootstrap belong here, not in GUI code or the device agent. Subprocesses run with `shell=False`; a test enforces this.

`backup.py` makes a manifest-bearing offline data backup after you confirm the server is stopped. It cannot itself prove the backend is stopped. Backups contain secrets and footage; keep them on protected, encrypted storage.

The webcam agent has its own scripts in `agent/scripts/`. Do not point its lightweight setup at the root backend requirements. Setup never installs startup tasks or services and never starts capture on its own.

## Release packaging

`python scripts/package_release.py [OUTPUT_DIR]` builds `Sentinel-CCTV-v<version>.zip` (whole project, including the PDF manual) and `Sentinel-Webcam-Agent-v<version>.zip`, each with a `.sha256` file. The version comes from `server/__init__.py`. Caches, `node_modules`, build output, local data, logs, keys and agent token/config files are never packaged.

## Real-browser and Qt QA (`qa/`)

Run these before a release, against a **disposable** backend, data directory and admin account. Never point them at production. They need `pip install playwright && python -m playwright install chromium` (plus PyQt6 for `qt_smoke.py`).

| Script | Checks |
|---|---|
| `qa/browser_qa.py` | Login; enroll and remove an intentionally unreachable camera; tabs; 390 px mobile overflow; logout |
| `qa/settings_browser_qa.py` | Settings load, cancel sends nothing, save unchanged, reload, host-approval cancel, recording diagnostics and self-test (needs FFmpeg) |
| `qa/devices_browser_qa.py` | Device register, one-time token clearing, real heartbeat, rotate (old token gets 401), revoke, remove |
| `qa/session_browser_qa.py` | Cookie-less operation in an iframe, reload persistence, session list, revoke others/current |
| `qa/live_browser_qa.py` | Live video really renders: every visible tile (up to 4) shows changing MJPEG frames, live view restarts after sign-out/sign-in, no JavaScript or CSP errors. Needs at least one online camera |
| `qa/qt_smoke.py` | Real Qt window with the seven expected tabs, plus an authenticated asynchronous request |

Environment:
- `QA_URL` (default `http://127.0.0.1:8765`), `QA_USER`, `QA_PASSWORD`.
- `qa/session_browser_qa.py` also needs `QA_ORIGIN` and `QA_BACKEND`. The backend must allow `QA_ORIGIN` in its allowed origins; that setting needs a restart.
- Set `QA_SCREENSHOT_DIR` to save screenshots. Without it, nothing is written to disk.

Some scripts expect a fresh database (for example, exactly two sessions in the session test). Run the session test first on a new data directory.

Before a release, also run the installer, launcher, backup and spaced-path regression tests. Keep the OS shell wrappers small and put cross-platform behaviour in Python. See [automated setup](../docs/guides/AUTOMATED_SETUP.md) and [maintenance](../docs/maintenance/MAINTENANCE.md).
