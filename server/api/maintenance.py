from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from .. import config, security
from ..models import MaintenanceConfirmation
from ..runtime import engine, mutation_lock, recording_test_lock
from ..store import db
from .dependencies import admin, get_camera

router = APIRouter()


@router.get("/api/recording-diagnostics")
def recording_diagnostics(who=Depends(admin)):
    from ..recording_tools import diagnostics

    return diagnostics(engine)


@router.get("/api/performance")
def performance(who=Depends(admin)):
    """Hardware acceleration and live-streaming status for the Settings tab."""
    from ..acceleration import encoders, opencv_report
    from ..settings import runtime
    from .stream import slots

    with db() as c:
        names = {row["id"]: row["name"] for row in c.execute("SELECT id,name FROM cameras")}
    cameras = []
    for camera_id, worker in list(engine.workers.items()):
        cameras.append(
            {
                "id": camera_id,
                "name": names.get(camera_id, camera_id),
                "status": worker.status,
                "decoder": worker.decoder,
                "source_fps": round(worker.source_fps, 1),
                "live_fps": round(worker.output_fps, 1),
                "processing_fps": worker.config.get("fps"),
                "watched": worker.viewed(),
            }
        )
    return {
        "system": opencv_report(),
        "decode": {
            "setting": runtime("hardware_decode"),
            "gpu_cameras": sum(1 for camera in cameras if camera["decoder"] != "cpu"),
        },
        "encoder": encoders.status(),
        "ai": {
            "setting": runtime("ai_device"),
            "loaded": engine.detector is not None,
            "device": engine.ai_options.get("device", "cpu") if engine.detector else "not loaded",
            "half_precision": bool(engine.ai_options.get("half")),
            "image_size": runtime("ai_image_size"),
        },
        "live": {
            "active_streams": slots.active,
            "max_streams": runtime("max_live_streams"),
            "max_fps": runtime("live_stream_max_fps"),
            "jpeg_quality": runtime("jpeg_quality"),
            "preview": f"{runtime('preview_width')}x{runtime('preview_height')}",
        },
        "cameras": sorted(cameras, key=lambda camera: str(camera["name"]).lower()),
    }


@router.post("/api/recording-self-test")
def recording_self_test(who=Depends(admin)):
    from ..recording_tools import self_test

    if not recording_test_lock.acquire(blocking=False):
        raise HTTPException(409, "Recording self-test already running")
    try:
        result = self_test()
        security.audit(
            who["username"],
            "recording_self_test",
            "passed" if result["ok"] else "failed",
        )
        return result
    finally:
        recording_test_lock.release()


@router.post("/api/cameras/{camera_id}/finalize")
def finalize_recording(camera_id: str, who=Depends(admin)):
    get_camera(camera_id)
    worker = engine.workers.get(camera_id)
    if worker is None:
        raise HTTPException(409, "Camera is not running; restart the backend")
    requested = worker.request_finalize()
    security.audit(who["username"], "recording_finalize_requested", camera_id)
    return {
        "ok": True,
        "message": (
            "The active segment will close on the next frame and encode in the background;"
            " it appears in Recordings when encoding finishes. Live view is not interrupted."
            if requested
            else "No segment is being recorded right now. Check Record is on and frames arrive."
        ),
    }


@router.post("/api/maintenance/{kind}")
def maintain_data(kind: str, data: MaintenanceConfirmation, who=Depends(admin)):
    phrases = {
        "logs": "CLEAR LOGS",
        "events": "CLEAR ACTIVITY",
        "recordings": "DELETE RECORDINGS",
    }
    if kind not in phrases:
        raise HTTPException(404, "Unknown maintenance action")
    if data.confirmation != phrases[kind]:
        raise HTTPException(422, "Exact confirmation phrase required")
    with mutation_lock:
        deleted = 0
        failed = 0
        if kind == "logs":
            from ..logging_setup import clear_application_logs

            clear_application_logs()
        elif kind == "events":
            with db() as c:
                deleted = c.execute("DELETE FROM events").rowcount
        else:
            from ..engine import _prune_lock

            with _prune_lock, db() as c:
                for row in c.execute("SELECT id,filename FROM recordings").fetchall():
                    filename = row["filename"]
                    if Path(filename).name != filename:
                        failed += 1
                        continue
                    try:
                        (config.MEDIA / filename).unlink(missing_ok=True)
                    except OSError:
                        failed += 1
                        continue
                    c.execute("DELETE FROM recordings WHERE id=?", (row["id"],))
                    deleted += 1
        security.audit(who["username"], "maintenance_" + kind, f"deleted={deleted};failed={failed}")
    return {
        "ok": failed == 0,
        "deleted": deleted,
        "failed": failed,
        "message": (
            "Completed. Security audit history was not cleared. New logs/events and new recording"
            " segments can appear immediately. In-progress segments were not deleted."
        ),
    }
