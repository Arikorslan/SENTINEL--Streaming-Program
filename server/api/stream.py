"""Live MJPEG streaming: one long-lived response per viewer instead of a request per frame.

``multipart/x-mixed-replace`` is understood natively by browsers and is trivially parsed by the
web and desktop clients (which use it through ``fetch``/``QNetworkReply`` so the bearer token
still applies). Each published JPEG is encoded once by the camera worker and shared by every
viewer; the stream only forwards new frames, capped at the viewer's requested frame rate.
"""

import asyncio
import threading
import time
import weakref
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from .. import security
from ..runtime import engine
from ..settings import runtime
from .dependencies import token_from, user

router = APIRouter()

BOUNDARY = "sentinel-frame"
SESSION_RECHECK_SECONDS = 15.0  # revoked/expired sessions stop streaming within this time
OFFLINE_CLOSE_SECONDS = 20.0  # free the slot when a camera has no frames for this long


class Slot:
    """One acquired stream slot; release is idempotent."""

    def __init__(self, owner: "StreamSlots") -> None:
        self._owner: StreamSlots | None = owner

    def release(self) -> None:
        owner, self._owner = self._owner, None
        if owner is not None:
            owner.release()


class StreamSlots:
    """Process-wide counter bounding concurrent live streams."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.active = 0

    def acquire(self) -> Slot | None:
        with self._lock:
            if self.active >= runtime("max_live_streams"):
                return None
            self.active += 1
        return Slot(self)

    def release(self) -> None:
        with self._lock:
            self.active = max(0, self.active - 1)


slots = StreamSlots()


def part(jpeg: bytes) -> bytes:
    header = (
        f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n"
    ).encode("ascii")
    return header + jpeg + b"\r\n"


async def frames(
    request: Request, camera_id: str, token: str, fps: int, limit: int | None, slot: Slot
) -> AsyncIterator[bytes]:
    """Yield multipart JPEG parts until disconnect, sign-out, camera removal or ``limit``."""
    interval = 1 / fps
    poll = min(0.05, interval / 2)
    sent, last_key = 0, (0, -1)
    next_check = time.monotonic() + SESSION_RECHECK_SECONDS
    last_frame = time.monotonic()
    try:
        while True:
            worker = engine.workers.get(camera_id)
            if worker is None or await request.is_disconnected():
                return
            now = time.monotonic()
            if now >= next_check:
                if not await asyncio.to_thread(security.identity, token):
                    return
                next_check = now + SESSION_RECHECK_SECONDS
            worker.mark_viewed()
            latest = worker.latest()
            # The key includes the worker identity: feature changes replace the worker.
            if latest is not None and (id(worker), latest[0]) != last_key:
                last_key = (id(worker), latest[0])
                last_frame = now
                yield part(latest[1])
                sent += 1
                if limit is not None and sent >= limit:
                    return
                await asyncio.sleep(max(poll, interval - (time.monotonic() - now)))
                continue
            if now - last_frame > OFFLINE_CLOSE_SECONDS:
                return
            await asyncio.sleep(poll)
    finally:
        slot.release()


@router.get("/api/cameras/{camera_id}/stream")
async def stream(
    camera_id: str,
    request: Request,
    fps: int | None = Query(default=None, ge=1, le=30),
    limit: int | None = Query(default=None, ge=1, le=100_000),
    who=Depends(user),
):
    worker = engine.workers.get(camera_id)
    if worker is None:
        raise HTTPException(404, "Camera not found")
    slot = slots.acquire()
    if slot is None:
        raise HTTPException(429, "Live stream limit reached; using snapshots")
    rate = min(fps or runtime("live_stream_max_fps"), runtime("live_stream_max_fps"))
    worker.mark_viewed()
    body = frames(request, camera_id, token_from(request), rate, limit, slot)
    # If the client vanishes before the body starts, the generator's finally never runs;
    # releasing on garbage collection keeps the slot count exact.
    weakref.finalize(body, slot.release)
    return StreamingResponse(
        body,
        media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}",
        headers={"X-Accel-Buffering": "no"},  # disable nginx proxy buffering
    )
