# Live-view performance and GPU acceleration (0.3.0)

Sentinel 0.3.0 rebuilt the live-video path. Live view now shows each camera within a fraction of a
second, at up to 15 frames per second by default, on the CPU alone. Graphics hardware (GPU), when
present, takes over the heaviest work: video decoding, recording encoding and AI detection. Every
GPU path is detected automatically and falls back to the CPU on failure, so the same settings work
on a Windows PC with a graphics card, a Linux server without one, and a Raspberry Pi.

## What changed, and why live view was slow before

| Before (0.2.x) | Now (0.3.0) |
|---|---|
| The camera was read only as often as frames were processed. RTSP data queued up in FFmpeg's buffer, so every picture was older than the last: live view drifted up to **20 s behind** and showed decoding corruption when the buffer overflowed. | A dedicated grabber thread per camera reads at the camera's own speed and keeps only the newest frame. Delay stays constant (measured **~0.03 s** over a direct decoder) and decoding errors are gone. |
| Browsers and the desktop polled one JPEG snapshot every 250 ms or more (about **4 frames/s**), with one HTTP request per frame. | Each tile receives one continuous MJPEG stream (**12–15 frames/s** measured, configurable up to 30). Snapshots remain the automatic fallback. |
| The grid was rebuilt on every refresh, which made pictures flicker. | Tiles are updated in place. |
| A recording segment was encoded on the capture thread, so the picture froze while FFmpeg ran. | Segments are encoded in the background, on the GPU when possible. |
| "Finish segment now" restarted the camera. | It closes the segment without interrupting live view. |

Measured results are at the end of this guide.

## What is accelerated on each platform

| Work | Windows | Linux PC / server | Raspberry Pi 4 | Fallback |
|---|---|---|---|---|
| **Decoding** IP-camera video | Direct3D 11 (`d3d11`): NVIDIA, AMD and Intel GPUs | VA-API (`vaapi`, Intel/AMD) or Intel Quick Sync (`mfx`), **only if** your OpenCV build includes them. The standard `pip` OpenCV wheels for Linux usually do not, so Linux normally decodes on the CPU | CPU (the `pip` OpenCV build has no Pi hardware decoder) | CPU decoding |
| **Encoding** recordings (H.264) | NVIDIA NVENC, Intel QSV, AMD AMF | NVENC, QSV, VA-API | V4L2 M2M (`h264_v4l2m2m`), when the kernel and FFmpeg provide it | `libx264` on the CPU |
| **AI** person/vehicle detection | NVIDIA CUDA (half precision) | NVIDIA CUDA | CPU | CPU |

USB cameras attached to the server, and webcam agents, are decoded by the operating system's camera
driver. GPU decoding applies to RTSP IP cameras.

### How "auto" decides

* **Decoding:** OpenCV is asked for "any" hardware decoder when the camera connects. If none is
  usable, it decodes in software without an error. If you choose a specific type (for example
  `d3d11`) and the camera cannot open with it, the camera is reopened on the CPU automatically.
* **Encoding:** FFmpeg builds often *list* encoders whose hardware is missing (every NVENC-enabled
  build lists `h264_nvenc`, even on PCs without NVIDIA). Sentinel therefore runs a short real test
  encode with each candidate, in the order NVENC, QSV, AMF, VideoToolbox, VA-API, V4L2 M2M, and
  uses the first that works. Probing takes under a second. If the GPU encoder later fails for a
  segment, that segment is re-encoded with `libx264`; after three failures in a row the GPU encoder
  is demoted until the backend restarts or the encoder setting is changed. A driver problem never loses a recording.
* **AI:** CUDA is used when PyTorch reports an NVIDIA GPU; Apple MPS on Apple silicon; otherwise
  the CPU.

### Checking what is in use

* **Settings → Performance / GPU status** (browser and desktop, administrators): OpenCV version and
  hardware-decode support, the active recording encoder and which encoders were probed, the AI
  device, the live-stream limits, and for every camera its decoder, source frame rate, live frame
  rate and processing frame rate.
* Camera tiles show **GPU** (desktop badge "● LIVE · GPU", browser "GPU decode") when that camera is
  decoded on the GPU, and the browser shows the delivered live frame rate.
