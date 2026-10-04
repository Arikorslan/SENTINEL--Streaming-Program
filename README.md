# Sentinel CCTV
### Private camera operations · web + native PyQt6

**Version 0.3.0: smooth real-time live view, automatic GPU acceleration, a code-quality pass, and a PDF user manual.**

**Developed by Ariko & Arena**

New users: start with the **[PDF user manual](docs/manual/Sentinel-CCTV-User-Manual-0.3.0.pdf)**. Then see the [documentation map](docs/README.md), [project structure / upgrade guide](docs/maintenance/PROJECT_STRUCTURE.md), and [standalone agent setup](agent/README.md). Existing root launchers and data paths remain supported. Back up data and stop the backend before upgrading; use a fresh source folder and preserve your data key.

### New in 0.3.0
- **Live view is real-time and smooth.** Each camera is read continuously at its own speed, so pictures no longer fall behind. Measured on the same camera: delay dropped from about 12 s to about 0.03 s, with no decoder errors. Tiles receive a continuous MJPEG stream at up to 15 fps by default (configurable 1–30) instead of about 4 polled snapshots per second. Browsers and the desktop fall back to snapshots automatically. See [Performance and GPU](docs/guides/PERFORMANCE.md).
- **Automatic GPU acceleration with safe CPU fallback.** Covers Direct3D 11 / VA-API / Quick Sync video decoding, NVENC / QSV / AMF / VA-API / Raspberry Pi V4L2 recording encoders (verified by a real test encode, with per-segment fallback to libx264) and CUDA for AI. New **Settings → Performance and GPU acceleration** controls and a **Performance / GPU status** report are in both dashboards. GPU-decoded cameras are marked on their tiles.
- **Recording no longer freezes live view.** Segments are encoded in the background, and "Finish segment now" no longer restarts the camera.
- **Webcam agents** may send up to 15 fps (needs backend 0.3.0; older agents and backends keep working at up to 10 fps).
- **Code quality:**
  - monotonic clocks for all timing;
  - no runtime `assert`s;
  - diagnostics recognise LGPL FFmpeg builds that have only GPU encoders;
  - quieter agent logs;
  - smaller functions (no complexity grade D; every file maintainability grade A);
  - 256 tests on Python 3.11 and 3.13, with the coverage floor raised to 80%.
