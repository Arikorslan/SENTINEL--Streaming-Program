"""Live MJPEG streams for the desktop wall, with snapshot polling as the fallback.

One ``QNetworkReply`` per visible camera stays open on ``/api/cameras/{id}/stream``; parts are
parsed incrementally as ``readyRead`` delivers bytes, and only the newest complete JPEG of each
burst is decoded. Cameras the backend will not stream (older backend: 404, stream limit: 429)
are polled with snapshots for a while before streaming is retried.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .network import build_request

MAX_STREAMS = 4  # one 2x2 wall page; keeps HTTP/1.1 connections free for API calls
FALLBACK_SECONDS = 30.0
RETRY_DELAYS = (1.0, 2.0, 5.0, 10.0)
_LENGTH = re.compile(rb"content-length:\s*(\d+)", re.IGNORECASE)


class MjpegParser:
    """Incremental ``multipart/x-mixed-replace`` parser for parts with Content-Length."""

    def __init__(self, max_part_bytes: int = 8 * 1024 * 1024) -> None:
        self.buffer = bytearray()
        self.max_part_bytes = max_part_bytes

    def feed(self, data: bytes) -> list[bytes]:
        """Add received bytes; return complete JPEG bodies. Raises ValueError if malformed."""
        self.buffer.extend(data)
        frames: list[bytes] = []
        while True:
            end = self.buffer.find(b"\r\n\r\n")
            if end < 0:
                if len(self.buffer) > 4096:
                    raise ValueError("Invalid stream header")
                return frames
            match = _LENGTH.search(self.buffer, 0, end)
            if match is None:
                raise ValueError("Stream part without Content-Length")
            length = int(match.group(1))
            if length > self.max_part_bytes:
                raise ValueError("Stream part too large")
            start = end + 4
            if len(self.buffer) < start + length:
                return frames
            frames.append(bytes(self.buffer[start : start + length]))
            del self.buffer[: start + length]


@dataclass
class _Stream:
    reply: QNetworkReply
    parser: MjpegParser = field(default_factory=MjpegParser)


class LiveStreams(QObject):
    """Keep streams open for exactly the wanted cameras (at most :data:`MAX_STREAMS`)."""

    frame = pyqtSignal(str, bytes)  # camera id, JPEG
    unauthorized = pyqtSignal()

    def __init__(
        self,
        network: QNetworkAccessManager,
        parent: QObject | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(parent)
        self.network = network
        self.clock = clock
        self.streams: dict[str, _Stream] = {}
        self.fallback_until: dict[str, float] = {}
        self.retry_at: dict[str, float] = {}
        self.failures: dict[str, int] = {}

    def sync(self, base: str, token: str, wanted: list[str]) -> list[str]:
        """Start/stop streams to match ``wanted``; return cameras that need snapshot polling."""
        for camera_id in list(self.streams):
            if camera_id not in wanted:
                self._abort(camera_id)
        now = self.clock()
        poll: list[str] = []
        for camera_id in wanted:
            if camera_id in self.streams:
                continue
            if (
                now < self.fallback_until.get(camera_id, 0)
                or now < self.retry_at.get(camera_id, 0)
                or len(self.streams) >= MAX_STREAMS
            ):
                poll.append(camera_id)
                continue
            self._start(base, token, camera_id)
        return poll

    def stop_all(self) -> None:
        for camera_id in list(self.streams):
            self._abort(camera_id)

    def reset(self) -> None:
        """Forget all state (sign-out)."""
        self.stop_all()
        self.fallback_until.clear()
        self.retry_at.clear()
        self.failures.clear()

    def _start(self, base: str, token: str, camera_id: str) -> None:
        request = build_request(base, token, f"/cameras/{camera_id}/stream", "GET")
        reply = self.network.get(request)
        if reply is None:
            return
        self.streams[camera_id] = _Stream(reply)
        reply.readyRead.connect(lambda: self._read(camera_id, reply))
        reply.finished.connect(lambda: self._finished(camera_id, reply))

    def _abort(self, camera_id: str) -> None:
        stream = self.streams.pop(camera_id, None)
        if stream is not None:
            stream.reply.abort()

    def _read(self, camera_id: str, reply: QNetworkReply) -> None:
        stream = self.streams.get(camera_id)
        if stream is None or stream.reply is not reply:
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        data = reply.readAll().data()
        if status != 200:
            return  # error bodies are handled when the reply finishes
        try:
            frames = stream.parser.feed(data)
        except ValueError:
            self.fallback_until[camera_id] = self.clock() + FALLBACK_SECONDS
            self._abort(camera_id)
            return
        if frames:
            self.failures.pop(camera_id, None)
            self.frame.emit(camera_id, frames[-1])

    def _finished(self, camera_id: str, reply: QNetworkReply) -> None:
        reply.deleteLater()
        stream = self.streams.get(camera_id)
        if stream is None or stream.reply is not reply:
            return  # aborted on purpose
        del self.streams[camera_id]
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status == 401:
            self.unauthorized.emit()
            return
        now = self.clock()
        if status in (404, 429):
            self.fallback_until[camera_id] = now + FALLBACK_SECONDS
            return
        failures = self.failures.get(camera_id, 0) + 1
        self.failures[camera_id] = failures
        self.retry_at[camera_id] = now + RETRY_DELAYS[min(failures, len(RETRY_DELAYS)) - 1]
