import time

import cv2
import numpy as np
import pytest
from support import H, login

from server import config, security
from server.agents import frames
from server.agents.worker import AgentWorker
from server.runtime import engine
from server.store import db


def enroll(client):
    login(client)
    result = client.post("/api/devices", headers=H, json={"name": "Laptop"})
    assert result.status_code == 201, result.text
    row = result.json()
    return row, {**H, "Authorization": "Bearer " + row["token"]}


def jpeg(w=320, h=180):
    return cv2.imencode(".jpg", np.zeros((h, w, 3), np.uint8))[1].tobytes()


def frame(client, headers, data=None):
    return client.post(
        "/api/agent/frame",
        headers={**headers, "Content-Type": "image/jpeg", "X-Capture-FPS": "5"},
        content=jpeg() if data is None else data,
    )


class FakeWorker:
    def __init__(self):
        self.received = []
        self.paused = False

    def submit(self, image, fps):
        self.received.append((image, fps))

    def pause(self):
        self.paused = True


def test_device_token_scoped_and_not_disclosed(client):
    device, headers = enroll(client)
    assert device["token"] not in client.get("/api/devices").text
    with db() as c:
        assert c.execute("SELECT token_hash FROM devices").fetchone()[0] == security.digest(
            device["token"]
        )
    client.cookies.clear()
    for url in ["/api/me", "/api/cameras", "/api/devices", "/api/audit"]:
        assert client.get(url, headers=headers).status_code == 401
    assert (
        client.post(
            "/api/agent/heartbeat", headers=headers, json={"status": "no_camera"}
        ).status_code
        == 200
    )
    with db() as c:
        assert c.execute("SELECT count(*) FROM cameras").fetchone()[0] == 0


@pytest.mark.parametrize("role", ["watch", "operate"])
def test_only_admin_provisions(client, role):
    login(client, role)
    assert client.get("/api/devices").status_code == 403
    assert client.post("/api/devices", headers=H, json={"name": "x"}).status_code == 403


def test_user_session_not_device_credential(client):
    token = login(client)
    assert (
        client.post(
            "/api/agent/heartbeat",
            headers={**H, "Authorization": "Bearer " + token},
            json={"status": "no_camera"},
        ).status_code
        == 401
    )
    assert frame(client, {**H, "Authorization": "Bearer " + token}).status_code == 401


def test_first_frame_creates_camera_once(client, monkeypatch):
    device, headers = enroll(client)
    worker = FakeWorker()
    monkeypatch.setattr(engine, "add", lambda cid, cfg: engine.workers.update({cid: worker}))
    r = frame(client, headers)
    assert r.status_code == 200, r.text
    cid = r.json()["camera_id"]
    assert worker.received[0][1] == 5
    frames.clear_rate(device["id"])
    assert frame(client, headers).json()["camera_id"] == cid
    with db() as c:
        assert c.execute("SELECT count(*) FROM cameras").fetchone()[0] == 1
        row = c.execute("SELECT config FROM cameras").fetchone()
        assert '"kind": "agent"' in security.decrypt(row[0])
    assert (
        client.post(
            "/api/agent/heartbeat", headers=headers, json={"status": "disabled"}
        ).status_code
        == 200
    )
    assert worker.paused


def test_revoke_rotate_delete(client):
    device, headers = enroll(client)
    path = "/api/devices/" + device["id"]
    assert client.post(path + "/revoke", headers=H).status_code == 200
    assert (
        client.post(
            "/api/agent/heartbeat", headers=headers, json={"status": "capturing"}
        ).status_code
        == 401
    )
    rotated = client.post(path + "/rotate", headers=H).json()
    assert rotated["token"] != device["token"]
    assert frame(client, headers).status_code == 401
    new = {**H, "Authorization": "Bearer " + rotated["token"]}
    assert (
        client.post("/api/agent/heartbeat", headers=new, json={"status": "disabled"}).status_code
        == 200
    )
    assert client.delete(path, headers=H).status_code == 200
    assert (
        client.post("/api/agent/heartbeat", headers=new, json={"status": "disabled"}).status_code
        == 401
    )


