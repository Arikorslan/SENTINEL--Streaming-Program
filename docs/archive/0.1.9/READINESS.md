> **Historical report retained from 0.1.9. Not evidence for 0.2.0.** See the current maintenance verification report.

# Readiness and verification report

**Delivery:** Sentinel 0.1.9 source reference implementation  
**Report date:** 2026-09-28  
**Decision:** suitable for supervised development and camera acceptance testing; **not approved as a finished commercial VMS/NVR**.

## Checks actually run in this workspace

| Check | Result / scope |
|---|---|
| Automated pytest suite | **90 passed**, no skips in final run; one upstream Starlette/httpx test-client deprecation warning |
| API authentication and roles | Anonymous access rejection, viewer denials, session hashing/logout/expiry, camera CRUD/secret redaction |
| Request boundary tests | Origin/custom-header checks, mutation body limit, IP SSRF allowlist cases, PTZ input bounds, login rate limit |
| Media/API tests | Authenticated snapshot response, missing-camera response, real HTTP byte-range response |
| Engine tests | Motion event, JPEG freshness, worker capture/release with fake source, AI event mapping with fake model, expired-media cleanup |
| Real encoding test | Synthetic moving frames → actual OpenCV writer → actual FFmpeg H.264 MP4 → OpenCV decode passed |
| Browser end-to-end | Real Chromium and running backend: login, enroll intentionally unreachable camera, switch all four tabs, delete camera, mobile horizontal-overflow check, logout; zero JavaScript exceptions |
| Desktop smoke | PyQt6 main window instantiation, four tabs, asynchronous authenticated HTTP response passed in offscreen Linux mode |
| Source checks | Python compileall and Node JavaScript syntax check passed; wheel contents verified to include browser assets and desktop client |
| Backend dependency audit | Locked backend set: no known vulnerabilities reported by pip-audit at scan time |
| Desktop + PTZ dependency audit | Locked Linux/Python 3.13 backend/desktop/PTZ set: no known vulnerabilities reported by pip-audit at scan time |
| Static security analysis | Bandit: zero medium/high findings; four low findings reviewed below |
| Backup smoke | Offline disposable DB/key backed up, ZIP manifest hashes verified |

Reports are in `pytest-results.txt`, `qt-smoke-results.txt`, `dependency-audit.json`, `desktop-ptz-dependency-audit.json`, and `static-analysis.json`. `browser-dashboard.png` is a real browser screenshot of an intentionally **offline** camera used during QA, not a simulated video feed.

The cryptography version initially resolved under an overly restrictive bound had known advisories. The dependency floor was updated to 50.0.1, the locks were regenerated, and the affected dependency sets were re-audited. This is why fixed old version ranges should not be treated as permanent security guarantees.

### Static findings reviewed

- Two B105 findings mark assignments of an **empty string** to the desktop session token during logout/expiry. These clear tokens; they are not hardcoded credentials.
- B404 flags the subprocess import; B603 flags invoking FFmpeg. The invocation uses a fixed argument structure, no shell, generated local media paths and a timeout. FFmpeg is resolved through service PATH. Protect PATH/executable ownership. A trusted binary can still contain decoder vulnerabilities.

These are reviewed findings, not a blanket claim that all source code is secure. No independent penetration test has been performed.

### Environment notes

- Execution: Linux x86-64, Python 3.13; not Windows or ARM64.
- The test FFmpeg binary was provisioned in the QA environment; no FFmpeg executable is bundled in the source ZIP. Production installations must install and license a trusted compatible build.
- The Qt headless environment had warnings for absent PipeWire/VA hardware-acceleration/PulseAudio services. Window/network smoke passed, but this does not validate real display drivers, native playback or audio on target machines.
- The pytest warning comes from the installed framework's test-client dependency transition, not a failed application assertion. Track the upstream test-client migration before upgrading framework versions.
- Lockfiles pin Python packages for Linux/Python 3.13, not every native/OS dependency. Optional AI packages/weights are **not** included in either audited dependency lock.
- A GitHub Actions regression/audit workflow is supplied but has not been executed on GitHub; Windows CI may skip the encoding test when FFmpeg is absent. Pin reviewed action commit SHAs and add installer/signing/native scans for production releases.

## Feature readiness matrix

