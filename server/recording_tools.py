"""Recording preflight diagnostics without exposing camera URLs or native stderr."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import config, settings

if TYPE_CHECKING:
    from .engine import Engine

# Windows: never flash a console window for background FFmpeg runs. 0 elsewhere.
NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ffmpeg_executable() -> str | None:
    """Return the configured FFmpeg path if it exists, else FFmpeg from PATH, else None."""
    configured = settings.active_restart["ffmpeg_path"]
    if configured:
        return configured if Path(configured).is_file() else None
    return shutil.which("ffmpeg")


_STATUS_HINTS = {
    "disk_low": "Free storage is below the configured reserve.",
    "writer_error": (
        "OpenCV could not open a temporary MJPEG writer. Check storage permissions and OpenCV"
        " support."
    ),
    "encoder_error": "Segment encoding failed. Check FFmpeg/libx264, available space and timeout.",
    "storage_error": "Storage write/cleanup failed. Check permissions and disk availability.",
    "finalizing": "Encoding MP4; the segment appears only when this finishes.",
}


def _ffmpeg_status(path: str | None) -> tuple[bool, bool, str]:
    """``(libx264, usable, problem)`` for the FFmpeg at ``path``; problem is "" when fine."""
    if not path:
        return (
            False,
            False,
            (
                "FFmpeg not found. Install FFmpeg with libx264, reopen the terminal and restart the"
                " backend, or set its absolute path in Settings and restart."
            ),
        )
    try:
        result = subprocess.run(  # noqa: S603 - fixed argument list, no shell
            [path, "-nostdin", "-hide_banner", "-encoders"],
            capture_output=True,
            timeout=15,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return (
            False,
            False,
            (
                "FFmpeg could not run or timed out. Check the executable path and permissions on"
                " the backend."
            ),
        )
    if result.returncode == 0 and b"libx264" in result.stdout:
        return True, True, ""
    return (False, *_without_libx264())


def _storage_status() -> tuple[bool, int]:
    """``(writable, free_bytes)`` for the media directory, with a real fsync'd write."""
    writable = False
    try:
        with tempfile.TemporaryFile(dir=config.MEDIA) as f:
            f.write(b"sentinel-storage-check")
            f.flush()
            os.fsync(f.fileno())
        writable = True
    except OSError:
        pass
    try:
        return writable, shutil.disk_usage(config.MEDIA).free
    except OSError:
        return writable, 0


def _camera_hint(camera: dict[str, Any], worker: Any, status: str, problem: str) -> str:
    if not camera["recording"]:
        return "Recording is disabled for this camera. Enable Record on its camera tile."
    if not worker or worker.status != "online":
        return "No live frames are arriving; fix the stream connection/authentication first."
    if status == "recording":
        return (
            f"Segment in progress. Wait up to {settings.runtime('segment_seconds')} seconds plus"
            " encoding time, then Refresh."
        )
    if status == "ffmpeg_missing":
        return problem
    return _STATUS_HINTS.get(status, "Check the recording status and storage/encoder diagnostics.")


def _camera_rows(engine: "Engine", problem: str) -> list[dict[str, Any]]:
    from .engine import load_config
    from .store import db

    with db() as c:
        rows = c.execute("SELECT * FROM cameras ORDER BY name").fetchall()
    cameras = []
    for row in rows:
        camera = load_config(row)
        worker = engine.workers.get(row["id"])
        status = worker.recording_status if worker else "stopped"
        cameras.append(
            {
                "id": row["id"],
                "name": row["name"],
                "enabled": camera["recording"],
                "stream_status": worker.status if worker else "stopped",
                "recording_status": status,
                "hint": _camera_hint(camera, worker, status, problem),
            }
        )
    return cameras