def test_camera_delete_revokes_device(client, monkeypatch):
    device, headers = enroll(client)
    monkeypatch.setattr(engine, "add", lambda cid, cfg: engine.workers.update({cid: FakeWorker()}))
    cid = frame(client, headers).json()["camera_id"]
    assert client.delete("/api/cameras/" + cid, headers=H).status_code == 200
    assert frame(client, headers).status_code == 401
    with db() as c:
        assert c.execute("SELECT enabled FROM devices").fetchone()[0] == 0


def test_frame_bounds_and_auth_before_body(client):
    device, headers = enroll(client)
    assert frame(client, H, b"x" * (512 * 1024 + 1)).status_code == 401
    assert frame(client, headers, b"x" * (512 * 1024 + 1)).status_code == 413
    assert frame(client, headers, b"not a jpeg").status_code == 422
    frames.clear_rate(device["id"])
    assert frame(client, headers, jpeg(1282, 720)).status_code == 422
    assert frame(client, headers).status_code == 429
    assert (
        client.post("/api/agent/heartbeat", headers=headers, content=b"x" * 17000).status_code
        == 413
    )


def test_no_camera_does_not_consume_camera_limit(client, monkeypatch):
    device, headers = enroll(client)
    monkeypatch.setattr(config, "MAX_CAMERAS", 0)
    assert (
        client.post(
            "/api/agent/heartbeat", headers=headers, json={"status": "no_camera"}
        ).status_code
        == 200
    )
    assert frame(client, headers).status_code == 409


def test_recheck_token_after_decode(client, monkeypatch):
    device, headers = enroll(client)
    original = frames.decode

    def revoke_during_decode(data):
        with db() as c:
            c.execute("UPDATE devices SET enabled=0 WHERE id=?", (device["id"],))
        return original(data)

    monkeypatch.setattr(frames, "decode", revoke_during_decode)
    assert frame(client, headers).status_code == 401
    with db() as c:
        assert c.execute("SELECT count(*) FROM cameras").fetchone()[0] == 0


def test_decode_valid_and_malformed():
    assert frames.decode(jpeg()).shape == (180, 320, 3)
    for value in [b"", b"123", b"\xff\xd8\xff\xc0\x00\x01", jpeg()[:20]]:
        with pytest.raises(ValueError):
            frames.decode(value)


def test_agent_worker_snapshot_pause_and_pipeline(monkeypatch):
    worker = AgentWorker("test", {"fps": 5, "recording": False, "motion": False, "ai": False})
    calls = []
    monkeypatch.setattr(worker, "record", lambda f: calls.append("record"))
    monkeypatch.setattr(worker, "analyze", lambda f, p: calls.append("analyze"))
    worker.start()
    try:
        worker.submit(np.zeros((180, 320, 3), np.uint8), 5)
        deadline = time.monotonic() + 3
        while worker.snapshot() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert worker.snapshot() is not None
        assert calls == ["analyze", "record"]
        worker.pause()
        assert worker.snapshot() is None
    finally:
        worker.halt.set()
        worker.thread.join(timeout=3)


def test_agent_assets_and_no_unsafe_registration(client):
    assert client.get("/assets/js/devices.js").status_code == 200
    assert client.get("/assets/../../security.py").status_code == 404
    assert client.get("/assets/js/..%2Fapp.css").status_code == 404
    assert client.get("/assets/js/missing.js").status_code == 404
    login(client)
    assert (
        client.post("/api/cameras", headers=H, json={"name": "bypass", "kind": "agent"}).status_code
        == 422
    )
    assert client.post("/api/devices", headers=H, json={"name": "   "}).status_code == 422


