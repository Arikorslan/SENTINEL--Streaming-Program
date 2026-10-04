"""Validate pushed JPEG frames before native decoding and limit per-device upload rate."""

import threading
import time
from collections.abc import Iterator

import cv2
import numpy as np
from numpy import ndarray

MAX_BYTES = 512 * 1024
MAX_WIDTH = 1280
MAX_HEIGHT = 720
_decode_slots = threading.BoundedSemaphore(4)
_gate = threading.Lock()
_last: dict[str, float] = {}  # device id -> monotonic time of last accepted frame
MAX_AGENT_FPS = 15
MIN_FRAME_INTERVAL = 0.06  # roughly 15 frames per second per device, with jitter headroom
MAX_RATE_ENTRIES = 256


def clear_rate(device_id: str) -> None:
    with _gate:
        _last.pop(device_id, None)


def rate_allowed(device_id: str) -> bool:
    now = time.monotonic()
    with _gate:
        if now - _last.get(device_id, -1) < MIN_FRAME_INTERVAL:
            return False
        # This cache is bounded independently of registration churn.
        if len(_last) >= MAX_RATE_ENTRIES:
            oldest = min(_last, key=lambda key: _last[key])
            _last.pop(oldest, None)
        _last[device_id] = now
        return True


# JPEG markers (ITU T.81). Only baseline/progressive Huffman frames are accepted.
EOI, SOS = 0xD9, 0xDA
FRAME_MARKERS = (0xC0, 0xC2)  # SOF0 baseline, SOF2 progressive
NOT_FRAME_MARKERS = (0xC4, 0xC8, 0xCC)  # DHT, reserved JPG, DAC share the 0xC_ range
FORBIDDEN_MARKERS = {0x00, 0x01, 0xD8, *range(0xD0, 0xD8)}  # stuffing, TEM, SOI, RSTn


def _segments(data: bytes) -> Iterator[tuple[int, int, int]]:
    """Yield ``(marker, payload_start, length)`` for header segments, ending at SOS.

    Stops quietly at EOI or when data runs out; the caller then reports an incomplete file.
    """
    pos = 2
    while pos < len(data):
        if data[pos] != 0xFF:
            raise ValueError("Invalid JPEG marker")
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1  # fill bytes
        if pos >= len(data):
            return
        marker = data[pos]
        pos += 1
        if marker == EOI:
            return
        if marker == SOS:
            yield marker, pos, 0
            return
        if marker in FORBIDDEN_MARKERS:
            raise ValueError("Unexpected JPEG marker")
        if pos + 2 > len(data):
            return
        size = int.from_bytes(data[pos : pos + 2], "big")
        if size < 2 or pos + size > len(data):
            raise ValueError("Truncated JPEG")
        yield marker, pos, size
        pos += size


def _frame_size(data: bytes, pos: int) -> tuple[int, int]:
    height = int.from_bytes(data[pos + 3 : pos + 5], "big")
    width = int.from_bytes(data[pos + 5 : pos + 7], "big")
    components = data[pos + 7]
    if not (2 <= width <= MAX_WIDTH and 2 <= height <= MAX_HEIGHT) or components not in (1, 3):
        raise ValueError("JPEG must be at most 1280x720 with one or three components")
    return width, height


def dimensions(data: bytes) -> tuple[int, int]:
    """Return ``(width, height)`` from JPEG headers without decoding any image data.

    Runs before OpenCV sees the bytes, so oversized or unusual files never reach the native
    decoder. Exactly one supported frame header must appear before the scan data starts.
    """
    if not 4 <= len(data) <= MAX_BYTES or data[:2] != b"\xff\xd8":
        raise ValueError("Expected bounded JPEG data")
    found = None
    for marker, pos, size in _segments(data):
        if marker == SOS:
            if found:
                return found
            raise ValueError("JPEG dimensions missing")
        if marker in FRAME_MARKERS:
            if found or size < 8:
                raise ValueError("Ambiguous JPEG dimensions")
            found = _frame_size(data, pos)
        elif 0xC0 <= marker <= 0xCF and marker not in NOT_FRAME_MARKERS:
            raise ValueError("Unsupported JPEG encoding")
    raise ValueError("Incomplete JPEG")


def decode(data: bytes) -> ndarray:
    width, height = dimensions(data)
    if not _decode_slots.acquire(blocking=False):
        raise BlockingIOError("Frame decoder busy")
    try:
        try:
            frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            raise ValueError("Invalid decoded JPEG") from None
        if frame is None or frame.shape != (height, width, 3):
            raise ValueError("Invalid decoded JPEG")
        return frame
    finally:
        _decode_slots.release()
