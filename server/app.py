"""ASGI composition root. Public launch path remains server.app:app."""

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from . import settings, security
from .runtime import engine, attempts
from .store import initialize
from .logging_setup import configure_logging, event
from .middleware import boundary, request_logging, validation_error
from .api import auth, cameras, library, network, preferences, maintenance, web, agents


@asynccontextmanager
async def lifespan(app):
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
    version="0.2.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.add_exception_handler(RequestValidationError, validation_error)
app.middleware("http")(boundary)
app.middleware("http")(request_logging)
for module in (web, auth, cameras, library, network, preferences, maintenance, agents):
    app.include_router(module.router)
