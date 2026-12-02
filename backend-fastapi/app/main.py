"""FastAPI application factory: the same stack and routes as backend/server.js."""

from __future__ import annotations

import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.database import create_client, ensure_indexes, get_database
from app.errors import UnhandledErrorMiddleware, register_error_handlers
from app.middleware.cors import CorsMiddleware
from app.middleware.json_body import JsonBodyMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.security import SecurityHeadersMiddleware
from app.routers import employees, health

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    client = None
    try:
        client = create_client(settings.mongo_uri or "")
        await client.admin.command("ping")
    except Exception as exc:
        # Only the error type is logged: error messages can contain the connection host.
        logger.error("MongoDB Connection Error: %s", type(exc).__name__)
        if client is not None:
            await client.close()
        raise SystemExit(
            1
        ) from None  # no chained traceback: it would print the server host
    logger.info("MongoDB connected")
    db = get_database(client)
    await ensure_indexes(db)
    app.state.db = db
    try:
        yield
    finally:
        await client.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    if settings.mongo_uri is None:
        logger.error("MONGO_URI is not defined in environment variables.")
        sys.exit(1)

    # The Express app has no interactive docs, and its unmatched paths answer 404, so the
    # FastAPI docs are off and redirects are off (no 307 for a missing trailing slash).
    app = FastAPI(
        title="Personal Details API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
        lifespan=lifespan,
    )
    app.state.settings = settings

    # Starlette runs the last middleware added first (outermost), so this list is innermost-first.
    production = settings.is_production
    app.add_middleware(UnhandledErrorMiddleware, production=production)
    app.add_middleware(JsonBodyMiddleware, production=production)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(CorsMiddleware, allowed_origins=settings.allowed_origins)
    app.add_middleware(SecurityHeadersMiddleware)

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(employees.router)
    return app
