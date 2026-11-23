from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pymongo.errors import DuplicateKeyError

from app import main
from app.config import Settings
from app.dependencies import get_employee_repository
from app.main import create_app
from app.repositories.employee_repository import EmployeeRepository, _duplicate_field
from tests.conftest import VALID_EMPLOYEE, make_settings


def test_client_url_is_split_and_trailing_slashes_stripped() -> None:
    settings = make_settings(client_url="http://a.com/, https://b.com ,")
    assert settings.client_url == ["http://a.com", "https://b.com"]


def test_mongo_uri_is_not_exposed_in_repr() -> None:
    settings = make_settings(mongo_uri="mongodb://user:secret@host/db")
    assert "secret" not in repr(settings)


def test_missing_mongo_uri_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MONGO_URI", raising=False)
    with pytest.raises(ValueError, match="mongo_uri"):
        Settings(_env_file=None)


async def test_security_headers_are_set(client: httpx.AsyncClient) -> None:
    response = await client.get("/")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" in response.headers


async def test_cors_allows_configured_origin_only(client: httpx.AsyncClient) -> None:
    allowed = await client.get("/", headers={"Origin": "http://localhost:5173"})
    denied = await client.get("/", headers={"Origin": "http://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers


async def test_cors_preflight(client: httpx.AsyncClient) -> None:
    response = await client.options(
        "/api/employees",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]


async def test_oversized_body_is_rejected_with_413(client: httpx.AsyncClient) -> None:
    payload = {**VALID_EMPLOYEE, "address": "x" * 11_000}
    response = await client.post("/api/employees", json=payload)
    assert response.status_code == 413
    assert response.json() == {"success": False, "message": "Request body too large"}


async def test_streamed_oversized_body_is_rejected_with_413(client: httpx.AsyncClient) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(12):
            yield b" " * 1024

    response = await client.post(
        "/api/employees", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413


async def test_rate_limit_returns_429_after_limit(
    repository: EmployeeRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "RATE_LIMIT_REQUESTS", 3)
    app: FastAPI = create_app(make_settings())
    app.dependency_overrides[get_employee_repository] = lambda: repository

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        statuses = [(await client.get("/api/employees")).status_code for _ in range(4)]
        limited = await client.get("/api/employees")
        health = await client.get("/")  # only /api is limited

    assert statuses == [200, 200, 200, 429]
    assert limited.json() == {"success": False, "message": "Too many requests, please try again later."}
    assert int(limited.headers["retry-after"]) >= 1
    assert health.status_code == 200


async def test_unexpected_error_is_hidden_in_production(repository: EmployeeRepository) -> None:
    class Broken:
        async def list(self, **_: int) -> None:
            raise RuntimeError("secret internals")

    app = create_app(make_settings(environment="production"))
    app.dependency_overrides[get_employee_repository] = lambda: Broken()

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.get("/api/employees")

    assert response.status_code == 500
    assert response.json() == {"success": False, "message": "Internal Server Error"}


def test_docs_are_disabled_in_production() -> None:
    assert create_app(make_settings(environment="production")).docs_url is None
    assert create_app(make_settings()).docs_url == "/docs"


async def test_unexpected_error_still_carries_cors_and_security_headers(
    repository: EmployeeRepository,
) -> None:
    class Broken:
        async def list(self, **_: int) -> None:
            raise RuntimeError("boom")

    app = create_app(make_settings())
    app.dependency_overrides[get_employee_repository] = lambda: Broken()

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        response = await client.get("/api/employees", headers={"Origin": "http://localhost:5173"})

    assert response.status_code == 500
    assert response.json() == {"success": False, "message": "boom"}  # details shown outside production
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_rejected_bodies_count_towards_rate_limit(
    repository: EmployeeRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "RATE_LIMIT_REQUESTS", 2)
    app = create_app(make_settings())
    app.dependency_overrides[get_employee_repository] = lambda: repository
    big = {**VALID_EMPLOYEE, "address": "x" * 11_000}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        first = await client.post("/api/employees", json=big)
        second = await client.post("/api/employees", json=big)
        third = await client.post("/api/employees", json=big)

    assert (first.status_code, second.status_code, third.status_code) == (413, 413, 429)
    assert first.headers["ratelimit-remaining"] == "1"


async def test_rate_limit_window_resets_and_sweeps(
    repository: EmployeeRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = {"now": 1000.0}
    # Patch only the middleware's clock; patching time.monotonic globally would freeze the event loop.
    monkeypatch.setattr("app.middleware.time", SimpleNamespace(monotonic=lambda: clock["now"]))
    monkeypatch.setattr(main, "RATE_LIMIT_REQUESTS", 1)
    app = create_app(make_settings())
    app.dependency_overrides[get_employee_repository] = lambda: repository

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        assert (await client.get("/api/employees")).status_code == 200
        assert (await client.get("/api/employees")).status_code == 429
        clock["now"] += main.RATE_LIMIT_WINDOW_SECONDS + 1
        assert (await client.get("/api/employees")).status_code == 200


@pytest.mark.parametrize(
    ("details", "message", "expected"),
    [
        ({"keyPattern": {"email": 1}, "keyValue": {"email": "a"}}, "", "email"),
        ({"keyValue": {"employeeId": "EMP1"}}, "", "employeeId"),
        (
            {"errmsg": "E11000 duplicate key error collection: db.HR index: employeeId_1 dup key: { x: 1 }"},
            "E11000 duplicate key error collection: db.HR index: employeeId_1 dup key: { x: 1 }",
            "employeeId",
        ),
        (None, "something unexpected", "value"),
    ],
)
def test_duplicate_field_extraction(details: dict[str, Any] | None, message: str, expected: str) -> None:
    assert _duplicate_field(DuplicateKeyError(message, 11000, details)) == expected
