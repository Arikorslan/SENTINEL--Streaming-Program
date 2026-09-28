@page|WELCOME|Sentinel CCTV|Operator & Administrator Manual
!cover
@page|WELCOME|Start here|What this guide covers, and what to read first
This manual explains Sentinel **0.1.9**, a self-hosted camera-monitoring reference implementation with a browser dashboard and a PyQt6 desktop client. It is written for a first-time operator as well as the person responsible for installation, accounts, storage and maintenance.
## Choose your starting point
- **First installation:** read pages 4–9, then add a camera using pages 13–16.
- **Daily viewing:** use the browser and desktop walkthroughs on pages 10–12.
- **Empty recording library:** go directly to pages 17–19. An enabled Record switch does not prove that files are being created.
- **Settings or maintenance:** use pages 22–28. Review warnings before changing network access or deleting data.
- **An error is blocking you:** use the symptom-based procedures on pages 33–36.
## How screenshots were produced
Screenshots were captured from the actual 0.1.9 browser and PyQt interfaces in an isolated documentation instance on Linux. The example camera is deliberately stopped; **no camera capture was attempted**. Empty libraries, Unavailable tiles and an AI-unavailable state are intentional examples, not successful live video or fabricated recordings. The sample hostname `camera.example.com` is illustrative. Appearance may differ slightly on Windows.
## What has and has not been verified
The delivered software passed 153 automated tests in its Linux workspace, including actual synthetic video encoding/decoding. This is not proof that every camera, codec, Windows installation or Raspberry Pi driver works. Those require acceptance testing on the target machine. This manual is not a commercial certification or a guarantee of zero vulnerabilities.
!note|IMPORTANT|Treat camera URLs, credentials, database backups and the encryption key as sensitive. Do not place real passwords or URL tokens in screenshots or support messages.
@page|WELCOME|Contents|Clickable page references and PDF bookmarks
!toc
@page|GETTING STARTED|How the system fits together|Understand the backend before connecting a camera
!diagram|system
## Three different connections
1. **Camera → backend:** the backend opens RTSP streams or reads a USB camera physically attached to that backend computer.
2. **Backend → client:** the browser and PyQt app request authenticated preview images, status and recorded media. The browser does not open your RTSP URL directly.
3. **Operator → settings:** administrators configure the same backend through either client; preferences are shared.
## What the backend owns
The backend manages users, sessions, approved destinations, encrypted camera configuration, activity, application logs and recording files. It must remain running for live viewing and recording. Closing the desktop app does not stop a separately running backend; closing the backend does stop capture.
## Supported versus unsupported
Sentinel accepts standard compatible `rtsp://` sources and server-side USB camera indices. Public addresses and hostname streams still need valid authorization and a reachable network route. Browser viewing-page URLs, proprietary vendor-cloud links and `rtsps://` are not supported in this version. Preview is authenticated JPEG polling, not full-rate RTSP/WebRTC video or audio.
!note|KEY DISTINCTION|127.0.0.1 means “this computer.” In a browser on your laptop, it does not mean a backend running on a different PC or Raspberry Pi.
@page|GETTING STARTED|Before installation|A short readiness checklist prevents most setup problems
## Computer and storage
Use a supported 64-bit environment. The supplied installers target Python **3.11–3.13**. Choose the server profile for a headless backend, the desktop profile for a client-only computer, or the full profile for both. Install the prerequisites using the supplied installer where supported; do not mix unrelated system and virtual-environment packages.
Recording requires a trusted FFmpeg build with the **libx264** encoder. The desktop's Qt multimedia libraries are not a replacement for the backend's recording FFmpeg executable. Use reliable local storage with free space for both temporary AVI files and finalized MP4 files.
## Collect the camera details
- Camera IP address or complete RTSP URL; correct stream path and RTSP port.
- Camera account and password, or a current provider token where required.
- Whether RTSP must first be enabled in the camera's own administration interface.
- ONVIF support, port and account privileges if you need PTZ.
- The backend-to-camera route: same LAN, routed camera VLAN or a private VPN.
## Protect the installation
Use a non-administrator operating-system account where practical. Restrict access to the data directory. Windows needs suitable NTFS permissions; POSIX file modes alone do not secure Windows files. Do not publish camera RTSP/ONVIF ports directly to the Internet just to make a test work.
## Set sensible expectations
Start with one low-resolution substream and AI disabled. Confirm live frames and a playable recording before adding more cameras. A configured maximum of 8 or 64 cameras is an enrollment limit, not a throughput guarantee. Actual capacity depends on CPU, decoding, encoding, storage and camera behavior.
!note|FIRST-TIME SUCCESS CRITERION|You should be able to sign in, see fresh frames from one camera, finalize a short recording, play it, restart the backend and repeat the test.
@page|GETTING STARTED|Install on Windows|Use the supplied setup and launchers, not individual package files
1. Extract the release ZIP. In the correct `sentinel` folder you should see `setup.bat`, `setup.ps1`, `pyproject.toml`, `server` and `desktop` together. Avoid an accidental extra `sentinel\sentinel` nesting level.
2. For an upgrade, stop the old backend and desktop, and back up the existing data directory first. Preserve `.sentinel-install.json`, the data directory and `credentials.key`.
3. Double-click **setup.bat**. Allow only installation actions you understand. If prompted and permitted, it can use winget to install required system prerequisites.
4. For a new backend, create the local administrator. Password entry is hidden; seeing no characters while typing is normal. There is no universal default password.
5. Run **check-install.bat**. Resolve failed dependency imports. A missing FFmpeg warning means recording is not ready, even if live viewing works.
6. Start the backend and clients as described on page 7.
## Optional PowerShell examples
Run commands from the project folder. The process-level execution-policy option does not override enforced corporate policy.
```powershell
# Default full installation
.\setup.bat

# Backend only
.\setup.bat -Profile server

# Store runtime data on another local drive
.\setup.bat -DataDir "D:\Sentinel Data"
```
## Files the installer creates
The project uses its own `.venv` environment and an installer configuration file named `.sentinel-install.json`. Existing users are preserved during an update. Setup snapshots of the database/key may be created under the data directory, but **they do not include footage** and are not a complete backup.
!note|IF INSTALLATION FAILS|Do not delete the data directory to fix Python dependencies. Keep the error visible, confirm the Python architecture/version and use the troubleshooting workflow on page 33.
@page|GETTING STARTED|Start the server and open the app|Keep the backend running while you use either dashboard
## On the same Windows computer
1. In the project folder, run `start-server.bat`. From PowerShell, use `.\start-server.bat`.
2. Wait for **Application startup complete** and **Uvicorn running on ...**. An initial “Starting backend” message alone does not prove startup succeeded.
3. Leave that window open. Browse to **http://127.0.0.1:8000**, unless you configured a different listener port.
4. Sign in using the administrator created during setup.
5. For the native interface, run **start-desktop.bat** and sign in to the same backend. You may use both interfaces simultaneously.
!image|browser-login.png|Figure 1. Browser sign-in screen. The documentation account is not a default account on your installation.|235
## When the address does not open
If the command prompt returns or the server window closes, the backend is no longer running: inspect the launch error first. If the server is running elsewhere, `127.0.0.1` on your current device is the wrong address. Remote deployment needs the network and HTTPS configuration on page 30.
!note|DO NOT START TWO COPIES|If the backend is already running for PyQt, open its browser URL without starting another backend. An “address already in use” error usually indicates a duplicate process or occupied port.
@page|GETTING STARTED|Install on Linux or Raspberry Pi|Use a server-only profile for a headless camera host
Use a regular account and grant sudo only for approved system-package installation. On Debian, Ubuntu or a supported 64-bit Raspberry Pi OS, the shell installer can install supported system dependencies through apt. Other distributions need equivalent packages installed manually.
```bash
# Headless backend / Raspberry Pi
bash setup.sh --profile server --install-system-deps
bash start-server.sh

# Graphical Linux computer: backend + desktop
bash setup.sh --profile full --install-system-deps
# Open separate terminals for these two commands:
bash start-server.sh
bash start-desktop.sh
```
## Raspberry Pi recommendations
Use reliable power, active cooling and an external SSD for continuous recording rather than relying on a microSD card. Start with one substream, modest processing FPS and AI disabled. Check temperature, CPU load, storage throughput and actual recording playback before increasing the workload. Eight GB of RAM does not guarantee real-time multi-camera encoding or inference.
## USB and graphical access
USB cameras belong to the backend machine. Verify device permissions and driver availability under the account that runs the backend. A desktop app needs a working graphical session and Qt dependencies; a server-only deployment does not. Pi-specific camera-stack integrations and hardware accelerators are not built in.
## Paths and startup context
The default runtime directory is `sentinel-data`; saved installer settings may point elsewhere. Use an absolute data path for a service and keep it consistent for server, account-management CLI and backups. Do not run a second version against the same active database.
!note|VERIFICATION BOUNDARY|Linux tests passed in the development workspace. End-to-end Raspberry Pi hardware acceptance is still required on your own OS image, camera drivers and storage.
@page|GETTING STARTED|Accounts, roles and sign-in|Separate everyday viewing from administrative changes
!table
Role|Typical permitted work|Not permitted by that role
Administrator|View, camera controls, enrollment, settings, diagnostics and confirmed data maintenance|No bypass of camera/provider authentication
Operator|View and use permitted recording/motion/AI switches and PTZ controls|Global Settings, enrollment and administrative clearing
Viewer|View live cameras, activity and available recordings|Camera-control and administrative mutations
!endtable
## Creating or resetting an administrator
Use the project launcher with the same installation/data configuration as the backend. It prompts for a password rather than putting a password in your command history.
```powershell
.\create-admin.bat admin
```
On Linux, use `bash create-admin.sh admin`. Resetting an existing username updates that account and revokes its existing sessions. The password must contain 12–256 characters; prefer a long, unique password stored in a password manager.
## Advanced role management
The CLI also supports `--role admin`, `--role operator` or `--role viewer`. If invoking it directly, use the project's virtual environment, run from the project root and explicitly select the correct `SENTINEL_DATA` directory. For example, with the correct environment already set:
```powershell
& ".\.venv\Scripts\python.exe" -m server.cli viewer1 --role viewer
```
## Signing out and expiry
Use **Sign out** on a shared computer. New sessions use the configured session lifetime; changing that lifetime does not retroactively shorten existing tokens. Review/revoke sessions when credentials or devices may have been compromised. The current model has no per-camera access-control lists or MFA; do not assume a viewer sees only selected cameras.
@page|CAMERAS & LIVE VIEW|The browser workspace|Know where to look before changing a setting
!image|browser-live.png|Figure 2. Current browser dashboard with a stopped documentation camera. “Unavailable” is not a live feed.|295
## Navigation map
- **Live overview:** camera status, previews and role-appropriate camera controls. The summary counts indicate configured/connection states, not recording-file verification.
- **Recordings:** up to the latest 500 finalized segments, playback and administrator recording diagnostics.
- **Activity & alerts:** recent motion/detection/recording-error events; not a push-notification service.
- **Sessions / Audit log / System logs:** session control, administrative history and operational troubleshooting. Administrative pages are role-restricted.
- **Allowed hosts / Settings:** destination approvals and shared backend configuration.
## Refresh without guessing
The header's **Refresh tab** button is available on every tab. It refreshes the current view; on Settings it asks before discarding unsaved edits. Refreshing the library does not generate footage or make an unavailable camera online. Do not repeatedly reconnect a camera just because a segment is still finalizing.
@page|CAMERAS & LIVE VIEW|The PyQt camera wall|Four slots at a time, with honest freshness indicators
!image|native-grid.png|Figure 3. Actual 0.1.9 PyQt camera wall. One stopped example camera and three empty slots are shown.|325
## Read the four-slot layout
Each page contains a 2×2 grid. An unused slot says that no camera is assigned. An enrolled camera without fresh frames says **Unavailable**. A fresh video frame is not retained indefinitely as a misleading live image; old/failed preview frames expire.
## Move between cameras
Use **Previous grid / Next grid** for more than four cameras. The camera list is name-sorted rather than a persistent drag-and-drop wall. Click a populated feed or its expand arrow to open full view. Empty slots do not open or make stream requests.
## Use the persistent toolbar
**Refresh current tab**, **Recording diagnostics**, and **Clear current tab data** remain accessible at the top. Administrative actions are still checked by the server. Preview polling focuses on the visible cameras and pauses on other tabs or when minimized; this saves work but does not stop backend recording.
!note|PERFORMANCE|The wall uses JPEG polling, approximately every 350 ms in the native client. It is not full-frame-rate direct RTSP playback. Enlarging a tile does not increase source resolution or FPS.
@page|CAMERAS & LIVE VIEW|Full view, controls and PTZ|A larger view of one camera—not a different video source
!image|native-full-view.png|Figure 4. Single-camera view. The stopped documentation source remains Unavailable; no live video is being implied.|295
## Open and return
Click a populated tile or focus it and press Enter/Space. **Back to grid** or **Escape** returns to the originating grid page. This is a view inside the application, not operating-system fullscreen. Maximize the window if you need more viewing area.
## Camera controls
Authorized operators and administrators can switch recording, motion and AI, and issue supported ONVIF movement/zoom/stop commands. A feature change can restart the worker and briefly interrupt capture. Viewer accounts cannot issue these control commands. USB sources do not expose ONVIF controls.
## Before using PTZ
The camera must actually support the requested ONVIF/PTZ functions. Enable ONVIF in its own configuration, use the correct ONVIF port and a suitably privileged camera account. A working RTSP stream does not prove ONVIF is reachable or supported. Use **Stop** if motion continues, and avoid unnecessary movement in a monitored area.
!note|WHEN PTZ FAILS|Check camera capability, account privileges, ONVIF port and network route before changing video settings. Do not expose the camera's administration service to the Internet as a workaround.
@page|CAMERAS & LIVE VIEW|Add an RTSP camera|Use the full URL when you have it
!image|add-camera-upper.png|Figure 5. Upper part of Add camera, using a public example hostname—not real credentials. The URL is normally masked.|285
1. Sign in as an administrator and choose **Add camera**. Give the camera a recognizable name, such as “Reception.”
2. Select **IP camera / RTSP**. Paste the provider's complete `rtsp://` link into **RTSP URL**. A numeric IP alone still needs the correct RTSP path/port if you use separate fields.
3. Enter camera credentials separately if the URL contains none. Embedded URL credentials take precedence over separate username/password fields.
4. Review recording/motion/AI and processing defaults. A full URL overrides separate host, port and path. Without an explicit URL port, RTSP uses 554.
5. Connect/save. Review any destination-approval prompt. After enrollment, verify actual frames; a saved camera is not proof of successful authentication or streaming.
```text
rtsp://192.168.1.64:554/Streaming/Channels/102
rtsp://camera.example.com:8554/live
```
!note|HIKVISION EXAMPLE|/Streaming/Channels/102 is a common channel-1 substream path, not a universal promise. Confirm the correct path and RTSP enablement for your firmware/model.
@page|CAMERAS & LIVE VIEW|Approve a new host or IP|Approve exactly what you intend to contact
!image|host-approval-detail.png|Figure 6. Actual native confirmation, cropped for readability. This documentation prompt was cancelled; no destination was approved.|185
## How automatic approval works
Sentinel extracts the canonical hostname/IP and RTSP port from your camera details. If it is not already allowed, an administrator sees a confirmation before the destination is saved and the camera is enrolled. The prompt shows the destination and port, not the password, query token or full secret-bearing path.
## Your two choices
- **Yes / OK:** saves that exact host/IP and RTSP port, then attempts enrollment. It is permission to try the connection—not a guarantee the provider will accept your credentials.
- **No / Cancel:** saves neither the new approval nor the new camera. The native prompt defaults to No.
## Review or forget an approval
Use **Allowed hosts**, or the host manager within Settings. Saved approvals survive restarts. Forgetting an approval affects future enrollment only: it does not stop already-enrolled streams. Configured network or hostname rules can independently allow a destination, so forgetting one saved entry may not revoke every allowance.
## Limits you cannot override with approval
Loopback, link-local, multicast, known metadata addresses and other unsafe destinations remain blocked. DNS answers are checked, and the initial stored connection address is pinned. Some hostname-dependent or redirected provider streams are incompatible with that behavior; DNS changes may require re-enrollment.
!note|NARROWER IS BETTER|An exact host/IP + port approval is narrower than allowing a broad network or an unrestricted configured hostname. Approve only streams you are authorized to access.
@page|CAMERAS & LIVE VIEW|Configure camera networks|CIDR rules are allowlists—not routing or firewall configuration
!image|settings-networks.png|Figure 7. Camera networks and configured hostnames. These example defaults cover private IPv4 ranges.|205
## Enter one canonical CIDR per line
In **Settings → Camera networks and trusted hosts**, use complete network prefixes such as the examples below. Use your actual camera subnet; these examples do not discover or change your network.
!table
Example|What it permits for enrollment
192.168.50.10/32|One IPv4 camera address
192.168.50.0/24|The 192.168.50.x subnet
10.20.0.0/16|A much larger routed private range; use only if required
!endtable
A canonical network has its host bits cleared: `192.168.50.3/24` is not canonical; use `192.168.50.0/24`. An empty list leaves no network-based approvals; exact saved approvals may still apply. Universal or excessively broad prefixes are rejected. Unsafe-address blocks continue to apply even when a CIDR includes them.
## Configured hosts versus saved approvals
The configured-host list accepts exact DNS names, not IPs, URLs or wildcards. A configured hostname permits its RTSP ports; an exact host/IP + port approval is more restrictive. A private DNS result must satisfy allowed-network or separately approved-IP rules. Merely adding a CIDR does not create a VPN route or open a firewall.
!note|AFTER SAVING|Network/host changes affect future enrollment. They do not disconnect an existing camera. Test a new enrollment and inspect routing separately before assuming access is working.
@page|CAMERAS & LIVE VIEW|USB cameras and URL credentials|Know which computer owns the device and the secret
## Add a USB or built-in webcam
1. Attach or enable the webcam on the **backend computer**. A camera on your browser laptop is not automatically visible to a backend on another PC.
2. Choose **Add camera → USB**. Leave the RTSP URL empty.
3. Select a server USB index from 0–15. Start at the known index for your device; indices are operating-system dependent and can change when devices are reconnected.
4. Check live video. If unavailable, close other software that may own the camera and check device permissions/drivers under the backend account.
A USB source can be recorded and analyzed, but it has no ONVIF/PTZ controls. Remote USB forwarding, Docker device access and specialized Pi camera stacks require separate host configuration; they are not automatically provisioned by Sentinel.
## URL credential precedence
A full RTSP URL overrides separate host, port and path. If it includes username/password, those override separate credential fields. If it does not include them, separate fields are used. For passwordless cameras, leave credentials blank only if the endpoint genuinely permits it and is adequately isolated.
## Reserved characters
If embedding a password in a URL, characters such as `@`, `:`, `/`, `?`, `#` and `%` must be percent-encoded correctly. For example, the illustrative password `my@pass#1` becomes `my%40pass%231`. Using the separate password field avoids manual userinfo encoding.
## Handle provider tokens carefully
A query token can expire independently of the hostname approval. If the provider returns 401, obtain current authorization rather than repeatedly approving the same host. Do not paste a token-bearing link into public support messages or the global default-path setting.
!note|SECRET STORAGE|Camera configuration is encrypted using credentials.key. Recording footage itself is not encrypted by this application. Keep the key with protected backups and restrict access to media separately.
@page|RECORDING & DETECTION|Make your first recording|A repeatable acceptance test for one camera
## Before pressing Record
Verify that the camera is online and displays fresh live frames. The backend needs FFmpeg with libx264, working OpenCV video writing, a writable media directory and enough free space above the configured reserve. A stopped, rejected or unavailable source cannot produce new video.
## The short acceptance procedure
1. Enable **Record** on the specific existing camera. Changing “record new cameras by default” does not turn on recording for previously enrolled cameras.
2. Open **Recording diagnostics** and run the **synthetic recording self-test**. See page 18 for how to interpret it.
3. Optionally set **segment_seconds** to 10 in Settings for a shorter test; the normal default is 60. Save the change.
4. Let the camera run beyond a complete segment plus encoding time. The library does not show the in-progress temporary AVI.
5. Refresh **Recordings**, select a new MP4 segment and play it. Check that it contains the expected camera scene and a meaningful span of time.
6. Restart the backend cleanly, repeat the test and verify that settings and previous recordings remain available.
## Finalize without waiting for a long segment
An administrator can choose **Finalize / reconnect** in recording diagnostics. It briefly stops that camera, attempts to finish its active segment and reconnects the worker. Expect a live-view gap. This is not a repair for invalid credentials or a broken encoder; if no frames were recorded, there may be nothing to finalize.
## Understand the pipeline
Frames are processed/resized, written into a temporary MJPEG AVI, then encoded into a silent H.264 MP4. Finalization briefly blocks that worker, so this is a best-effort pipeline with possible gaps—not a continuous lossless NVR bitstream recorder. A failed finalization may discard the temporary segment.
!note|PROOF OF SUCCESS|A playable, recent finalized segment from the intended camera is the acceptance evidence. A green checkbox, a healthy backend endpoint or a synthetic self-test alone is not enough.
@page|RECORDING & DETECTION|Use recording diagnostics|Separate camera problems from encoder and storage problems
!image|browser-recordings.png|Figure 8. Browser recording diagnostics for a deliberately stopped example camera. Tool readiness does not make this source live.|265
## Read the checks in order
1. **FFmpeg path and libx264:** the backend must locate and execute the intended trusted encoder. Qt's playback FFmpeg is a separate component.
2. **Storage writable and free MiB:** compare free space with the minimum reserve. The account running a service may have different permissions from your interactive user.
3. **Camera enabled / stream status / recording status:** disabled recording or missing frames explains an empty library even when the encoder is available.
4. **Segment length:** allow enough time for the configured segment and finalization before refreshing the library.
## What the self-test does
The button creates temporary synthetic frames, writes an AVI, encodes H.264 and attempts to decode the resulting MP4. It removes the temporary files and does not add a fake camera recording to your library. A pass checks this toolchain on that backend; it does not contact or validate the camera.
!note|WHERE TO FIND IT|Browser: Recordings → Refresh recording diagnostics. PyQt: Recording diagnostics in the persistent top toolbar, or the corresponding Settings control. Run it on the backend you actually use for recording.
@page|RECORDING & DETECTION|Fix an empty recording library|Match the reported state to the next action
!table
State / symptom|Meaning|What to do
Off / disabled|Recording is not enabled for this camera|Turn on Record on that camera; global defaults affect only new cameras.
No frames / offline|The backend has no usable input|Fix URL, credentials, token, routing or device ownership before debugging encoding.
ffmpeg_missing|Backend cannot resolve FFmpeg|Install a trusted build or set its absolute path, then restart the backend.
No libx264|The FFmpeg build lacks the expected encoder|Use a build with H.264/libx264 support; rerun the self-test.
disk_low|Free space is below the configured reserve|Free storage, review retention or plan an offline data move. Do not exhaust the disk.
writer_error|Temporary video writer could not open|Check storage permissions and OpenCV MJPEG support; run the self-test.
storage_error|Writing or cleanup failed|Check drive availability and permissions. Live preview may continue despite this error.
recording / finalizing|A segment is still accumulating or encoding|Wait for completion, then refresh. Avoid repeated reconnects.
encoder_error|MP4 encoding failed or timed out|Check FFmpeg, space, timeout and the self-test result.
!endtable
## Windows FFmpeg checks
Open a new PowerShell window after installation so PATH changes are available. These commands do not include camera secrets:
```powershell
where.exe ffmpeg
ffmpeg -hide_banner -encoders | Select-String libx264
```
Where winget is available and installation is permitted, a trusted package option is `winget install --id Gyan.FFmpeg --exact`. If the backend still cannot find it, use the actual executable path in Settings → Deployment → FFmpeg path, save and restart. A path containing spaces is allowed; do not paste shell quote characters into the path field.
!note|STILL EMPTY?|Send the diagnostics and self-test message, plus whether live frames work and how long recording was enabled. Do not send a full secret-bearing RTSP URL.
@page|RECORDING & DETECTION|Find and play recordings|The library contains finalized segments, not a timeline recorder
!image|native-playback.png|Figure 9. PyQt Playback controls with no segment loaded. A real finalized recording must first be selected from the Recordings table.|230
## Browser playback
Open **Recordings**, refresh, then select **Play segment** on the intended item. The library returns up to the latest 500 finalized entries. A successful playback request requires a valid session and a media file that still exists. Retention or an administrator's deletion may remove a file between listing it and opening it.
## PyQt playback
Open the **Recordings** table and double-click the desired row. The client downloads the selected segment into temporary local storage and switches to **Playback**. Use Play, Pause and Stop. The temporary copy is removed on normal application exit; protect the client device too, because downloaded media may exist locally while in use.
## If a listed file will not play
- Refresh to rule out a stale entry after retention/deletion.
- Check that you are signed in and that the backend media directory is accessible.
- Run the recording self-test to distinguish encoding/decoding problems from camera-input problems.
- If a file is valid but only Qt playback fails, investigate the local multimedia environment rather than changing camera credentials.
## Retention is not export
The library is not a synchronized export/archive system, and there is no event timeline scrubber in this version. Preserve required footage in a protected backup before reducing retention or deleting finalized segments. Do not assume that a clip remains available merely because it was listed earlier.
@page|RECORDING & DETECTION|Motion, AI and activity|Configure useful signals without treating them as guarantees
## Motion detection
Motion detection compares processed images and records an event when the changed-area ratio exceeds the camera's threshold, subject to the shared cooldown. A lower threshold is more sensitive and may produce events from rain, shadows, insects, exposure changes or camera shake. A higher threshold may miss smaller movements. Test against your real scene, not just a static image.
## AI person/vehicle detection
AI requires the optional dependencies and a compatible trusted local model on the backend. Selecting AI on a camera does not install a model or guarantee inference. The shared interval and confidence threshold affect processing frequency and the detections accepted. This is not identification of named people, a biometric access system or an emergency alarm service.
## When AI is unavailable
Check the model path, optional installation and diagnostics/logs. In 0.1.9, a failed model startup leaves camera operation available with AI unavailable and records an `ai_start_failed` event, rather than claiming detection is running. Do not load untrusted model files: deserialization may execute code with backend permissions.
!image|browser-events.png|Figure 10. Activity & alerts is empty in this isolated instance. No synthetic motion/detection events were inserted.|210
## Review events responsibly
The view shows recent activity, not an unlimited archive. Use context from the camera and a playable recording to interpret an event. Clearing activity removes existing entries but does not disable detection; new events may appear immediately. Retention is configurable, while the independent security audit follows its own policy.
@page|SETTINGS REFERENCE|Work safely in Settings|Shared preferences, explicit scope and restart staging
!image|native-settings.png|Figure 11. Detailed Settings in PyQt. Scroll for additional groups; the browser exposes the same shared preferences.|265
## Three different apply modes
- **Live / next use:** general runtime controls are saved for the shared backend. Some are read when the next connection or segment begins.
- **New-camera default:** values populate future enrollment; existing camera feature choices are not silently changed.
- **RESTART:** deployment changes are saved as pending. Restart the backend to use them. Listener settings apply through the supplied launcher; explicit raw uvicorn CLI arguments remain authoritative for its listener.
## A safe change sequence
Record the current value, change one group, save, inspect the pending-restart list and test the intended behavior. If changing listener/origins, prepare local recovery access before restarting. Use **Reload / Refresh Settings** to discard unsaved edits; the global refresh asks for confirmation. Concurrent administrators use last successful save wins.
## Settings versus secrets
Preferences are stored in the backend database and persist across restarts. They override corresponding environment defaults after saving. This is not an editor for arbitrary OS variables, private keys or camera passwords. The active data directory needs an offline migration; the desktop backend URL is per-client, not a shared backend preference.
@page|SETTINGS REFERENCE|System and new-camera defaults|Reference 1 of 4 — values, bounds and consequences
!table
Control|Typical default / bounds|Effect and caution
Camera limit|8; 1–64|Enrollment cap. Cannot be below the current camera count; not a capacity guarantee.
Recording quota|20 decimal GB; 1–100000|Best-effort retention of finalized files. Temporary AVI storage is additional.
Retention days|7; 1–3650|Older finalized footage may be removed during cleanup.
Session hours|8; 1–168|New logins only. Existing sessions keep their expiry.
Default recording|Off|Populates new cameras. Existing cameras need their own Record switch.
Default motion|On|Populates new cameras; does not change existing ones.
Default AI|Off|Model/dependencies must also be available.
Default FPS|8; 1–20|New-camera processing/recording rate, not guaranteed source FPS.
Default motion threshold|0.025; 0.001–1|Fraction of changed pixels needed for motion on a new camera.
Default RTSP port|554; 1–65535|Separate-field enrollment default. A full URL overrides it.
Default ONVIF port|80; 1–65535|Must match the camera's actual ONVIF service.
Default USB index|0; 0–15|Index on the backend host, not on the browser's device.
Default path|/Streaming/Channels/102|New-camera path only. No credentials or query tokens; use full camera enrollment for those.
!endtable
## Why a new default did not change your camera
Defaults are templates, not bulk-edit operations. For example, setting Default recording to On does not start recording for every enrolled camera. Use that camera's control, then verify a new finalized recording. Processing defaults are chosen on enrollment; this version does not offer a general editor for every field of an existing camera.
!note|STORAGE WARNING|Reducing quota or retention may permanently delete footage on the next cleanup. Back up required recordings before saving lower values.
@page|SETTINGS REFERENCE|Recording and capture controls|Reference 2 of 4 — performance, timeouts and temporary storage
!table
Control|Default / bounds|When it matters
Segment seconds|60; 10–600|Sets the segment target; the library waits for finalization.
Minimum free MiB|512; 64–1048576|Pauses recording below this disk reserve. Keep room for temporary files.
Encoder timeout|90 s; 10–600|Maximum time allowed for MP4 finalization.
Preview width|960 px; 160–1920|Maximum processed width, used after reconnect; recordings are affected too.
Preview height|540 px; 90–1080|Maximum processed height. Image aspect ratio is maintained.
JPEG quality|75; 30–95|Higher values increase preview bandwidth and encoding cost.
Reconnect seconds|5; 1–120|Delay before retrying an unavailable capture source.
Open timeout|5000 ms; 1000–60000|Native RTSP opening limit, used on the next connection.
Read timeout|5000 ms; 1000–60000|Native RTSP reading limit, used on the next connection.
!endtable
## Tune one thing at a time
On a constrained machine, start with a camera substream, modest processing FPS and AI off. Raising preview dimensions also increases downstream recording work. Lower JPEG quality may reduce client bandwidth but does not repair RTSP authentication or network routing.
## Segment length trade-off
Shorter segments become visible sooner and reduce the amount of unfinalized work, but cause more frequent encoding transitions and files. Longer segments delay library appearance and can require larger temporary files. This pipeline can pause capture during finalization; no setting eliminates that architectural limitation.
## Units matter
Quota is expressed in decimal GB. Free-space reserve and diagnostic free-space values use MiB. Timeouts are milliseconds for capture and seconds for encoding/reconnect. A longer timeout may help a slow legitimate source, but it can also make a failed operation take longer to finish.
!note|AVOID BLIND RETRIES|An expired token will not be fixed by a longer timeout or faster reconnect loop. Inspect the camera/provider response and obtain valid authorization.
@page|SETTINGS REFERENCE|Detection, logs and activity retention|Reference 3 of 4 — reduce noise while preserving useful history
!table
Control|Default / bounds|Operational guidance
Motion cooldown|15 s; 1–3600|Limits the cadence of motion events; it is not a scene-quality filter.
AI interval|5 s; 1–300|Minimum interval between scheduled inference attempts per camera.
AI confidence|0.5; 0.05–0.99|Lower values accept less-confident detections and can increase false positives.
Event retention|30 days; 1–3650|Automatic retention of activity/alert metadata, not footage or audit rows.
Log rotation size|5 MiB; 1–100|Rotates the structured application log as it grows.
Log backups|5; 1–20|Number of rotated backups retained by the configured handler.
!endtable
## Three independent histories
**Recordings** are video files governed by recording retention/quota. **Activity** contains motion/detection/recording-error events and has its own retention. **Security audit** tracks actions such as settings changes and maintenance, with an existing 90-day retention policy that is not editable or manually cleared through these controls.
## Log rotation is not instant cleanup
Reducing the configured backup count does not immediately delete already-existing higher-numbered rotated files. The explicit Clear application logs action removes the active structured file and numbered backups, then logging resumes. It does not erase operating-system, proxy or native console logs.
## Practical starting point
Keep default thresholds until you have observed a representative day/night scene. Change motion sensitivity and cooldown separately, and check whether the events you actually need are still recorded. Enable AI only after a compatible local model loads and the camera's AI state shows it is available.
!note|NO EXTERNAL ALERT GUARANTEE|The current alerts are in-app events. There is no built-in SMS, email or push escalation, and no promise that every person, vehicle or motion event will be detected.
@page|SETTINGS REFERENCE|Deployment controls and environment mapping|Reference 4 of 4 — changes require a controlled restart
!table
Control|Initial default / environment source|Required action
FFmpeg path|Blank / SENTINEL_FFMPEG_PATH|Use a trusted absolute executable path, or blank for backend PATH. Save and restart.
AI model|Blank / SENTINEL_AI_MODEL|Choose a trusted compatible local model; install the optional AI dependencies.
Secure cookies|Environment/launcher dependent / SENTINEL_COOKIE_SECURE|Enable for production HTTPS. Loopback HTTP development normally uses off.
Allowed origins|Environment/launcher dependent / SENTINEL_ORIGINS|Exact HTTP(S) origins including port; no path, wildcard or credentials.
RTSP transport|TCP|Choose TCP or UDP, save and restart. Not arbitrary OpenCV option editing.
Listen host|127.0.0.1 / SENTINEL_HOST|Numeric bind IP. 0.0.0.0 listens on all IPv4 interfaces; secure the deployment first.
Listen port|8000 / SENTINEL_PORT or launcher configuration|1024–65535. Update origins and client URL with the listener.
!endtable
## Live environment-backed controls
The UI also covers camera CIDRs/hosts, camera limit, quota, retention and session hours. Their environment names are `SENTINEL_CAMERA_NETWORKS`, `SENTINEL_CAMERA_HOSTS`, `SENTINEL_MAX_CAMERAS`, `SENTINEL_QUOTA_GB`, `SENTINEL_RETENTION_DAYS` and `SENTINEL_SESSION_HOURS`. Saved preferences take precedence after saving.
## Two settings that are not shared live preferences
`SENTINEL_DATA` selects the runtime database/key/media directory and needs an offline migration (page 32). `SENTINEL_SERVER_URL` is the desktop client's destination and can be changed in its sign-in dialog or installer configuration. TLS keys, service permissions and OS PATH remain host-managed.
!note|PREVENT LOCKOUT|Before changing listener or origins, record the old values and keep local administrative access. A restart does not automatically update a reverse proxy, firewall or another computer's client URL.
@page|ADMINISTRATION|Clear logs or activity safely|Two separate actions; neither turns monitoring off
## Clear application logs
Use Settings → **Clear application logs**, the browser System logs action, or the PyQt current-tab action when System logs is selected. Type **CLEAR LOGS** exactly when asked. This truncates the structured application log and removes numbered rotated backups. Logging immediately resumes, so a fresh request or maintenance message may appear afterward.
## Clear activity and alerts
Use the corresponding Settings control or the activity tab action. Type **CLEAR ACTIVITY** exactly. Existing motion/detection/error event rows are removed. This does not disable motion or AI; new events can appear as cameras continue operating. It does not delete recordings or reset camera settings.
!image|settings-maintenance.png|Figure 12. Separate maintenance controls near the bottom of Settings. Active deployment values are shown above them.|245
## Before confirming either action
1. Decide whether you need the current log/event evidence for troubleshooting or an incident review. Export or retain it through your approved process first.
2. Confirm that you are acting on the intended backend, especially if you manage more than one site.
3. Read the prompt. Cancel, an incorrect phrase or insufficient permissions will not perform the requested clearing action.
4. Review the result and refresh the relevant tab. New entries do not necessarily mean clearing failed.
!note|AUDIT HISTORY IS DIFFERENT|These actions do not clear security audit rows. A maintenance audit entry records what was requested. The pre-existing audit retention policy still applies; the log clear is not forensic secure erasure.
@page|ADMINISTRATION|Delete finalized recordings|A permanent library operation, not a pause button
## What the action deletes
**Delete finalized recordings** removes finalized recording files and their corresponding database entries where deletion succeeds. It does not delete in-progress AVI segments, remove cameras, stop recording or erase camera credentials. Running workers may create new finalized segments immediately afterward.
## Safe procedure
1. Confirm the retention/incident requirements for the footage. Obtain any approval your organization requires and make a protected backup if you need to retain it.
2. Open the maintenance action in Settings or the Recordings tab. In PyQt, the persistent current-tab clearing action also applies to the Recordings table.
3. Type **DELETE RECORDINGS** exactly. Do not treat this as a harmless refresh.
4. Read the returned **deleted** and **failed** counts. Refresh the library.
5. If new files appear, inspect timestamps and recording switches. Those may be newly finalized segments, not undeleted originals.
!table
Result|Interpretation|Next action
Deleted count increases; failed = 0|Selected finalized items were removed successfully|Refresh, then check whether active cameras generated new segments.
Failed count is nonzero|Some files could not be removed; their entries remain|Check permissions or open file handles, particularly on Windows.
Library becomes nonempty again|An in-progress or later segment may have finalized|Disable recording separately if you intend to stop generating footage.
Disk space changes less than expected|Temporary files, backups or other data may occupy storage|Inspect storage safely; do not delete the database/key to free space.
!endtable
## If you intend to stop recording as well
Turn recording off for each relevant camera using its camera control and allow any worker transition/finalization to complete. Then run deletion and refresh. Do not assume a global new-camera default affects those cameras.
!note|IRREVERSIBLE WITHOUT A BACKUP|Deletion is not an archive, export or secure-wipe service. Files may be unrecoverable, while separate backups or copies downloaded to clients may still exist.
@page|ADMINISTRATION|Sessions, audit and security|Know who is connected and keep operational evidence
!image|browser-sessions.png|Figure 13. Sessions in the documentation instance. Actual account/device metadata should be treated as sensitive.|245
## Review and revoke sessions
Use the browser **Sessions** tab to inspect current/other sessions and revoke those you no longer trust. Ordinary users can manage their own sessions; administrators can request the all-users view. Signing out other sessions does not replace changing a compromised password. A password reset through the CLI revokes that user's existing sessions.
## Review the audit trail
The Audit log is distinct from activity and application logs. It records administrative/security-relevant actions, including settings saves and maintenance. Its existing automatic retention is 90 days. There is no tamper-evident external audit sink or immutable evidentiary archive in this version; an approved external retention process is needed if policy requires one.
## Practical account hygiene
Use separate named accounts, grant only needed roles, protect the backend computer and sign out of shared workstations. Browser sessions can use protected cookies or per-tab token fallback behavior; do not copy tokens or leave authenticated devices unattended. Review suspicious activity with camera/network administrators rather than repeatedly widening the allowlist.
!note|LIMITATIONS TO PLAN AROUND|There is no MFA or per-camera ACL system. Browser origin checks supplement authentication; they are not a substitute for a firewall, TLS or proper account privileges.
@page|ADMINISTRATION|Access from another device or site|Use routing, VPN and HTTPS—not a blind port-forward
!diagram|remote
## Plan the two network paths
The client must reach the backend, and the backend must independently reach the camera. A laptop's access to a camera does not prove the backend has the same route. A private camera at another site typically needs VPN routing between that camera network and the backend.
## Deployment checklist
- Keep the backend behind a private VPN or a carefully restricted LAN service boundary. Do not directly expose camera RTSP/ONVIF ports to the Internet.
- Terminate HTTPS with a reviewed reverse proxy or trusted Uvicorn TLS configuration. Install the appropriate CA trust on all browser and Qt clients.
- Set the exact external origin, including scheme and nondefault port, in allowed origins. Enable secure cookies for production HTTPS.
- Bind only where needed. `0.0.0.0` listens on all IPv4 interfaces; it does not configure TLS, access restrictions or a firewall for you.
- Update the desktop sign-in backend URL. PyQt permits plain HTTP only for local loopback; use HTTPS for a remote host.
## Do not confuse allowlisting and reachability
A saved hostname approval cannot fix NAT, missing routes, a blocked port, an expired token or an unsupported provider. Prefer the camera's intended authenticated substream over exposing its administrator account or management interface.
!note|SERVICE RULE|Run one backend worker. The current SQLite/in-process capture design is not a distributed camera scheduler. Running multiple workers against the same data can cause conflicting ownership and recording behavior.
@page|ADMINISTRATION|Daily checks and protected backups|Routine verification is more valuable than a green toggle
## Daily or after a significant change
- Confirm the backend responds, then separately authenticate and inspect fresh frames from each required camera. `/health` alone does not verify capture or recording.
- Open a recent finalized recording from every recording-enabled camera and play it. Compare the content and apparent duration with the expected scene/time.
- Check free disk space, recording errors, model availability and unexpected session/audit entries.
- Confirm that required VPN links, time synchronization and storage devices are healthy.
## Weekly and before upgrades
Review CPU/memory, Pi temperature where relevant, storage growth, TLS expiry and firmware/update plans. Verify your backup is readable and perform a controlled restore test periodically. Do not apply camera firmware or dependency upgrades blindly during an active monitoring window.
## Offline backup procedure
1. Schedule a recording outage. Stop the backend cleanly and let active segments finish within the configured shutdown allowance.
2. Back up the **whole runtime data directory**: database and sidecars, `credentials.key`, media, logs and other required runtime files. Preserve installer/service/TLS configuration separately.
3. Use the supplied helper only after actually stopping the server. It cannot independently verify your claim.
```powershell
& ".\.venv\Scripts\python.exe" scripts/backup.py `
  ".\sentinel-data" "D:\SentinelBackups\sentinel-backup.zip" `
  --server-stopped
```
Use your actual data path and a new output filename outside that directory. The helper refuses an existing destination, includes a SHA-256 manifest and does not encrypt the ZIP.
!note|HIGHLY SENSITIVE BACKUP|The archive contains the camera credential decryption key and footage. Store it with restricted access on encrypted backup storage. Setup's database/key snapshot is not a replacement for this complete backup.
@page|ADMINISTRATION|Upgrade, restore or move data|Preserve the key and the configured directory together
## Upgrade the application
1. Record the installed version, data path and listener/origin settings. Stop backend and desktop; make a complete protected backup.
2. Replace the application source with the new release in the intended project folder. Preserve `.sentinel-install.json`, runtime data and `credentials.key`. Avoid accidental nested project folders.
3. Run the supplied setup if dependencies need updating. Do not run old and new backends against the same data directory.
4. Restart one backend and the current desktop client. Hard-refresh the browser. Verify sign-in, camera state, approvals, settings and a new playable recording.
## Restore a trusted backup
Stop the backend and preserve the current data for rollback. Restore the trusted archive into an empty staging directory, validate its SHA-256 manifest and check SQLite integrity before making it active. The helper archive places runtime files under a `data/` folder: choose the directory that directly contains `sentinel.sqlite3` and `credentials.key`, not an extra parent level.
Restore the original matching encryption key. Generating a new key does not decrypt existing camera configuration. Apply restrictive ownership/permissions before restarting, then verify both old recordings and new capture.
## Move to a different data drive
This is an **offline migration**, not a live Settings edit. Copy the entire stopped data directory, preserve the original until verification succeeds, and update the installer/service `SENTINEL_DATA` configuration to the new absolute location. The media folder stays under that directory. Do not move only MP4 files and leave the database/key pointing elsewhere.
## Recover from a saved-settings lockout
If listener/origins or another saved value prevents access, use local host administration. Stop the backend, back up the database, and review the singleton `settings` row with trusted SQLite tooling. Removing that row reverts shared preferences to environment/default values on a fresh startup; it does not delete cameras or host approvals. This is an advanced recovery operation, not a routine update step.
!note|DO NOT “RESET” BY DELETING DATA|Deleting the database or credentials.key can destroy access to users, configuration and encrypted camera credentials. A dependency or launcher problem should not be solved by erasing runtime data.
@page|TROUBLESHOOTING|Windows launcher and installation errors|Start with the process that fails, not the browser
!table
Symptom|Likely direction|Action
Startup message appears, then the prompt returns|Backend launch failed or exited|Read the output after the message; success requires Uvicorn's running/startup-complete lines.
Python “can't open file ... JOHN” or another path fragment|Arguments/path split, often involving spaces|Use the current 0.1.9 scripts/manage.py and project launcher. It includes the Windows subprocess quoting fix.
Attempted relative import / no known parent package|A package-internal Python file was launched directly|Use start-server/start-desktop or the documented -m module invocation, not python server/app.py.
Missing module / wrong executable|Wrong Python environment or incomplete setup|Use the project .venv and rerun the supported setup profile; keep the actual dependency error.
Address already in use|Another server owns that port|Check for your already-running backend; do not start a duplicate. Change ports only with origins/client URLs updated.
QLineEdit “wrapped C/C++ object ... deleted”|An older desktop build/environment is running|Use the updated desktop files and project launcher, not a stale globally installed executable.
!endtable
## Run from PowerShell to keep the evidence visible
```powershell
# Run from the folder containing start-server.bat
& ".\.venv\Scripts\python.exe" --version
.\start-server.bat
```
The initial startup banner is not a diagnostic verdict. Keep the following error lines. Paths containing spaces should not require renaming your Windows user profile. Do not remove your data directory to rebuild a broken virtual environment.
## Installer or FFmpeg warning
Confirm 64-bit supported Python, network/package access and organizational execution policy. If an FFmpeg installation succeeded but PATH is stale, reopen PowerShell and restart the backend. A Qt “Using FFmpeg” startup line is informational and does not prove the separate recording executable is installed.
@page|TROUBLESHOOTING|Browser errors and sign-in loops|Use the request reference and the actual server address
## “Internal error; reference …”
This means the backend caught an exception. The random reference is a lookup key, not the cause. Reproduce the error once, record the reference and look for its matching entry in the active or rotated structured application log.
```powershell
Select-String `
  -Path ".\sentinel-data\logs\application.jsonl*" `
  -Pattern "PASTE_REFERENCE_HERE"
```
Use your configured data path if different. Share the matching safe entry and the action that triggered it, rather than the entire database or raw camera URL. A reference that no longer appears may have rotated out or been cleared.
## Windows Unicode decoding failure
Earlier browser routes used the operating system's default text encoding. Current 0.1.9 includes the 0.1.8 fix: both HTML and embedded asset reads specify UTF-8. If the matching error is `UnicodeDecodeError`, confirm you updated the actual `server/app.py` used by the running backend, restart it and hard-refresh the browser. This known fix does not prove that every other internal error has the same cause.
## Login page keeps returning
Check the actual backend URL, cookie security, exact allowed origin and whether the account/session is still valid. Secure cookies belong with HTTPS; local HTTP development normally uses the supplied loopback launcher defaults. An origin includes the scheme, hostname and port—not a trailing slash or URL path. Do not enable wildcard origins to hide the problem.
## Browser cannot connect at all
Confirm the backend is still running. `127.0.0.1` opens only the current device; use the approved remote HTTPS address when the backend is elsewhere. If the port changed, update bookmarks and origins. An iframe/embed attempt may be blocked intentionally by the application's security headers; open the app at its origin root instead.
!note|NOT AN ERROR|“Remote access requires VPN/HTTPS” is a startup notice. If the process then closes, diagnose the subsequent launch error, as on page 33.
@page|TROUBLESHOOTING|Camera, PTZ and AI errors|A systematic order avoids weakening security unnecessarily
!table
Symptom|Check first|Do not assume
Unavailable / stopped tile|Backend running, correct source and fresh incoming frames|A saved camera means authentication or capture succeeded.
401 Unauthorized|Current camera password/provider token, account scope and stream access|Hostname approval bypasses the provider's login rules.
Hostname not approved|Current client version, detected exact host/port, approval or Settings rules|An old manually configured environment value is the only approval method.
Cannot resolve hostname|Spelling and DNS on the backend host|DNS works just because your laptop browser resolves it.
Disallowed resolved address|DNS answers and private-network rules|One safe DNS answer cancels an unsafe answer.
Unsupported / browser URL|Provider supplies an actual compatible rtsp:// endpoint|A vendor web viewing page or rtsps:// link is interchangeable with RTSP.
PTZ fails but video works|ONVIF support, port, route and camera account rights|RTSP and ONVIF use the same service or privileges.
AI unavailable|Trusted compatible model, optional dependencies and AI startup event|The AI switch installs a model or provides guaranteed detection.
!endtable
## A good isolation test
Verify one camera at a time from the backend's network context. Confirm camera-side RTSP configuration and a documented stream path. Prefer a low-resolution substream and disable optional AI while testing. If using a remote private camera, verify VPN routing and firewall access independently.
## Provider-specific compatibility
The initial stored address is pinned after checked DNS resolution. Some providers depend on hostname-based virtual routing or redirects and may need transport support not present here. Native codec support also varies by installation. Be prepared to test an alternative authorized camera endpoint or substream; do not broadly disable unsafe-address rules.
!note|PRIVACY|Native OpenCV/FFmpeg console output can contain sensitive connection details even when structured application logs redact request bodies. Review and redact anything before sharing it.
@page|TROUBLESHOOTING|Collect a useful support report|Enough evidence to diagnose—without exposing credentials
## Include these facts
- Software version and whether you updated backend, desktop or both.
- Operating system, Python version and whether you used the project launchers.
- Backend location versus client location: same PC, LAN, Raspberry Pi or remote VPN.
- Exact action and visible symptom: start server, sign in, enroll, view, record, finalize or play.
- Whether live frames work, recording is enabled on that camera and how long you waited.
- Recording diagnostics and the synthetic self-test message for recording issues.
- The internal-error reference and matching structured log entry where applicable.
## Safe diagnostic sequence
1. Record the failure time and action. Avoid repeated toggles/reconnects that make the evidence harder to interpret.
2. Check the relevant tab's status, then Refresh once.
3. Run the appropriate diagnostics; do not clear logs/activity until you have preserved needed evidence.
4. Confirm that you are inspecting the intended data directory and process. Multiple extracted copies can lead you to edit a file that the running server never uses.
5. Share the smallest useful excerpt, with confidential identifiers redacted as required by your organization.
## Never attach these to a public report
Do not send `credentials.key`, the database, a full backup, account passwords, session tokens, private TLS keys, unredacted RTSP links or private footage. Log usernames/client addresses and screenshots of the scene may also be sensitive even when passwords are absent.
## Distinguish the two success statements
“Recording self-test passed” means temporary write/encode/decode worked on that backend. “Camera recording works” means a recent finalized segment from that camera plays correctly. Report which one you actually verified. The difference helps distinguish encoder/storage issues from missing camera frames.
!note|LIMITATIONS ARE DIAGNOSTIC INFORMATION|Include whether the link is RTSP versus RTSPS/vendor-cloud, whether a token expires and whether the backend can reach the destination. Do not paste the secret itself.
@page|QUICK REFERENCE|Glossary and everyday shortcuts|Plain-language terms used throughout this manual
!table
Term|Meaning in this application
Backend|The computer/process that connects to cameras, stores state and records video.
Client|The browser or PyQt desktop used to view/control that backend.
RTSP|The camera streaming protocol accepted as rtsp:// in this release. Sometimes mistyped as “rstp.”
ONVIF / PTZ|Camera interoperability/control service; pan, tilt and zoom need compatible hardware and permissions.
CIDR|An address-range notation such as 192.168.50.0/24 or one address as /32.
Origin|A browser scheme + hostname + port, for example https://cctv.example.com:8443.
Loopback|The current machine; commonly 127.0.0.1. Not a different device on your LAN.
Segment|A chunk of recorded video that appears in the library after MP4 finalization.
FFmpeg / libx264|The backend media tool and H.264 encoder needed by the recording pipeline.
MiB versus GB|Binary megabytes for free-space reserve; decimal gigabytes for recording quota.
Approval|Permission for an exact target/port; not provider authentication or firewall configuration.
Pending restart|A saved deployment preference that is not yet active in the current backend process.
Audit versus activity|Audit tracks actions/security history; activity tracks detections and operational events.
Encryption key|credentials.key decrypts stored camera configuration; it does not encrypt the video files.
!endtable
## Shortcuts worth remembering
**PyQt:** click a populated tile to expand; Enter/Space works on a focused feed; Escape or Back to grid returns. The global toolbar refreshes whichever tab you are using. **Browser:** use Refresh tab for current data; use a hard refresh after updating the application if you suspect stale assets. **Both:** sign out on shared devices and wait for a finalized file before declaring recording successful.
@page|QUICK REFERENCE|Acceptance and handover checklist|Print this page and keep the completed copy with your deployment record
## Installation record
Site / purpose: ______________________________________________________
Backend host and OS: _________________________________________________
Approved client URL: __________________________________________________
Runtime data directory: ________________________________________________
Software version / date: _______________________________________________
Responsible administrator: _____________________________________________
## Verify before relying on the system
- [ ] One backend worker starts reliably; launch errors are understood and resolved.
- [ ] Administrator sign-in works; viewer/operator permissions were checked as appropriate.
- [ ] Each required camera shows fresh live frames, including after a backend restart.
- [ ] Required host/IP approvals and narrow camera-network rules are documented.
- [ ] FFmpeg/libx264 and storage diagnostics pass on the actual backend.
- [ ] A recent finalized segment from each recording-enabled camera plays correctly.
- [ ] Motion/AI behavior was tested in representative conditions, if those features are required.
- [ ] Retention, free-space reserve and storage monitoring are appropriate for the site.
- [ ] Remote access uses the intended VPN/HTTPS/firewall controls; origins and certificates are correct.
- [ ] Complete backup includes the matching encryption key; a trusted restore was tested.
- [ ] Operators understand destructive clearing actions and how to preserve incident evidence.
## Keep these release documents nearby
The source archive includes `docs/SETTINGS.md`, `docs/SETTINGS_INVENTORY.md`, `docs/RECORDING_TROUBLESHOOTING.md`, `docs/SECURITY.md`, `docs/MAINTENANCE.md` and deployment examples. Some historical guides describe earlier releases; use this manual and the current settings inventory for 0.1.9 behavior.
!note|DOCUMENT CONTROL|Manual edition 1.0 • prepared 28 September 2026 • software baseline 0.1.9. Screenshots use a stopped documentation camera on Linux. Target Windows/Pi hardware acceptance remains the installer/operator's responsibility.
