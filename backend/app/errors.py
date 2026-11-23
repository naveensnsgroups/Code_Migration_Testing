"""Domain exceptions and the handlers that turn every error into ``{success: false, message}``."""

from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.employee import REQUIRED_MESSAGES


class ApiError(Exception):
    """An expected failure that maps to a specific HTTP status."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class DuplicateFieldError(ApiError):
    """A unique index was violated (e.g. employeeId or email already exists)."""

    def __init__(self, field: str) -> None:
        super().__init__(409, f"{field} already exists")


def _error_response(status_code: int, message: str, **extra: Any) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "message": message, **extra})


def _describe(error: Any) -> list[tuple[str, str]]:
    """Return ``(field, human message)`` pairs for one Pydantic/FastAPI validation error."""
    field = str(error["loc"][-1]) if error["loc"] else "body"
    kind = error["type"]
    if kind == "missing" and field == "body":  # no body at all: report every required field
        return list(REQUIRED_MESSAGES.items())
    if kind == "missing" and field in REQUIRED_MESSAGES:
        return [(field, REQUIRED_MESSAGES[field])]
    if kind == "value_error":
        return [(field, str(error["msg"]).removeprefix("Value error, "))]
    if kind in {"json_invalid", "model_attributes_type", "dict_type"}:
        return [(field, "Request body must be a valid JSON object")]
    return [(field, f"{field}: {error['msg']}")]


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    grouped: dict[str, list[str]] = {}
    for error in cast(RequestValidationError, exc).errors():
        for field, message in _describe(error):
            grouped.setdefault(field, []).append(message)
    messages = [message for group in grouped.values() for message in group]
    return _error_response(400, ", ".join(messages), errors=grouped)


async def _handle_api_error(_: Request, exc: Exception) -> JSONResponse:
    api_error = cast(ApiError, exc)
    return _error_response(api_error.status_code, api_error.message)


async def _handle_http_exception(_: Request, exc: Exception) -> JSONResponse:
    http_error = cast(StarletteHTTPException, exc)
    message = "Route not found" if http_error.status_code == 404 else str(http_error.detail)
    return _error_response(http_error.status_code, message)


def register_exception_handlers(app: FastAPI) -> None:
    """Install the JSON error handlers on ``app``.

    Unexpected exceptions are handled by ``ErrorBoundaryMiddleware`` instead, so that the
    resulting 500 still passes through the CORS and security-header middleware.
    """
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