| Capability | Implementation | Acceptance still needed |
|---|---|---|
| IP + credentials enrollment | Implemented with Hikvision path default and custom RTSP path | Real mixed-vendor stream/auth/codec tests |
| Server USB / built-in webcam | OpenCV index capture implemented | Windows/Linux device permissions, USB stability and index persistence |
| Browser live view | Authenticated JPEG polling implemented | Real stream latency, camera/viewer capacity |
| Native desktop | Async Qt UI, feeds, PTZ controls, enrollment, recordings/events, playback code | Real displayed frames/playback on each OS, long sessions, packaging |
| ONVIF PTZ | Optional bounded-move/stop adapter implemented | Real hardware profile/service/limits/timeout compatibility; no device tested here |
| Record/playback | Reduced-resolution silent segments and range endpoint implemented | Continuous recording redesign for commercial/evidentiary use; no field retention/soak tests |
| Motion alerts | Simple detector and in-app event list implemented | Tuning under lighting/rain/camera movement; notification channels absent |
| AI person/vehicles | Optional compatible local YOLO adapter implemented; fake-model mapping tested | Real weights/inference accuracy/latency/licensing; no actual AI model run here |
| Remote access | VPN/TLS deployment design and configuration guides | Actual VPN routes, firewall, trusted TLS and external-client test |
| Windows/Linux/Pi | Portable Python paths and setup guides | Only Linux x86-64 executed; Windows/Pi hardware qualification outstanding |
| Commercial security | Core controls and scans provided | Independent audit, adversarial testing, robust resource isolation and release gates |

## Explicitly not included

Automatic discovery/RTSP guessing; WebRTC/HLS; full-quality stream-copy NVR; audio/talkback; email/SMS/mobile push; AI model weights; face recognition; sophisticated object tracking; schedules/zones; ONVIF tours/presets; separate ONVIF credential fields; remote USB publisher; multi-backend federation; per-camera permissions; MFA/SSO; calendar/search timeline; recording legal hold; cloud backup; encrypted footage; installer/binaries; subscription/license server; firmware control; migration framework; HA/failover; production support/certification.

## Required target-hardware acceptance plan

For each vendor/model/firmware and host OS, record the camera path, codec, configured FPS/resolution, CPU/memory, actual preview age, recording duration gaps/drift, AI event latency and network bandwidth. Never include passwords in the test spreadsheet.

1. Enroll authorized and passwordless cameras; reject wrong credentials cleanly; restore the correct configuration.
2. Validate every supported stream/profile. Test camera reboot, cable pull, DHCP changes and reconnect.
3. Exercise PTZ axes/zoom, automatic timeout, explicit stop, network loss while moving and mechanical limits.
4. Record continuously for at least 72 hours; compare against an independent reference recorder. Test storage-full, slow storage, power loss and orphan recovery. Upgrade recording architecture if evidence continuity is a requirement.
5. Test real motion/AI false-positive and false-negative rates on intended scenes with licensed weights.
6. Confirm every role, session expiration/revocation, origin restriction, camera-network restriction and backup confidentiality from real clients.
7. Test browser and Qt over the intended VPN/TLS network including denied users/devices.
8. Restore a backup to replacement hardware; revoke restored sessions and verify playback/new capture.
9. Audit platform-specific dependency locks, native libraries, OS/container packages and shipped artifacts. Resolve legal/security findings before commercial release.

## 0.1.1 regression verification

Six additional API tests cover session inventory, cross-user access restrictions, individual/bulk revocation, per-account session caps, log redaction and migration of legacy sessions. A Chromium regression test in a synthetic cross-site iframe deliberately stripped all outgoing cookies and incoming Set-Cookie headers, then verified login, a subsequent periodic refresh, page-reload persistence, session inventory, revocation, logs and logout. It passed without JavaScript exceptions. This simulates blocked-cookie conditions; it is not a claim to have inspected the user’s own browser settings. See `session-browser-results.txt`.

## 0.1.2 desktop and installer verification

