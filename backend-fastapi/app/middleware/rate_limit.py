"""Rate limit for /api: 100 requests per 15 minutes per client IP (express-rate-limit v7 defaults)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from starlette.types import ASGIApp, Receive, Scope, Send

from app.errors import ExpressJSONResponse, error_body

RATE_LIMIT_MESSAGE = "Too many requests, please try again later."


@dataclass
class _Window:
    hits: int
    reset_at: float


class RateLimitMiddleware:
    """Fixed-window counter kept in this process's memory (like express-rate-limit's MemoryStore)."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        path_prefix: str = "/api",
        window_seconds: int = 15 * 60,
        max_requests: int = 100,
    ) -> None:
        self.app = app
        self.path_prefix = path_prefix
        self.window_seconds = window_seconds
        self.max_requests = max_requests
        self._windows: dict[str, _Window] = {}
        self._next_prune = 0.0

    def _applies(self, path: str) -> bool:
        # app.use('/api') matches /api and /api/... but not /apix.
        return path == self.path_prefix or path.startswith(self.path_prefix + "/")

    def _hit(self, key: str) -> _Window:
        now = time.monotonic()
        if (
            len(self._windows) > 10_000 and now >= self._next_prune
        ):  # forget ended windows, once per window
            self._windows = {k: w for k, w in self._windows.items() if w.reset_at > now}
            self._next_prune = now + self.window_seconds
        window = self._windows.get(key)
        if window is None or now >= window.reset_at:
            window = _Window(hits=0, reset_at=now + self.window_seconds)
            self._windows[key] = window
        window.hits += 1
        return window

    def _headers(self, window: _Window) -> dict[str, str]:
        remaining = max(0, self.max_requests - window.hits)
        reset = math.ceil(window.reset_at - time.monotonic())
        return {
            "RateLimit-Policy": f"{self.max_requests};w={self.window_seconds}",
            "RateLimit-Limit": str(self.max_requests),
            "RateLimit-Remaining": str(remaining),
            "RateLimit-Reset": str(reset),
        }

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._applies(scope["path"]):
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        key = client[0] if client else "unknown"
        window = self._hit(key)
        headers = self._headers(window)
        if window.hits > self.max_requests:
            response = ExpressJSONResponse(
                error_body(RATE_LIMIT_MESSAGE), status_code=429, headers=headers
            )
            await response(scope, receive, send)
            return

        async def send_with_headers(message: dict) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [
                    *message.get("headers", []),
                    *(
                        (name.lower().encode(), value.encode())
                        for name, value in headers.items()
                    ),
                ]
            await send(message)

        await self.app(scope, receive, send_with_headers)
