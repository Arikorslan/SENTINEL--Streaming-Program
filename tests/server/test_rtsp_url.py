import socket

import pytest
from pydantic import ValidationError

from server.engine import source
from server.models import Camera


@pytest.mark.parametrize(
    "url,expected",
    [
        (
            "rtsp://192.168.1.64/Streaming/Channels/102",
            "rtsp://192.168.1.64:554/Streaming/Channels/102",
        ),
        (
            "rtsp://192.168.1.64:8554/live?channel=1&subtype=1",
            "rtsp://192.168.1.64:8554/live?channel=1&subtype=1",
        ),
        (
            "rtsp://viewer:p%40ss%23word@192.168.1.64:554/live",
            "rtsp://viewer:p%40ss%23word@192.168.1.64:554/live",
        ),
        ("RTSP://viewer:secret@192.168.1.64/live", "rtsp://viewer:secret@192.168.1.64:554/live"),
        ("rtsp://192.168.1.64", "rtsp://192.168.1.64:554/"),
        ("rtsp://192.168.1.64/live;channel=1", "rtsp://192.168.1.64:554/live;channel=1"),
    ],
)
def test_rtsp_url_roundtrip(url, expected):
    model = Camera(name="Camera", rtsp_url=url)
    assert source(model.model_dump()) == expected
    assert "rtsp_url" not in model.model_dump()
    assert model.rtsp_url == ""


def test_url_credentials_override_other_fields():
    model = Camera(
        name="Camera",
        rtsp_url="rtsp://viewer:encoded%3Asecret@192.168.1.64:8554/real",
        host="192.168.1.99",
        port=555,
        path="/ignored",
        username="ignored",
        password="ignored",
    )
    assert model.username == "viewer" and model.password == "encoded:secret"
    assert model.host == "192.168.1.64" and model.port == 8554 and model.path == "/real"


def test_url_without_userinfo_uses_separate_credentials():
    model = Camera(
        name="Camera", rtsp_url="rtsp://192.168.1.64/live", username="viewer", password="secret"
    )
    assert source(model.model_dump()) == "rtsp://viewer:secret@192.168.1.64:554/live"


def test_legacy_ip_field_accepts_full_url():
    model = Camera(name="Camera", host="rtsp://viewer:secret@192.168.1.64/live")
    assert model.host == "192.168.1.64" and model.password == "secret"


@pytest.mark.parametrize(
    "url",
    [
        "http://192.168.1.64/live",
        "file:///etc/passwd",
        "rtsp://127.0.0.1/live",
        "rtsp://169.254.169.254/live",
        "rtsp://8.8.8.8/live",
        "rtsp://camera.example/live",
        "rtsp://192.168.1.64:0/live",
        "rtsp://192.168.1.64:65536/live",
        "rtsp://192.168.1.64:bad/live",
        "rtsp://u:p@192.168.1.64/live#fragment",
        "rtsp://u:p\n@192.168.1.64/live",
        "rtsp://u:%00@192.168.1.64/live",
        "rtsp://u:%zz@192.168.1.64/live",
        "rtsp://u:%FF@192.168.1.64/live",
        "rtsp://[invalid/live",
        "rtsp://:secret@192.168.1.64/live",
    ],
)
def test_reject_unsafe_or_malformed_rtsp_urls(url):
    with pytest.raises(ValidationError):
        Camera(name="Camera", rtsp_url=url)


def test_usb_rejects_rtsp_url():
    with pytest.raises(ValidationError):
        Camera(name="USB", kind="usb", rtsp_url="rtsp://192.168.1.64/live")


def test_explicit_hostname_is_pinned(monkeypatch):
    import socket

    import server.models as models

    monkeypatch.setattr(models, "CAMERA_HOSTS", {"rtsp.example.test"})
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 554))],
    )
    camera = Camera(name="Hostname", rtsp_url="rtsp://rtsp.example.test/live?token=secret")
    assert camera.host == "8.8.8.8"
    assert source(camera.model_dump()) == "rtsp://8.8.8.8:554/live?token=secret"


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "169.254.169.254", "0.0.0.0", "224.0.0.1", "::ffff:127.0.0.1"]
)
def test_hostname_cannot_resolve_to_forbidden_address(monkeypatch, address):
    import socket

    import server.models as models

    monkeypatch.setattr(models, "CAMERA_HOSTS", {"rtsp.example.test"})
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 554))],
    )
    with pytest.raises(ValidationError, match="disallowed"):
        Camera(name="Hostname", rtsp_url="rtsp://rtsp.example.test/live")


def test_unapproved_hostname_does_not_trigger_dns(monkeypatch):
    import server.models as models

    monkeypatch.setattr(models, "CAMERA_HOSTS", set())
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **kw: pytest.fail("DNS must not run for unapproved names")
    )
    with pytest.raises(ValidationError, match="not approved"):
        Camera(name="Hostname", rtsp_url="rtsp://unapproved.example.test/live")
