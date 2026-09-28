# Empty recording library — diagnostic workflow (0.1.9)

An enabled checkbox alone does not prove recording is working. The backend needs incoming camera frames, an OpenCV MJPEG writer, writable storage with sufficient free space, and FFmpeg with the **libx264** encoder. The library lists finalized MP4 segments only.

## Step by step
1. Make sure the camera displays live video and is **online**. If it is Unavailable/offline/401, fix its connection or credentials first. A token rejected by a provider cannot produce recordings.
2. Enable **Record** on that existing camera. The global “record new cameras” default does not change existing cameras.
3. In the browser, open **Recordings → Refresh recording diagnostics**. In PyQt, use **Recording diagnostics** on the top toolbar (available from every tab).
4. Check the resolved FFmpeg path, libx264, writable media directory, free disk space versus the reserve, and the camera-specific status/hint.
5. Choose **Run synthetic recording self-test**. It tests temporary MJPEG writing, H.264 encoding and decoding. Its generated frames are clearly synthetic; it never adds a pretend camera recording to the library and deletes its temporary files. Passing it does not prove that your camera is sending frames.
6. Wait for the configured segment duration (default 60 seconds), plus encoding time, then Refresh the recording library. For quicker diagnosis, set segment duration to 10 seconds and save. Alternatively, **Finalize / reconnect** briefly stops that camera, attempts to finish any active segment, then reconnects it. It does not guarantee success if the encoder is broken.

## Common results
| Result | Meaning / next action |
|---|---|
| `off` / recording disabled | Enable recording on the specific camera. |
| `ffmpeg_missing` | Install FFmpeg or set its absolute executable path; restart the backend. |
| No libx264 | Install a FFmpeg build that includes H.264/libx264 encoding. |
| `disk_low` | Free space is below Settings → minimum free MiB. Free space or move the full data directory offline. Lowering the reserve too far risks disk exhaustion. |
| `writer_error` | Check storage permissions and OpenCV MJPEG support; run the self-test. |
| `storage_error` | Storage writes/cleanup failed. Inspect drive availability/permissions. Live preview is now allowed to continue instead of going offline solely due to a recording storage error. |
| `recording` | AVI segment is accumulating frames; MP4 is not finalized yet. |
| `finalizing` | FFmpeg is encoding. Wait; do not repeatedly reconnect. |
| `encoder_error` | Encoding failed/timed out. Check libx264, free space, permissions and encoder timeout. |
| Offline / no frames | Recording cannot work until live capture works. |

## Windows FFmpeg
If missing, install a trusted FFmpeg build; for example, where winget is available:

```powershell
winget install --id Gyan.FFmpeg --exact
```

Close and reopen PowerShell after installation. Check:

```powershell
where.exe ffmpeg
ffmpeg -hide_banner -encoders | Select-String libx264
```

Start Sentinel from the new terminal. If FFmpeg still is not found, paste the actual full executable path reported by `where.exe` into **Settings → Deployment → FFmpeg path**, save, and restart the backend. Enter the path without shell quotes; spaces are supported. Do not select an untrusted executable. For a service, its account/PATH may differ from your interactive terminal.

## Known limits
This remains a reduced-resolution, best-effort, silent recording pipeline. Finalization blocks that worker briefly, causing a capture gap. Temporary AVI files can exceed finalized-footage quota and need reserve storage. If encoding fails, the existing failed temporary segment is discarded; no recovery or zero-loss promise is made. A library can be empty because retention removed files, because no complete segment exists yet, or because the stream/toolchain failed.

Actual Linux synthetic encode/decode tests pass in this delivery. Your Windows camera hardware and recording path still require the above acceptance test. If it fails, send the diagnostic result and self-test message—not RTSP tokens, passwords, encryption keys or full secret-bearing URLs.
