"""Bounded, best-effort decoded substream workers. Not a lossless NVR pipeline."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import threading
import time
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import quote

from numpy import ndarray

# Must be set before opening VideoCapture. Do not log stream URLs. settings.apply() replaces
# this at startup with the configured transport and low-latency options.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "4194304")
import cv2

from .acceleration import decode_label, decode_params, encoders, resolve_ai_device
from .capture import FrameGrabber
from .config import AI_MODEL, MEDIA, QUOTA_GB, RETENTION_DAYS
from .encoder import Segment, segments
from .logging_setup import event
from .recording_tools import ffmpeg_executable
from .security import decrypt
from .settings import runtime
from .store import db


def source(config: dict[str, Any]) -> str | int:
    if config["kind"] == "usb":
        return config["usb_index"]
    auth = ""
    if config["username"]:
        auth = quote(config["username"], safe="") + ":" + quote(config["password"], safe="") + "@"
    host = config["host"]
    if ":" in host:
        host = "[" + host + "]"
    return f"rtsp://{auth}{host}:{config['port']}{config['path']}"


def load_config(row: Mapping[str, Any]) -> dict[str, Any]:
    return json.loads(decrypt(row["config"]))


def add_event(camera_id: str, kind: str, details: str) -> None:
    event("camera_event", camera_id=camera_id, kind=kind)
    with db() as c:
        c.execute(
            "INSERT INTO events(camera_id,kind,details,created) VALUES(?,?,?,?)",
            (camera_id, kind, details, time.time()),
        )


_prune_lock = threading.Lock()


def prune() -> None:
    with _prune_lock:
        _prune()


def _prune() -> None:
    cutoff = time.time() - RETENTION_DAYS * 86400
    with db() as c:
        rows = c.execute("SELECT * FROM recordings ORDER BY created").fetchall()
        total = sum(r["size"] for r in rows)
        for r in rows:
            if r["created"] >= cutoff and total <= QUOTA_GB * 1_000_000_000:
                break
            (MEDIA / r["filename"]).unlink(missing_ok=True)
            c.execute("DELETE FROM recordings WHERE id=?", (r["id"],))
            total -= r["size"]
        # Limit metadata growth; audit history is retained for 90 days.
        c.execute(
            "DELETE FROM events WHERE created < ?",
            (time.time() - runtime("event_retention_days") * 86400,),
        )
        c.execute("DELETE FROM audit WHERE created < ?", (time.time() - 90 * 86400,))


def fit(frame: ndarray, width: int, height: int) -> ndarray:
    """Downscale to fit ``width``x``height`` (never upscale); even dimensions for encoders."""
    h, w = frame.shape[:2]
    scale = min(1.0, width / w, height / h)
    size = (max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2))
    if size == (w, h):
        return frame
    return cv2.resize(frame, size, interpolation=cv2.INTER_AREA)


class Worker:
    """One camera: capture, motion/AI analysis, recording and live JPEG publication.

    Two rates are independent:

    * **processing** (``config["fps"]``) - motion, AI and recording;
    * **live preview** - while someone watches, JPEGs are published up to
      ``live_stream_max_fps``; otherwise about once per second so snapshots stay fresh while
      CPU use stays low (important on Raspberry Pi).
    """

    VIEW_GRACE_SECONDS = 5.0  # keep the fast preview rate this long after the last viewer poll
    IDLE_PREVIEW_SECONDS = 1.0
    STALE_SECONDS = 10.0

    def __init__(
        self,
        camera_id: str,
        config: dict[str, Any],
        detector: Any = None,
        ai_lock: threading.Lock | None = None,
        ai_options: dict[str, Any] | None = None,
    ) -> None:
        self.id, self.config = camera_id, config
        self.detector, self.ai_lock = detector, ai_lock
        self.ai_options = ai_options or {}
        self.halt = threading.Event()
        self.lock = threading.Lock()
        self.jpeg: bytes | None = None  # latest encoded preview frame
        self.seq = 0  # increments with each published JPEG; used by live streams
        self.last_frame = float("-inf")  # monotonic; never
        self.last_publish = 0.0  # monotonic
        self.viewed_until = 0.0  # monotonic
        self.status = "connecting"
        self.recording_status = "off"
        self.ai_status = "ready" if detector else "unavailable"
        self.decoder = "cpu"
        self.source_fps = 0.0
        self.output_fps = 0.0
        self.writer: cv2.VideoWriter | None = None  # open intermediate recording segment
        self.raw: Path | None = None  # the open temporary segment
        self.started = 0.0  # wall-clock start of the open segment (stored with the recording)
        self.segment_clock = 0.0  # monotonic start of the open segment
        self.written = 0  # frames written to the open segment
        self.last_codec = ""
        self.finalize_requested = threading.Event()  # set by HTTP; honoured by the capture thread
        self.last_event = float("-inf")  # monotonic clock: immune to wall-clock changes
        self.last_ai = float("-inf")
        self.thread = threading.Thread(target=self.run, daemon=True, name="camera-" + camera_id)

    # ---- State shared with HTTP handlers -------------------------------------------------------

    def set_status(self, status: str) -> None:
        if self.status != status:
            event("camera_status", camera_id=self.id, status=status)
        self.status = status

    def start(self) -> None:
        event("camera_worker_start", camera_id=self.id)
        self.thread.start()

    def mark_viewed(self) -> None:
        """Called by snapshot/stream handlers: switch to the fast live preview rate."""
        self.viewed_until = time.monotonic() + self.VIEW_GRACE_SECONDS

    def viewed(self) -> bool:
        return time.monotonic() < self.viewed_until

    def snapshot(self) -> bytes | None:
        with self.lock:
            return self.jpeg if time.monotonic() - self.last_frame < self.STALE_SECONDS else None

    def latest(self) -> tuple[int, bytes] | None:
        """Newest fresh JPEG with its sequence number, for live streaming."""
        with self.lock:
            if self.jpeg is None or time.monotonic() - self.last_frame >= self.STALE_SECONDS:
                return None
            return self.seq, self.jpeg

    def preview_interval(self) -> float:
        if self.viewed():
            return 1 / max(1, runtime("live_stream_max_fps"))
        return self.IDLE_PREVIEW_SECONDS

    def preview_due(self, now: float) -> bool:
        return now - self.last_publish >= self.preview_interval() * 0.95

    def publish(self, frame: ndarray) -> bool:
        """JPEG-encode ``frame`` once for all viewers."""
        ok, encoded = cv2.imencode(
            ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, runtime("jpeg_quality")]
        )
        if not ok:
            return False
        now = time.monotonic()
        if self.last_publish and self.viewed():
            gap = now - self.last_publish
            if gap > 0:
                rate = 1 / gap
                self.output_fps = (
                    rate if not self.output_fps else self.output_fps * 0.8 + rate * 0.2
                )
        elif not self.viewed():
            self.output_fps = 0.0
        with self.lock:
            self.jpeg = encoded.tobytes()
            self.seq += 1
            self.last_frame = time.monotonic()
        self.last_publish = now
        return True

    # ---- Recording ------------------------------------------------------------------------------

    def finish_segment(self) -> None:
        """Close the open segment and hand it to the background encoder (non-blocking)."""
        if self.writer is None:
            return
        self.writer.release()
        self.writer = None
        raw, self.raw = self.raw, None
        if raw is None:
            return
        if self.written == 0:
            raw.unlink(missing_ok=True)
            return
        self.recording_status = "finalizing"
        segments.submit(Segment(self.id, raw, self.started, self._segment_done))

    def request_finalize(self) -> bool:
        """Ask the capture thread to close the open segment; False when none is open."""
        if self.writer is None:
            return False
        self.finalize_requested.set()
        return True

    def _segment_done(self, segment: Segment, codec: str | None) -> None:
        """Encoder-thread callback: index the finished MP4 or report the failure."""
        output = segment.raw.with_suffix(".mp4")
        if codec is None:
            self.recording_status = "encoder_error"
            add_event(
                self.id,
                "recording_error",
                "Segment could not be finalized; check FFmpeg and free disk space",
            )
            return
        try:
            size = output.stat().st_size
            with _prune_lock, db() as c:
                c.execute(
                    "INSERT INTO recordings VALUES(?,?,?,?,?)",
                    (output.stem, self.id, output.name, segment.started, size),
                )
            prune()
        except Exception as exc:  # noqa: BLE001 - storage failures are reported, not fatal
            output.unlink(missing_ok=True)
            self.recording_status = "storage_error"
            event("recording_index_failed", camera_id=self.id, error_type=type(exc).__name__)
            return
        self.last_codec = codec
        if self.recording_status == "finalizing":
            self.recording_status = "ready"
        event(
            "recording_finalized",
            camera_id=self.id,
            recording_id=output.stem,
            size=size,
            encoder=codec,
        )

    def _open_segment(self, frame: ndarray) -> bool:
        prune()
        if shutil.disk_usage(MEDIA).free < runtime("min_free_mb") * 1024 * 1024:
            self.recording_status = "disk_low"
            return False
        self.raw = MEDIA / (uuid.uuid4().hex + ".avi")
        self.started = time.time()
        self.segment_clock = time.monotonic()
        self.written = 0
        self.writer = cv2.VideoWriter(
            str(self.raw),
            cv2.VideoWriter.fourcc(*"MJPG"),
            self.config["fps"],
            (frame.shape[1], frame.shape[0]),
        )
        if not self.writer.isOpened():
            self.writer.release()
            self.writer = None
            self.raw.unlink(missing_ok=True)
            self.raw = None
            self.recording_status = "writer_error"
            return False
        return True

    def record(self, frame: ndarray) -> None:
        """Append ``frame`` keeping real-time pacing at the segment's nominal frame rate.

        Frames are skipped when processing runs ahead and repeated (up to one second's worth)
        when the source or CPU falls behind, so playback speed matches wall-clock time.
        """
        if not self.config["recording"]:
            return
        if not ffmpeg_executable():
            self.recording_status = "ffmpeg_missing"
            return
        now = time.monotonic()
        requested = self.finalize_requested.is_set()
        if requested:
            self.finalize_requested.clear()
        if self.writer is not None and (
            requested or now - self.segment_clock >= runtime("segment_seconds")
        ):
            self.finish_segment()
        if self.writer is None and not self._open_segment(frame):
            return
        writer = self.writer
        if writer is None:  # _open_segment returned True without a writer: nothing to write
            return
        fps = self.config["fps"]
        due = int((time.monotonic() - self.segment_clock) * fps) + 1 - self.written
        if due > 0:
            for _ in range(min(due, fps)):
                writer.write(frame)
            self.written += min(due, fps)
        self.recording_status = "recording"

    # ---- Analysis -------------------------------------------------------------------------------

    def analyze(self, frame: ndarray, previous: ndarray | None) -> ndarray:
        small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (7, 7), 0)
        now = time.monotonic()
        if (
            self.config["motion"]
            and previous is not None
            and now - self.last_event > runtime("motion_cooldown_seconds")
        ):
            mask = cv2.threshold(cv2.absdiff(gray, previous), 25, 255, cv2.THRESH_BINARY)[1]
            ratio = cv2.countNonZero(mask) / mask.size
            if ratio > self.config["motion_threshold"]:
                add_event(self.id, "motion", f"Changed image area: {ratio:.1%}")
                self.last_event = now
        if (
            self.config["ai"]
            and self.detector
            and self.ai_lock is not None
            and now - self.last_ai >= runtime("ai_interval_seconds")
        ):
            self._detect(frame, now)
        return gray

    def _detect(self, frame: ndarray, now: float) -> None:
        lock = self.ai_lock
        # Shared model avoids one model allocation per camera. Never block another worker.
        if lock is None or not lock.acquire(blocking=False):
            return
        try:
            self.last_ai = now
            result = self.detector.predict(
                frame,
                classes=[0, 2, 3, 5, 7],
                conf=runtime("ai_confidence"),
                imgsz=runtime("ai_image_size"),
                verbose=False,
                **self.ai_options,
            )[0]
            labels = sorted({result.names[int(x)] for x in result.boxes.cls.tolist()})
            if labels:
                add_event(self.id, "detection", ", ".join(labels))
            self.ai_status = "ready"
        except Exception as exc:  # noqa: BLE001 - optional AI must never stop the camera
            if self.ai_status != "inference_error":
                event("ai_inference_failed", camera_id=self.id, error_type=type(exc).__name__)
            self.ai_status = "inference_error"
        finally:
            lock.release()

    def process(self, frame: ndarray, previous: ndarray | None) -> ndarray:
        """Motion/AI analysis plus recording; storage errors never stop live view."""
        previous = self.analyze(frame, previous)
        try:
            self.record(frame)
        except Exception as exc:  # noqa: BLE001 - keep live view running
            if self.writer is not None:
                self.writer.release()
                self.writer = None
            if self.raw is not None:
                self.raw.unlink(missing_ok=True)
                self.raw = None
            if self.recording_status != "storage_error":
                event("recording_storage_error", camera_id=self.id, error_type=type(exc).__name__)
            self.recording_status = "storage_error"
        return previous

    # ---- Capture loop ---------------------------------------------------------------------------

    def open_capture(self) -> Any:
        """Open the source, preferring hardware decode for network streams."""
        if self.config["kind"] != "ip":
            cap = cv2.VideoCapture(source(self.config))
            with contextlib.suppress(Exception):  # not every backend supports buffer size
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.decoder = "cpu"
            return cap
        params = [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
            runtime("open_timeout_ms"),
            cv2.CAP_PROP_READ_TIMEOUT_MSEC,
            runtime("read_timeout_ms"),
        ]
        hardware = decode_params(runtime("hardware_decode"))
        started = time.monotonic()
        cap = cv2.VideoCapture(source(self.config), cv2.CAP_FFMPEG, params + hardware)
        # A quick failure with hardware requested is a decoder problem, not a network timeout:
        # retry in software instead of leaving the camera offline.
        if hardware and not cap.isOpened() and time.monotonic() - started < 2:
            cap.release()
            event("hardware_decode_fallback", camera_id=self.id)
            cap = cv2.VideoCapture(source(self.config), cv2.CAP_FFMPEG, params)
        self.decoder = decode_label(cap) if hardware else "cpu"
        return cap

    def stream(self, grabber: FrameGrabber) -> None:
        """Process frames from ``grabber`` until the source ends, stalls or the worker halts."""
        width, height = runtime("preview_width"), runtime("preview_height")
        stall = runtime("read_timeout_ms") / 1000 + 2
        seq, previous, next_process = 0, None, 0.0
        while not self.halt.is_set():
            got = grabber.next_frame(seq, stall)
            if got is None:
                return
            seq, frame = got
            now = time.monotonic()
            process_due, preview_due = now >= next_process, self.preview_due(now)
            if process_due or preview_due:
                frame = fit(frame, width, height)
                if process_due:
                    next_process = max(next_process + 1 / self.config["fps"], now)
                    previous = self.process(frame, previous)
                if preview_due:
                    self.publish(frame)
                self.source_fps = grabber.source_fps()
                self.set_status("online")
            # Sleep until the next due time; short slices notice new viewers quickly.
            wake = min(next_process, self.last_publish + self.preview_interval())
            self.halt.wait(min(max(0.0, wake - time.monotonic()), 0.1))

    def run(self) -> None:
        cap = None
        try:
            while not self.halt.is_set():
                self.set_status("connecting")
                grabber = None
                try:
                    cap = self.open_capture()
                    if not cap.isOpened():
                        raise RuntimeError("Unavailable")
                    grabber = FrameGrabber(cap, "grab-" + self.id).start()
                    self.stream(grabber)
                except Exception as exc:  # noqa: BLE001 - thread boundary; reconnect
                    if self.status != "error":
                        event("capture_error", camera_id=self.id, error_type=type(exc).__name__)
                    self.set_status("error")
                finally:
                    released = grabber is None or grabber.stop(
                        runtime("read_timeout_ms") / 1000 + 2
                    )
                    if cap is not None and released:
                        cap.release()
                    elif cap is not None:
                        # Releasing while a native read is blocked can crash the process.
                        event("capture_release_deferred", camera_id=self.id)
                    cap = None
                    self.finish_segment()
                if not self.halt.is_set():
                    self.set_status("offline")
                    self.halt.wait(runtime("reconnect_seconds"))
        finally:
            self.set_status("stopped")
            if cap is not None:
                cap.release()
            self.finish_segment()


class Engine:
    def __init__(self) -> None:
        self.workers: dict[str, Worker] = {}
        self.detector: Any = None  # shared optional YOLO model
        self.ai_error = ""
        self.ai_options: dict[str, Any] = {}
        self.maintenance: threading.Thread | None = None
        self.ai_lock = threading.Lock()
        self.maintenance_stop = threading.Event()

    def _load_ai(self) -> None:
        self.ai_error = ""
        self.ai_options = {}
        if not AI_MODEL:
            return
        try:
            if not Path(AI_MODEL).is_file():
                raise RuntimeError("Trusted local model unavailable")
            from ultralytics import YOLO

            device, half = resolve_ai_device(runtime("ai_device"))
            self.detector = YOLO(AI_MODEL)
            self.ai_options = {"device": device, "half": half}
            event("ai_device_selected", device=device, half=half)
        except Exception as exc:  # noqa: BLE001 - optional AI stack; failure is logged
            self.detector = None
            self.ai_error = (
                "AI model/dependencies unavailable; review the trusted local model setting and"
                " installed AI extra."
            )
            event("ai_start_failed", error_type=type(exc).__name__)

    @staticmethod
    def remove_orphan_segments() -> int:
        """Delete temporary segments left by a crash; they cannot be finalized reliably."""
        removed = 0
        for path in MEDIA.glob("*.avi"):
            with contextlib.suppress(OSError):
                path.unlink()
                removed += 1
        if removed:
            event("orphan_segments_removed", count=removed)
        return removed

    def start(self) -> None:
        self._load_ai()
        self.remove_orphan_segments()
        # Probe hardware encoders off the startup path so the first segment does not wait.
        threading.Thread(target=encoders.select, daemon=True, name="encoder-probe").start()
        with db() as c:
            rows = c.execute("SELECT * FROM cameras").fetchall()
        for row in rows:
            self.add(row["id"], load_config(row))
        self.maintenance_stop.clear()

        def maintain() -> None:
            while not self.maintenance_stop.wait(60):
                try:
                    prune()
                except Exception as exc:  # noqa: BLE001 - maintenance thread must keep running
                    event("retention_cleanup_failed", error_type=type(exc).__name__)
                    logging.getLogger(__name__).error(
                        "Retention cleanup failed; inspect storage permissions and free space"
                    )

        self.maintenance = threading.Thread(target=maintain, daemon=True)
        self.maintenance.start()

    def add(self, camera_id: str, config: dict[str, Any]) -> None:
        from .agents.worker import AgentWorker

        factory = AgentWorker if config["kind"] == "agent" else Worker
        worker = factory(camera_id, config, self.detector, self.ai_lock, self.ai_options)
        self.workers[camera_id] = worker
        worker.start()

    def stop_one(self, camera_id: str) -> None:
        worker = self.workers.get(camera_id)
        if worker:
            worker.halt.set()
            worker.thread.join(
                timeout=2 * runtime("read_timeout_ms") / 1000
                + runtime("open_timeout_ms") / 1000
                + 20
            )
            if worker.thread.is_alive():
                raise RuntimeError("Capture driver did not stop; restart server before retrying")
            self.workers.pop(camera_id, None)

    def stop(self) -> None:
        self.maintenance_stop.set()
        for worker in self.workers.values():
            worker.halt.set()
        for camera_id in list(self.workers):
            self.stop_one(camera_id)
        # Give queued recordings a chance to finish before the process exits.
        segments.wait_idle(runtime("encoder_timeout") + 5)
        if self.maintenance:
            self.maintenance.join(timeout=5)
