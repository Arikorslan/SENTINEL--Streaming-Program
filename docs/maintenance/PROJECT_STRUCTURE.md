# Project structure and upgrades

## Ownership map

```text
sentinel/
  README.md                  entry point and quick start
  setup/start-*              compatible OS launchers (.bat/.ps1/.sh)
  pyproject.toml             dependencies, version (from server/__init__.py), ruff/black/mypy/coverage config
  package.json               development-only eslint/prettier/VM-test tooling for the browser code
  server/
    __init__.py              __version__ (single source for backend, wheel and browser footer)
    app.py                   composition/lifecycle only
    runtime.py               shared engine and locks
    middleware.py            request safety/logging
    rtsp.py                  RTSP URL parsing/validation helpers (used by models.py)
    api/                     endpoint groups + README
    agents/                  push repository/decoder/worker + README
    web/                     index.html, app.css, js/ (9 browser modules) + README
    capture.py, acceleration.py, encoder.py  0.3.0 live capture, GPU detection, segment encoding
    engine.py, store.py, ...  stable core module paths
  desktop/                   Qt client split into main/network/streams/dialogs/live_view/camera_tile/
                             camera_admin/library/maintenance/settings_panel/devices_panel/theme + README
  agent/                     independent Python client + README
    config.py                JSON/INI and local token policy
    capture.py               isolated detection/capture child
    transport.py             authenticated outbound HTTPS
    main.py                  lifecycle/reconnect/logs
    scripts/, services/      explicit manual/optional startup
  scripts/                   manage.py (launchers), backup.py + README
    qa/                      real-browser (Playwright) and Qt release checks
  deploy/                    backend service/TLS/container templates + README
  tests/                     server/, desktop/, agent/ suites, web_ui_check.cjs + README
  docs/
    guides/                  task-oriented operator instructions
    reference/               architecture/security/settings/licensing
    maintenance/             upgrade/backup/release/verification/code quality
    reports/0.3.0/           current execution outputs, measurements and screenshots
    manual/                  PDF user manual and its source
```

### Why this boundary

Route groups are no longer one large `server/app.py`; browser code is split by feature into small modules, and the desktop client by panel. Existing core import paths stay stable to avoid breaking scripts/tests and data handling unnecessarily. The agent is intentionally independent of backend/UI dependencies. New behavior belongs in the responsible component, with a nearby README and focused tests—not another growing universal module.

## Upgrading 0.2.1 → 0.3.0

There is no database migration. Saved settings keep their values, and the new *Performance and GPU acceleration* fields start at safe defaults (`auto`, 15 fps live view). Existing users, cameras, device tokens, recordings and audit history keep working: this was verified by starting 0.3.0 on a 0.2.1 data directory, where all 0.2.1 recordings played back and range requests worked.

1. Stop the backend and back up the data directory and `credentials.key` as usual.
2. Extract 0.3.0 into a fresh source folder, point `SENTINEL_DATA` at your existing data, rerun the root setup script for your profile, and start the backend.
3. Reload open browser tabs so they load the new `live.js`. Restart the desktop app.
4. **Behind a reverse proxy:** live view now uses long-lived streaming responses. Caddy works as supplied. For nginx, see [Deployment → Live video streams through a proxy](../guides/DEPLOYMENT.md#live-video-streams-through-a-proxy-030).
5. **Optional, for GPU use:** install current GPU drivers and an FFmpeg build with hardware encoders. Then check *Settings → Performance / GPU status*. AI on an NVIDIA GPU needs a CUDA build of PyTorch. See [Performance and GPU](../guides/PERFORMANCE.md).
6. **Agents:** reinstalling is optional. 0.2.x agents keep working. A 0.3.0 agent may be configured for up to 15 fps, but values above 10 need backend 0.3.0, because older backends reject them with HTTP 422.

**Behaviour changes to know about:**
- "Finish segment now" closes the segment without restarting the camera. It returns HTTP 409 if the camera is not running.
- Recording segments are encoded in the background. A segment appears in Recordings when encoding finishes, usually within seconds.
- Camera FPS (motion/recording rate) now accepts 1–30.

If you copy 0.3.0 over an existing folder instead of using a fresh one, no files need deleting. `desktop/live_view.py` still exports `CameraCanvas`, which moved to `desktop/camera_tile.py`.

## Upgrading 0.2.0 → 0.2.1

0.2.1 is a maintenance release: there are no database, settings, API, agent-protocol or launcher changes, and existing data directories and device tokens keep working. Stop the backend, back up the data directory as usual, extract 0.2.1 into a fresh source folder (recommended; keep your data folder and `credentials.key` where they are and point `SENTINEL_DATA` at them), rerun the root setup script for your profile, and start the backend. Reload open browser tabs so they fetch the new `js/` modules. Agents do not need to be reinstalled; replacing their files with the 0.2.1 agent bundle is optional.

If you copy 0.2.1 over an existing 0.2.0 folder instead, delete these obsolete files afterwards: `server/web/app.js`, `server/web/agents.js`, the old flat `tests/test_*.py` files (tests now live in `tests/server|desktop|agent/`), `tests/web_approval_check.cjs`, `tests/web_agents_check.cjs`, and `scripts/browser_qa.py`, `scripts/session_browser_qa.py`, `scripts/settings_browser_qa.py`, `scripts/qt_smoke.py` (now in `scripts/qa/`). Stale copies are not served or imported, but the old tests would run twice and fail against the new layout.

## Upgrading 0.1.9 → 0.2.x

1. Stop the old backend and clients. Back up the **entire data directory**, credentials.key, settings, deployment environment and TLS configuration; test the backup. Do not rename or replace the data key.
2. Extract 0.2.x into a **fresh source folder**, not on top of old source. Preserve the original data folder separately and point the new installation to the same `SENTINEL_DATA` absolute path. If you used a relative/default data directory, migrate/copy it while stopped or use an explicit absolute path first.
3. Run the existing root setup script/profile to refresh the venv/package. Root launch commands and `server.app:app` still work. Remove stale `server/index.html` if manually overlaying; current assets live only in `server/web/` (`index.html`, `app.css`, `js/`).
4. Start the backend. Existing session migrations remain; a new `devices` table is added. Existing users/cameras/media remain. Check health, login, camera list, settings, approvals and recording playback before adding agents.
5. Update the HTTPS proxy's **scoped** frame-body limit (see `deploy/Caddyfile.example`). Do not make all JSON endpoints accept large uploads.
6. Enroll each authorized device in Devices. Install its own lightweight agent and one-time token locally. Start manually and confirm live view/status/recording before explicitly setting up Task Scheduler/systemd.
7. Record the installed commit/archive hash, Python/OpenCV/FFmpeg versions and hardware acceptance result.

## Rollback

Stop all agents and the backend first. Restore the matched **pre-upgrade data backup and old code/environment**, not only the code. Old versions do not understand `kind=agent` camera configurations. Never allow old/new backends to operate simultaneously on the same database/media. Device tokens present in a restored backup may become valid again; revoke/rotate credentials after recovery as appropriate.

## Development routine

Follow `tests/README.md` and [code quality](CODE_QUALITY.md): black, ruff, mypy, eslint/prettier and the full suite must pass before a change is merged. Keep frontend security policy and package-data declarations synchronized with asset changes. Test a built wheel and the separate agent ZIP, not just an editable checkout. Use an isolated dataset for synthetic media tests and never include real footage/credentials in deliverables.
