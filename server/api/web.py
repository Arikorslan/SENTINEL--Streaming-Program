"""Serve bundled frontend files; never accept arbitrary filesystem paths."""

from pathlib import Path
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import HTMLResponse

router = APIRouter()
WEB = Path(__file__).resolve().parents[1] / "web"


@router.get("/", response_class=HTMLResponse)
def index():
    return (WEB / "index.html").read_text(encoding="utf-8")


@router.get("/assets/{filename}")
def asset(filename: str):
    allowed = {
        "app.js": "text/javascript",
        "app.css": "text/css",
        "agents.js": "text/javascript",
    }
    if filename not in allowed:
        raise HTTPException(404)
    return Response(
        (WEB / filename).read_text(encoding="utf-8"), media_type=allowed[filename]
    )


@router.get("/health")
def health():
    return {"status": "ok", "version": "0.2.0"}
