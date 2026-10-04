"""Live MJPEG streaming, preview pacing, frame grabbing and non-blocking recording."""

import threading
import time

import cv2
import numpy as np
import pytest
from support import H, login

from server.api import stream as stream_api
from server.capture import FrameGrabber
from server.encoder import Segment, SegmentQueue
from server.engine import Engine, Worker, fit
from server.models import Camera
from server.runtime import engine


class StreamWorker:
    """Minimal worker double publishing a new JPEG on every ``latest()`` call."""

    def __init__(self, frames=None):
        self.seq = 0
        self.viewed_calls = 0
        self.frames = frames

    def mark_viewed(self):
        self.viewed_calls += 1

    def latest(self):
        if self.frames is not None and self.seq >= self.frames:
            return None
        self.seq += 1
        return self.seq, b"\xff\xd8jpeg-%d\xff\xd9" % self.seq


def split_parts(body: bytes) -> list[bytes]:
    frames = []
    while body:
        head, _, rest = body.partition(b"\r\n\r\n")
        length = int(
            next(
                line.split(b":", 1)[1]
                for line in head.split(b"\r\n")
                if line.lower().startswith(b"content-length")
            )
        )
        frames.append(rest[:length])
        body = rest[length + 2 :]
    return frames


def test_stream_requires_login_and_known_camera(client):
    engine.workers["cam"] = StreamWorker()
    assert client.get("/api/cameras/cam/stream").status_code == 401
    login(client, "watch")  # viewers may watch live video
    assert client.get("/api/cameras/missing/stream").status_code == 404


def test_stream_sends_multipart_jpeg_parts(client, monkeypatch):
    from server import settings

    monkeypatch.setattr(settings.current, "live_stream_max_fps", 30)
    worker = StreamWorker()
    engine.workers["cam"] = worker
    login(client, "watch")
    response = client.get("/api/cameras/cam/stream?limit=3")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("multipart/x-mixed-replace")
    assert "boundary=" + stream_api.BOUNDARY in response.headers["content-type"]
    assert response.headers["cache-control"] == "no-store"
    frames = split_parts(response.content)
    assert frames == [b"\xff\xd8jpeg-%d\xff\xd9" % i for i in (1, 2, 3)]
    assert worker.viewed_calls >= 3  # viewers keep the worker at the fast preview rate
    assert stream_api.slots.active == 0


def test_stream_rate_is_capped(client, monkeypatch):
    from server import settings

    monkeypatch.setattr(settings.current, "live_stream_max_fps", 10)
    engine.workers["cam"] = StreamWorker()
    login(client)
    started = time.monotonic()
    # Asking for more than the server maximum is clamped to it: 5 frames at 10 fps >= 0.4 s.
    assert client.get("/api/cameras/cam/stream?limit=5&fps=30").status_code == 200
    assert time.monotonic() - started >= 0.35
    assert client.get("/api/cameras/cam/stream?fps=31").status_code == 422


def test_stream_limit_returns_429(client, monkeypatch):
    from server import settings

    monkeypatch.setattr(settings.current, "max_live_streams", 1)
    engine.workers["cam"] = StreamWorker()
    login(client)
    held = stream_api.slots.acquire()
    try:
        assert client.get("/api/cameras/cam/stream?limit=1").status_code == 429
    finally:
        held.release()
        held.release()  # idempotent
    assert stream_api.slots.active == 0
    assert client.get("/api/cameras/cam/stream?limit=1").status_code == 200


def test_stream_stops_after_session_revocation(client, monkeypatch):
    monkeypatch.setattr(stream_api, "SESSION_RECHECK_SECONDS", 0.0)
    engine.workers["cam"] = StreamWorker()
    token = login(client)
    seen = []
    real = stream_api.security.identity

    def identity(value):
        seen.append(value)
        return None if len(seen) > 2 else real(value)

    monkeypatch.setattr(stream_api.security, "identity", identity)
    response = client.get(
        "/api/cameras/cam/stream?limit=1000", headers={"Authorization": "Bearer " + token}
    )
    assert response.status_code == 200
    assert 0 < len(split_parts(response.content)) < 1000
    assert stream_api.slots.active == 0


def test_stream_ends_when_camera_removed(client):
    worker = StreamWorker(frames=2)
    engine.workers["cam"] = worker
    login(client)

    def remove():
        time.sleep(0.3)
        engine.workers.pop("cam", None)

    threading.Thread(target=remove).start()
    response = client.get("/api/cameras/cam/stream")
    assert response.status_code == 200 and len(split_parts(response.content)) == 2


def test_stream_slot_released_when_body_never_starts():
    import gc
    import weakref

    from starlette.requests import Request

    slot = stream_api.slots.acquire()
    body = stream_api.frames(Request({"type": "http"}), "x", "t", 5, None, slot)
    weakref.finalize(body, slot.release)
    before = stream_api.slots.active
    del body
    gc.collect()
    assert stream_api.slots.active == before - 1