- Real-Qt unit regression: dispose the QDialog and all its QLineEdit children **before** delivering a simulated delayed login callback. Success, failure/retry and cancellation pass without accessing destroyed widgets.
- Real network smoke: auto-accept a real Qt login dialog against the installed backend; verify the dialog is destroyed and login/camera/event requests finish successfully.
- Fresh `setup.sh --profile full --skip-system-deps --skip-admin` executed in a directory containing spaces. A new venv installed all Python dependencies, including argon2-cffi, ONVIF and PyQt6; doctor imports and FFmpeg encoder checks passed. Existing OS libraries and test FFmpeg were provisioned separately.
- `create-admin.sh` exercised through a pseudo-terminal with hidden password prompts. Installer rerun preserves the administrator password and custom port and creates a database/key metadata backup. `start-server.sh` launched the installed backend from outside the project directory.
- Installer helper unit tests cover settings, environment preservation, backup/admin detection, desktop-only initialization, remote-HTTP rejection and missing-key protection.
- Shell launchers pass `bash -n`. PowerShell installer parses successfully using PowerShell 7.5.4 on Linux. **Windows PowerShell 5.1, winget, Windows native installation and ARM64/Pi setup have not been executed here.** apt package installation was not invoked by the fresh-install smoke test.
- `.bat` launchers were source-reviewed; this is not an end-to-end Windows test. No claim of signed/production installers or hardware qualification is made.

Optional Qt tests are skipped when the desktop dependencies/native libraries are unavailable; the reported final run included them. See `installer-verification.txt` and `qt-login-e2e-results.txt`. Earlier 0.1.1 browser/session regression evidence remains in this package; 0.1.2 does not change the browser authentication implementation.

## 0.1.3 RTSP URL verification

The final suite includes **67 passing tests**, with no skips in the reported run. New checks cover full URL normalization, custom port/query, percent-encoded credentials, field precedence, legacy IP-field paste, malformed/unsafe targets, missing authentication, USB rejection, API response/log redaction and the masked Qt RTSP field. Chromium exercised the real web form and API with capture workers mocked: bad-scheme feedback, masked/reveal input, URL enrollment, redacted camera listing and removal all passed without JavaScript exceptions. See `rtsp-browser-results.txt`. This does not claim real-camera stream connectivity or diagnose the separately reported, unprovided local-server error log. No new runtime dependencies were introduced by RTSP URL support.

## 0.1.4 hostname and live-source check

Seven additional tests cover explicitly approved hostname resolution/pinning, rejection of loopback/link-local/multicast/unspecified/mapped-loopback answers and rejection before DNS lookup for unapproved names. Final suite: **90 passed**. An authorized, user-supplied remote source was contacted on port 554. Both original-hostname and pinned-address OpenCV attempts received **401 Unauthorized** on RTSP DESCRIBE; no frames were received. A direct RTSP DESCRIBE request confirmed that status. This is an authentication/access failure from that environment, not a successful video preview. No access tokens or private source URLs are included in this package.

## 0.1.5 native grid/full-view verification

Sixteen additional real-Qt cases cover four empty slots, camera counts 1/4/5/8/9, pagination, tile click into full view, Back/Escape navigation, page preservation, synthetic decoded frames in both views, unavailable/freshness transitions, aspect-ratio-preserving paint, removed selected cameras, viewer control restrictions, reset clearing, visible-only request selection and late-response isolation. Final suite: **90 passed**, no skips in the reported run. The encoding test used actual FFmpeg.

The actual native dashboard was also opened through the authenticated noVNC remote desktop; a pointer click opened the configured camera in full view and Escape returned to the four-slot grid. Screenshots `native-grid.png` and `native-full-view.png` show the real UI, not mock camera imagery. The user's upstream source remains unavailable/authentication-rejected; no successful real-source video is claimed. Windows hardware qualification is still outstanding. The web dashboard layout was not changed by this native-client update.

## 0.1.6 destination approvals
Added persistent exact host/IP + RTSP port approval, admin/CSRF protection, DNS revalidation and address pinning, native/browser confirmation, and approval management. Automated regression coverage includes cancellation, credential non-disclosure, mixed unsafe DNS answers, and forbidden destinations. Windows/Pi hardware acceptance remains outstanding. This is not a guarantee of vulnerability-free commercial readiness.

## 0.1.7 shared Settings
Admin-only persistent Settings added in both clients. Actual browser load/save/reload/cancel tested, and native Settings captured from the running Qt application. Deployment-sensitive fields remain read-only. No Windows/Pi hardware acceptance claim is made.

## 0.1.9 acceptance boundary
Advanced settings, live CIDR updates with forbidden-address protection, restart staging, typed/role-gated maintenance, recording diagnostics/self-test, and refresh access in both clients are implemented. Synthetic MJPEG→H.264→decode and real Worker segment tests pass on Linux. Actual browser save/reload/cancel/diagnostics/self-test and refresh flows were exercised. Native Windows/Pi hardware verification is still outstanding; the user’s empty recording library has not been diagnosed on their machine. Data-directory migration remains offline; this is not an arbitrary OS-environment or secret editor.
