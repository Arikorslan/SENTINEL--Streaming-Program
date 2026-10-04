"""Body bounds, CSRF/origin checks and sanitized request logging."""

import asyncio
import time
import uuid

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

from . import config
from .logging_setup import event


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Pydantic's default payload includes rejected input, which may contain RTSP credentials.
    errors = [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


async def boundary(request: Request, call_next: RequestResponseEndpoint) -> Response:
    origin = request.headers.get("origin")
    if origin and origin not in config.ORIGINS:
        return Response("Origin not permitted", status_code=403)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if request.headers.get("x-sentinel-client") != "1":
            return Response("Client header required", status_code=403)
        limit = 16384
        if request.url.path == "/api/agent/frame" and request.method == "POST":
            from .agents.repository import authenticate

            if not await asyncio.to_thread(authenticate, request.headers.get("authorization", "")):
                return Response("Device token invalid or revoked", status_code=401)
            limit = 512 * 1024
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                return Response("Request too large", status_code=413)
            body.extend(chunk)
        request._body = bytes(body)
    result = await call_next(request)
    result.headers["X-Content-Type-Options"] = "nosniff"
    result.headers["X-Frame-Options"] = "DENY"
    result.headers["Referrer-Policy"] = "no-referrer"
    result.headers["Cache-Control"] = "no-store"
    result.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; media-src"
        " 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    return result


async def request_logging(request: Request, call_next: RequestResponseEndpoint) -> Response:
    request_id = uuid.uuid4().hex
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - request boundary; logged without details
        # Exception messages/tracebacks can contain camera URLs or credentials.
        event("request_error", request_id=request_id, error_type=type(exc).__name__)
        return Response(
            "Internal error; reference " + request_id,
            status_code=500,
            headers={"X-Request-ID": request_id, "Cache-Control": "no-store"},
        )
    route = request.scope.get("route")
    path = getattr(route, "path", "unmatched")
    # High-frequency snapshots are logged only on errors; no bodies/query strings/headers.
    if not (
        (path.endswith("/snapshot") or path in ("/api/agent/frame", "/api/agent/heartbeat"))
        and response.status_code == 200
    ):
        event(
            "http_request",
            request_id=request_id,
            method=request.method,
            route=path,
            status=response.status_code,
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
    response.headers["X-Request-ID"] = request_id
    return response
