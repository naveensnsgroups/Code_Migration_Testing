"""Error responses in the Express backend's JSON shape: { success: false, message, ... }."""

from __future__ import annotations

import logging
from typing import Any

from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

ROUTE_NOT_FOUND = "Route not found"
PRODUCTION_ERROR_MESSAGE = "Internal Server Error"


class ExpressJSONResponse(JSONResponse):
    """Express sends JSON as application/json; charset=utf-8."""

    media_type = "application/json; charset=utf-8"


class ApiError(Exception):
    """A deliberate error response: sent with its message as written (never masked)."""

    def __init__(self, status_code: int, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.extra = extra


class HttpError(Exception):
    """An error that goes through the global error handler (masked in production)."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def error_body(message: str, **extra: Any) -> dict[str, Any]:
    return {"success": False, "message": message, **extra}


def log_error(method: str, path: str, detail: str) -> None:
    """console.error('[ERROR] METHOD URL —', message) in server.js."""
    logger.error("[ERROR] %s %s — %s", method, path, detail)


def global_error_response(exc: Exception, production: bool) -> ExpressJSONResponse:
    """The Express global error handler: status from the error, message hidden in production."""
    status_code = getattr(exc, "status_code", None) or 500
    message = PRODUCTION_ERROR_MESSAGE if production else str(exc)
    return ExpressJSONResponse(error_body(message), status_code=status_code)


def route_not_found_response() -> ExpressJSONResponse:
    return ExpressJSONResponse(error_body(ROUTE_NOT_FOUND), status_code=404)


def register_error_handlers(app: Any) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> ExpressJSONResponse:
        return ExpressJSONResponse(
            error_body(exc.message, **exc.extra), status_code=exc.status_code
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _: Request, exc: StarletteHTTPException
    ) -> ExpressJSONResponse:
        # Express answers an unmatched path or method with its own 404, never 405.
        if exc.status_code in (404, 405):
            return route_not_found_response()
        return ExpressJSONResponse(
            error_body(str(exc.detail)), status_code=exc.status_code
        )


class UnhandledErrorMiddleware:
    """Last-resort global error handler: logs the error and answers in the Express shape."""

    def __init__(self, app: ASGIApp, production: bool) -> None:
        self.app = app
        self.production = production

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            # PyMongo error messages can name the server host, so only their type is logged.
            detail = type(exc).__name__ if isinstance(exc, PyMongoError) else str(exc)
            log_error(scope["method"], scope["path"], detail)
            if started:
                raise
            response = global_error_response(exc, self.production)
            await response(scope, receive, send)
