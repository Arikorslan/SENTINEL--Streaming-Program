"""Hardware (GPU) acceleration discovery with safe CPU fallbacks.

Three independent paths are accelerated when the hardware and drivers allow it:

* **Decode** - OpenCV's FFmpeg backend is asked for hardware decoding
  (``CAP_PROP_HW_ACCELERATION``). ``auto`` silently falls back to software; an explicit
  type that fails to open is retried in software by the capture worker.
* **Recording encode** - FFmpeg hardware H.264 encoders are *probed by a real test encode*
  because builds often list encoders (for example ``h264_v4l2m2m`` or ``h264_nvenc``) whose
  hardware or driver is absent. Failures fall back to ``libx264`` per segment.
* **AI inference** - Ultralytics runs on CUDA (half precision) or Apple MPS when available.

Nothing here raises to callers: every probe failure means "use the CPU".
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2

from .logging_setup import event
from .recording_tools import NO_WINDOW, ffmpeg_executable
from .settings import runtime

# ---- Decode ----------------------------------------------------------------------------------

# OpenCV constants are looked up defensively; very old builds do not define them.
_ACCEL = {
    "off": getattr(cv2, "VIDEO_ACCELERATION_NONE", 0),
    "auto": getattr(cv2, "VIDEO_ACCELERATION_ANY", 1),
    "d3d11": getattr(cv2, "VIDEO_ACCELERATION_D3D11", 2),
    "vaapi": getattr(cv2, "VIDEO_ACCELERATION_VAAPI", 3),
    "mfx": getattr(cv2, "VIDEO_ACCELERATION_MFX", 4),
}
_ACCEL_NAMES = {0: "cpu", 2: "d3d11", 3: "vaapi", 4: "mfx"}
HW_PROP: int | None = getattr(cv2, "CAP_PROP_HW_ACCELERATION", None)


def decode_params(mode: str) -> list[int]:
    """Return VideoCapture open parameters requesting hardware decode for ``mode``."""
    if mode == "off" or HW_PROP is None or mode not in _ACCEL:
        return []
    return [HW_PROP, _ACCEL[mode]]


def decode_label(capture: Any) -> str:
    """Describe the decoder OpenCV actually selected: ``cpu`` or ``gpu:<api>``."""
    if HW_PROP is None:
        return "cpu"
    try:
        value = int(capture.get(HW_PROP))
    except Exception:  # noqa: BLE001 - fake/old capture objects; report CPU
        return "cpu"
    name = _ACCEL_NAMES.get(value)
    if name is None:
        return "gpu" if value > 0 else "cpu"
    return "cpu" if name == "cpu" else "gpu:" + name


def capture_options(transport: str, low_latency: bool) -> str:
    """FFmpeg demuxer options for RTSP capture (``OPENCV_FFMPEG_CAPTURE_OPTIONS`` syntax)."""
    options = ["rtsp_transport;" + transport]
    if low_latency:
        # Low-delay decoding and a bounded demuxer reorder delay. "fflags;nobuffer" is
        # deliberately absent: it breaks decoding of some streams and of local MP4 files, and
        # the continuous FrameGrabber already removes buffering latency.
        options += ["flags;low_delay", "max_delay;500000"]
    return "|".join(options)


# ---- Recording encode ------------------------------------------------------------------------


@dataclass(frozen=True)
class EncoderProfile:
    """One FFmpeg H.264 encoder and the arguments it needs."""

    key: str
    codec: str
    pre_input: tuple[str, ...] = ()
    output: tuple[str, ...] = ()
    platforms: tuple[str, ...] = ("win32", "linux", "darwin")

    def arguments(self) -> tuple[list[str], list[str]]:
        return list(self.pre_input), ["-c:v", self.codec, *self.output]


SOFTWARE = EncoderProfile(
    "libx264", "libx264", output=("-preset", "ultrafast", "-pix_fmt", "yuv420p")
)
_VAAPI_DEVICE = "/dev/dri/renderD128"
PROFILES: dict[str, EncoderProfile] = {
    profile.key: profile
    for profile in (
        EncoderProfile(
            "nvenc", "h264_nvenc", output=("-pix_fmt", "yuv420p"), platforms=("win32", "linux")
        ),
        EncoderProfile(
            "qsv", "h264_qsv", output=("-pix_fmt", "nv12"), platforms=("win32", "linux")
        ),
        EncoderProfile("amf", "h264_amf", output=("-pix_fmt", "nv12"), platforms=("win32",)),
        EncoderProfile(
            "videotoolbox", "h264_videotoolbox", output=("-pix_fmt", "nv12"), platforms=("darwin",)
        ),
        EncoderProfile(
            "vaapi",
            "h264_vaapi",
            pre_input=("-vaapi_device", _VAAPI_DEVICE),
            output=("-vf", "format=nv12,hwupload"),
            platforms=("linux",),
        ),
        # Raspberry Pi 4 hardware encoder; needs an explicit bitrate or quality is very low.
        EncoderProfile(
            "v4l2m2m",
            "h264_v4l2m2m",
            output=("-pix_fmt", "yuv420p", "-b:v", "3M"),
            platforms=("linux",),
        ),
    )
}
# Probe order: discrete GPUs first, then integrated/SoC encoders.
AUTO_ORDER = ("nvenc", "qsv", "amf", "videotoolbox", "vaapi", "v4l2m2m")


def _platform() -> str:
    return "linux" if sys.platform.startswith("linux") else sys.platform


def _candidates(choice: str) -> list[EncoderProfile]:
    if choice == "off":
        return []
    keys = AUTO_ORDER if choice == "auto" else (choice,)
    platform = _platform()
    result = []
    for key in keys:
        profile = PROFILES.get(key)
        if profile is None or platform not in profile.platforms:
            continue
        if key == "vaapi" and not Path(_VAAPI_DEVICE).exists():
            continue
        result.append(profile)
    return result


def probe_encoder(ffmpeg: str, profile: EncoderProfile, timeout: float = 20) -> bool:
    """Encode a short synthetic clip with ``profile``; True only if FFmpeg succeeds."""
    pre, out = profile.arguments()
    command = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        *pre,
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=640x360:rate=10",
        "-frames:v",
        "10",
        *out,
        "-f",
        "null",
        "-",
    ]
    try:
        result = subprocess.run(  # noqa: S603 - fixed argument list, no shell
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


@dataclass
class EncoderState:
    choice: str = ""
    ffmpeg: str = ""
    profile: EncoderProfile | None = None  # None = software
    probed: list[dict[str, Any]] = field(default_factory=list)
    failures: int = 0
    checked: float = 0.0


class EncoderSelector:
    """Select, cache and demote the recording encoder. Thread-safe."""

    FAILURE_LIMIT = 3

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = EncoderState()

    def select(self) -> EncoderProfile:
        """Return the encoder to use now, probing once per (choice, FFmpeg) combination."""
        choice = runtime("hardware_encoder")
        ffmpeg = ffmpeg_executable() or ""
        with self._lock:
            state = self._state
            if state.choice != choice or state.ffmpeg != ffmpeg:
                self._state = state = self._probe(choice, ffmpeg)
            return state.profile or SOFTWARE

    def _probe(self, choice: str, ffmpeg: str) -> EncoderState:
        state = EncoderState(choice=choice, ffmpeg=ffmpeg, checked=time.time())
        if not ffmpeg:
            return state
        for profile in _candidates(choice):
            started = time.monotonic()
            ok = probe_encoder(ffmpeg, profile)
            state.probed.append(
                {
                    "encoder": profile.codec,
                    "available": ok,
                    "ms": round((time.monotonic() - started) * 1000),
                }
            )
            if ok:
                state.profile = profile
                break
        event(
            "encoder_selected",
            requested=choice,
            encoder=(state.profile or SOFTWARE).codec,
            probed=len(state.probed),
        )
        return state

    def report_failure(self, profile: EncoderProfile) -> None:
        """Demote a hardware encoder to software after repeated runtime failures."""
        if profile is SOFTWARE:
            return
        with self._lock:
            state = self._state
            if state.profile is not profile:
                return
            state.failures += 1
            if state.failures >= self.FAILURE_LIMIT:
                event("encoder_demoted", encoder=profile.codec)
                state.profile = None

    def report_success(self, profile: EncoderProfile) -> None:
        with self._lock:
            if self._state.profile is profile:
                self._state.failures = 0

    def status(self) -> dict[str, Any]:
        with self._lock:
            state = self._state
            return {
                "requested": state.choice or runtime("hardware_encoder"),
                "active": (state.profile or SOFTWARE).codec if state.choice else "not probed yet",
                "hardware": state.profile is not None,
                "probed": list(state.probed),
            }

    def reset(self) -> None:
        with self._lock:
            self._state = EncoderState()


encoders = EncoderSelector()


# ---- AI inference ----------------------------------------------------------------------------


def resolve_ai_device(choice: str) -> tuple[str, bool]:
    """Return ``(device, half_precision)`` for Ultralytics; falls back to CPU."""
    if choice == "cpu":
        return "cpu", False
    try:
        import torch
    except Exception:  # noqa: BLE001 - optional dependency; any import failure means CPU
        return "cpu", False
    try:
        cuda = bool(torch.cuda.is_available())
        mps_backend = getattr(torch.backends, "mps", None)
        mps = bool(mps_backend is not None and mps_backend.is_available())
    except Exception:  # noqa: BLE001 - broken driver stacks raise many error types
        cuda = mps = False
    if choice in ("auto", "cuda") and cuda:
        return "cuda:0", True
    if choice in ("auto", "mps") and mps:
        return "mps", False
    if choice not in ("auto", "cpu"):
        event("ai_device_fallback", requested=choice, device="cpu")
    return "cpu", False


# ---- Report ----------------------------------------------------------------------------------


def opencv_report() -> dict[str, Any]:
    """Summarize OpenCV video I/O capabilities relevant to hardware decode."""
    info = cv2.getBuildInformation()
    lines = {
        line.split(":", 1)[0].strip(): line.split(":", 1)[1].strip()
        for line in info.splitlines()
        if ":" in line
    }
    return {
        "opencv_version": cv2.__version__,
        "ffmpeg_backend": lines.get("FFMPEG", "unknown"),
        "hw_decode_api": HW_PROP is not None,
        "cuda_devices": _cuda_device_count(),
        "platform": _platform(),
        "cpu_count": os.cpu_count() or 1,
    }


def _cuda_device_count() -> int:
    try:
        return int(cv2.cuda.getCudaEnabledDeviceCount())
    except Exception:  # noqa: BLE001 - cv2.cuda is absent from standard wheels
        return 0
