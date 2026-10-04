"""Hardware acceleration discovery: every path must fall back safely to the CPU."""

import shutil
import sys
import types

import cv2
import pytest
from support import H, login

from server import acceleration, settings
from server.acceleration import (
    PROFILES,
    SOFTWARE,
    EncoderProfile,
    EncoderSelector,
    capture_options,
    decode_label,
    decode_params,
    resolve_ai_device,
)


def test_decode_params_and_labels():
    assert decode_params("off") == []
    assert decode_params("unknown") == []
    assert decode_params("auto") == [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY]
    assert decode_params("d3d11")[1] == cv2.VIDEO_ACCELERATION_D3D11

    class Cap:
        def __init__(self, value):
            self.value = value

        def get(self, prop):
            assert prop == cv2.CAP_PROP_HW_ACCELERATION
            return self.value

    assert decode_label(Cap(0)) == "cpu"
    assert decode_label(Cap(cv2.VIDEO_ACCELERATION_VAAPI)) == "gpu:vaapi"
    assert decode_label(Cap(99)) == "gpu"
    assert decode_label(object()) == "cpu"  # captures without get() report CPU


def test_capture_options_never_include_nobuffer():
    assert capture_options("tcp", False) == "rtsp_transport;tcp"
    options = capture_options("udp", True)
    assert options.startswith("rtsp_transport;udp|") and "low_delay" in options
    # fflags;nobuffer breaks decoding of some streams and local MP4 files.
    assert "nobuffer" not in options


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("win32", ["nvenc", "qsv", "amf"]),
        ("darwin", ["videotoolbox"]),
        ("linux", ["nvenc", "qsv", "v4l2m2m"]),  # vaapi only when /dev/dri exists
    ],
)
def test_candidate_order_per_platform(monkeypatch, platform, expected):
    monkeypatch.setattr(acceleration, "_platform", lambda: platform)
    monkeypatch.setattr(acceleration, "_VAAPI_DEVICE", "/nonexistent/renderD128")
    assert [p.key for p in acceleration._candidates("auto")] == expected
    assert acceleration._candidates("off") == []
    assert [p.key for p in acceleration._candidates("amf")] == (
        ["amf"] if platform == "win32" else []
    )


def test_selector_uses_first_working_encoder_and_demotes(monkeypatch):
    monkeypatch.setattr(acceleration, "_platform", lambda: "win32")
    monkeypatch.setattr(acceleration, "ffmpeg_executable", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(settings.current, "hardware_encoder", "auto")
    probed = []

    def probe(ffmpeg, profile, timeout=20):
        probed.append(profile.key)
        return profile.key == "qsv"

    monkeypatch.setattr(acceleration, "probe_encoder", probe)
    selector = EncoderSelector()
    profile = selector.select()
    assert profile.key == "qsv" and probed == ["nvenc", "qsv"]
    assert selector.select() is profile and probed == ["nvenc", "qsv"]  # cached
    status = selector.status()
    assert status["hardware"] and status["active"] == "h264_qsv"
    for _ in range(EncoderSelector.FAILURE_LIMIT):
        selector.report_failure(profile)
    assert selector.select() is SOFTWARE and not selector.status()["hardware"]
    monkeypatch.setattr(settings.current, "hardware_encoder", "off")
    assert selector.select() is SOFTWARE  # a changed setting re-probes (nothing for "off")
    assert probed == ["nvenc", "qsv"]


def test_selector_without_ffmpeg_is_software(monkeypatch):
    monkeypatch.setattr(acceleration, "ffmpeg_executable", lambda: None)
    assert EncoderSelector().select() is SOFTWARE


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_real_probe_rejects_listed_but_unusable_encoders():
    ffmpeg = shutil.which("ffmpeg")
    assert acceleration.probe_encoder(ffmpeg, SOFTWARE)
    bogus = EncoderProfile("bogus", "h264_does_not_exist")
    assert not acceleration.probe_encoder(ffmpeg, bogus)
    # Builds often list hardware encoders without the device/driver; probing must say no
    # unless the hardware really works on this machine.
    for key in ("nvenc", "v4l2m2m"):
        result = acceleration.probe_encoder(ffmpeg, PROFILES[key], timeout=20)
        assert isinstance(result, bool)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_encode_falls_back_to_libx264(monkeypatch, tmp_path):
    import numpy as np

    from server import encoder

    raw = tmp_path / "seg.avi"
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter.fourcc(*"MJPG"), 5, (160, 90))
    for i in range(6):
        writer.write(np.full((90, 160, 3), i * 30, np.uint8))
    writer.release()
    broken = EncoderProfile("broken", "h264_does_not_exist")
    failures = []
    monkeypatch.setattr(encoder.encoders, "select", lambda: broken)
    monkeypatch.setattr(encoder.encoders, "report_failure", failures.append)
    output = tmp_path / "seg.mp4"
    assert encoder.encode_segment(raw, output, timeout=60) == "libx264"
    assert failures == [broken] and output.stat().st_size > 0