- **Fixes found while photographing the apps for the manual:** browser live tiles could stay on "Waiting for camera"; Add-camera forms offered the old FPS range; the desktop tab label "Activity & alerts" showed a stray underscore; desktop dialogs were too narrow; two inline styles were blocked by the Content Security Policy; the browser Recordings view did not show the encoder. A new real-browser release check (`scripts/qa/live_browser_qa.py`) confirms video appears in every tile.
- **[PDF user manual](docs/manual/Sentinel-CCTV-User-Manual-0.3.0.pdf)** with screenshots of the current app.
- No data migration. Settings gain new fields with safe defaults, and the device protocol is unchanged. See the [upgrade notes](docs/maintenance/PROJECT_STRUCTURE.md#upgrading-021--030).

### New in 0.2.1 (maintenance)
- Browser code rewritten as 8 small, documented modules in `server/web/js/` (previously two files with lines up to 1,695 characters). The desktop client is split into focused panel modules.
- The three most complex functions (RTSP parsing, agent config loading, JPEG dimension parsing) were broken up. No function remains at complexity grade D or worse.
- Type hints throughout (mypy clean), narrower exceptions, consistent formatting (black, ruff, eslint, prettier), and a 75% coverage floor, all enforced in CI on Python 3.11 and 3.13.
- Tests reorganised into `tests/server`, `tests/desktop` and `tests/agent` (195 passing). Real-browser and Qt release checks live in `scripts/qa/`.
- The browser footer now shows the real version, taken from `server/__init__.py`.
- Upgrading from 0.2.0 needs no data migration or agent reinstall; see the [upgrade notes](docs/maintenance/PROJECT_STRUCTURE.md).

### New in 0.2.0
- Focused API routers; separate HTML/CSS/JavaScript source assets; component-local maintenance READMEs.
- Independently installable, headless webcam agent with JSON **or** INI IP/port configuration.
- Authenticated outbound HTTPS, per-device revocable tokens, automatic first-camera detection, no-camera status without video, bounded queues and reconnect handling.
- Admin Devices management in both browser and PyQt; pushed feeds use existing live view, motion/AI and recording controls.
- Explicit manual launch plus optional Windows Task Scheduler / Linux systemd instructions. Setup alone does not start capture.

Use only on owner-authorized devices with their users’ knowledge. See [current verification and limitations](docs/maintenance/VERIFICATION-0.3.0.md); this remains a reference platform, not a commercially certified NVR.

A shared Python backend for mixed RTSP IP cameras and server-attached USB webcams, with a dark browser dashboard and a native PyQt6 client. There are no demo camera feeds, default passwords, cloud accounts, or required third-party web assets.

> **Read before commercial use:** this delivery implements a useful foundation, not every capability of an enterprise VMS. PTZ/AI adapters require optional dependencies and real-device acceptance testing. The current decoded recording pipeline can have gaps and does not preserve original quality, audio, or accurate variable-rate timing. Do not use it as your sole security or evidentiary recorder. See [readiness and test report](docs/maintenance/VERIFICATION-0.3.0.md) and [commercial licensing](docs/reference/COMMERCIAL.md).

## Login/session update (0.1.1)

The web client now supports blocked-cookie previews, session inventory/revocation and rotating JSON application logs. See [session and logging guide](docs/guides/SESSIONS_AND_LOGGING.md). Existing 0.1.0 databases receive an additive session-metadata migration at startup.

## RTSP URL support (0.1.3)

Both **Add camera** forms now accept a complete `rtsp://` URL, including optional embedded username/password, custom port and query parameters. Paste it into **RTSP URL** and give the camera a name; there is no need to split it into IP/path fields. LAN IPs covered by configured networks work directly. New hostnames/public IPs trigger an administrator approval prompt; no environment-variable edit is needed. See [destination approvals](docs/guides/DESTINATION_APPROVALS.md). See [RTSP URL guide](docs/guides/RTSP_URLS.md) for examples, encoding, precedence and security restrictions.

## PyQt6 four-camera wall (0.1.5)

The native client now displays **four equal slots in a 2×2 grid**. Empty slots and failed feeds display **Unavailable**. Click a populated tile (or its expand arrow) to open one full-view feed; use **Back to grid** or **Escape** to return to the same page. Additional cameras use Previous/Next grid pages. Recording, motion/AI and PTZ controls are in the selected-camera view. See [camera grid guide](docs/guides/CAMERA_GRID.md).

## Included

- Shared FastAPI backend; SQLite metadata and disk media storage.
- IP camera enrollment by IP + port + RTSP path, with optional username/password.
- Hikvision substream path prefilled; arbitrary validated paths for other RTSP models.
- Server-connected USB/built-in camera capture by device index.
- Authenticated real-time live view (MJPEG streams with snapshot fallback) in web and Qt; reconnect attempts for offline cameras.
- Automatic GPU decoding, GPU recording encoders and CUDA AI where available, with CPU fallback.
- Optional ONVIF pan/tilt/zoom with bounded movement and stop commands.
- Continuous approximately 60-second segments, background FFmpeg H.264 finalization (GPU or CPU), playback and HTTP range requests.
- Frame-difference motion events; optional local YOLO person/car/motorcycle/bus/truck inference.
- Recording/motion/AI switches, camera deletion, status indicators, event history.
- Admin/operator/viewer roles; Argon2 password hashes; encrypted camera configuration.
- Eight-hour revocable opaque sessions, HttpOnly browser cookies, CSRF/origin checks, camera IP allowlists and audit history.
- Retention/soft storage quota cleanup, health endpoint, tests and operations documentation.

## Recommended: automated installation (0.1.2)

**Windows:** stop the previous backend/desktop, extract this update over the existing project (preserve `sentinel-data` and `credentials.key`), and double-click **`setup.bat`**. It runs `setup.ps1`, creates `.venv`, installs the full local profile and prompts for a new admin only if one does not already exist. It offers to install missing Python/FFmpeg through winget with your permission.

Then double-click **`start-server.bat`**, keep that window open, and double-click **`start-desktop.bat`**. The browser URL defaults to `http://127.0.0.1:8000`.

**Linux / Raspberry Pi:** run `bash setup.sh --profile server --install-system-deps` for a headless backend, then `bash start-server.sh`. On a Linux desktop, choose `--profile full` and use `bash start-desktop.sh` as well.

No virtual-environment activation or direct execution of package files is needed. These are local-development launchers, not a public HTTPS deployment or system service. See [automated setup guide](docs/guides/AUTOMATED_SETUP.md) for all options, remote-client setup and upgrade precautions.

The 0.1.2 desktop fix prevents login callbacks from touching deleted QLineEdit widgets. The `qt.multimedia.ffmpeg: Using Qt multimedia...` startup message is informational.

## requirements.txt

A standard `requirements.txt` is included at the project root. It installs the local project and reads backend dependencies from `pyproject.toml`, including **argon2-cffi** (whose Python import is `argon2`). Run it from the extracted `sentinel` directory, not from a directory containing only the requirements file:

```bash
python -m pip install -r requirements.txt
# Optional desktop client and ONVIF controls:
python -m pip install -e ".[desktop,ptz]"
```

## Quick start — Linux / Raspberry Pi OS (64-bit)

Use **Python 3.11–3.13**; this build was actually tested on Python 3.13 Linux x86-64. Other target platforms still need acceptance testing. Prefer a virtual environment and a dedicated unprivileged service account.

```bash
sudo apt update
sudo apt install python3-venv ffmpeg
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[test,ptz]'
export SENTINEL_DATA="$PWD/sentinel-data"
sentinel-admin admin   # asks for a new password; no built-in credentials

# LOCAL DEVELOPMENT ONLY — not remote access
export SENTINEL_COOKIE_SECURE=0
export SENTINEL_ORIGINS=http://127.0.0.1:8000
python -m uvicorn server.app:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Open **http://127.0.0.1:8000**, sign in, and add a camera. Do not use `--reload` with cameras or more than one server worker. `requirements.lock` pins the backend dependency resolution for **Linux/Python 3.13**; use it there with `pip install -r requirements.lock` followed by `pip install --no-deps -e .`. Regenerate and audit platform-specific locks for Windows, ARM64 and other Python versions. The lock is not a cross-platform compatibility promise.

### Windows PowerShell

Install Python 3.11–3.13 and a trusted FFmpeg distribution; ensure `ffmpeg -version` works in the same terminal that starts the service.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test,ptz,desktop]"
$env:SENTINEL_DATA = "$PWD\sentinel-data"
sentinel-admin admin
$env:SENTINEL_COOKIE_SECURE = "0" # loopback development only
$env:SENTINEL_ORIGINS = "http://127.0.0.1:8000"
python -m uvicorn server.app:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Allow camera access for desktop applications in Windows privacy settings. Do not disable TLS verification to make the desktop connect.

### PyQt6 desktop client

```bash
python -m pip install -e '.[desktop]'
sentinel-desktop
```

Start the backend separately. The desktop login requests a backend HTTPS address, your Sentinel username, and password. Only loopback development URLs may use plain HTTP. Credentials are not saved by the desktop; session tokens remain in memory. Qt needs a graphical session and platform libraries; on Debian these may include `libxkbcommon0`, `libegl1`, `libopengl0`, `libdbus-1-3`, `libpulse0`, and XCB libraries for X11. Playback codecs depend on the deployed Qt build.

A desktop webcam is available when the **backend is running on that desktop**. A backend on a Raspberry Pi cannot automatically access a webcam on a different PC. Remote USB-camera publishing and multi-backend federation are not implemented.

## Remote access

**Recommended: a private WireGuard/Tailscale VPN plus HTTPS.** Keep cameras and RTSP off the public internet. The VPN connects clients to the server; the server reaches cameras through its LAN/VLAN or a site-to-site VPN. Use a valid trusted TLS certificate and set `SENTINEL_ORIGINS` to the exact HTTPS address, including a non-default port. Leave `SENTINEL_COOKIE_SECURE=1`.

See [deployment](docs/guides/DEPLOYMENT.md) for TLS, Linux services, Docker and Windows guidance. VPN provisioning is an operator task, not an automatic feature of this software.

## Documentation

| Guide | Contents |
|---|---|
| [PDF user manual](docs/manual/Sentinel-CCTV-User-Manual-0.3.0.pdf) | Illustrated step-by-step guide for operators and administrators |
| [User guide](docs/guides/USER_GUIDE.md) | Camera setup, Hikvision, USB, controls, recording and troubleshooting |
| [Performance and GPU](docs/guides/PERFORMANCE.md) | Live-view smoothness, GPU acceleration per platform, tuning, measurements |
| [Architecture & API](docs/reference/ARCHITECTURE.md) | Modules, data flow, API contract, extension points |
| [Deployment](docs/guides/DEPLOYMENT.md) | Environment variables, VPN/TLS, Windows/Linux/Pi, Docker |
| [Security](docs/reference/SECURITY.md) | Threat model, implemented safeguards, remaining risks |
| [Maintenance](docs/maintenance/MAINTENANCE.md) | Backup/restore, upgrades, monitoring, incident response |
| [Readiness & tests](docs/maintenance/VERIFICATION-0.3.0.md) | What was actually verified and what was not |
| [Commercial considerations](docs/reference/COMMERCIAL.md) | PyQt6, AI model, codec licensing and release gates |

## Project layout

```text
server/
  __init__.py     version (single source)
  app.py          composition root and lifecycle
  api/            focused auth/camera/library/settings/device routers
  agents/         scoped push credentials, JPEG validation, source adapter
  web/            index.html, app.css and js/ (9 browser modules)
  config.py       environment-backed settings
  models.py       typed validation and camera-network restriction
  rtsp.py         RTSP URL parsing helpers
  security.py     password hashing, encryption, sessions, audit
  store.py        SQLite schema and transaction context
  engine.py       camera workers: live frames, motion/AI, recording, retention
  capture.py      continuous frame grabber (always the newest frame)
  acceleration.py GPU decode/encode/AI detection with CPU fallback
  encoder.py      background segment encoding queue
  ptz.py          optional ONVIF bounded-move adapter
  cli.py          initialize/create/reset a user locally
desktop/          native asynchronous Qt client, one module per panel
agent/            independent headless webcam client, config and startup
tests/            server/, desktop/, agent/ suites and browser VM tests
deploy/           Dockerfile, systemd example, Caddy example
scripts/          launcher/backup tooling; qa/ real-browser and Qt checks
docs/             PDF manual, guides, reference, maintenance and current reports
pyproject.toml    dependencies, entry points, ruff/black/mypy/coverage config
package.json      development-only eslint/prettier tooling (Node is not needed to run Sentinel)
requirements.lock Linux/Python 3.13 backend resolution
```

## Run checks

```bash
python -m pip install -e ".[dev,desktop]"
black --check server desktop agent tests scripts && ruff check server desktop agent tests scripts && mypy
QT_QPA_PLATFORM=offscreen python -m pytest -q -rs --cov
npm ci && npm run lint && npm test          # browser JavaScript (development only)
python -m pip install pip-audit && python -m pip_audit -r requirements.lock
```

See [code quality](docs/maintenance/CODE_QUALITY.md) for the conventions these checks enforce.

The media integration test is skipped if FFmpeg is unavailable. A passing mocked API test is **not** proof of camera compatibility. Do not collect footage you are not authorized to access; apply local privacy, consent, retention and data-protection requirements.

## Shared Settings (0.1.7)
An admin-only Settings tab is available in both dashboards: camera limits, recording quota/retention, session lifetime, new-camera feature defaults, and exact host/IP approvals. Saved values persist on the backend. Sensitive deployment configuration remains read-only. See the [Settings and maintenance guide](docs/guides/SETTINGS.md).

## Windows browser encoding fix (0.1.8)
HTML and JS/CSS assets are explicitly read as UTF-8, avoiding UnicodeDecodeError on Windows installations with legacy default encodings.

## Detailed controls, maintenance and recording diagnostics (0.1.9)
37 shared settings now include camera CIDRs, capture/detection/recording controls and staged deployment changes. Both dashboards have refresh access on every tab. Separate typed confirmations clear application logs, activity/alerts or finalized recordings without clearing security audit history. See [Settings](docs/guides/SETTINGS.md), the [complete inventory](docs/reference/SETTINGS_INVENTORY.md), and [empty-recording troubleshooting](docs/guides/RECORDING_TROUBLESHOOTING.md). Windows UTF-8 and spaced-path launcher fixes are included.
