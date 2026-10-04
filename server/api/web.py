"""Serve the bundled browser frontend.

Only files listed in a fixed allowlist, built once at import time, can be returned, so
request paths are never joined onto the filesystem.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import HTMLResponse

from .. import __version__

router = APIRouter()
WEB = Path(__file__).resolve().parents[1] / "web"
SCRIPTS = {path.name: path for path in (WEB / "js").glob("*.js")}


def _read(path: Path) -> str:
    # Explicit UTF-8: Windows default encodings cannot decode the bundled assets.
    return path.read_text(encoding="utf-8")


@router.get("/", response_class=HTMLResponse)
def index() -> str:
    # The version is single-sourced in server/__init__.py; the page never hardcodes it.
    return _read(WEB / "index.html").replace("{{SENTINEL_VERSION}}", __version__)


@router.get("/assets/app.css")
def stylesheet() -> Response:
    return Response(_read(WEB / "app.css"), media_type="text/css")


@router.get("/assets/js/{filename}")
def script(filename: str) -> Response:
    path = SCRIPTS.get(filename)
    if path is None:
        raise HTTPException(404)
    return Response(_read(path), media_type="text/javascript")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