def test_ai_device_resolution(monkeypatch):
    assert resolve_ai_device("cpu") == ("cpu", False)
    monkeypatch.setitem(sys.modules, "torch", None)  # import fails -> CPU
    assert resolve_ai_device("auto") == ("cpu", False)

    def fake_torch(cuda, mps):
        module = types.ModuleType("torch")
        module.cuda = types.SimpleNamespace(is_available=lambda: cuda)
        module.backends = types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: mps))
        return module

    monkeypatch.setitem(sys.modules, "torch", fake_torch(True, False))
    assert resolve_ai_device("auto") == ("cuda:0", True)
    assert resolve_ai_device("mps") == ("cpu", False)  # requested but missing -> CPU
    monkeypatch.setitem(sys.modules, "torch", fake_torch(False, True))
    assert resolve_ai_device("auto") == ("mps", False)
    assert resolve_ai_device("cuda") == ("cpu", False)


def test_ai_options_reach_the_model():
    import threading

    import numpy as np

    from server.engine import Worker
    from server.models import Camera
    from server.store import initialize

    initialize()
    calls = []

    class Model:
        def predict(self, *args, **kwargs):
            calls.append(kwargs)
            raise RuntimeError("stop after recording kwargs")

    worker = Worker(
        "ai-options",
        Camera(name="t", kind="usb", motion=False, ai=True).model_dump(),
        Model(),
        threading.Lock(),
        {"device": "cuda:0", "half": True},
    )
    worker.analyze(np.zeros((90, 160, 3), np.uint8), None)
    assert calls[0]["device"] == "cuda:0" and calls[0]["half"] is True
    assert calls[0]["imgsz"] == settings.current.ai_image_size
    assert worker.ai_status == "inference_error"


def test_settings_schema_offers_choices(client):
    login(client)
    result = client.get("/api/settings").json()
    schema = result["schema"]
    assert schema["hardware_decode"]["enum"] == ["auto", "off", "d3d11", "vaapi", "mfx"]
    assert "nvenc" in schema["hardware_encoder"]["enum"]
    assert schema["rtsp_transport"]["enum"] == ["tcp", "udp"]
    assert schema["live_stream_max_fps"]["section"] == "Performance and GPU acceleration"
    assert "ai_device" in result["restart_fields"]
    from server import __version__

    assert result["deployment"]["version"] == __version__
    values = result["values"]
    for change in (
        {"hardware_encoder": "cuda"},
        {"ai_image_size": 300},
        {"live_stream_max_fps": 31},
        {"default_fps": 31},
    ):
        r = client.put("/api/settings", headers=H, json={**values, **change})
        assert r.status_code == 422, change
    r = client.put(
        "/api/settings",
        headers=H,
        json={**values, "hardware_encoder": "off", "ai_image_size": 640, "default_fps": 30},
    )
    assert r.status_code == 200, r.text
    client.put("/api/settings", headers=H, json=values)


def test_performance_report_is_admin_only(client):
    login(client, "operate")
    assert client.get("/api/performance").status_code == 403
    login(client)
    report = client.get("/api/performance").json()
    assert {"system", "decode", "encoder", "ai", "live", "cameras"} <= set(report)
    assert report["system"]["opencv_version"] == cv2.__version__
    assert report["ai"]["device"] == "not loaded"


def test_camera_list_reports_decoder_and_fps(client):
    from server import security
    from server.models import Camera
    from server.runtime import engine
    from server.store import db

    with db() as c:
        c.execute(
            "INSERT INTO cameras VALUES(?,?,?)",
            ("gpu", "Gate", security.encrypt(Camera(name="Gate", kind="usb").model_dump_json())),
        )

    class Running:
        status, recording_status, ai_status = "online", "off", "unavailable"
        decoder, output_fps = "gpu:d3d11", 14.6

    engine.workers["gpu"] = Running()
    login(client, "watch")
    camera = client.get("/api/cameras").json()[0]
    assert camera["decoder"] == "gpu:d3d11" and camera["live_fps"] == 15


@pytest.mark.parametrize("hardware", [True, False])
def test_diagnostics_without_libx264_depend_on_a_working_gpu_encoder(
    client, monkeypatch, tmp_path, hardware
):
    """LGPL FFmpeg builds have no libx264 but may still record through a GPU encoder."""
    import subprocess

    import server.recording_tools as tools

    login(client)
    lgpl_listing = b" V....D h264_nvenc NVIDIA NVENC H.264 encoder\n"
    monkeypatch.setattr(tools, "ffmpeg_executable", lambda: str(tmp_path / "ffmpeg"))
    monkeypatch.setattr(
        tools.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, lgpl_listing, b""),
    )
    chosen = acceleration.PROFILES["nvenc"] if hardware else acceleration.SOFTWARE
    monkeypatch.setattr(acceleration.encoders, "select", lambda: chosen)
    result = client.get("/api/recording-diagnostics").json()
    assert not result["libx264"]
    assert result["ready"] is hardware
    expected = "h264_nvenc hardware encoder" if hardware else "no working hardware"
    assert expected in result["encoder_message"]
