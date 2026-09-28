from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from .. import config, security
from ..models import MaintenanceConfirmation
from ..store import db
from ..runtime import engine, mutation_lock, recording_test_lock
from .dependencies import admin, get_camera

router = APIRouter()


@router.get("/api/recording-diagnostics")
def recording_diagnostics(who=Depends(admin)):
    from ..recording_tools import diagnostics

    return diagnostics(engine)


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
    with mutation_lock:
        camera = get_camera(camera_id)
        try:
            engine.stop_one(camera_id)
        except RuntimeError:
            raise HTTPException(503, "Camera did not stop; restart backend") from None
        engine.add(camera_id, camera)
    security.audit(who["username"], "recording_finalize_requested", camera_id)
    return {
        "ok": True,
        "message": "Camera restarted; any active segment was finalized if encoding succeeded. Refresh diagnostics and recordings. A brief live-view gap is expected.",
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
        security.audit(
            who["username"], "maintenance_" + kind, f"deleted={deleted};failed={failed}"
        )
    return {
        "ok": failed == 0,
        "deleted": deleted,
        "failed": failed,
        "message": "Completed. Security audit history was not cleared. New logs/events and new recording segments can appear immediately. In-progress segments were not deleted.",
    }