# ---- Worker pacing ---------------------------------------------------------------------------


def make_worker(**config):
    values = {"name": "test", "kind": "usb", "motion": False, **config}
    return Worker("pace-" + str(time.monotonic_ns()), Camera(**values).model_dump())


def test_preview_rate_depends_on_viewers(monkeypatch):
    from server import settings

    monkeypatch.setattr(settings.current, "live_stream_max_fps", 20)
    worker = make_worker()
    assert worker.preview_interval() == Worker.IDLE_PREVIEW_SECONDS
    worker.mark_viewed()
    assert worker.viewed() and worker.preview_interval() == pytest.approx(0.05)
    frame = np.zeros((90, 160, 3), np.uint8)
    assert worker.publish(frame)
    seq, jpeg = worker.latest()
    assert seq == 1 and jpeg.startswith(b"\xff\xd8")
    assert not worker.preview_due(time.monotonic())
    assert worker.preview_due(time.monotonic() + 0.06)
    worker.last_frame = time.monotonic() - 11
    assert worker.latest() is None and worker.snapshot() is None


def test_fit_never_upscales_and_keeps_even_sizes():
    small = np.zeros((101, 151, 3), np.uint8)
    assert fit(small, 960, 540).shape[:2] == (100, 150)
    big = np.zeros((1080, 1920, 3), np.uint8)
    assert fit(big, 960, 540).shape[:2] == (540, 960)
    same = np.zeros((540, 960, 3), np.uint8)
    assert fit(same, 960, 540) is same


class CountingWriter:
    def __init__(self):
        self.frames = 0

    def write(self, frame):
        self.frames += 1

    def release(self):
        pass

    def isOpened(self):
        return True


def test_recording_keeps_real_time_pacing(monkeypatch):
    import server.engine as module

    monkeypatch.setattr(module, "ffmpeg_executable", lambda: "ffmpeg")
    worker = make_worker(recording=True, fps=10)
    writer = CountingWriter()

    def open_segment(frame):
        worker.writer, worker.segment_clock, worker.written = writer, time.monotonic(), 0
        return True

    monkeypatch.setattr(worker, "_open_segment", open_segment)
    frame = np.zeros((90, 160, 3), np.uint8)
    worker.record(frame)
    worker.record(frame)  # processing ran ahead: skipped, not written twice
    assert writer.frames == 1
    worker.segment_clock -= 0.5  # half a second passed without frames (slow source/CPU)
    worker.record(frame)
    assert writer.frames == 6  # gap filled so playback speed matches wall-clock time
    worker.segment_clock -= 30  # gaps are filled with at most one second of repeats
    worker.record(frame)
    assert writer.frames == 16
    worker.writer = None


def test_finalize_request_closes_segment_in_capture_thread(monkeypatch):
    import server.engine as module

    submitted = []
    monkeypatch.setattr(module, "ffmpeg_executable", lambda: "ffmpeg")
    monkeypatch.setattr(module.segments, "submit", submitted.append)
    worker = make_worker(recording=True, fps=5)
    assert not worker.request_finalize()  # nothing open
    frame = np.zeros((90, 160, 3), np.uint8)
    worker.record(frame)
    assert worker.writer is not None
    assert worker.request_finalize()
    worker.record(frame)
    assert len(submitted) == 1 and submitted[0].camera_id == worker.id
    assert worker.writer is not None  # a new segment started immediately
    worker.finish_segment()
    for segment in submitted:
        segment.raw.unlink(missing_ok=True)


# ---- Frame grabber ---------------------------------------------------------------------------


class FakeCapture:
    def __init__(self, count, delay=0.0):
        self.count, self.delay, self.reads = count, delay, 0

    def read(self):
        if self.reads >= self.count:
            return False, None
        time.sleep(self.delay)
        self.reads += 1
        return True, np.full((4, 4, 3), self.reads, np.uint8)


def test_grabber_returns_newest_frame_and_skips_stale_ones():
    grabber = FrameGrabber(FakeCapture(50, 0.005), "grab-test").start()
    time.sleep(0.15)
    seq, frame = grabber.next_frame(0, 1)
    assert seq > 5 and int(frame[0, 0, 0]) == seq  # older frames were dropped, not queued
    later = grabber.next_frame(seq, 1)
    assert later is not None and later[0] > seq
    assert grabber.source_fps() > 20
    assert grabber.stop(1)


def test_grabber_only_converts_frames_that_are_used():
    class SplitCapture:
        def __init__(self):
            self.grabs = self.retrieves = 0

        def grab(self):
            time.sleep(0.004)
            self.grabs += 1
            return self.grabs <= 200

        def retrieve(self):
            self.retrieves += 1
            return True, np.full((2, 2, 3), self.grabs % 256, np.uint8)

        def read(self):  # pragma: no cover - must not be used when grab/retrieve exist
            raise AssertionError("read() used")

    capture = SplitCapture()
    grabber = FrameGrabber(capture, "grab-split").start()
    seq = 0
    for _ in range(5):
        got = grabber.next_frame(seq, 1)
        assert got is not None
        seq, frame = got
        assert int(frame[0, 0, 0]) >= capture.grabs - 2  # at most a frame or two old
        time.sleep(0.05)  # consumer slower than the source
    assert grabber.stop(2)
    assert capture.retrieves <= 6 < capture.grabs  # skipped frames were never converted


