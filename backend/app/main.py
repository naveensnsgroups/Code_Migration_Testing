"""Application factory.

Run with::

    uvicorn app.main:create_app --factory --port 5000
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import database
from app.config import Settings, get_settings
from app.errors import register_exception_handlers
from app.middleware import (
    BodySizeLimitMiddleware,
    ErrorBoundaryMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.models.employee import COLLECTION_NAME
from app.repositories.employee_repository import EmployeeRepository
from app.routers import employees

logger = logging.getLogger(__name__)

RATE_LIMIT_REQUESTS = 100
RATE_LIMIT_WINDOW_SECONDS = 15 * 60
MAX_BODY_BYTES = 10 * 1024


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""
    settings = settings or get_settings()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client, db = await database.connect(settings)
        try:
            app.state.database = db
            await EmployeeRepository(db[COLLECTION_NAME]).ensure_indexes()
            logger.info("Server running in %s mode", settings.environment)
            yield
        finally:
            await client.close()

    app = FastAPI(
        title="Personal Details API",
        description="HR personal details management API.",
        version="2.0.0",
        lifespan=lifespan,
        # Interactive docs are a development convenience only.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    register_exception_handlers(app)

    # add_middleware() makes the last one added the outermost. Order, outside -> inside:
    # CORS, security headers, rate limit, body-size limit, error boundary. CORS wraps everything,
    # so 413/429/500 responses carry CORS headers; the rate limiter also counts rejected bodies.
    app.add_middleware(ErrorBoundaryMiddleware, is_production=settings.is_production)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=MAX_BODY_BYTES)
    app.add_middleware(
        RateLimitMiddleware, max_requests=RATE_LIMIT_REQUESTS, window_seconds=RATE_LIMIT_WINDOW_SECONDS
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.client_url,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )

    app.include_router(employees.router)

    @app.get("/", tags=["health"], summary="Health check")
    async def health() -> dict[str, object]:
        return {"success": True, "message": "Personal Details API is running."}

    return app
