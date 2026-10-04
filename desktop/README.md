# Native PyQt6 dashboard

Launch it with the root helpers, `sentinel-desktop`, or `python -m desktop.main`. Do not run the module files directly. The backend URL is configurable. The dashboard captures no local cameras; agent webcams appear through the same redacted camera/snapshot API as every other camera.

## Modules

| File | Owns |
|---|---|
| `main.py` | `Client` main window: sign-in/out, asynchronous `request()`, tab wiring, live-view refresh |
| `streams.py` | Live video: up to 4 MJPEG streams (`MjpegParser`, `LiveStreams`), snapshot fallback and retry |
| `network.py` | Request building, timeouts, error text, backend-URL rules (no widgets) |
| `dialogs.py` | Reusable modal dialogs (login, add camera, hosts, text viewer) and table helpers |
| `live_view.py` | Four-slot 2×2 camera wall and full view; widgets only, no networking |
| `camera_tile.py` | Scaled camera canvas and grid tile with its LIVE / UNAVAILABLE / GPU badge |
| `camera_admin.py` | Admin camera enrollment and destination approvals |
| `library.py` | Recordings/activity tables and local playback |
| `maintenance.py` | Admin data clearing, recording diagnostics, self-test and Performance / GPU status |
| `settings_panel.py` | Admin Settings tab built from the backend's schema |
| `devices_panel.py` | Admin webcam-agent devices: register, rotate, revoke, remove, one-time token dialog |
| `theme.py` | Application style sheet |

Panels receive the `Client` and call `client.request(path, method, body, done)`. They never create their own network objects.

## Rules

- Keep GUI work on the Qt thread and all network work asynchronous.
- Replies are matched against `Client.generation`. Anything that arrives after sign-out is dropped.
- Copy field values out of a dialog before it closes. Never touch deleted widgets in callbacks (this was the 0.1.2 login fix).
- Clear camera and device state on sign-out.
- The backend enforces all permissions even when the UI hides an action.
- Device credentials are shown only after registration or rotation. The read-only field is cleared before its dialog is deleted. Never put them in QSettings, crash reports, command-line arguments or URLs.
- Deleting a device keeps its finalized recordings; say so in confirmation dialogs.

## Checks

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/desktop
QA_URL=... QA_USER=... QA_PASSWORD=... QT_QPA_PLATFORM=offscreen python scripts/qa/qt_smoke.py
```

Linux offscreen tests do not qualify a Windows desktop, camera drivers or video playback. On the target OS, test with:
- Valid HTTPS.
- Session expiry and revoked devices.
- Grid/full-view transitions.
- Real recordings.
- Stop/start behaviour.

See [client installation](../docs/guides/AUTOMATED_SETUP.md) and [agent deployment](../agent/README.md).
