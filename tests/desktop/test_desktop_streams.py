"""Desktop live streaming: MJPEG parsing, stream lifecycle and snapshot fallback."""

import pytest
from PyQt6.QtNetwork import QNetworkRequest

from desktop.streams import FALLBACK_SECONDS, MAX_STREAMS, LiveStreams, MjpegParser


def part(body: bytes) -> bytes:
    return (
        b"--sentinel-frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
        + str(len(body)).encode()
        + b"\r\n\r\n"
        + body
        + b"\r\n"
    )


def test_parser_handles_every_split_point():
    bodies = [b"\xff\xd8\r\n\r\n\xff\xd9", b"--sentinel-frame", b"x"]
    stream = b"".join(part(body) for body in bodies)
    for size in range(1, len(stream) + 1):
        parser = MjpegParser()
        frames = []
        for i in range(0, len(stream), size):
            frames.extend(parser.feed(stream[i : i + size]))
        assert frames == bodies, size


@pytest.mark.parametrize(
    "data",
    [b"--x\r\nContent-Type: a\r\n\r\nzz", b"--x\r\nContent-Length: 11\r\n\r\n", b"\0" * 5000],
)
def test_parser_rejects_malformed_parts(data):
    with pytest.raises(ValueError):
        MjpegParser(max_part_bytes=10).feed(data)


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self):
        for slot in self.slots:
            slot()


class FakeReply:
    def __init__(self, url):
        self.url = url
        self.status = 200
        self.data = b""
        self.aborted = False
        self.readyRead = Signal()
        self.finished = Signal()

    def attribute(self, name):
        assert name == QNetworkRequest.Attribute.HttpStatusCodeAttribute
        return self.status

    def readAll(self):
        data, self.data = self.data, b""
        return type("Bytes", (), {"data": lambda _self: data})()

    def abort(self):
        self.aborted = True
        self.finished.emit()

    def deleteLater(self):
        pass


class FakeNetwork:
    def __init__(self):
        self.replies = []

    def get(self, request):
        reply = FakeReply(request.url().toString())
        self.replies.append(reply)
        return reply


@pytest.fixture
def streams(qt_app):
    clock = [100.0]
    network = FakeNetwork()
    manager = LiveStreams(network, clock=lambda: clock[0])
    frames, unauthorized = [], []
    manager.frame.connect(lambda camera_id, data: frames.append((camera_id, data)))
    manager.unauthorized.connect(lambda: unauthorized.append(True))
    return manager, network, clock, frames, unauthorized


def test_streams_follow_visible_cameras(streams):
    manager, network, _clock, frames, _ = streams
    wanted = [f"cam{i}" for i in range(MAX_STREAMS + 1)]
    poll = manager.sync("http://127.0.0.1:8000", "token", wanted)
    assert len(network.replies) == MAX_STREAMS and poll == [wanted[-1]]
    assert network.replies[0].url.endswith("/api/cameras/cam0/stream")
    reply = network.replies[0]
    reply.data = part(b"one") + part(b"two")
    reply.readyRead.emit()
    assert frames == [("cam0", b"two")]  # only the newest frame of a burst is decoded
    manager.sync("http://127.0.0.1:8000", "token", ["cam1"])
    assert reply.aborted and list(manager.streams) == ["cam1"]
    assert manager.sync("http://127.0.0.1:8000", "token", ["cam1"]) == []  # no duplicate
    assert len(network.replies) == MAX_STREAMS


def test_old_backend_falls_back_to_snapshots(streams):
    manager, network, clock, _frames, _ = streams
    manager.sync("http://h", "t", ["cam"])
    reply = network.replies[0]
    reply.status = 404
    reply.finished.emit()
    assert manager.sync("http://h", "t", ["cam"]) == ["cam"]  # poll snapshots meanwhile
    clock[0] += FALLBACK_SECONDS + 1
    assert manager.sync("http://h", "t", ["cam"]) == [] and len(network.replies) == 2


def test_errors_retry_with_backoff_and_401_signals(streams):
    manager, network, clock, _frames, unauthorized = streams
    manager.sync("http://h", "t", ["cam"])
    network.replies[0].status = 500
    network.replies[0].finished.emit()
    assert manager.sync("http://h", "t", ["cam"]) == ["cam"]
    clock[0] += 1.1
    assert manager.sync("http://h", "t", ["cam"]) == []
    network.replies[1].status = 401
    network.replies[1].finished.emit()
    assert unauthorized == [True]


def test_malformed_stream_switches_to_snapshots(streams):
    manager, network, _clock, frames, _ = streams
    manager.sync("http://h", "t", ["cam"])
    network.replies[0].data = b"\0" * 5000
    network.replies[0].readyRead.emit()
    assert network.replies[0].aborted and not frames
    assert manager.sync("http://h", "t", ["cam"]) == ["cam"]


def test_client_stops_streams_when_hidden_or_signed_out(client):
    window, _scheduled = client
    calls = []

    class Recorder:
        def sync(self, base, token, wanted):
            calls.append(("sync", list(wanted)))
            return []

        def stop_all(self):
            calls.append(("stop",))

        def reset(self):
            calls.append(("reset",))

    window.streams = Recorder()
    window.token, window.base = "token", "http://127.0.0.1:8000"
    window.live_view.set_cameras([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], "viewer")
    window.poll_frames()
    assert calls[-1] == ("sync", ["a", "b"])
    window.tabs.setCurrentIndex(1)
    window.poll_frames()
    assert calls[-1] == ("stop",)
    window.clear_live_session()
    assert ("reset",) in calls


def test_enum_settings_use_combo_boxes(qt_app):
    from PyQt6.QtWidgets import QComboBox

    from desktop.settings_panel import field_for, get_value, reset_value, set_value

    field = field_for({"type": "string", "enum": ["auto", "off", "nvenc"]})
    assert isinstance(field, QComboBox)
    set_value(field, "nvenc")
    assert get_value(field) == "nvenc"
    reset_value(field)
    assert get_value(field) == "auto"
