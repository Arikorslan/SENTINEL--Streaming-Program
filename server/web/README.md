# Browser dashboard

Plain HTML, CSS and JavaScript with no build step, bundler or CDN. Everything is served by `api/web.py`, which:

- Serves `index.html` and fills in the version from `server/__init__.py`.
- Serves `app.css`.
- Serves the files in `js/`. The allowlist is built at import time; request paths are never joined onto the filesystem.

## Modules (`js/`, loaded in this order with `defer`)

| File          | Owns                                                                                                                           |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `core.js`     | Shared state, authenticated `api()`/`postJson()`, session token fallback, DOM helpers (`$`, `element`, `notice`, `renderList`) |
| `session.js`  | Sign-in, sign-out and resetting every view when a session ends                                                                 |
| `live.js`     | Live video: up to 4 MJPEG streams per tab via `fetch`, snapshot fallback for the rest, stale-frame detection and retry         |
| `cameras.js`  | Incremental live grid (cards are reused, never rebuilt), camera controls and the add-camera form (with destination approval)   |
| `library.js`  | Recordings and playback, activity/audit lists, recording diagnostics, self-test and "Finish segment now"                       |
| `admin.js`    | Sessions, application logs, approved hosts, typed-confirmation data clearing                                                   |
| `settings.js` | Schema-driven Settings form, save/reload, deployment summary, Performance / GPU status                                         |
| `devices.js`  | Webcam-agent devices: register, rotate, revoke, remove, and the one-time token dialog                                          |
| `main.js`     | Tab navigation, periodic refresh, start-up (must stay last)                                                                    |

Each file starts with a one-line purpose comment, followed by a `/* global ... */` list of the functions it uses from earlier files. eslint (`no-undef`) fails if that list is incomplete.

## Rules

- Put fetched or user-supplied text in `textContent` (use `element()`), never in HTML strings.
- Every async reply checks the generation counter it started with: `sessionGeneration` for session/device replies, `generation` for camera cards. Late replies after sign-out are dropped.
- One-time device tokens are cleared as soon as the dialog closes and on sign-out. Never store them, log them or put them in a URL.
- The user session uses the HttpOnly cookie. Only when cookies are blocked does `core.js` keep a bearer token in tab-scoped `sessionStorage` (`sentinel.tab-session`); it is cleared on sign-out.
- CSP: same-origin scripts and styles, `blob:` media/images, no framing. Do not add inline handlers, inline scripts or external assets without a security review.

## Checks

```bash
npm ci && npm run lint && npm test        # eslint + prettier, then tests/web_ui_check.cjs (VM tests)
python -m pytest -q tests/server/test_browser_encoding.py
```

Before a release, also run the real-browser scripts in `scripts/qa/` (see `scripts/README.md`). Check:

- Admin/viewer tab permissions.
- Sign-out while requests are in flight.
- The mobile layout (390 px wide).
- That one-time tokens are cleared.
