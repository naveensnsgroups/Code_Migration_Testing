"""CORS limited to the origins in CLIENT_URL, as the `cors` package is configured in server.js."""

from __future__ import annotations

import re

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import ExpressJSONResponse, error_body, log_error

ALLOWED_METHODS = b"GET,POST,PUT,DELETE"
ALLOWED_HEADERS = b"Content-Type"


class CorsMiddleware:
    def __init__(self, app: ASGIApp, allowed_origins: list[str]) -> None:
        self.app = app
        self.allowed_origins = allowed_origins

    def _is_allowed(self, origin: str) -> bool:
        clean_origin = re.sub(r"/$", "", origin)
        return clean_origin in self.allowed_origins or "*" in self.allowed_origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope["headers"]}
        origin = headers.get(b"origin", b"").decode("latin-1")
        if origin and not self._is_allowed(origin):
            # cors() passes the error on: a 403 with no CORS headers.
            log_error(scope["method"], scope["path"], "Not allowed by CORS")
            response = ExpressJSONResponse(
                error_body("CORS: Origin not allowed"), status_code=403
            )
            await response(scope, receive, send)
            return

        cors_headers: list[tuple[bytes, bytes]] = [(b"vary", b"Origin")]
        if origin:
            cors_headers.append(
                (b"access-control-allow-origin", origin.encode("latin-1"))
            )

        if scope["method"] == "OPTIONS":
            # Preflight: answered here, so it never reaches routing or the rate limiter.
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": [
                        *cors_headers,
                        (b"access-control-allow-methods", ALLOWED_METHODS),
                        (b"access-control-allow-headers", ALLOWED_HEADERS),
                        (b"content-length", b"0"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *cors_headers]
            await send(message)

        await self.app(scope, receive, send_with_cors)
