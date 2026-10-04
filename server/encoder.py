"""Background recording finalization so capture threads never wait for FFmpeg.

Capture writes a temporary MJPEG ``.avi`` segment. When the segment closes it is queued here
and converted to H.264 MP4 by a small pool of encoder threads, using a probed hardware encoder
when available and ``libx264`` otherwise. The queue is bounded: if storage or the encoder falls
far behind, the oldest work is not silently accumulated without limit.
"""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .acceleration import SOFTWARE, EncoderProfile, encoders
from .logging_setup import event
from .recording_tools import NO_WINDOW, ffmpeg_executable
from .settings import runtime


def _run_ffmpeg(
    ffmpeg: str, profile: EncoderProfile, raw: Path, output: Path, timeout: float
) -> bool:
    pre, out = profile.arguments()
    command = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        *pre,
        "-i",
        str(raw),
        "-an",
        *out,
        "-movflags",
        "+faststart",
        str(output),
    ]
    try:
        result = subprocess.run(  # noqa: S603 - fixed argument list, no shell
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        output.unlink(missing_ok=True)
        return False
    if result.returncode or not output.is_file() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        return False
    return True


def encode_segment(raw: Path, output: Path, timeout: float | None = None) -> str:
    """Encode ``raw`` to H.264 ``output``; returns the codec used. Raises RuntimeError on failure.

    The selected hardware encoder is tried first; any failure retries with libx264 so a driver
    problem never loses a recording.
    """
    ffmpeg = ffmpeg_executable()
    if not ffmpeg:
        raise RuntimeError("FFmpeg unavailable")
    limit = float(timeout if timeout is not None else runtime("encoder_timeout"))
    profile = encoders.select()
    if profile is not SOFTWARE:
        if _run_ffmpeg(ffmpeg, profile, raw, output, limit):
            encoders.report_success(profile)
            return profile.codec
        encoders.report_failure(profile)
        event("hardware_encode_fallback", encoder=profile.codec)
    if _run_ffmpeg(ffmpeg, SOFTWARE, raw, output, limit):
        return SOFTWARE.codec
    raise RuntimeError("Encoder failed")


@dataclass
class Segment:
    """A closed temporary segment waiting for finalization."""

    camera_id: str
    raw: Path
    started: float
    on_done: Callable[[Segment, str | None], None]  # (segment, codec or None on failure)


class SegmentQueue:
    """Bounded FIFO with a small pool of daemon encoder threads, started lazily."""

    MAX_PENDING = 64

    def __init__(self, threads: int | None = None) -> None:
        cpus = os.cpu_count() or 1
        # One encoder on small machines (Pi); two where cores allow parallel segments.
        self.threads = threads or (2 if cpus >= 6 else 1)
        self._queue: queue.Queue[Segment | None] = queue.Queue(maxsize=self.MAX_PENDING)
        self._workers: list[threading.Thread] = []
        self._lock = threading.Lock()

    def _ensure_started(self) -> None:
        with self._lock:
            self._workers = [t for t in self._workers if t.is_alive()]
            while len(self._workers) < self.threads:
                worker = threading.Thread(
                    target=self._run, daemon=True, name=f"segment-encoder-{len(self._workers)}"
                )
                worker.start()
                self._workers.append(worker)

    def submit(self, segment: Segment) -> bool:
        """Queue a segment; False (and the raw file is removed) when the queue is full."""
        self._ensure_started()
        try:
            self._queue.put_nowait(segment)
        except queue.Full:
            event("recording_queue_full", camera_id=segment.camera_id)
            segment.raw.unlink(missing_ok=True)
            segment.on_done(segment, None)
            return False
        return True

    def pending(self) -> int:
        """Segments queued or being encoded (``Queue.unfinished_tasks`` covers both)."""
        return self._queue.unfinished_tasks

    def _run(self) -> None:
        while True:
            segment = self._queue.get()
            if segment is None:
                self._queue.task_done()
                return
            codec: str | None = None
            output = segment.raw.with_suffix(".mp4")
            try:
                codec = encode_segment(segment.raw, output)
            except Exception as exc:  # noqa: BLE001 - encoder thread boundary; reported below
                event(
                    "recording_encode_failed",
                    camera_id=segment.camera_id,
                    error_type=type(exc).__name__,
                )
                output.unlink(missing_ok=True)
            finally:
                segment.raw.unlink(missing_ok=True)
            try:
                segment.on_done(segment, codec)
            except Exception as exc:  # noqa: BLE001 - callback errors must not kill the pool
                event("recording_callback_failed", error_type=type(exc).__name__)
            finally:
                self._queue.task_done()

    def wait_idle(self, timeout: float) -> bool:
        """Block until every queued segment is finalized or ``timeout`` elapses."""
        deadline = time.monotonic() + timeout
        while self.pending():
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)
        return True


segments = SegmentQueue()
