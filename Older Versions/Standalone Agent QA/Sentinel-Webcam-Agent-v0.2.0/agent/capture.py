"""Webcam capture in disposable child processes, bounded latest-frame delivery."""

import multiprocessing as mp
import os
import sys
import threading
import time

MAX_FRAME_BYTES = 512 * 1024


class LatestFrameSlot:
    """Fixed shared buffer; a killed producer cannot block a consumer or shutdown.

    Unlike Queue.get_nowait(), a shared slot cannot strand the parent halfway
    through receiving a pipe message when a native driver process is killed.
    The lock is always bounded/nonblocking; a dead owner's slot is discarded.
    """

    def __init__(self, context):
        self.buffer = context.RawArray("B", MAX_FRAME_BYTES)
        self.length = context.RawValue("i", 0)
        self.version = context.RawValue("Q", 0)
        self.lock = context.Lock()
        self.seen = 0

    def publish(self, data):
        if len(data) > MAX_FRAME_BYTES or not self.lock.acquire(timeout=0.02):
            return False
        try:
            memoryview(self.buffer).cast("B")[: len(data)] = data
            self.length.value = len(data)
            self.version.value += 1
            return True
        finally:
            self.lock.release()

    def take(self):
        if not self.lock.acquire(False):
            return None
        try:
            if (
                self.version.value == self.seen
                or not 0 < self.length.value <= MAX_FRAME_BYTES
            ):
                return None
            self.seen = self.version.value
            return bytes(memoryview(self.buffer).cast("B")[: self.length.value])
        finally:
            self.lock.release()


def capture_process(index, options, output, stop):
    # If a service/task forcibly kills the parent, do not leave a capture orphan.
    def parent_watch():
        parent = mp.parent_process()
        while not stop.value:
            time.sleep(1)
            if parent is not None and not parent.is_alive():
                os._exit(0)

    threading.Thread(target=parent_watch, daemon=True).start()
    import cv2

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
    cap = None
    try:
        cap = cv2.VideoCapture(index, api)
        if (
            not cap.isOpened()
            and options["backend"] == "auto"
            and sys.platform == "win32"
        ):
            cap.release()
            cap = cv2.VideoCapture(index, cv2.CAP_MSMF)
        if not cap.isOpened():
            return
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, options["width"])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, options["height"])
        cap.set(cv2.CAP_PROP_FPS, options["fps"])
        while not stop.value:
            started = time.monotonic()
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            h, w = frame.shape[:2]
            scale = min(1.0, options["width"] / w, options["height"] / h)
            frame = cv2.resize(
                frame,
                (max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)),
            )
            ok, encoded = cv2.imencode(
                ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, options["jpeg_quality"]]
            )
            if ok and len(encoded) > 512 * 1024:
                ok, encoded = cv2.imencode(
                    ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 50]
                )
            if ok and len(encoded) <= 512 * 1024:
                output.publish(encoded.tobytes())
            time.sleep(max(0, 1 / options["fps"] - (time.monotonic() - started)))
    finally:
        if cap is not None:
            cap.release()


class CaptureSupervisor:
    def __init__(self, config, context=None, clock=time.monotonic):
        self.config = config
        self.context = context or mp.get_context("spawn")
        self.clock = clock
        self.process = None
        self.output = None
        self.stop_event = None
        self.position = 0
        self.due = 0
        self.last_frame = 0
        self.index = None
        self.status = "searching" if config.enabled else "disabled"

    def poll(self):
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
        latest = self.output.take()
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
            self.due = now + (
                self.config.scan_interval_seconds if self.position == 0 else 0.2
            )
        return None

    def _close_process(self):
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

    def close(self):
        self._close_process()
        self.status = "stopping"
