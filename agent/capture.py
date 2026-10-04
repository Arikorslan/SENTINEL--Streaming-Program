"""Webcam capture in disposable child processes, bounded latest-frame delivery."""

import multiprocessing as mp
import os
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from agent.config import AgentConfig

MAX_FRAME_BYTES = 512 * 1024


class LatestFrameSlot:
    """Fixed shared buffer; a killed producer cannot block a consumer or shutdown.

    Unlike Queue.get_nowait(), a shared slot cannot strand the parent halfway
    through receiving a pipe message when a native driver process is killed.
    The lock is always bounded/nonblocking; a dead owner's slot is discarded.
    """

    def __init__(self, context: Any) -> None:
        self.buffer = context.RawArray("B", MAX_FRAME_BYTES)
        self.length = context.RawValue("i", 0)
        self.version = context.RawValue("Q", 0)
        self.lock = context.Lock()
        self.seen = 0

    def publish(self, data: bytes) -> bool:
        if len(data) > MAX_FRAME_BYTES or not self.lock.acquire(timeout=0.02):
            return False
        try:
            memoryview(self.buffer).cast("B")[: len(data)] = data
            self.length.value = len(data)
            self.version.value += 1
            return True
        finally:
            self.lock.release()

    def take(self) -> bytes | None:
        if not self.lock.acquire(False):
            return None
        try:
            if self.version.value == self.seen or not 0 < self.length.value <= MAX_FRAME_BYTES:
                return None
            self.seen = self.version.value
            return bytes(memoryview(self.buffer).cast("B")[: self.length.value])
        finally:
            self.lock.release()


MAX_JPEG_BYTES = 512 * 1024  # the backend rejects larger frames


def open_camera(cv2: Any, index: int, options: dict[str, Any]) -> Any:
    """Open webcam ``index`` with the configured backend; None if it cannot be opened."""
    backend = options["backend"]
    if backend == "auto":
        backend = (
            "dshow"
            if sys.platform == "win32"
            else "v4l2" if sys.platform.startswith("linux") else "auto"
        )
    api = {
        "dshow": cv2.CAP_DSHOW,
        "msmf": cv2.CAP_MSMF,
        "v4l2": cv2.CAP_V4L2,
        "auto": cv2.CAP_ANY,
    }[backend]
    cap = cv2.VideoCapture(index, api)
    if not cap.isOpened() and options["backend"] == "auto" and sys.platform == "win32":
        cap.release()  # some USB cameras only work through Media Foundation
        cap = cv2.VideoCapture(index, cv2.CAP_MSMF)
    if not cap.isOpened():
        cap.release()
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, options["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, options["height"])
    cap.set(cv2.CAP_PROP_FPS, options["fps"])
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # ignored by backends without buffer control
    return cap


def encode_frame(cv2: Any, frame: Any, options: dict[str, Any]) -> bytes | None:
    """Scale within the configured size (even dimensions) and JPEG-encode under the size cap."""
    h, w = frame.shape[:2]
    scale = min(1.0, options["width"] / w, options["height"] / h)
    frame = cv2.resize(frame, (max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)))
    for quality in (options["jpeg_quality"], 50):
        ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not ok:
            return None
        if len(encoded) <= MAX_JPEG_BYTES:
            return bytes(encoded.tobytes())
    return None


def capture_process(
    index: int, options: dict[str, Any], output: LatestFrameSlot, stop: Any
) -> None:
    # If a service/task forcibly kills the parent, do not leave a capture orphan.
    def parent_watch() -> None:
        parent = mp.parent_process()
        while not stop.value:
            time.sleep(1)
            if parent is not None and not parent.is_alive():
                os._exit(0)

    threading.Thread(target=parent_watch, daemon=True).start()
    # Probing absent indices makes OpenCV print WARN lines on every scan; the agent logs the
    # outcome itself, so keep service logs readable. An explicit OPENCV_LOG_LEVEL still wins.
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    import cv2

    cap = open_camera(cv2, index, options)
    if cap is None:
        return
    try:
        interval, next_due = 1 / options["fps"], 0.0
        while not stop.value:
            # grab() drains the driver queue at camera speed without decoding, so the frame we
            # retrieve is always the newest one rather than one aged in the driver buffer.
            if not cap.grab():
                break
            now = time.monotonic()
            if now < next_due:
                continue
            next_due = max(next_due + interval, now)
            ok, frame = cap.retrieve()
            if not ok or frame is None:
                break
            jpeg = encode_frame(cv2, frame, options)
            if jpeg is not None:
                output.publish(jpeg)
    finally:
        cap.release()


class CaptureSupervisor:
    def __init__(
        self,
        config: AgentConfig,
        context: Any = None,
        clock: Callable = time.monotonic,
    ) -> None:
        self.config = config
        self.context = context or mp.get_context("spawn")
        self.clock = clock
        self.process: Any = None  # multiprocessing Process while a webcam is open
        self.output: LatestFrameSlot | None = None
        self.stop_event: Any = None
        self.position = 0  # next entry in config.indices to try
        self.due = 0.0  # monotonic time of the next scan attempt
        self.last_frame = 0.0
        self.index: int | None = None
        self.status = "searching" if config.enabled else "disabled"

    def poll(self) -> bytes | None:
        if not self.config.enabled:
            self.status = "disabled"
            return None
        now = self.clock()
        if self.process is None:
            if now < self.due:
                return None
            self.index = self.config.indices[self.position]
            self.output = LatestFrameSlot(self.context)
            self.stop_event = self.context.RawValue("b", 0)
            self.process = self.context.Process(
                target=capture_process,
                args=(
                    self.index,
                    self.config.capture_options,
                    self.output,
                    self.stop_event,
                ),
                daemon=True,
            )
            self.process.start()
            self.last_frame = now
            self.status = "searching"
            return None
        latest = self.output.take() if self.output is not None else None
        if latest is not None:
            self.last_frame = now
            self.status = "capturing"
            return latest
        if (
            not self.process.is_alive()
            or now - self.last_frame > self.config.capture_timeout_seconds
        ):
            self._close_process()
            self.position = (self.position + 1) % len(self.config.indices)
            self.status = "no_camera" if self.position == 0 else "searching"
            self.due = now + (self.config.scan_interval_seconds if self.position == 0 else 0.2)
        return None

    def _close_process(self) -> None:
        if self.process is not None:
            self.stop_event.value = 1
            self.process.join(timeout=1)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(timeout=2)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(timeout=2)
            self.process.close()
            self.process = None
            self.output = None
        self.index = None

    def close(self) -> None:
        self._close_process()
        self.status = "stopping"
