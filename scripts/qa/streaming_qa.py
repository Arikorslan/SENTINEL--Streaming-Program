"""Measure live-view smoothness and delay end to end against a disposable QA server.

The RTSP test source must encode its frame number as 16 black/white squares across the top of a
1280x720 picture (see docs/guides/PERFORMANCE.md for the full procedure), published
at QA_SOURCE_FPS. Each received JPEG is decoded back to its frame number, which gives:

* distinct frames per second actually delivered to the viewer,
* end-to-end delay (receive time minus the frame's scheduled publish time). That reference
  carries a constant offset from publisher start-up, so run ``QA_MODE=direct`` first: it decodes
  the RTSP stream directly with OpenCV, and Sentinel's added latency is the difference between
  the two medians,
* drift (does delay grow over the run - the symptom of a backed-up capture buffer),
* the longest freeze between distinct frames (recording-segment stalls show up here).

Environment: QA_URL, QA_USER, QA_PASSWORD, QA_RTSP_URL, QA_T0_FILE (publisher start time),
QA_MODE=stream|snapshot|direct, QA_SECONDS (default 40), QA_SERVER_PID (optional, for CPU use).
The camera is created with recording on and 10-second segments, then removed.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from pathlib import Path

import cv2
import httpx
import numpy as np

H = {"X-Sentinel-Client": "1"}
SOURCE_FPS = float(os.getenv("QA_SOURCE_FPS", "25"))


def frame_filter() -> str:
    """FFmpeg filter drawing the frame number as 16 squares (white = 1, bit 0 on the left)."""
    boxes = []
    for bit in range(16):
        box = f"drawbox=x={20 + bit * 70}:y=20:w=60:h=60"
        boxes.append(f"{box}:color=black:t=fill")
        boxes.append(f"{box}:color=white:t=fill:enable='eq(mod(floor(n/{2**bit})\\,2)\\,1)'")
    return ",".join(boxes)


def frame_number(jpeg: bytes) -> int | None:
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None
    scale = image.shape[1] / 1280
    number = 0
    for bit in range(16):
        x, y = int((50 + bit * 70) * scale), int(50 * scale)
        if image[y - 3 : y + 3, x - 3 : x + 3].mean() > 128:
            number |= 1 << bit
    return number


def cpu_seconds(pid: str) -> float:
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def setup(client: httpx.Client) -> str:
    token = client.post(
        "/api/login",
        headers=H,
        json={"username": os.environ["QA_USER"], "password": os.environ["QA_PASSWORD"]},
    ).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    values = client.get("/api/settings").json()["values"]
    values["segment_seconds"] = 10
    assert client.put("/api/settings", headers=H, json=values).status_code == 200
    created = client.post(
        "/api/cameras",
        headers=H,
        json={"name": "Streaming QA", "rtsp_url": os.environ["QA_RTSP_URL"], "recording": True},
    )
    assert created.status_code == 201, created.text
    camera_id = created.json()["id"]
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if client.get(f"/api/cameras/{camera_id}/snapshot").status_code == 200:
            return camera_id
        time.sleep(0.5)
    raise SystemExit("Camera never produced a frame")


def receive_stream(client: httpx.Client, camera_id: str, seconds: float) -> list[tuple[float, int]]:
    samples: list[tuple[float, int]] = []
    buffer = b""
    end = time.monotonic() + seconds
    with client.stream("GET", f"/api/cameras/{camera_id}/stream", timeout=30) as response:
        assert response.status_code == 200, response.status_code
        for chunk in response.iter_bytes():
            buffer += chunk
            while True:
                head_end = buffer.find(b"\r\n\r\n")
                if head_end < 0:
                    break
                length = int(buffer[:head_end].lower().split(b"content-length:")[1].split()[0])
                start = head_end + 4
                if len(buffer) < start + length:
                    break
                number = frame_number(buffer[start : start + length])
                if number is not None:
                    samples.append((time.time(), number))
                buffer = buffer[start + length + 2 :]
            if time.monotonic() > end:
                break
    return samples


def receive_snapshots(
    client: httpx.Client, camera_id: str, seconds: float
) -> list[tuple[float, int]]:
    """Emulate the 0.2.x clients: one snapshot request every 250 ms."""
    samples: list[tuple[float, int]] = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        started = time.monotonic()
        response = client.get(f"/api/cameras/{camera_id}/snapshot")
        if response.status_code == 200:
            number = frame_number(response.content)
            if number is not None:
                samples.append((time.time(), number))
        time.sleep(max(0, 0.25 - (time.monotonic() - started)))
    return samples


def summarize(samples: list[tuple[float, int]], seconds: float, t0: float | None) -> dict:
    distinct: list[tuple[float, int]] = []
    for received, number in samples:
        if not distinct or number != distinct[-1][1]:
            distinct.append((received, number))
    gaps = [b[0] - a[0] for a, b in zip(distinct, distinct[1:], strict=False)]
    result = {
        "distinct_fps": round(len(distinct) / seconds, 2),
        "max_freeze_s": round(max(gaps), 2) if gaps else None,
        "frames": len(distinct),
    }
    if t0 is not None and distinct:
        delays = [received - (t0 + number / SOURCE_FPS) for received, number in distinct]
        window = max(1, int(len(delays) * 0.15))
        result.update(
            delay_median_s=round(statistics.median(delays), 2),
            delay_p95_s=round(sorted(delays)[int(len(delays) * 0.95) - 1], 2),
            drift_s=round(
                statistics.median(delays[-window:]) - statistics.median(delays[:window]), 2
            ),
        )
    return result


def receive_direct(rtsp_url: str, seconds: float) -> list[tuple[float, int]]:
    """Reference measurement: decode the camera directly, without Sentinel in the path."""
    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
    capture = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
    samples: list[tuple[float, int]] = []
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            ok, frame = capture.read()
            if not ok:
                break
            received = time.time()
            number = frame_number(cv2.imencode(".jpg", frame)[1].tobytes())
            if number is not None:
                samples.append((received, number))
    finally:
        capture.release()
    return samples


def measure_direct(seconds: float, t0_file: str | None) -> dict:
    receive_direct(os.environ["QA_RTSP_URL"], 3)  # warm-up connection, like the server's
    t0 = float(Path(t0_file).read_text(encoding="utf-8")) if t0_file else None
    summary = summarize(receive_direct(os.environ["QA_RTSP_URL"], seconds), seconds, t0)
    summary.update(mode="direct", seconds=seconds)
    return summary


def main() -> None:
    seconds = float(os.getenv("QA_SECONDS", "40"))
    mode = os.getenv("QA_MODE", "stream")
    t0_file = os.getenv("QA_T0_FILE")
    if mode == "direct":
        print(json.dumps(measure_direct(seconds, t0_file)))
        return
    with httpx.Client(base_url=os.getenv("QA_URL", "http://127.0.0.1:8765"), timeout=20) as client:
        camera_id = setup(client)
        time.sleep(3)  # let capture settle
        t0 = float(Path(t0_file).read_text(encoding="utf-8")) if t0_file else None
        pid = os.getenv("QA_SERVER_PID")
        cpu_before, wall_before = (cpu_seconds(pid) if pid else 0.0), time.monotonic()
        receive = receive_stream if mode == "stream" else receive_snapshots
        samples = receive(client, camera_id, seconds)
        summary = summarize(samples, seconds, t0)
        if pid:
            summary["server_cpu_percent"] = round(
                100 * (cpu_seconds(pid) - cpu_before) / (time.monotonic() - wall_before), 1
            )
        recordings = [
            r for r in client.get("/api/recordings").json() if r["camera_id"] == camera_id
        ]
        summary.update(mode=mode, seconds=seconds, recordings_finalized=len(recordings))
        client.delete(f"/api/cameras/{camera_id}", headers=H)
    print(json.dumps(summary))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--write-filter":
        Path(sys.argv[2]).write_text(frame_filter(), encoding="utf-8")
    else:
        main()
