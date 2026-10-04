# User guide

## 1. Users and permissions

Create the initial user with `sentinel-admin admin` from the activated virtual environment. The configured data directory must match the server's directory. Minimum password length is 12 characters. Use a password manager and unique passwords.

- **admin**: all functions, add/remove cameras, view audit log.
- **operator**: view all cameras/recordings/events, PTZ and feature switches.
- **viewer**: view all cameras, recordings and events only.

Create users locally with `sentinel-admin alice --role viewer`. Running it again resets that user's password/role and revokes all existing sessions for that user. User management is CLI-only. Roles apply to the whole installation; there are no per-camera permissions. Sessions expire after eight hours rather than renewing indefinitely.

## 2. Add an IP camera

1. Give the camera a DHCP reservation/static address. Verify that the backend—not just your laptop—can reach it.
2. Enable RTSP in the camera. Install current vendor firmware. Use a dedicated least-privilege camera user.
3. Choose **Add camera**, enter a friendly name, type `ip`, and paste a complete link into **RTSP URL**. Alternatively, use the separate literal IP, RTSP port (normally 554) and camera-specific path fields. See `RTSP_URLS.md` for examples.
4. Supply camera credentials if required. For a truly passwordless RTSP endpoint, leave both fields blank. Sentinel never bypasses camera authentication.
5. For Hikvision, try `/Streaming/Channels/102` for channel 1 substream. `/Streaming/Channels/101` is commonly channel 1 mainstream. NVR channel numbers and firmware vary. Confirm the path in the model's documentation rather than assuming all Hikvision devices match.
6. Other manufacturers require their own documented path; e.g. parameters in an RTSP path are accepted, but use the dedicated RTSP URL field for a complete link (the legacy IP field also accepts an `rtsp://` link for compatibility).
7. Save. Connection establishment is asynchronous. A saved camera can still be offline, unauthorized or misconfigured; the UI does not pretend enrollment proves connectivity.

The IP must be in `SENTINEL_CAMERA_NETWORKS`. Narrow the default private ranges to your actual camera VLAN or individual `/32` addresses. Hostnames are intentionally rejected to reduce DNS-rebinding risk. Cameras on a distant property need a VPN route from the backend to their private IPs. No discovery wizard, vendor-cloud integration, RTSP URL guessing or password recovery is implemented.

To change a camera IP/path/password in this version, remove it and re-add it. Old recordings remain until retention cleanup and appear under the old camera ID. A credential-preserving edit workflow is a future enhancement.

## 3. USB and integrated webcams

Select `usb` and index `0` for the first capture device on the server. Try other indices if necessary. IP fields are ignored for USB capture. On Linux, grant the service account access to the device through the `video` group or a targeted udev policy, not by running as root. Another application can hold a device exclusively. Enumeration order can change after reboot/replug; stable device-path selection is not implemented.

A Pi CSI ribbon camera using libcamera is not automatically a USB webcam. Configure a compatible V4L2 device or publish a supported RTSP stream separately. The browser does not request webcam access; it displays frames from the backend.

## 4. Live viewing

The PyQt6 client uses a fixed 2×2 wall with four slots per page. Click a populated tile to expand it, then select **Back to grid** or press **Escape**. More than four enrolled cameras use Previous/Next grid buttons; empty or unavailable feeds explicitly show **Unavailable**. Full-view controls include the existing recording/motion/AI switches and optional PTZ controls, subject to your role.

Since 0.3.0, each visible tile receives a continuous authenticated **MJPEG stream**: up to 15 frames per second by default (Settings → *Live stream max FPS*, 1–30), shown within a fraction of a second of the camera. Each browser tab and the desktop app stream up to four cameras at once and show the others by snapshots, about 2–3 per second. A feed that stops updating for 5 s is marked unavailable and reconnects automatically. A single backend worker per camera shares decoded frames across all viewers. Double-click a web feed for fullscreen where the browser permits it. Offline frames older than 10 seconds are never shown. The capture worker retries about five seconds after a failed connection.

Tiles show the delivered frame rate, plus **GPU** when the camera is decoded by the graphics card. For smoothness, GPU acceleration, Raspberry Pi tuning and troubleshooting, see [Performance and GPU](PERFORMANCE.md).

Live view is video only: there is no live audio, two-way talk, synchronized wall or instant replay. Bandwidth grows with cameras, viewers and frame rate. Only the Live tab streams. On slow links, lower the live FPS and JPEG quality or use camera sub-streams.

## 5. PTZ

Install `.[ptz]`. Enable ONVIF on the camera; some Hikvision firmware requires a separately provisioned ONVIF user. This version uses the same stored camera username/password for RTSP and ONVIF, so provision a compatible account or adapt the configuration model.

The arrows and zoom buttons issue short normalized continuous moves (default 0.35 seconds) with a device timeout plus an explicit stop. The **Stop** button sends an ONVIF stop command. Only one PTZ operation is permitted at a time server-wide; concurrent requests receive 409. A stop submitted while another command is running may receive 409: the active command must stop in its `finally` block and via the device timeout. This is not an emergency-stop system. Mechanical limits, supported ranges and timeout behavior must be tested on each camera.