* **Recording diagnostics** shows the recording encoder (for example `h264_nvenc (GPU; setting: auto)`
  or `libx264 (CPU; setting: auto)`), and the self-test reports the encoder it used.

## Settings (Settings → Performance and GPU acceleration)

| Setting | Default | When to change it |
|---|---|---|
| Live stream max FPS (`live_stream_max_fps`) | 15 | Raise to 20–30 on a strong PC for smoother motion. Lower to 5–8 for slow remote links or a Raspberry Pi with several cameras. Applies immediately. |
| Max live streams (`max_live_streams`) | 32 | Total simultaneous live streams for the whole server. Extra viewers get snapshots. |
| Hardware decode (`hardware_decode`) | auto | Set `off` if a camera shows green or corrupted pictures with GPU decoding. Applies on the next camera connection. |
| Hardware encoder (`hardware_encoder`) | auto | Force one encoder, or `off` to always use `libx264`. |
| AI device (`ai_device`) | auto | `cpu` to keep the GPU free for other software. Restart required. |
| AI image size (`ai_image_size`) | 320 | 640 detects small or distant people/vehicles better; recommended with a GPU. |
| Processed width/height (`preview_width`, `preview_height`) | 960 × 540 | Size of live view and recordings. Lower values save CPU and bandwidth. |
| JPEG quality (`jpeg_quality`) | 75 | Lower (50–60) for remote viewing over mobile data. |
| Low-latency capture (`low_latency_capture`) | on | Turn off only if a camera shows grey or smeared frames. Restart required. |

Each camera's own **FPS** (in its settings) is the motion-detection and recording rate. It is
independent of live-view smoothness, which is set by *Live stream max FPS*.

## Getting the best results

1. **Use the camera's sub-stream for live view on small machines.** A 1080p or 4K main stream
   must be fully decoded 25–30 times a second, even though Sentinel shows it at 960 × 540. On a
   Hikvision camera, `/Streaming/Channels/102` (the sub-stream, typically 640 × 360 or 704 × 576)
   costs a fraction of the CPU. This is the biggest single saving on a Raspberry Pi.
2. **Lower the camera's own frame rate** in its web interface (for example 12–15 fps). Sentinel
   decodes every frame the camera sends.
3. **Install the GPU driver and an FFmpeg build with hardware encoders** on Windows (the "full" or
   "essentials" gyan.dev builds, or the BtbN builds, include NVENC, QSV and AMF). If your FFmpeg
   has no `libx264` (LGPL builds), recordings still work through a GPU encoder, and the diagnostics
   tell you there is no CPU fallback.