def diagnostics(engine: "Engine") -> dict[str, Any]:
    path = ffmpeg_executable()
    encoder, usable, problem = _ffmpeg_status(path)
    writable, free = _storage_status()
    cameras = _camera_rows(engine, problem)
    return {
        "ffmpeg_path": path or "",
        "libx264": encoder,
        "encoder_message": problem or "FFmpeg with libx264 is available.",
        "media_directory": str(config.MEDIA),
        "storage_writable": writable,
        "free_mb": round(free / 1024**2, 1),
        "minimum_free_mb": settings.runtime("min_free_mb"),
        "segment_seconds": settings.runtime("segment_seconds"),
        "ready": usable and writable and free >= settings.runtime("min_free_mb") * 1024**2,
        "cameras": cameras,
        "recording_encoder": _encoder_summary(),
        "ai_ready": engine.detector is not None,
        "ai_message": getattr(engine, "ai_error", ""),
        "note": (
            "Preflight is not a camera recording test. Live frames must arrive. MP4 files appear"
            " only after finalization. Recordings are reduced-resolution, silent segments."
        ),
    }


def _without_libx264() -> tuple[bool, str]:
    """``(usable, message)`` when FFmpeg lacks libx264, e.g. an LGPL build with GPU encoders."""
    from .acceleration import SOFTWARE, encoders

    profile = encoders.select()  # real probe: an advertised encoder may lack its GPU/driver
    if profile is not SOFTWARE:
        return True, (
            f"Recordings use the {profile.codec} hardware encoder. This FFmpeg build has no"
            " libx264, so there is no CPU fallback if the GPU driver fails; install a full"
            " (GPL) FFmpeg build to add one."
        )
    return False, (
        "FFmpeg does not advertise libx264 and no working hardware H.264 encoder was found;"
        " install a full FFmpeg build with H.264 encoding support."
    )


def _encoder_summary() -> str:
    from .acceleration import encoders

    status = encoders.status()
    kind = "GPU" if status["hardware"] else "CPU"
    return f"{status['active']} ({kind}; setting: {status['requested']})"


def self_test() -> dict[str, Any]:
    import cv2
    import numpy as np

    path = ffmpeg_executable()
    if not path:
        return {
            "ok": False,
            "message": "FFmpeg is missing. Configure its path and restart the backend.",
        }
    try:
        with tempfile.TemporaryDirectory(prefix="recording-check-", dir=config.MEDIA) as directory:
            raw = Path(directory) / "check.avi"
            output = Path(directory) / "check.mp4"
            writer = cv2.VideoWriter(str(raw), cv2.VideoWriter.fourcc(*"MJPG"), 4, (320, 180))
            try:
                if not writer.isOpened():
                    return {
                        "ok": False,
                        "message": (
                            "OpenCV MJPEG writer could not open. Check permissions and installed"
                            " OpenCV build."
                        ),
                    }
                for i in range(12):
                    frame = np.zeros((180, 320, 3), np.uint8)
                    frame[:, i * 20 : i * 20 + 20] = (40, 180, 80)
                    writer.write(frame)
            finally:
                writer.release()
            from .encoder import encode_segment

            try:
                codec = encode_segment(raw, output, timeout=30)
            except RuntimeError:
                return {
                    "ok": False,
                    "message": (
                        "FFmpeg H.264 encoding failed. Check encoder support, permissions, and free"
                        " space."
                    ),
                }
            cap = cv2.VideoCapture(str(output))
            try:
                ok, _decoded = cap.read()
            finally:
                cap.release()
            return {
                "ok": bool(ok),
                "encoder": codec,
                "message": (
                    f"Synthetic write → H.264 encode ({codec}) → decode test passed. This does"
                    " not test the camera connection; no test clip was added to your library."
                    if ok
                    else "Encoded file could not be decoded."
                ),
            }
    except (OSError, subprocess.TimeoutExpired, cv2.error):
        return {
            "ok": False,
            "message": (
                "Recording self-test failed. Check FFmpeg, storage permissions/free space and"
                " OpenCV installation."
            ),
        }
