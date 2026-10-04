# Sentinel Webcam Agent · 0.3.0
**Developed by Ariko & Arena**

An independent, headless Python client for **Windows and Linux**. It connects **outbound** to a Sentinel 0.2.0 or newer backend using a unique device token; no listening port or inbound firewall rule is needed on the device. It has no PyQt, FastAPI, ONVIF or AI dependency. The full backend does not have to be installed on the device.

## What happens when you run it

1. Validate JSON/INI settings and read the local token file.
2. Authenticate to the configured backend **before opening a webcam**.
3. Probe configured camera indices in order (default 0–3), selecting the first working webcam. Capture only that camera.
4. Send resized JPEG frames over authenticated HTTPS, normally 5 FPS. No audio, desktop capture, remote commands or video files on the client.
5. If no camera is available, send `no_camera` status and retry every 30 seconds; do not upload video. No backend camera slot is allocated until its first valid frame.
6. On connection failure, release capture, drop frames and retry; there is **no offline video buffer**. A revoked/invalid credential stops the client with exit code 2. A stopped backend, unavailable network or full camera limit is retried.

**Install/run only on devices you own or are authorized to administer, with the device users’ knowledge.** Capture is enabled by default when intentionally launched. Startup installation is a separate explicit step, not performed by setup scripts. The backend may record/analyze the feed according to its recording, motion and AI settings. To opt out, stop the process/task/service or set `capture.enabled=false` and restart. Disabled mode sends status only.

## 1 · Prepare the backend and issue a token

- Run backend **0.2.0 or newer** (older versions lack the device endpoints). The 0.3.0 agent uses the same protocol as 0.2.0. The only difference is that `capture.fps` may now be up to 15, and values above 10 need backend 0.3.0.
- 0.3.0 agent changes: the newest webcam frame is always sent (no driver-buffer lag), and absent camera indices no longer flood the log with OpenCV warnings during scans.
- In the browser or PyQt admin dashboard, open **Devices → Register device**. Give it a recognizable name.
- Save the **one-time** token as `device.token`. Use one registration/token per device, never an administrator session/password.
- The browser can download the token; the desktop shows it for copying. Close the dialog after saving. Tokens are not available from later list/read requests.
- Publish the backend through a trusted HTTPS reverse proxy, preferably inside a VPN. See the full project's `deploy/Caddyfile.example`; it allows 512 KiB only on the frame endpoint. Configure the server certificate for the hostname/IP you actually use.
- Registering a device does **not** turn on its webcam. An authorized person must install/configure/start this client locally.

## 2 · Windows manual installation

Install a supported **64-bit Python 3.11+** with the `py` launcher. Extract the separate agent ZIP; keep its `agent` folder intact. In PowerShell, change into that folder:

```powershell
.\scripts\setup.ps1
Copy-Item .\config.example.json .\config.json
notepad .\config.json
# Save the issued token in device.token using Notepad (one line only).
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
icacls .\device.token /inheritance:r /grant:r "${me}:(F)"
.\.venv\Scripts\python.exe .\run.py --config .\config.json --check-config
.\scripts\start.ps1 -Config .\config.json
```

Review the resulting ACL: no unrelated users/groups should have access. Remove any pre-existing explicit grants if necessary. Keep configuration/token/CA files in a user-controlled private folder. Do not use shared folders or email tokens. Setup/start `.bat` wrappers are also supplied; they use a process-local PowerShell execution-policy override, not a persistent system policy change. Follow your organization's script-signing policy rather than bypassing it if required.

Allow **Settings → Privacy & security → Camera → Let desktop apps access your camera**. Close applications holding exclusive camera access. Press **Ctrl+C** in the running console to stop and release capture. No FFmpeg executable is required on the agent (recording is backend-side).

## 3 · Linux manual installation

On Debian/Ubuntu, install Python and venv support, then work inside the extracted `agent` directory:

```bash
sudo apt-get install python3 python3-venv
sh scripts/setup.sh
cp config.example.json config.json
# Edit config.json and save the one-line issued credential as device.token.
chmod 600 device.token config.json
.venv/bin/python run.py --config config.json --check-config
sh scripts/start.sh "$PWD/config.json"
```

Your account needs permission to access the relevant `/dev/video*` device. Desktop session ACLs may already provide this. If your distribution uses a `video` group, an administrator can add your account (`sudo usermod -aG video "$USER"`); sign out/in afterward. Do **not** solve this by running the agent as root or making all devices world-writable. Restrict membership to authorized users.

On Raspberry Pi/ARM Linux, Python wheel/native library availability depends on the OS and Python version; target-hardware installation remains an acceptance test. This client uses OpenCV/V4L2 webcams, **not** a dedicated libcamera/Picamera2 CSI-camera integration.

## 4 · JSON or INI: configure IP and port

Both included examples are equivalent. Paths resolve relative to the configuration file, not the shell's current directory. INI booleans must be `true`/`false`; indices use a comma-separated list. Unknown sections/keys are rejected to catch typos.

