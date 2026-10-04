"""Continuous frame grabbing that keeps only the newest decoded frame.

Reading a camera slower than its native frame rate makes FFmpeg/driver buffers fill up, so
every frame shown is older than the last - live view drifts seconds behind and stutters.
:class:`FrameGrabber` drains the source on its own thread at source speed.

Draining uses ``grab()``, which demuxes and decodes but skips the colour conversion (and, with
hardware decoding, the GPU-to-CPU copy). ``retrieve()`` runs only when the consumer is waiting
for a frame, so frames that would be dropped anyway cost as little as possible.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from numpy import ndarray

from .logging_setup import event


class FrameGrabber:
    """Own one ``VideoCapture`` read loop. The caller owns open/release of the capture."""

    def __init__(self, capture: Any, name: str) -> None:
        self.capture = capture
        self._cond = threading.Condition()
        self._frame: ndarray | None = None
        self._seq = 0
        self._wanted = True  # deliver the first frame immediately
        self._ended = False
        self._stop = threading.Event()
        self._interval = 0.0  # exponential moving average of seconds between source frames
        self._last = 0.0
        self._grabs = 0
        self.retrieved = 0
        # Captures without grab()/retrieve() (test doubles, exotic backends) fall back to read().
        self._split = callable(getattr(capture, "grab", None)) and callable(
            getattr(capture, "retrieve", None)
        )
        self.thread = threading.Thread(target=self._run, daemon=True, name=name)

    def start(self) -> FrameGrabber:
        self.thread.start()
        return self

    def _tick(self) -> None:
        now = time.monotonic()
        if self._last:
            gap = now - self._last
            self._interval = gap if not self._interval else self._interval * 0.9 + gap * 0.1
        self._last = now
        self._grabs += 1

    def _next(self) -> tuple[bool, ndarray | None]:
        """Advance one source frame; returns (ok, frame-or-None-when-not-wanted)."""
        if not self._split:
            ok, frame = self.capture.read()
            with self._cond:
                self._tick()
            return bool(ok and frame is not None), frame
        if not self.capture.grab():
            return False, None
        with self._cond:
            self._tick()
            wanted = self._wanted
        if not wanted:
            return True, None
        ok, frame = self.capture.retrieve()
        return bool(ok and frame is not None), frame

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                ok, frame = self._next()
                if not ok:
                    break
                if frame is None:
                    continue
                with self._cond:
                    self._frame = frame
                    self._seq += 1
                    self._wanted = False
                    self.retrieved += 1
                    self._cond.notify_all()
        except Exception as exc:  # noqa: BLE001 - native read errors end this connection only
            event("capture_read_failed", error_type=type(exc).__name__)
        finally:
            with self._cond:
                self._ended = True
                self._cond.notify_all()

    def next_frame(self, after: int, timeout: float) -> tuple[int, ndarray] | None:
        """Return ``(seq, frame)`` newer than ``after``; None when the source ended or stalled.

        Asking for a frame marks the next grabbed frame as wanted, so the result is at most one
        source frame old.
        """
        deadline = time.monotonic() + timeout
        with self._cond:
            if self._seq <= after:
                self._wanted = True
            while self._seq <= after and not self._ended:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._cond.wait(remaining)
            if self._seq <= after or self._frame is None:
                return None
            return self._seq, self._frame

    def source_fps(self) -> float:
        """Measured source frame rate, or 0 until enough frames have arrived."""
        with self._cond:
            return 1 / self._interval if self._interval > 0 and self._grabs >= 5 else 0.0

    def stop(self, timeout: float) -> bool:
        """Ask the loop to end and wait; False if a native read is still blocked."""
        self._stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout)
        return not self.thread.is_alive()
