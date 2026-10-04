import shutil
import time

import cv2
import numpy as np
import pytest

from server.config import MEDIA
from server.encoder import segments
from server.engine import Worker, prune, source
from server.models import Camera
from server.store import db, initialize


def test_credentials_url_encoding():
    c = Camera(name="test", host="192.168.1.2", username="a@b", password="a:/#?").model_dump()
    assert "a%40b:a%3A%2F%23%3F@192.168.1.2" in source(c)
    assert source(Camera(name="USB", kind="usb", usb_index=1).model_dump()) == 1


def test_motion_and_freshness():
    initialize()
    worker = Worker("motion-test", Camera(name="test", kind="usb").model_dump())
    black = np.zeros((180, 320, 3), np.uint8)
    previous = worker.analyze(black, None)
    worker.analyze(np.full_like(black, 255), previous)
    with db() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM events WHERE camera_id='motion-test' AND kind='motion'"
            ).fetchone()[0]
            >= 1
        )
    worker.jpeg = b"test"
    worker.last_frame = time.monotonic()
    assert worker.snapshot() == b"test"
    worker.last_frame = time.monotonic() - 11
    assert worker.snapshot() is None


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_real_segment_encoding():
    initialize()
    worker = Worker(
        "encoding-test", Camera(name="test", kind="usb", recording=True, fps=4).model_dump()
    )
    for i in range(12):
        frame = np.zeros((180, 320, 3), np.uint8)
        cv2.rectangle(frame, (i * 8, 20), (i * 8 + 50, 100), (0, 200, 100), -1)
        worker.record(frame)
    worker.finish_segment()
    assert segments.wait_idle(60)  # finalization runs on the background encoder
    with db() as c:
        row = c.execute(
            "SELECT * FROM recordings WHERE camera_id='encoding-test' ORDER BY created DESC"
        ).fetchone()
    assert row is not None
    path = MEDIA / row["filename"]
    cap = cv2.VideoCapture(str(path))
    ok, frame = cap.read()
    cap.release()
    assert ok and frame.shape[:2] == (180, 320)
    assert worker.recording_status == "ready"


def test_expired_cleanup():
    initialize()
    path = MEDIA / "expired.mp4"
    path.write_bytes(b"old")
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO recordings VALUES(?,?,?,?,?)",
            ("expired", "test", path.name, 0, 3),
        )
    prune()
    assert not path.exists()
    with db() as c:
        assert not c.execute("SELECT * FROM recordings WHERE id='expired'").fetchone()


def test_capture_worker_lifecycle(monkeypatch):
    import threading

    import server.engine as module

    initialize()
    released = threading.Event()

    class Capture:
        def __init__(self, *a, **kw):
            pass

        def isOpened(self):
            return True

        def read(self):
            return True, np.zeros((240, 320, 3), np.uint8)

        def release(self):
            released.set()

    monkeypatch.setattr(module.cv2, "VideoCapture", Capture)
    worker = Worker("worker-test", Camera(name="test", kind="usb", motion=False).model_dump())
    worker.start()
    deadline = time.monotonic() + 3
    while worker.snapshot() is None and time.monotonic() < deadline:
        time.sleep(0.02)
    assert worker.snapshot() is not None
    decoded = cv2.imdecode(np.frombuffer(worker.snapshot(), dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape == (240, 320, 3)
    worker.halt.set()
    worker.thread.join(3)
    assert not worker.thread.is_alive() and released.is_set()
    assert worker.status == "stopped"


def test_ai_adapter_event_with_fake_model():
    import threading

    initialize()

    class Classes:
        def tolist(self):
            return [0, 2]

    class Boxes:
        cls = Classes()

    class Result:
        names = {0: "person", 2: "car"}
        boxes = Boxes()

    class Model:
        def predict(self, *args, **kwargs):
            return [Result()]

    worker = Worker(
        "ai-test",
        Camera(name="test", kind="usb", motion=False, ai=True).model_dump(),
        Model(),
        threading.Lock(),
    )
    worker.analyze(np.zeros((180, 320, 3), np.uint8), None)
    with db() as c:
        row = c.execute("SELECT details FROM events WHERE camera_id='ai-test'").fetchone()
    assert row and row[0] == "car, person"
