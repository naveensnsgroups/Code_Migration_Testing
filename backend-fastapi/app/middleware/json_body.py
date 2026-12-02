"""JSON body parsing with a 10kb limit, like express.json({ limit: '10kb' }).

Like body-parser: only requests with a body and an application/json content type are
parsed; anything else sees an empty body. The parsed value is stored in
`scope["state"]["json_body"]` for the route handlers.
"""

from __future__ import annotations

import json
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import HttpError, global_error_response, log_error

BODY_LIMIT_BYTES = 10 * 1024  # '10kb' in body-parser is 10240 bytes
JSON_WHITESPACE = " \t\n\r"


def _reject_constant(name: str) -> None:
    raise ValueError(f"Unexpected token '{name}' in JSON")


def parse_json_body(raw: bytes) -> Any:
    """JSON.parse as body-parser calls it: an empty body is {}, only objects and arrays are accepted."""
    if not raw:
        return {}
    text = raw.decode(
        "utf-8", errors="replace"
    )  # body-parser decodes UTF-8 leniently too
    first = next((char for char in text if char not in JSON_WHITESPACE), None)
    if first is None:
        raise HttpError(400, "Unexpected end of JSON input")
    if first not in "{[":
        raise HttpError(
            400, f"Unexpected token '{first}', \"{text.strip()}\" is not valid JSON"
        )
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc
    except RecursionError as exc:  # a body nested too deeply for the parser
        raise HttpError(400, "JSON nesting is too deep") from exc


class JsonBodyMiddleware:
    def __init__(
        self, app: ASGIApp, *, production: bool, limit: int = BODY_LIMIT_BYTES
    ) -> None:
        self.app = app
        self.production = production
        self.limit = limit

    def _has_json_body(self, headers: dict[bytes, bytes]) -> bool:
        has_body = b"transfer-encoding" in headers or b"content-length" in headers
        media_type = headers.get(b"content-type", b"").decode("latin-1").split(";")[0]
        return has_body and media_type.strip().lower() == "application/json"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        scope.setdefault("state", {})["json_body"] = {}
        headers = {key.lower(): value for key, value in scope["headers"]}
        if not self._has_json_body(headers):
            await self.app(scope, receive, send)
            return

        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.limit:
            await self._too_large(scope, receive, send)
            return

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > self.limit:
                await self._too_large(scope, receive, send)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        raw = b"".join(chunks)

        try:
            scope["state"]["json_body"] = parse_json_body(raw)
        except HttpError as exc:
            await self._fail(scope, receive, send, exc)
            return

        replayed = False

        async def replay_receive() -> Message:
            # The body was read above; hand it to the app once more in case it reads it.
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": raw, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)

    async def _too_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._fail(
            scope, receive, send, HttpError(413, "request entity too large")
        )

    async def _fail(
        self, scope: Scope, receive: Receive, send: Send, error: HttpError
    ) -> None:
        # Only the status is logged: the message may quote the request body (personal data).
        log_error(
            scope["method"],
            scope["path"],
            f"request body rejected with {error.status_code}",
        )
        await global_error_response(error, self.production)(scope, receive, send)