def test_push_to_real_snapshot_motion_and_recording(client, monkeypatch):
    from server import settings
    from server.recording_tools import ffmpeg_executable

    if not ffmpeg_executable():
        pytest.skip("FFmpeg not installed: recording acceptance requires FFmpeg")
    device, headers = enroll(client)
    monkeypatch.setattr(settings.current, "default_recording", True)
    monkeypatch.setattr(settings.current, "default_motion", True)
    monkeypatch.setattr(settings.current, "default_motion_threshold", 0.01)
    workers = []

    def start(cid, cfg):
        worker = AgentWorker(cid, cfg)
        workers.append(worker)
        engine.workers[cid] = worker
        worker.start()

    monkeypatch.setattr(engine, "add", start)
    try:
        for color in (0, 255, 0):
            frames.clear_rate(device["id"])
            data = cv2.imencode(".jpg", np.full((180, 320, 3), color, np.uint8))[1].tobytes()
            previous = workers[0].last_frame if workers else 0
            if workers:
                workers[0].mark_viewed()  # a live viewer publishes every pushed frame
            r = frame(client, headers, data)
            assert r.status_code == 200, r.text
            cid = r.json()["camera_id"]
            deadline = time.monotonic() + 5
            while workers[0].last_frame <= previous and time.monotonic() < deadline:
                time.sleep(0.03)
            assert workers[0].last_frame > previous
        response = client.get("/api/cameras/" + cid + "/snapshot")
        assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
        assert (
            client.post(
                "/api/agent/heartbeat", headers=headers, json={"status": "no_camera"}
            ).status_code
            == 200
        )
        assert client.get("/api/cameras/" + cid + "/snapshot").status_code == 503
        deadline = time.monotonic() + 12
        record = None
        while time.monotonic() < deadline:
            with db() as c:
                record = c.execute("SELECT * FROM recordings WHERE camera_id=?", (cid,)).fetchone()
            if record:
                break
            time.sleep(0.1)
        assert record is not None
        video = client.get("/api/recordings/" + record["id"] + "/video")
        assert video.status_code == 200 and len(video.content) > 100
        with db() as c:
            assert (
                c.execute(
                    "SELECT count(*) FROM events WHERE camera_id=? AND kind='motion'",
                    (cid,),
                ).fetchone()[0]
                >= 1
            )
    finally:
        for worker in workers:
            worker.halt.set()
            worker.thread.join(timeout=15)


@pytest.mark.parametrize(("fps", "status"), [("15", 200), ("16", 422), ("0", 422), ("x", 422)])
def test_agent_capture_fps_bounds(client, monkeypatch, fps, status):
    """0.3.0 agents may send up to 15 FPS; older agents (1-10) keep working unchanged."""
    worker = FakeWorker()
    monkeypatch.setattr(engine, "add", lambda cid, cfg: engine.workers.update({cid: worker}))
    _device, headers = enroll(client)
    response = client.post(
        "/api/agent/frame",
        headers={**headers, "Content-Type": "image/jpeg", "X-Capture-FPS": fps},
        content=jpeg(),
    )
    assert response.status_code == status, response.text
    if status == 200:
        from server.engine import load_config

        with db() as c:
            assert load_config(c.execute("SELECT * FROM cameras").fetchone())["fps"] == 15
        assert worker.received[-1][1] == 15
    else:
        assert "1–15" in response.json()["detail"]


def test_device_status_writes_are_throttled(client, monkeypatch):
    from server.api import agents as agents_api

    monkeypatch.setattr(engine, "add", lambda cid, cfg: engine.workers.update({cid: FakeWorker()}))
    device, headers = enroll(client)

    def last_seen():
        with db() as c:
            return c.execute(
                "SELECT last_seen FROM devices WHERE id=?", (device["id"],)
            ).fetchone()[0]

    assert frame(client, headers).status_code == 200
    first = last_seen()
    assert first > 0
    time.sleep(frames.MIN_FRAME_INTERVAL)  # stay under the per-device frame-rate limit
    assert frame(client, headers).status_code == 200
    assert last_seen() == first  # within TOUCH_INTERVAL: no extra SQLite write
    agents_api._touched[device["id"]] -= agents_api.TOUCH_INTERVAL + 0.1
    time.sleep(frames.MIN_FRAME_INTERVAL)
    assert frame(client, headers).status_code == 200
    assert last_seen() > first
