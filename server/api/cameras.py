import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response

from .. import config, security, settings
from ..engine import load_config
from ..logging_setup import event
from ..models import PTZ, CameraInput, authorize_camera
from ..runtime import engine, mutation_lock, ptz_lock
from ..store import db
from ..target_policy import ApprovalRequired
from .dependencies import admin, get_camera, operator, user

router = APIRouter()


@router.get("/api/cameras")
def cameras(who=Depends(user)):
    with db() as c:
        rows = c.execute("SELECT * FROM cameras ORDER BY name").fetchall()
    result = []
    for row in rows:
        settings = load_config(row)
        worker = engine.workers.get(row["id"])
        # Secrets are never returned by read APIs, even to administrators.
        public = {
            k: v
            for k, v in settings.items()
            if k not in ("username", "password", "rtsp_url", "path")
        }
        public.update(
            id=row["id"],
            authenticated=bool(settings["username"]) or settings["kind"] == "agent",
            status=worker.status if worker else "stopped",
            recording_status=worker.recording_status if worker else "off",
            ai_status=worker.ai_status if worker else "unavailable",
            decoder=getattr(worker, "decoder", "cpu"),
            live_fps=round(getattr(worker, "output_fps", 0.0)),
        )
        result.append(public)
    return result


@router.post("/api/cameras", status_code=201)
def create_camera(data: CameraInput, who=Depends(admin)):
    defaults = settings.snapshot()["values"]
    for key in (
        "recording",
        "motion",
        "ai",
        "fps",
        "motion_threshold",
        "port",
        "onvif_port",
        "usb_index",
        "path",
    ):
        if key not in data.model_fields_set:
            setattr(data, key, defaults["default_" + key])
    try:
        data = authorize_camera(data)
    except ApprovalRequired as exc:
        raise HTTPException(409, exc.detail()) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    with mutation_lock:
        with db() as c:
            if c.execute("SELECT count(*) FROM cameras").fetchone()[0] >= config.MAX_CAMERAS:
                raise HTTPException(409, "Configured camera limit reached")
            camera_id = uuid.uuid4().hex
            c.execute(
                "INSERT INTO cameras VALUES(?,?,?)",
                (camera_id, data.name, security.encrypt(data.model_dump_json())),
            )
        engine.add(camera_id, data.model_dump())
        security.audit(who["username"], "camera_create", camera_id)
    return {"id": camera_id}


@router.patch("/api/cameras/{camera_id}/features")
def features(camera_id: str, data: dict, who=Depends(operator)):
    if (
        not data
        or set(data) - {"recording", "motion", "ai"}
        or any(type(v) is not bool for v in data.values())
    ):
        raise HTTPException(422, "Only boolean recording, motion, ai settings are permitted")
    with mutation_lock:
        settings = get_camera(camera_id)
        settings.update(data)
        try:
            engine.stop_one(camera_id)
        except RuntimeError:
            raise HTTPException(503, "Capture did not stop; restart backend") from None
        with db() as c:
            c.execute(
                "UPDATE cameras SET config=? WHERE id=?",
                (security.encrypt(json.dumps(settings)), camera_id),
            )
        engine.add(camera_id, settings)
        security.audit(who["username"], "features_update", camera_id)
    return {"ok": True}


@router.delete("/api/cameras/{camera_id}")
def delete_camera(camera_id: str, who=Depends(admin)):
    with mutation_lock:
        get_camera(camera_id)
        try:
            engine.stop_one(camera_id)
        except RuntimeError:
            raise HTTPException(503, "Capture did not stop; restart backend") from None
        with db() as c:
            c.execute(
                "UPDATE devices SET enabled=0,status='revoked' WHERE camera_id=?",
                (camera_id,),
            )
            c.execute("DELETE FROM cameras WHERE id=?", (camera_id,))
        security.audit(who["username"], "camera_delete", camera_id)
    return {"ok": True}


@router.get("/api/cameras/{camera_id}/snapshot")
def snapshot(camera_id: str, who=Depends(user)):
    worker = engine.workers.get(camera_id)
    if not worker:
        raise HTTPException(404, "Camera not found")
    worker.mark_viewed()
    frame = worker.snapshot()
    if frame is None:
        raise HTTPException(503, "No recent frame; check camera IP, credentials and RTSP path")
    return Response(frame, media_type="image/jpeg")


@router.post("/api/cameras/{camera_id}/ptz")
def ptz(camera_id: str, data: PTZ, who=Depends(operator)):
    settings = get_camera(camera_id)
    if settings["kind"] != "ip":
        raise HTTPException(409, "ONVIF control is for IP cameras only")
    if not ptz_lock.acquire(blocking=False):
        raise HTTPException(409, "A PTZ movement is already in progress")
    try:
        from ..ptz import move

        move(settings, data)
        security.audit(who["username"], "ptz", camera_id)
    except ImportError:
        raise HTTPException(501, "Install the ptz optional dependency") from None
    except Exception as exc:  # noqa: BLE001 - camera/ONVIF library errors vary widely
        event("ptz_failed", camera_id=camera_id, error_type=type(exc).__name__)
        raise HTTPException(
            502,
            "ONVIF command failed; verify camera support, permissions and ONVIF port",
        ) from None
    finally:
        ptz_lock.release()
    return {"ok": True}
