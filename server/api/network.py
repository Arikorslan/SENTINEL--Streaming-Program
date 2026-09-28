import uuid
import time
from fastapi import APIRouter, Depends, HTTPException
from .. import config, security
from ..models import CameraInput, TargetApproval
from ..target_policy import inspect_target, resolve_target
from ..store import db
from .dependencies import admin

router = APIRouter()


@router.post("/api/camera-targets/check")
def check_camera_target(data: CameraInput, who=Depends(admin)):
    if data.kind == "usb":
        return {"approval_required": False, "kind": "usb"}
    try:
        return inspect_target(
            data.host, data.port, config.NETWORKS, config.CAMERA_HOSTS
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.post("/api/camera-targets/approve")
def approve_camera_target(data: TargetApproval, who=Depends(admin)):
    try:
        state = inspect_target(
            data.target, data.port, config.NETWORKS, config.CAMERA_HOSTS
        )
        addresses = resolve_target(state["target"], data.port, config.NETWORKS)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    with db() as c:
        c.execute(
            "INSERT INTO camera_target_approvals(id,target,port,approved_by,created) "
            "VALUES(?,?,?,?,?) ON CONFLICT(target,port) DO NOTHING",
            (
                uuid.uuid4().hex,
                state["target"],
                data.port,
                who["username"],
                time.time(),
            ),
        )
    security.audit(
        who["username"], "camera_target_approve", state["target"] + ":" + str(data.port)
    )
    return {
        "approved": True,
        "target": state["target"],
        "port": data.port,
        "addresses": [str(ip) for ip in addresses],
    }


@router.get("/api/camera-targets")
def list_camera_targets(who=Depends(admin)):
    with db() as c:
        rows = [
            dict(row)
            for row in c.execute(
                "SELECT * FROM camera_target_approvals ORDER BY created DESC"
            )
        ]
    return {
        "saved": rows,
        "configured_hosts": sorted(config.CAMERA_HOSTS),
        "configured_networks": [str(net) for net in config.NETWORKS],
    }


@router.delete("/api/camera-targets/{approval_id}")
def forget_camera_target(approval_id: str, who=Depends(admin)):
    with db() as c:
        row = c.execute(
            "SELECT target,port FROM camera_target_approvals WHERE id=?", (approval_id,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Saved approval not found")
        c.execute("DELETE FROM camera_target_approvals WHERE id=?", (approval_id,))
    security.audit(
        who["username"], "camera_target_forget", row["target"] + ":" + str(row["port"])
    )
    return {
        "ok": True,
        "message": "Approval forgotten for future enrollment; existing cameras are unchanged",
    }
