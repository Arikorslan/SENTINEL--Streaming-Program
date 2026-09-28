from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from .. import config
from ..store import db
from ..logging_setup import recent_logs
from .dependencies import user, admin

router = APIRouter()


@router.get("/api/events")
def events(after: int = 0, who=Depends(user)):
    with db() as c:
        rows = c.execute(
            "SELECT * FROM events WHERE id>? ORDER BY id DESC LIMIT 200", (after,)
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/api/recordings")
def recordings(who=Depends(user)):
    with db() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT * FROM recordings ORDER BY created DESC LIMIT 500"
            )
        ]


@router.get("/api/recordings/{recording_id}/video")
def video(recording_id: str, who=Depends(user)):
    with db() as c:
        row = c.execute(
            "SELECT filename FROM recordings WHERE id=?", (recording_id,)
        ).fetchone()
    if not row:
        raise HTTPException(404)
    path = config.MEDIA / row["filename"]
    if not path.is_file():
        raise HTTPException(404, "Recording expired or unavailable")
    return FileResponse(path, media_type="video/mp4")


@router.get("/api/audit")
def audit(who=Depends(admin)):
    with db() as c:
        return [
            dict(r) for r in c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 200")
        ]


@router.get("/api/logs")
def logs(who=Depends(admin)):
    return recent_logs()