Fixed-lens cameras cannot acquire PTZ capabilities from software. Digital crop/zoom, presets, tours and vendor-specific controls are not implemented. Cross-host/port ONVIF service URLs are rejected by the adapter. Devices that advertise a different service port need an explicitly reviewed adapter change, not a bypass of the network guard.

## 6. Recording and playback

Enable **Record** per camera. FFmpeg must be on the service's PATH (or set in Settings). It needs either `libx264` or a working GPU H.264 encoder; Sentinel tests GPU encoders automatically and falls back to `libx264`. Segments are created in `SENTINEL_DATA/media`, finalized as H.264 MP4 with faststart, then listed for playback. A segment appears only after finalization; wait roughly one minute. Files already finalized support byte-range playback.

Capture is reduced to at most 960×540 (configurable) and recorded at the camera's configured FPS (default 12 for new cameras). Frames are paced against the clock, so slow moments repeat the previous frame instead of shortening the video. Since 0.3.0, segments are encoded in the background (GPU when available), so encoding no longer freezes live view or leaves gaps. **Finish segment now** (Recording diagnostics) closes the current segment immediately without interrupting live view. Fixed-rate output can have duration/timestamp drift under load. There is no original bitstream preservation, audio, pre-event buffer, event-only mode or forensic integrity signing.

The latest 500 segments are listed. There is no calendar search/pagination UI. The browser plays from an authenticated URL; Qt downloads the selected segment into a temporary private directory for native playback. Those downloads are retained until normal application exit; an application/OS crash can leave temporary copies. Protect the desktop disk and purge crash leftovers according to policy.

Default retention: 7 days and a soft 20 GB finalized-file quota, oldest first. Cleanup runs every minute and on segment finalization. Temporary AVI files and recordings being written are outside the soft quota. Recording pauses starting a new segment when free space is below 512 MiB; this is not a full disk-reservation guarantee.

## 7. Motion and AI

Motion is a simple blurred grayscale frame-difference detector. Alerts are stored as events with a 15-second motion cooldown. Shadows, insects, rain, auto-exposure and camera movement can trigger it. There are no regions of interest, schedules or motion snapshots in this version.

AI is optional: install `.[ai]`, obtain a legally licensed, trusted local Ultralytics-compatible detection model using the standard COCO class mapping, set `SENTINEL_AI_MODEL` to its absolute file path, then restart. Only load model files from trusted sources—some model formats can execute code during loading. The server does not download weights for you. Enable AI per camera. The shared model runs at most once every five seconds per camera, skipping inference if another camera is using it. It detects person/car/motorcycle/bus/truck classes at confidence 0.5. Class mappings for custom models must be changed in code. Do not enable AI on the Pi until you have profiled CPU, latency and thermals.

Events update in the browser and Qt every five seconds. **No email, SMS, push, audible alarm, notification acknowledgment, object tracking or identity recognition is included.** Detection accuracy has not been evaluated on your environment.

## Troubleshooting

| Symptom | Check |
|---|---|
| Login works then immediately returns to login | Secure cookies need HTTPS; for local-only development set secure flag to 0 and use exactly the configured origin |
| 403 Origin not permitted | Exact scheme/host/port in `SENTINEL_ORIGINS`; no trailing slash; do not use `*` |
| 422 when adding an IP | Literal allowed IP, valid path and port, correct field values; USB requires type `usb` |
| Camera offline | VLAN route/firewall, RTSP enabled, path, credentials, stream connection limits, camera codec/substream settings |
| USB unavailable | Device on backend machine, capture permissions, index, another app, V4L2/Windows privacy settings |
| FFmpeg missing / encoder error | Run `ffmpeg -encoders` as the service account and confirm `libx264`; verify permissions and free disk |
| PTZ fails | Optional dependency, ONVIF enabled, account/profile permissions, advertised service endpoint, physical support |
| AI unavailable | Local model path, optional dependencies, standard class mapping, restart after setting environment |
| Playback fails | File finalized, browser/Qt H.264 support, file not pruned, disk/driver issues |
| Desktop TLS error | Trusted certificate matching URL hostname and valid date; never ignore certificate errors |
| Capture will not stop | A native USB driver can hang outside timeout support. Restart backend; isolate capture into processes before commercial scale |

## Host/IP approval prompts (0.1.6)
See [Destination approvals](DESTINATION_APPROVALS.md) for the automatic detection and confirmation workflow in both dashboards.

## Settings (0.1.7)
Use the admin-only Settings tab in either client for shared preferences and host approvals. Read the [Settings guide](SETTINGS.md) before reducing retention or quota.

## 0.1.9 advanced Settings and recording checks
Use [Detailed Settings](SETTINGS.md) for live versus restart-required controls and separate confirmed data-clearing actions. Use [Recording troubleshooting](RECORDING_TROUBLESHOOTING.md) when the library stays empty. The top Refresh control is available on every tab in both clients.
