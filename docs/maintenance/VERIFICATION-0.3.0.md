# Sentinel 0.3.0 · verification and remaining limits

**Date:** 2026-10-04 · **Environment:** Linux x86-64 VM, 2 vCPU, **no GPU**; Python 3.13.14 and 3.11.17; FFmpeg 7.0.2 (static); MediaMTX 1.21.1; OpenCV 4.14.0; PyQt6; Chromium (Playwright 1.63). Exact versions: [`environment.json`](../reports/0.3.0/environment.json).
**Status:** a verified feature release of the reference implementation. It is **not a commercially certified or independently penetration-tested VMS/NVR**, and its GPU paths have **not been run on real GPU hardware**.

0.3.0 rebuilds the live-video path (continuous frame grabbing, MJPEG streaming, incremental UI), adds automatic GPU acceleration with CPU fallback, moves recording encoding to the background, makes a code-quality and cross-platform pass, and adds a PDF user manual. The database schema and device protocol are unchanged. Settings gain new fields with defaults.

## Checks actually completed

| Check | Result / exact scope |
|---|---|
| Full pytest suite | **256 passed, no skips** on Python 3.13 (with coverage) and on Python 3.11, with real FFmpeg and PyQt6. One upstream Starlette/httpx deprecation warning. [`pytest-py313-coverage.txt`](../reports/0.3.0/pytest-py313-coverage.txt), [`pytest-py311.txt`](../reports/0.3.0/pytest-py311.txt) |
| Coverage | **81.67%** of `server`, `desktop`, `agent` (0.2.1: 78.5%). The floor was raised from 75% to 80% |
| Formatting / lint / types | black clean; ruff clean (including `scripts/` and `docs/manual/tools/`) (E, W, F, B, BLE, I, UP, S, lines ≤ 100); **mypy 0 errors in 62 files** on 3.13 and 3.11 |
| Browser JavaScript | eslint + prettier clean on all 9 modules. VM tests run the real modules, including MJPEG parsing across every chunk split and malformed parts |
| Real browser end-to-end | Chromium against a fresh running backend, zero JavaScript exceptions in all four scripts (cookie-less session; devices lifecycle; camera enrol/remove, tabs, mobile; Settings). **New `live_browser_qa.py`:** against four RTSP cameras, 4/4 tiles render changing frames from MJPEG streams, live view restarts after sign-out/sign-in, no CSP errors; it fails (`[0, 0, 0, 0]`) when the pre-fix code is restored. [`browser-qt-streaming-qa.txt`](../reports/0.3.0/browser-qt-streaming-qa.txt) |
| Native desktop | Real PyQt6 offscreen window with seven tabs and an authenticated asynchronous request against the running backend |
| **Live streaming, end to end** | `scripts/qa/streaming_qa.py` against a real RTSP server (MediaMTX) carrying a 1280×720 25 fps H.264 test camera with the frame number drawn in the picture; recording on, 10 s segments, 45 s runs. **0.3.0:** 11.5–12.4 distinct fps; median delay ≈ 0.03 s over a direct OpenCV decoder; no drift; longest freeze ≤ 0.17 s; 0 decoder errors; 4/4 segments finalized. **0.2.1 on the same camera:** 3.9 fps; ≈ 12.1 s median delay growing by 13.9 s during the run; 5 decoder errors. [`streaming-measurements.json`](../reports/0.3.0/streaming-measurements.json), [procedure](../guides/PERFORMANCE.md#measuring-your-own-installation) |
| Server CPU | ≈ 26% of one core for that camera in 0.3.0 (repeat runs 25.8 / 26.1 / 26.6%; one 46.5% run under CPU contention was not reproducible), vs ≈ 10% in 0.2.1. 0.2.1 used less only because it fell behind, which caused its delay. Per-thread accounting showed streaming and snapshot modes cost the same |
| Stream slot release (real uvicorn) | Slot taken while open; released immediately on graceful close and within 10 ms of an abrupt TCP reset (RST); 4 parallel viewers take 4 slots and all are freed. [`stream-slot-release.json`](../reports/0.3.0/stream-slot-release.json) |
| Upgrade from 0.2.1 | 0.3.0 started on a data directory created and used by the real 0.2.1 build: login, settings preserved and new fields at defaults, settings re-save, audit history, **5/5 recordings from 0.2.1 decoded after download**, HTTP range 206. The console transcript was lost in a sandbox reset; the results are recorded here only |
| GPU fallback paths | No GPU is present. Every hardware encoder was probed by a real test encode and rejected (NVENC, QSV, V4L2 M2M listed but unusable). libx264 was selected in under 1 s. Decode `auto` → CPU. AI `auto` → CPU. Unit tests with fakes cover encoder order per OS, demotion after 3 failures, per-segment libx264 fallback, explicit-decoder retry on CPU, CUDA/MPS selection, and LGPL FFmpeg without libx264 |
| Real agent process | `python -m agent` 0.3.0: config check on 3.11 and 3.13; absent webcam → `no_camera`, no camera tile; clean SIGTERM exit with no orphan; token absent from output and log; no OpenCV warning flood. [`agent-process.txt`](../reports/0.3.0/agent-process.txt) |
| Wheel | Version 0.3.0, contains all 9 `server/web/js/*.js` modules, including `live.js` |
| Static security analysis | Bandit on server/desktop/agent: **0 high, 0 medium, 7 low**. The 0.2.1 six, plus the new background-encoder FFmpeg call; all are fixed-argument subprocess use without a shell, or the empty token assignment on sign-out. [`bandit.json`](../reports/0.3.0/bandit.json), re-run after the manual fixes |
| Dependency advisories | pip-audit: no known vulnerabilities in the pinned backend lock, the Linux desktop/PTZ lock (`--no-deps`) or the resolved agent requirements. 0.3.0 adds no dependency. `npm audit` (development tools): 0. Re-run after the manual fixes. Valid only for the scan date. [`audit.txt`](../reports/0.3.0/audit.txt), [`quality.txt`](../reports/0.3.0/quality.txt) |
| Maintainability | No function at complexity D or worse; average complexity A (3.5); **every file maintainability grade A** (the 0.2.1 report wrongly called `live_view.py`'s 15.7 grade A; radon's A band starts above 19; the file is now split and scores 26.1). [`metrics.md`](../reports/0.3.0/metrics.md) |
| PDF user manual | Built from the current code with real screenshots of the running browser and desktop apps, rendered by Chromium: 35 A4 pages, 27 screenshots, clickable contents and 49 PDF bookmarks. Camera pictures are simulated test feeds; every dashboard is a real screenshot. [`Sentinel-CCTV-User-Manual-0.3.0.pdf`](../manual/Sentinel-CCTV-User-Manual-0.3.0.pdf), [how it is built](../manual/README.md) |

## Defects found and fixed during this verification

- **Wall-clock timing:** frame freshness, motion cooldown, the AI interval and the device-status throttle used `time.time()`. A clock change could mark live cameras stale, or suppress or repeat motion alerts. They now use `time.monotonic()`, while stored timestamps stay wall-clock.
- **Runtime `assert`s** in the recording and AI paths would vanish under `python -O`. They are replaced with explicit guards.
- **LGPL FFmpeg builds** (common on Windows) have no libx264 but do have GPU encoders. Diagnostics reported them as "not ready" although recording worked. Readiness now uses a real encoder probe.
- **Agent log noise:** OpenCV printed warnings for every scan of an absent camera index.
- **Measurement pitfall (harness only):** FFmpeg ≥ 6.1 bursts the first 0.5 s with `-re`, which made the reference clock read negative delays. The procedure now uses `-readrate_initial_burst 0` and a direct-decoder reference run.
- **Found while photographing the running apps for the manual** (all fixed, with tests):
  - **Browser live view never started:** the feed loop checked whether the tile was on the page before the tile had been inserted, so tiles stayed on "Waiting for camera". Server-side streaming tests could not see this. Fixed in `live.js`; covered by a VM test and by the new real-browser `live_browser_qa.py`.
  - The Add-camera forms still offered the 0.2.x FPS range. Both dashboards now use 1–30, default 12, from the server schema (`test_form_limits.py`).
  - The desktop tab showed "Activity _alerts" because a single `&` is a Qt keyboard mnemonic. It now reads "Activity & alerts" (2 tests).
  - Desktop form dialogs were too narrow to read long fields. They now have a minimum width of 520 px.
  - Two inline `style` attributes were blocked by the Content Security Policy. They are replaced by a CSS class; the CSP was not weakened.
  - The browser Recordings view did not show which encoder made a clip, unlike the desktop. It does now.
- **Earlier in 0.3.0 development**, caught by tests and recorded for reviewers:
  - Adding `fflags;nobuffer` to the process-wide capture options broke local MP4 decoding, so it was removed permanently.
  - An unstarted streaming generator leaked a stream slot. It is now released on garbage collection as a backstop.
  - A live-rate cap dropped bunched agent frames.

## Not completed here: acceptance still required

- **Real GPU hardware:** NVIDIA/Intel/AMD on Windows, VA-API on Linux, V4L2 M2M on a Raspberry Pi 4, CUDA AI. Only the fallbacks and mocks were exercised.
- **Raspberry Pi 4 / ARM:** sustained multi-camera performance and thermals.
- Physical IP cameras and webcams (Hikvision main/sub-streams, USB on Windows and Linux, unplug/replug, privacy permissions).
- Windows PowerShell/Task Scheduler and native Windows playback. The Windows launcher fix for the "JOHN" user-name issue still needs confirmation on your PC.
- The supplied systemd template on a target host. A real HTTPS reverse proxy (Caddy/nginx) carrying live streams.
- Multi-viewer load over real networks, network-fault soak tests, real ONVIF PTZ.
- **Hosted GitHub Actions:** the workflow is supplied but has not run on GitHub.
- Independent penetration testing, a full native dependency/licence review, or any "zero vulnerabilities / no mistakes" guarantee.

## Known design limits

- Live view is MJPEG (reduced-resolution JPEGs). It is low-latency and firewall-friendly, but uses more bandwidth than H.264/WebRTC. There is no live audio.
- Staying live means decoding every camera frame. On CPU-only machines, use camera sub-streams.
- Webcam agents push JPEGs at up to 15 fps. Frames are dropped under load, and agents have no offline buffer.
- Recordings are reduced-resolution, silent and re-encoded, not the original stream. Do not use this as the sole evidentiary recorder.
- Run one backend process per data directory. At most 128 device registrations.

See the [release checklist](RELEASE_CHECKLIST.md), [performance guide](../guides/PERFORMANCE.md) and [agent guide](../../agent/README.md).
