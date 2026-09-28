"""Admin provisioning and narrowly scoped device-to-backend capture endpoints."""

import asyncio
import json
import time
import uuid
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from .. import config, security, settings
from ..store import db
from ..runtime import engine, mutation_lock
from ..models import CameraInput
from ..engine import load_config
from ..agents import repository, frames
from .dependencies import admin

router = APIRouter()


class DeviceName(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)


class Heartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal[
        "searching", "capturing", "no_camera", "disabled", "camera_error", "stopping"
    ]
    camera_index: int | None = Field(default=None, ge=0, le=15)


def device(request: Request):
    row = repository.authenticate(request.headers.get("authorization", ""))
    if not row:
        raise HTTPException(401, "Device token invalid or revoked")
    return row


def active(c, who):
    row = c.execute(
        "SELECT * FROM devices WHERE id=? AND enabled=1 AND token_hash=?",
        (who["id"], who["token_hash"]),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Device token invalid or revoked")
    return dict(row)


@router.get("/api/devices")
def devices(who=Depends(admin)):
    return repository.public_devices()


@router.post("/api/devices", status_code=201)
def create_device(data: DeviceName, who=Depends(admin)):
    with mutation_lock:
        try:
            result = repository.provision(data.name.strip())
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
    security.audit(who["username"], "device_create", result["id"])
    return result


@router.post("/api/devices/{device_id}/rotate")
def rotate_device(device_id: str, who=Depends(admin)):
    import secrets

    token = secrets.token_urlsafe(32)
    with mutation_lock:
        with db() as c:
            row = c.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Device not found")
            c.execute(
                "UPDATE devices SET token_hash=?,enabled=1,status='registered',last_seen=0,last_frame=0 WHERE id=?",
                (security.digest(token), device_id),
            )
        worker = engine.workers.get(row["camera_id"])
        if worker and hasattr(worker, "pause"):
            worker.pause()
        frames.clear_rate(device_id)
    security.audit(who["username"], "device_rotate", device_id)
    return {"id": device_id, "name": row["name"], "token": token}


@router.post("/api/devices/{device_id}/revoke")
def revoke_device(device_id: str, who=Depends(admin)):
    with mutation_lock:
        with db() as c:
            row = c.execute(
                "SELECT camera_id FROM devices WHERE id=?", (device_id,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "Device not found")
            c.execute(
                "UPDATE devices SET enabled=0,status='revoked' WHERE id=?", (device_id,)
            )
        worker = engine.workers.get(row["camera_id"])
        if worker and hasattr(worker, "pause"):
            worker.pause()
        # Worker remains registered, but stale/paused input finalizes its segment.
    security.audit(who["username"], "device_revoke", device_id)
    return {"ok": True}


@router.delete("/api/devices/{device_id}")
def delete_device(device_id: str, who=Depends(admin)):
    with mutation_lock:
        with db() as c:
            row = c.execute(
                "SELECT camera_id FROM devices WHERE id=?", (device_id,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "Device not found")
            c.execute(
                "UPDATE devices SET enabled=0,status='revoked' WHERE id=?", (device_id,)
            )
        if row["camera_id"]:
            try:
                engine.stop_one(row["camera_id"])
            except RuntimeError:
                raise HTTPException(
                    503,
                    "Device revoked, but camera did not stop; restart backend before removal",
                ) from None
        with db() as c:
            c.execute("DELETE FROM devices WHERE id=?", (device_id,))
            if row["camera_id"]:
                c.execute("DELETE FROM cameras WHERE id=?", (row["camera_id"],))
        frames.clear_rate(device_id)
    security.audit(who["username"], "device_delete", device_id)
    return {
        "ok": True,
        "message": "Device and camera enrollment removed; finalized recordings retained",
    }


@router.post("/api/agent/heartbeat")
def heartbeat(data: Heartbeat, who=Depends(device)):
    with mutation_lock, db() as c:
        row = active(c, who)
        c.execute(
            "UPDATE devices SET last_seen=?,status=?,camera_index=? WHERE id=?",
            (time.time(), data.status, data.camera_index, row["id"]),
        )
        if data.status != "capturing":
            worker = engine.workers.get(row["camera_id"])
            if worker and hasattr(worker, "pause"):
                worker.pause()
    return {"ok": True, "device_id": who["id"], "camera_id": row["camera_id"]}


@router.post("/api/agent/frame")
async def upload_frame(request: Request, who=Depends(device)):
    if request.headers.get("content-type", "").split(";", 1)[0] != "image/jpeg":
        raise HTTPException(415, "Send image/jpeg")
    try:
        fps = int(request.headers.get("x-capture-fps", "5"))
    except ValueError:
        raise HTTPException(422, "Capture FPS must be 1–10") from None
    if not 1 <= fps <= 10:
        raise HTTPException(422, "Capture FPS must be 1–10")
    if not frames.rate_allowed(who["id"]):
        raise HTTPException(429, "Frame rate limit; send at most 10 FPS")
    data = await request.body()
    try:
        frame = await asyncio.to_thread(frames.decode, data)
    except BlockingIOError:
        raise HTTPException(429, "Decoder busy; drop this frame") from None
    except Exception:
        raise HTTPException(
            422, "Invalid JPEG or dimensions; maximum 1280x720 and 512 KiB"
        ) from None
    # SQLite/native operations must not block the ASGI event loop.
    return await asyncio.to_thread(deliver_frame, who, frame, fps)


def deliver_frame(who, frame, fps):
    with mutation_lock:
        with db() as c:
            row = active(c, who)
            camera_id = row["camera_id"]
            if not camera_id:
                if (
                    c.execute("SELECT count(*) FROM cameras").fetchone()[0]
                    >= config.MAX_CAMERAS
                ):
                    raise HTTPException(
                        409, "Camera limit reached; device status is still accepted"
                    )
                camera_id = uuid.uuid4().hex
                defaults = settings.snapshot()["values"]
                camera = CameraInput(
                    name=row["name"],
                    kind="usb",
                    fps=fps,
                    recording=defaults["default_recording"],
                    motion=defaults["default_motion"],
                    ai=defaults["default_ai"],
                    motion_threshold=defaults["default_motion_threshold"],
                ).model_dump()
                camera.update(kind="agent", agent_id=row["id"])
                c.execute(
                    "INSERT INTO cameras VALUES(?,?,?)",
                    (camera_id, row["name"], security.encrypt(json.dumps(camera))),
                )
                c.execute(
                    "UPDATE devices SET camera_id=? WHERE id=?", (camera_id, row["id"])
                )
                new = True
            else:
                stored = c.execute(
                    "SELECT * FROM cameras WHERE id=?", (camera_id,)
                ).fetchone()
                camera = load_config(stored)
                new = False
                if camera["fps"] != fps:
                    camera["fps"] = fps
                    c.execute(
                        "UPDATE cameras SET config=? WHERE id=?",
                        (security.encrypt(json.dumps(camera)), camera_id),
                    )
            c.execute(
                "UPDATE devices SET last_seen=?,last_frame=?,status='capturing' WHERE id=?",
                (time.time(), time.time(), row["id"]),
            )
        worker = engine.workers.get(camera_id)
        if worker is None:
            engine.add(camera_id, camera)
            worker = engine.workers.get(camera_id)
        if worker is None or not hasattr(worker, "submit"):
            raise HTTPException(503, "Agent camera worker unavailable")
        worker.submit(frame, fps)
        if new:
            security.audit("device:" + row["id"], "agent_camera_create", camera_id)
    return {"ok": True, "camera_id": camera_id}
