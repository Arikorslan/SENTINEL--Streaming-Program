"""Bound JPEG uploads before native decoding; reject oversized frame dimensions."""

import threading
import time
import cv2
import numpy as np

MAX_BYTES = 512 * 1024
MAX_WIDTH = 1280
MAX_HEIGHT = 720
_decode_slots = threading.BoundedSemaphore(4)
_gate = threading.Lock()
_last = {}


def clear_rate(device_id):
    with _gate:
        _last.pop(device_id, None)


def rate_allowed(device_id):
    now = time.monotonic()
    with _gate:
        if now - _last.get(device_id, -1) < 0.09:
            return False
        # This cache is bounded independently of registration churn.
        if len(_last) >= 256:
            oldest = min(_last, key=_last.get)
            _last.pop(oldest, None)
        _last[device_id] = now
        return True


def dimensions(data):
    if not 4 <= len(data) <= MAX_BYTES or data[:2] != b"\xff\xd8":
        raise ValueError("Expected bounded JPEG data")
    pos = 2
    found = None
    while pos < len(data):
        if data[pos] != 255:
            raise ValueError("Invalid JPEG marker")
        while pos < len(data) and data[pos] == 255:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker == 0xD9:
            break
        if marker == 0xDA:
            if found:
                return found
            raise ValueError("JPEG dimensions missing")
        if marker in (0, 0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            raise ValueError("Unexpected JPEG marker")
        if pos + 2 > len(data):
            break
        size = int.from_bytes(data[pos : pos + 2], "big")
        if size < 2 or pos + size > len(data):
            raise ValueError("Truncated JPEG")
        if marker in (0xC0, 0xC2):
            if found or size < 8:
                raise ValueError("Ambiguous JPEG dimensions")
            height = int.from_bytes(data[pos + 3 : pos + 5], "big")
            width = int.from_bytes(data[pos + 5 : pos + 7], "big")
            if not (2 <= width <= MAX_WIDTH and 2 <= height <= MAX_HEIGHT) or data[
                pos + 7
            ] not in (1, 3):
                raise ValueError(
                    "JPEG must be at most 1280x720 with one or three components"
                )
            found = (width, height)
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            raise ValueError("Unsupported JPEG encoding")
        pos += size
    raise ValueError("Incomplete JPEG")


def decode(data):
    width, height = dimensions(data)
    if not _decode_slots.acquire(blocking=False):
        raise BlockingIOError("Frame decoder busy")
    try:
        frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None or frame.shape != (height, width, 3):
            raise ValueError("Invalid decoded JPEG")
        return frame
    finally:
        _decode_slots.release()
