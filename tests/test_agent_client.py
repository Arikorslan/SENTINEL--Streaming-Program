import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace
import pytest
import httpx
from agent.config import load_config, read_token
from agent.capture import CaptureSupervisor
from agent.transport import Transport, AuthorizationLost, DeliveryError
from agent.main import run


@pytest.fixture
def config_file(tmp_path):
    data = json.loads(Path("agent/config.example.json").read_text())
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data))
    return path


def change(path, section, key, value):
    data = json.loads(path.read_text())
    data[section][key] = value
    path.write_text(json.dumps(data))


def test_json_ini_equivalent(tmp_path):
    for name in ["json", "ini"]:
        (tmp_path / f"config.{name}").write_text(
            Path(f"agent/config.example.{name}").read_text()
        )
    assert load_config(tmp_path / "config.json") == load_config(tmp_path / "config.ini")


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("connection", "scheme", "ftp"),
        ("connection", "host", "https://localhost"),
        ("connection", "port", 65536),
        ("connection", "verify", False),
        ("capture", "enabled", "yes"),
        ("capture", "fps", 11),
        ("capture", "fps", True),
        ("capture", "scan_indices", []),
        ("capture", "scan_indices", [16]),
        ("capture", "width", 5000),
        ("runtime", "heartbeat_seconds", 0),
    ],
)
def test_invalid_settings(config_file, section, key, value):
    change(config_file, section, key, value)
    with pytest.raises(ValueError):
        load_config(config_file)


def test_https_required_for_remote(config_file):
    change(config_file, "connection", "scheme", "http")
    with pytest.raises(ValueError):
        load_config(config_file)
    change(config_file, "connection", "host", "127.0.0.1")
    assert load_config(config_file).base_url == "http://127.0.0.1:8443"
    change(config_file, "connection", "host", "::1")
    assert load_config(config_file).base_url == "http://[::1]:8443"


def test_private_token(tmp_path):
    p = tmp_path / "device.token"
    p.write_text("a" * 43)
    p.chmod(0o600)
    assert read_token(p) == "a" * 43
    if os.name != "nt":
        p.chmod(0o644)
        with pytest.raises(ValueError):
            read_token(p)


def test_disabled_never_opens_capture(config_file):
    change(config_file, "capture", "enabled", False)
    c = CaptureSupervisor(load_config(config_file))
    for _ in range(4):
        assert c.poll() is None
    assert c.process is None and c.status == "disabled"
    c.close()


def test_auth_rejected_never_opens_camera(config_file):
    opened = []

    class Denied:
        def __init__(self, *args):
            pass

        def heartbeat(self, *args):
            raise AuthorizationLost("revoked")

        def close(self):
            pass

    result = run(
        load_config(config_file),
        "x" * 43,
        transport_factory=Denied,
        capture_factory=lambda c: opened.append(True),
    )
    assert result == 2 and not opened


def test_no_camera_reports_status_only(config_file):
    stop = threading.Event()
    sent = []

    class NoCamera:
        index = None
        status = "no_camera"

        def __init__(self, *args):
            pass

        def poll(self):
            return None

        def close(self):
            pass

    class Backend:
        def __init__(self, *args):
            pass

        def heartbeat(self, status, index):
            sent.append(status)
            if status == "no_camera":
                stop.set()

        def frame(self, data):
            raise AssertionError("No webcam must not upload")

        def close(self):
            pass

    assert run(load_config(config_file), "x" * 43, stop, Backend, NoCamera) == 0
    assert "no_camera" in sent


@pytest.mark.parametrize(
    "code,error",
    [
        (401, AuthorizationLost),
        (403, AuthorizationLost),
        (302, DeliveryError),
        (429, DeliveryError),
        (503, DeliveryError),
    ],
)
def test_transport_status_handling(config_file, code, error):
    t = Transport(load_config(config_file), "x" * 43)
    t.client.close()
    t.client = httpx.Client(
        base_url="https://backend.test",
        transport=httpx.MockTransport(lambda r: httpx.Response(code)),
    )
    try:
        with pytest.raises(error):
            t.heartbeat("no_camera", None)
    finally:
        t.close()


def test_stuck_capture_process_terminated_and_retry_bounded(config_file):
    import queue

    change(config_file, "capture", "scan_indices", [0])
    cfg = load_config(config_file)
    clock = [0]
    processes = []

    class Q(queue.Queue):
        def cancel_join_thread(self):
            pass

        def close(self):
            pass

    class Process:
        def __init__(self, **kwargs):
            self.alive = True
            self.terminated = False
            processes.append(self)

        def start(self):
            pass

        def is_alive(self):
            return self.alive

        def join(self, timeout):
            pass

        def terminate(self):
            self.terminated = True
            self.alive = False

        def close(self):
            pass

    context = SimpleNamespace(
        RawArray=lambda kind, size: bytearray(size),
        RawValue=lambda kind, value: SimpleNamespace(value=value),
        Lock=threading.Lock,
        Process=Process,
    )
    supervisor = CaptureSupervisor(cfg, context, lambda: clock[0])
    assert supervisor.poll() is None
    clock[0] = 10
    supervisor.poll()
    assert processes[0].terminated and supervisor.status == "no_camera"
    clock[0] = 20
    supervisor.poll()
    assert len(processes) == 1
    clock[0] = 41
    supervisor.poll()
    assert len(processes) == 2
    supervisor.close()


def test_transport_failure_releases_camera(config_file):
    stop = threading.Event()
    closed = []

    class Camera:
        index = 0
        status = "capturing"

        def __init__(self, *args):
            pass

        def poll(self):
            return b"jpeg"

        def close(self):
            closed.append(True)
            stop.set()

    class Offline:
        def __init__(self, *args):
            pass

        def heartbeat(self, *args):
            pass

        def frame(self, *args):
            raise DeliveryError("offline")

        def close(self):
            pass

    assert run(load_config(config_file), "x" * 43, stop, Offline, Camera) == 0
    assert closed == [True]


def _hold_frame_lock(slot, ready):
    import time

    slot.lock.acquire()
    ready.value = 1
    time.sleep(30)


def test_shared_slot_latest_only_and_killed_writer_never_blocks():
    import multiprocessing as mp
    import time
    from agent.capture import LatestFrameSlot, MAX_FRAME_BYTES

    context = mp.get_context("spawn")
    slot = LatestFrameSlot(context)
    assert slot.take() is None
    assert slot.publish(b"old") and slot.publish(b"new")
    assert slot.take() == b"new" and slot.take() is None
    assert not slot.publish(b"x" * (MAX_FRAME_BYTES + 1))
    ready = context.RawValue("b", 0)
    child = context.Process(target=_hold_frame_lock, args=(slot, ready))
    child.start()
    try:
        deadline = time.monotonic() + 6
        while not ready.value and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.value
        child.terminate()
        child.join(timeout=3)
        assert not child.is_alive()
        started = time.monotonic()
        assert slot.take() is None
        assert time.monotonic() - started < 0.5
    finally:
        if child.is_alive():
            child.kill()
            child.join(timeout=3)
        child.close()


def test_log_cannot_overwrite_credentials(config_file):
    change(config_file, "runtime", "log_file", "device.token")
    with pytest.raises(ValueError):
        load_config(config_file)
