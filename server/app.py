"""ASGI composition root. Public launch path remains server.app:app."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from . import __version__, security, settings
from .api import (
    agents,
    auth,
    cameras,
    library,
    maintenance,
    network,
    preferences,
    stream,
    web,
)
from .logging_setup import configure_logging, event
from .middleware import boundary, request_logging, validation_error
from .runtime import engine
from .store import initialize


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    initialize()
    settings.load()
    configure_logging()
    security.cipher()
    event("server_start")
    await asyncio.to_thread(engine.start)
    try:
        yield
    finally:
        await asyncio.to_thread(engine.stop)
        event("server_stop")


app = FastAPI(
    title="Sentinel CCTV",
    version=__version__,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
# Starlette types handlers as taking Exception; this one only receives RequestValidationError.
app.add_exception_handler(RequestValidationError, validation_error)  # type: ignore[arg-type]
app.middleware("http")(boundary)
app.middleware("http")(request_logging)
for module in (web, auth, cameras, stream, library, network, preferences, maintenance, agents):
    app.include_router(module.router)