| Section/key | Default / meaning |
|---|---|
| `connection.scheme` | `https`; remote HTTP is rejected. `http` is accepted only for loopback testing. |
| `connection.host` | Required IP or hostname **without** a URL/path; IPv6 is accepted unbracketed. |
| `connection.port` | 8443; change to your HTTPS listener's port (usually 443). Not necessarily the backend's internal 8000 port. |
| `connection.token_file` | Required path to the issued one-line credential. Owner-only file permissions required on Linux. |
| `connection.ca_file` | Empty = system trusted roots; otherwise a PEM CA certificate file. Certificate/hostname validation is never disabled. |
| `connection.timeout_seconds` | 10; allowed 2–60. Per-request network timeout. |
| `capture.enabled` | `true`; `false` disables all webcam opening/capture but keeps status reports. Restart after editing. |
| `capture.device_index` | `auto`, or an explicit integer 0–15. |
| `capture.scan_indices` | `[0,1,2,3]` (INI: `0,1,2,3`); 1–16 indices, each 0–15, searched in order. |
| `capture.width`, `height` | 960×540; bounds 160–1280 and 90–720. Frame aspect ratio is preserved; no upscaling. |
| `capture.fps` | 10; 1–15. JPEG upload cadence, not guaranteed delivered FPS. Values above 10 need backend 0.3.0 or newer. |
| `capture.jpeg_quality` | 75; 30–90. Automatically falls back to 50 if a frame would exceed 512 KiB. |
| `capture.backend` | `auto`; Windows uses DirectShow with an open-failure MSMF fallback; Linux uses V4L2. Explicit `dshow`, `msmf`, `v4l2` also accepted. |
| `capture.capture_timeout_seconds` | 8; 3–60. Parent terminates an unresponsive probe/read process after no frame progress. |
| `runtime.heartbeat_seconds` | 10; 2–30. Status interval when connected. |
| `runtime.reconnect_seconds` | 5; 1–60. Delay following transient delivery failures. |
| `runtime.scan_interval_seconds` | 30; 5–600. Delay after scanning all configured indices without a working stream. |
| `runtime.log_file` | `agent.log`; local rotating status/error log, 1 MiB with three backups. No tokens or frames are logged. |

For the sample `192.168.1.20:8443`, you must actually provide an HTTPS listener there. An IP connection needs a certificate whose Subject Alternative Name includes that IP. With a private CA, copy its **public root certificate** to the device and set `ca_file`; never copy its private key. The client does not use environment HTTP proxies and does not follow redirects: configure its final HTTPS address directly. TLS is required even on LAN/VPN, except loopback development.

`--check-config` validates schema, token syntax and basic Linux token permissions without network or webcam access. It does not verify server reachability, certificate acceptance, the credential's validity on that server or driver permissions.

## 5 · Optional automatic startup (explicit owner action)

### Windows Task Scheduler: at your sign-in

Use the account that has webcam access. First verify manual capture, then:

```powershell
.\scripts\register-task.ps1 -Config "$PWD\config.json" -WhatIf
.\scripts\register-task.ps1 -Config "$PWD\config.json"
# Optional: deliberately start now (registration alone does not start capture).
Start-ScheduledTask -TaskName 'Sentinel Webcam Agent'
```

Inspect **Task Scheduler → Sentinel Webcam Agent**. The supplied task uses your interactive session, limited privileges and a clear capture description. It runs at sign-in, not invisibly as SYSTEM before sign-in. It allows battery operation; change that in Task Scheduler if undesired. Standard-user task creation may be restricted by organizational policy.

```powershell
# Stop now AND prevent the next automatic start:
Disable-ScheduledTask -TaskName 'Sentinel Webcam Agent'
Stop-ScheduledTask -TaskName 'Sentinel Webcam Agent'
# Remove automatic startup completely:
Unregister-ScheduledTask -TaskName 'Sentinel Webcam Agent' -Confirm
```

Avoid simultaneous manual/task instances competing for one webcam. Task settings prevent overlapping task instances, not independent manual launches. A rejected token requires local intervention/restart; the task does not hide or bypass that failure.

### Linux systemd: system boot

Review `services/sentinel-webcam-agent.service`. The example assumes the **whole extracted `agent` directory** is at `/opt/sentinel-agent/agent` and its venv has been created there. Do not move a previously created venv: recreate it at the final path.

