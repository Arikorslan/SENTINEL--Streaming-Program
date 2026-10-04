# User manual (PDF)

**[Sentinel-CCTV-User-Manual-0.3.0.pdf](Sentinel-CCTV-User-Manual-0.3.0.pdf)**: 35 A4 pages covering:

- installation, sign-in and live view;
- adding cameras, recording and playback;
- activity and alerts, and webcam agents;
- the desktop dashboard;
- performance and GPU acceleration;
- settings and maintenance, sessions, logs and audit;
- troubleshooting and a quick reference.

It has clickable contents, PDF bookmarks and 27 screenshots.

## What is real and what is simulated

- **Real:** every dashboard screenshot comes from the shipped 0.3.0 code. A real backend ran with 4 RTSP cameras, real motion events, recordings encoded by FFmpeg, registered devices, sessions and audit entries. The browser screenshots were taken with Chromium (Playwright). The desktop screenshots come from the real PyQt6 `Client`, rendered offscreen.
- **Simulated:** the four camera *scenes* (driveway, front door, backyard, storeroom) are generated still images. They were published as live RTSP streams with a running timestamp and sensor noise. The driveway feed shows a car and a person for 6 s every 30 s, which produces genuine motion events. The token shown in the device-credential figure belongs to a throw-away demo database.
- **Not shown:** desktop video *playback*, because Qt's video widget cannot be captured on the offscreen platform; the browser playback figure is used instead. The demo computer has no GPU, so the status screenshots show CPU fallback.

## Layout

| Path | Contents |
|---|---|
| `source/manual.html` | Chapter text. `h1` = chapter, `h2` = section. Numbering, figure numbers and cross-references are automatic. |
| `images/` | Screenshots as optimised JPEGs (captured as PNG, converted by the builder). |
| `tools/capture_web.py` | Browser screenshots (Playwright, 1440×900 at 2×, plus a phone viewport). |
| `tools/capture_desktop.py` | Desktop screenshots (`QT_QPA_PLATFORM=offscreen`, `QT_SCALE_FACTOR=2`). |
| `tools/build_manual.py` | Builds the PDF: Chromium render in two passes (real page numbers in the contents), ReportLab running headers and footers, pypdf bookmarks and metadata. |

## Regenerating

These steps need the `test`/`desktop` extras plus `playwright`, `pypdf` and `reportlab`, and `python -m playwright install chromium`.

1. **Start a disposable backend.** Use a fresh `SENTINEL_DATA` folder, never your real data. Sign in with an `admin` account, add cameras, and let recordings and events accumulate for a few minutes.

   ```bash
   SENTINEL_DATA=/tmp/manual-data SENTINEL_COOKIE_SECURE=0 \
     SENTINEL_ORIGINS=http://127.0.0.1:8000 \
     python -m uvicorn server.app:app --host 127.0.0.1 --port 8000
   ```

2. **Capture the screenshots and build:**

   ```bash
   export MANUAL_URL=http://127.0.0.1:8000 MANUAL_PASSWORD='<admin and viewer password>'
   python docs/manual/tools/capture_web.py          # expects users admin and family (viewer)
   QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 python docs/manual/tools/capture_desktop.py
   python docs/manual/tools/build_manual.py         # converts new PNGs, writes the PDF
   ```

The version in the file name and on the cover comes from `server/__init__.py`. After changing UI text, update `source/manual.html` and recapture the affected screenshots.

## Defects found while producing the manual (fixed in 0.3.0)

Capturing real screenshots exposed six defects, all fixed before release:

1. **Browser live view did not start.** Tiles stayed on "Waiting for camera". A new tile's feed loop ran before the tile was attached to the page and stopped immediately.
2. **Add-camera FPS limits were stale.** Both forms capped FPS at 20 with a default of 8, although the API accepts 1–30 with a default of 12.
3. **A desktop tab label lost its ampersand.** "Activity & alerts" showed as "Activity _alerts", because Qt treats a single `&` as a mnemonic marker.
4. **Desktop dialogs were too narrow.** The sign-in and Add-camera dialogs truncated URLs.
5. **Inline styles were blocked by the CSP.** Two inline `style=""` attributes broke the page's own Content-Security-Policy.
6. **The browser did not show the recording encoder.** Recording diagnostics in the browser omitted it.

Regression tests cover items 1–4: `tests/web_ui_check.cjs`, `tests/server/test_form_limits.py` and `tests/desktop/test_desktop_login.py`.