def test_grabber_reports_end_and_stall():
    grabber = FrameGrabber(FakeCapture(1), "grab-end").start()
    first = grabber.next_frame(0, 1)
    assert first is not None
    assert grabber.next_frame(first[0], 1) is None  # source ended
    assert grabber.stop(1)

    class Blocking:
        def read(self):
            time.sleep(0.5)
            return True, np.zeros((2, 2, 3), np.uint8)

    stalled = FrameGrabber(Blocking(), "grab-stall").start()
    started = time.monotonic()
    assert stalled.next_frame(0, 0.1) is None
    assert time.monotonic() - started < 0.4
    assert stalled.stop(2)


def test_capture_worker_uses_grabber_and_hardware_fallback(monkeypatch):
    import server.engine as module
    from server import settings

    monkeypatch.setattr(settings.current, "hardware_decode", "d3d11")
    opened = []

    class Capture:
        def __init__(self, source, api=None, params=None):
            self.hardware = bool(params) and cv2.CAP_PROP_HW_ACCELERATION in params
            opened.append(self.hardware)

        def isOpened(self):
            return not self.hardware  # the requested GPU decoder is unavailable

        def get(self, prop):
            return 0

        def read(self):
            time.sleep(0.01)
            return True, np.zeros((240, 320, 3), np.uint8)

        def release(self):
            pass

    monkeypatch.setattr(module.cv2, "VideoCapture", Capture)
    worker = Worker("hw-test", Camera(name="ip", host="192.168.1.20", motion=False).model_dump())
    worker.start()
    deadline = time.monotonic() + 3
    while worker.snapshot() is None and time.monotonic() < deadline:
        time.sleep(0.02)
    worker.halt.set()
    worker.thread.join(3)
    assert opened[:2] == [True, False]  # GPU first, then automatic software retry
    assert worker.decoder == "cpu" and worker.status == "stopped"


# ---- Background encoder ----------------------------------------------------------------------


def test_segment_queue_full_drops_and_reports(tmp_path):
    class Tiny(SegmentQueue):
        MAX_PENDING = 1

        def _ensure_started(self):
            pass  # no encoder threads: the queue stays full

    queue = Tiny(threads=1)
    results = []
    first, second = tmp_path / "a.avi", tmp_path / "b.avi"
    for path in (first, second):
        path.write_bytes(b"data")
    assert queue.submit(Segment("cam", first, 0.0, lambda s, codec: results.append(codec)))
    assert not queue.submit(Segment("cam", second, 0.0, lambda s, codec: results.append(codec)))
    assert results == [None] and first.exists() and not second.exists()
    assert queue.pending() == 1 and not queue.wait_idle(0.1)


def test_orphan_segments_removed_at_start():
    from server.config import MEDIA

    orphan = MEDIA / "orphan-test.avi"
    orphan.write_bytes(b"partial")
    keep = MEDIA / "keep-test.mp4"
    keep.write_bytes(b"done")
    assert Engine.remove_orphan_segments() >= 1
    assert not orphan.exists() and keep.exists()
    keep.unlink()


def test_finalize_endpoint_does_not_restart_camera(client):
    class Running:
        def __init__(self):
            self.requests = 0

        def request_finalize(self):
            self.requests += 1
            return True

    from server import security
    from server.store import db

    with db() as c:
        c.execute(
            "INSERT INTO cameras VALUES(?,?,?)",
            ("fin", "Door", security.encrypt(Camera(name="Door", kind="usb").model_dump_json())),
        )
    worker = Running()
    engine.workers["fin"] = worker
    login(client)
    response = client.post("/api/cameras/fin/finalize", headers=H)
    assert response.status_code == 200 and worker.requests == 1
    assert "not interrupted" in response.json()["message"]


def test_finalize_reports_missing_worker_and_idle_segment(client):
    from server import security
    from server.store import db

    with db() as c:
        c.execute(
            "INSERT INTO cameras VALUES(?,?,?)",
            ("idle", "Gate", security.encrypt(Camera(name="Gate", kind="usb").model_dump_json())),
        )
    login(client)
    engine.workers.pop("idle", None)
    response = client.post("/api/cameras/idle/finalize", headers=H)
    assert response.status_code == 409 and "not running" in response.json()["detail"]

    class Idle:
        def request_finalize(self):
            return False

    engine.workers["idle"] = Idle()
    try:
        response = client.post("/api/cameras/idle/finalize", headers=H)
        assert response.status_code == 200
        assert response.json()["message"].startswith("No segment")
    finally:
        engine.workers.pop("idle", None)
    assert client.post("/api/cameras/missing/finalize", headers=H).status_code == 404
