"""Webcam open/encode helpers used inside the agent's capture process."""

import sys

import cv2
import numpy as np
import pytest

from agent import capture

OPTIONS = {"backend": "auto", "width": 640, "height": 360, "fps": 10, "jpeg_quality": 80}


class FakeCapture:
    def __init__(self, api, opened):
        self.api, self.opened, self.released, self.props = api, opened, False, {}

    def isOpened(self):  # noqa: N802 - OpenCV API name
        return self.opened

    def release(self):
        self.released = True

    def set(self, prop, value):
        self.props[prop] = value


class FakeCV2:
    CAP_DSHOW, CAP_MSMF, CAP_V4L2, CAP_ANY = 700, 1400, 200, 0
    CAP_PROP_FRAME_WIDTH, CAP_PROP_FRAME_HEIGHT, CAP_PROP_FPS, CAP_PROP_BUFFERSIZE = 3, 4, 5, 38

    def __init__(self, working_apis):
        self.working, self.opened = working_apis, []

    def VideoCapture(self, index, api):  # noqa: N802 - OpenCV API name
        cap = FakeCapture(api, api in self.working)
        self.opened.append(cap)
        return cap


def test_windows_auto_falls_back_to_media_foundation(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    fake = FakeCV2({FakeCV2.CAP_MSMF})
    cap = capture.open_camera(fake, 0, OPTIONS)
    assert cap is fake.opened[1] and cap.api == FakeCV2.CAP_MSMF
    assert fake.opened[0].api == FakeCV2.CAP_DSHOW and fake.opened[0].released
    assert cap.props[FakeCV2.CAP_PROP_BUFFERSIZE] == 1 and cap.props[FakeCV2.CAP_PROP_FPS] == 10


def test_linux_uses_v4l2_and_releases_unopenable_camera(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    fake = FakeCV2(set())
    assert capture.open_camera(fake, 2, OPTIONS) is None
    assert [cap.api for cap in fake.opened] == [FakeCV2.CAP_V4L2]
    assert fake.opened[0].released  # no leaked device handle


def test_explicit_backend_has_no_fallback(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    fake = FakeCV2(set())
    assert capture.open_camera(fake, 0, {**OPTIONS, "backend": "dshow"}) is None
    assert len(fake.opened) == 1


def test_encode_scales_to_even_size_within_limits():
    frame = np.random.default_rng(1).integers(0, 255, (721, 1281, 3), np.uint8)
    jpeg = capture.encode_frame(cv2, frame, OPTIONS)
    assert jpeg is not None and len(jpeg) <= capture.MAX_JPEG_BYTES
    decoded = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    h, w = decoded.shape[:2]
    assert w <= 640 and h <= 360 and w % 2 == 0 and h % 2 == 0


@pytest.mark.parametrize("limit", [1, 10**9])
def test_encode_retries_lower_quality_then_gives_up(monkeypatch, limit):
    monkeypatch.setattr(capture, "MAX_JPEG_BYTES", limit)
    frame = np.random.default_rng(2).integers(0, 255, (360, 640, 3), np.uint8)
    result = capture.encode_frame(cv2, frame, {**OPTIONS, "jpeg_quality": 95})
    assert (result is None) if limit == 1 else (result is not None)
