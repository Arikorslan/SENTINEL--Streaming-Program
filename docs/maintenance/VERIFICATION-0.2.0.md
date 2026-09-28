# Sentinel 0.2.0 · verification and remaining limits

**Date:** 2026-09-28 · **Environment:** Linux x86-64, Python 3.13.14  
**Status:** verified reference implementation for supervised deployment and target-device acceptance; **not a commercially certified or independently penetration-tested VMS/NVR**.

## Checks actually completed

| Check | Result / exact scope |
|---|---|
| Full pytest regression suite | **193 passed, no skips** with a real FFmpeg executable available; one upstream Starlette/httpx test-client deprecation warning |
| Python source | Compileall passed for server, desktop, agent and tests; new modules formatted for readability |
| Existing browser approval flow | Real form handler tested for cancel, confirm and previously approved targets |
| Device credential UI | JavaScript tests for immediate close clearing and rejection of stale/logged-out responses; independent session generation avoids invalidating token replies on camera refresh |
| Browser end-to-end | Real Chromium against isolated running backend: login, Devices enrollment, token close/clear, actual no-camera heartbeat, refresh, rotation rejecting old credential, revoke, remove and logout; zero page JavaScript exceptions |
| Native desktop | Real PyQt6 offscreen window and asynchronous backend request: Devices admin visibility/table, session clearing hides/reset panel and dismisses/clears an open one-time token dialog |
| Real Linux agent process | Standalone launcher against isolated loopback backend: authenticate before probing, absent `/dev/video15` produces no-camera status, no video/camera enrollment, SIGTERM exits cleanly, token absent from output/log |
| Agent process failure boundary | Reproduced and fixed a shutdown deadlock found during real no-camera probing; now uses a lock-free stop flag and bounded fixed shared-memory frame slot. Regression test kills a spawned process while it owns the frame lock and confirms the parent read never blocks |
| Push integration | Synthetic JPEG uploads through real endpoint → actual worker → authenticated snapshot, motion event, actual OpenCV/FFmpeg finalized MP4 and authenticated video retrieval; pause clears snapshot and finalizes segment |
| Authentication/security regression | Device/user token separation; admin-only enrollment; hashed device tokens; revoked/replaced in-flight token recheck; camera deletion revokes linked device; malformed/oversized JPEG and request limits; no-camera status does not consume camera capacity |
| Agent config/lifecycle | JSON/INI equivalence; bounds/unknown-key rejection; remote HTTPS requirement; owner-only Linux token permissions; capture disabled/no-camera never uploads; rejected credential never opens webcam; transport failure releases camera; bounded probe retries |
| Static security analysis | Bandit: **zero medium/high**, six low findings reviewed below |
| Python dependency advisory scans | No known vulnerabilities reported for resolved standalone-agent requirements, fully pinned backend lock, or fully pinned Linux desktop/PTZ lock at scan time; see scope below |
| Packaging | Final wheel and full/separate source archives checked for required modules/assets; standalone launcher/config validation checked from a separately extracted bundle; secrets/runtime files excluded |
| Local documentation/shell checks | Local Markdown links resolved; agent POSIX launch/setup shell syntax checked. PowerShell/systemd target execution remains unverified |

Execution outputs and screenshots are in [`../reports/0.2.0/`](../reports/0.2.0/). Screenshots depict QA **no-camera** devices, not a claimed real webcam feed. Earlier screenshots/audits under `archive/0.1.9` are historical and not current validation.

## Static findings and advisory-scan scope

The six Bandit low findings concern an empty desktop token assignment (clearing a session), subprocess imports, and controlled FFmpeg invocations. FFmpeg is invoked without a shell, with bounded timeouts and generated local media paths. Trusted executable ownership/PATH and native codec updates remain operational requirements. No finding count proves absence of vulnerabilities.

The first full backend dependency-resolution audit attempt failed because the package index timed out. The subsequent scan used `--disable-pip --no-deps` on the **fully pinned, complete** backend lock, then the desktop/PTZ lock, and succeeded. This checks the explicit locked versions against known advisories without re-resolving/installing them; it is not a Windows/ARM lock validation. The agent requirements scan did resolve its own dependency set. Audit artifacts record exact scanned versions; the execution environment inventory records actual test versions. These sets can differ (for example, NumPy resolver selection).

Advisory results are time-limited, not an assurance about the OS, drivers, FFmpeg build, optional AI packages/models, malicious authenticated devices, operational misconfiguration or undiscovered vulnerabilities. No real secrets or footage were used in QA. The testing FFmpeg executable is external to the deliverable; operators must install a trusted/licensed compatible build on the backend.

## Not completed here — acceptance still required

- Physical webcam capture on Windows/Linux, supported drivers, unplug/replug recovery, real OS privacy permissions and a busy camera.
- Windows PowerShell/Task Scheduler registration, sign-in/start/stop behavior, and native Windows playback.
- Installation/start/stop of the supplied systemd template on a target Linux host; actual service-account video permissions.
- Raspberry Pi 4/ARM package availability, sustained performance, thermal behavior and real camera/USB compatibility. CSI/libcamera support is not implemented.
- A real deployed HTTPS proxy/private CA certificate chain and IP SAN configuration. Client TLS behavior/configuration is enforced/tested, but loopback QA deliberately used local HTTP.
- Optional AI model inference on physical streams, real ONVIF PTZ, sustained multi-device load, network fault soak tests and hard-kill cleanup on Windows.
- Hosted GitHub Actions execution: the Linux/Windows Python 3.11/3.13 workflow is supplied, not claimed as run.
- Independent penetration testing, complete native dependency/license review, commercial certification or any “zero vulnerabilities/no mistakes” guarantee.

## Known design limits

JPEG push is a low-FPS monitoring transport (1–10 FPS), not RTSP/WebRTC or original-bitstream archival. Both agent and backend retain only bounded latest-frame data; network/load failures drop frames, with no client-side offline footage buffer. Encoding is synchronous and may introduce gaps. Reduced-resolution silent MP4 recordings may have timing differences; do not rely on this as the sole evidentiary recorder.

Use one backend process per data directory. Device registrations are bounded to 128; the configured camera limit applies only when valid video first arrives. Native JPEG validation/decode limits reduce risk but are not complete denial-of-service protection; restrict ingress, use TLS/VPN and configure proxy limits. A deleted/revoked device's historical finalized recordings are retained under the normal storage/retention rules.

See the [release checklist](RELEASE_CHECKLIST.md) for deployment gates and [agent guide](../../agent/README.md) for installation, explicit startup and emergency stop/removal.