4. **Behind a reverse proxy,** make sure streams are not buffered; see
   [Deployment → Live video streams through a proxy](DEPLOYMENT.md#live-video-streams-through-a-proxy-030).
5. **Browsers** allow about six connections per site, so each browser tab streams at most four
   cameras and shows the rest by snapshots. The desktop app follows the same rule. Use the single
   camera view for the smoothest picture.

## Resource use to expect

Staying live means decoding every frame the camera sends. For one 1280 × 720, 25 fps H.264 camera on
two CPU cores without a GPU, the 0.3.0 backend used about **26 %** of one core with recording and
motion detection on. 0.2.1 used about 10 % on the same camera, but only because it fell behind:
it skipped decoding by letting video queue up, which caused the 12–20 s delay and the corrupted
frames. GPU decoding, the camera's sub-stream or a lower camera frame rate bring the CPU cost
down. Streaming to viewers adds very little: stream and snapshot modes measured the same CPU use.

## Measured results

Run on a 2-vCPU Linux x86-64 VM **without a GPU**. A local RTSP server (MediaMTX) carried a 1280 × 720, 25 fps
H.264 test camera whose frame number was drawn into the picture. Recording, motion detection and
10-second segments were on. Each run lasted 45 s. Raw data:
[`docs/reports/0.3.0/streaming-measurements.json`](../reports/0.3.0/streaming-measurements.json).

| | 0.2.1 (snapshot polling) | 0.3.0, snapshot polling | 0.3.0, live stream |
|---|---|---|---|
| Distinct frames shown per second | 3.9 | 4.0 | **11.5–12.4** |
| Delay added over a direct decoder (median) | **≈ 12.1 s** | ≈ 0.06 s | **≈ 0.03 s** |
| Delay growth during the run | +13.9 s (backlog) | 0.0 s | 0.0 s |
| Longest freeze | 0.51 s | 0.26 s | 0.14–0.17 s |
| Decoder errors in the log | 5 | 0 | 0 |
| Recordings finalized | 4 | 4 | 4 |
| Backend CPU (one core = 100 %) | ≈ 10 % | ≈ 26 % | ≈ 26 % |

The 12 fps ceiling here comes from the 2-vCPU VM, which was also running the test camera's
encoder. The streams target 15 fps. GPU paths could not be measured, because there was no GPU;
only their automatic fallbacks were verified.

## Measuring your own installation

`scripts/qa/streaming_qa.py` reproduces the measurement against any disposable test backend. It
needs FFmpeg, [MediaMTX](https://github.com/bluenviron/mediamtx) and a camera address that your
camera-network policy allows. Loopback addresses are blocked for cameras, so on Linux add a private
alias first, for example `sudo ip addr add 192.168.77.10/32 dev lo`.

```bash
# 1. RTSP server (mediamtx.yml: rtspAddress: 192.168.77.10:8554, rtspTransports: [tcp])
mediamtx mediamtx.yml &

# 2. Test camera: 1280x720 @ 25 fps with the frame number drawn as 16 squares
python scripts/qa/streaming_qa.py --write-filter filter.txt
date +%s.%N > t0
ffmpeg -re -readrate_initial_burst 0 -f lavfi -i testsrc2=size=1280x720:rate=25 \
  -filter_script:v filter.txt -c:v libx264 -preset ultrafast -tune zerolatency -g 25 \
  -pix_fmt yuv420p -f rtsp -rtsp_transport tcp rtsp://192.168.77.10:8554/cam &

# 3. Reference: decode the camera directly (gives the clock offset of this setup)
QA_RTSP_URL=rtsp://192.168.77.10:8554/cam QA_T0_FILE=t0 QA_MODE=direct \
  python scripts/qa/streaming_qa.py

# 4. Through Sentinel (disposable backend and admin; the camera is created and removed)
QA_URL=http://127.0.0.1:8765 QA_USER=qa-admin QA_PASSWORD=... \
QA_RTSP_URL=rtsp://192.168.77.10:8554/cam QA_T0_FILE=t0 QA_MODE=stream \
QA_SERVER_PID=<backend pid> python scripts/qa/streaming_qa.py
```

Each run prints JSON with `distinct_fps`, `max_freeze_s`, `delay_median_s`, `delay_p95_s`,
`drift_s`, `server_cpu_percent` (Linux only) and `recordings_finalized`. Subtract the direct
reference's `delay_median_s` from Sentinel's to get the delay Sentinel adds. `QA_MODE=snapshot`
emulates the 0.2.x polling clients. `-readrate_initial_burst 0` matters: FFmpeg 6.1 and newer
otherwise send the first 0.5 s in a burst, which shifts the reference clock.

## Troubleshooting

| Symptom | Check |
|---|---|
| Live view shows ~1 fps and "snapshot" behaviour | The browser or desktop fell back to snapshots: more than four streams in one tab, `max_live_streams` reached, or a proxy is buffering the stream. Streams are retried every 30 s. |
| Live view smooth on the LAN, jerky remotely | Bandwidth. Lower *Live stream max FPS* and *JPEG quality*, or use the camera sub-stream. |
| Green or corrupted picture after enabling GPU decoding | Set *Hardware decode* to `off` (driver issue) and reconnect the camera. |
| Diagnostics say `libx264 (CPU)` although the PC has a GPU | Your FFmpeg build lacks the GPU encoder, or the driver is missing/outdated. Check `ffmpeg -encoders`, update the driver, then restart the backend (the probe runs once per FFmpeg path). |
| AI device shows `cpu` on an NVIDIA PC | Install a CUDA-enabled PyTorch build for your Python version, then restart. |
| High CPU on a Raspberry Pi | Use the sub-stream, lower the camera frame rate, keep *AI image size* at 320 and keep the AI interval at 5 s or more. |