```bash
sudo useradd --system --user-group --home-dir /var/lib/sentinel-agent --shell /usr/sbin/nologin sentinel-agent
sudo usermod -aG video sentinel-agent
# Copy the reviewed source into /opt/sentinel-agent/agent first.
sudo sh /opt/sentinel-agent/agent/scripts/setup.sh
sudo install -d -o sentinel-agent -g sentinel-agent -m 700 /etc/sentinel-agent
sudo install -o sentinel-agent -g sentinel-agent -m 600 config.json /etc/sentinel-agent/config.json
sudo install -o sentinel-agent -g sentinel-agent -m 600 device.token /etc/sentinel-agent/device.token
# Edit /etc/sentinel-agent/config.json:
# runtime.log_file = /var/lib/sentinel-agent/agent.log
# Keep token_file=device.token; copy a public CA PEM here too if needed.
sudo install -m 644 /opt/sentinel-agent/agent/services/sentinel-webcam-agent.service /etc/systemd/system/
sudo systemctl daemon-reload
# This command intentionally starts webcam capture now and at subsequent boots:
sudo systemctl enable --now sentinel-webcam-agent
sudo systemctl status sentinel-webcam-agent
sudo journalctl -u sentinel-webcam-agent -n 50 --no-pager
```

Adjust group names, paths and access policy for your distribution. Keep `/opt` code and the venv administrator-owned, not writable by the service account. `StateDirectory` creates the private writable runtime directory; config is read-only to the hardened service. The service stops its whole process group, including capture children, and does not restart on credential rejection (exit 2).

```bash
sudo systemctl disable --now sentinel-webcam-agent
# To remove startup: also remove its .service file and run daemon-reload.
```

## 6 · Day-to-day operation and troubleshooting

- **Devices status, no camera tile:** expected for devices without webcams. Click Refresh. A tile is allocated after the first valid uploaded JPEG, subject to the backend camera limit.
- **No camera, but one is installed:** check OS camera privacy/permissions, another app using it, selected indices, USB connection and driver. Try Windows `backend=msmf`, or the correct explicit index. Disconnect/reconnect; scanning retries automatically. Devices exposing only unsupported virtual/CSI interfaces may require additional integration.
- **Tile becomes Unavailable:** snapshots expire after 10 seconds without fresh frames; the Devices connection label becomes offline after 90 seconds without contact. Capture pauses finalize backend segments. Paused/revoked devices retain their existing camera tile until removed.
- **Network/TLS failure:** verify host/port, route/VPN, firewall, server certificate validity and CA file. Do not disable certificate verification. Check the HTTPS reverse proxy's frame body limit.
- **HTTP 401/403 / exit 2:** check Devices registration; rotate/reactivate if appropriate. Replace only that device's token file, keep its permissions private, and restart locally. Registration tokens remain valid until rotated/revoked/removed; they do not expire like user sessions.
- **HTTP 409:** camera capacity is full. No-camera status still works. Increase the backend camera limit responsibly or remove an unused camera. Agent retries without buffering frames.
- **HTTP 429:** decoder/rate backpressure. Lower FPS/resolution or reduce device count. Frames are deliberately dropped, never queued without bound.
- **HTTP 413:** proxy/server body size exceeded. Use the supplied scoped proxy settings, reduce resolution/quality. Never raise every API body's limit indiscriminately.
- **Config/startup error:** check supported `.json`/`.ini` format, schema and bounds, correct absolute/relative paths, token content and permissions. Error output deliberately does not dump secret-bearing configuration.
- **Empty recording library:** live capture alone is not proof of recording. Enable recording in the camera controls, install FFmpeg on the backend, check disk space, and wait for segment finalization. See the full project's recording troubleshooting guide.
- **Emergency stop:** stop/disable the local task/service AND revoke the credential in Devices. Revocation blocks uploads; a disconnected process may take up to a network/capture timeout to release local hardware.

Remove the task/service before uninstalling. Revoke/delete its device registration and securely remove its token. Deleting a camera through the normal camera API also revokes the linked device to prevent accidental automatic recreation. Removing the **device** removes camera enrollment but retains finalized recordings.

## Maintenance boundaries

- `config.py`: schema/path/TLS policy and token-file checks.
- `capture.py`: spawned capture isolation, fixed shared-memory latest-frame slot, detection and driver timeout. Slot reads never wait on a producer lock; shutdown uses a lock-free stop flag so a killed/exited driver child cannot deadlock the parent.
- `transport.py`: scoped HTTP client; TLS validation, no redirects, status handling.
- `main.py`: lifecycle, reconnect, logs, signals; never handles shell commands from the backend.
- `scripts/`: explicit local setup/manual launch/Task Scheduler operations.
- `services/`: reviewed optional Linux boot service.
- `run.py` / `__main__.py`: launch compatibility for separate ZIP and full package.

Run `python agent/run.py --config ...` from the full project, `python run.py --config ...` from this folder, or `python -m agent --config ...` from its parent. Do not run `agent/main.py` directly: it uses package-relative imports. The full project also installs `sentinel-agent`; the standalone ZIP intentionally avoids installing all backend dependencies.

**Limits:** JPEG push is low-FPS monitoring, not RTSP/WebRTC or a lossless NVR. Bandwidth scales with compressed frame size × FPS × device count. The backend's existing recording path resizes, drops frames under load, records no audio, and can produce gaps/timing differences during synchronous encoding. Windows hardware, webcams/drivers, systemd/Task Scheduler deployment and Raspberry Pi performance need your environment's acceptance testing. No claim of zero vulnerabilities or production certification is made.
