"""Middleware, routing and error handling. These need no database: the app is never started,
so its lifespan (the MongoDB connection) does not run. Only requests that reach a handler need it."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio

from app.config import Settings
from app.main import create_app

pytestmark = pytest.mark.asyncio

SECURITY_HEADERS = {
    "content-security-policy": "default-src 'self';base-uri 'self';font-src 'self' https: data:;"
    "form-action 'self';frame-ancestors 'self';img-src 'self' data:;object-src 'none';"
    "script-src 'self';script-src-attr 'none';style-src 'self' https: 'unsafe-inline';"
    "upgrade-insecure-requests",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "origin-agent-cluster": "?1",
    "referrer-policy": "no-referrer",
    "strict-transport-security": "max-age=15552000; includeSubDomains",
    "x-content-type-options": "nosniff",
    "x-dns-prefetch-control": "off",
    "x-download-options": "noopen",
    "x-frame-options": "SAMEORIGIN",
    "x-permitted-cross-domain-policies": "none",
    "x-xss-protection": "0",
}
JSON_HEADERS = {"content-type": "application/json"}


def settings(node_env: str = "development") -> Settings:
    return Settings(
        mongo_uri="mongodb://127.0.0.1:1/unused",  # never connected: the lifespan is not run
        client_url="http://localhost:5173, http://localhost:4173/",
        port=5000,
        node_env=node_env,
    )


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(
        app=create_app(settings()), raise_app_exceptions=False
    )
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest_asyncio.fixture
async def production_client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(
        app=create_app(settings("production")), raise_app_exceptions=False
    )
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


# --- health check, routing and 404 -----------------------------------------------------


async def test_health_check(client: httpx.AsyncClient):
    response = await client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Personal Details API is running.",
    }
    assert response.headers["content-type"] == "application/json; charset=utf-8"


async def test_security_headers_are_sent(client: httpx.AsyncClient):
    response = await client.get("/")
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/nope"),
        ("POST", "/"),
        ("GET", "/api"),
        ("PATCH", "/api/employees/abc"),
        ("PUT", "/api/employees"),
    ],
)
async def test_unmatched_routes_answer_express_404(
    client: httpx.AsyncClient, method: str, path: str
):
    response = await client.request(method, path)
    assert response.status_code == 404
    assert response.json() == {"success": False, "message": "Route not found"}


# --- CORS ------------------------------------------------------------------------------


async def test_allowed_origin_is_reflected(client: httpx.AsyncClient):
    response = await client.get("/", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["vary"] == "Origin"


async def test_second_origin_with_trailing_slash_is_allowed(client: httpx.AsyncClient):
    response = await client.get("/", headers={"Origin": "http://localhost:4173/"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:4173/"


async def test_request_without_origin_has_no_allow_origin_header(
    client: httpx.AsyncClient,
):
    response = await client.get("/")
    assert "access-control-allow-origin" not in response.headers
    assert response.headers["vary"] == "Origin"


async def test_disallowed_origin_is_refused_with_403(client: httpx.AsyncClient):
    response = await client.get("/", headers={"Origin": "http://evil.example"})
    assert response.status_code == 403
    assert response.json() == {"success": False, "message": "CORS: Origin not allowed"}
    assert "access-control-allow-origin" not in response.headers
    assert "vary" not in response.headers


async def test_preflight_is_answered_with_204(client: httpx.AsyncClient):
    response = await client.options(
        "/api/employees/",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
        },
    )
    assert response.status_code == 204
    assert response.headers["access-control-allow-methods"] == "GET,POST,PUT,DELETE"
    assert response.headers["access-control-allow-headers"] == "Content-Type"
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


async def test_preflight_from_unknown_origin_is_403(client: httpx.AsyncClient):
    response = await client.options("/", headers={"Origin": "http://evil.example"})
    assert response.status_code == 403


# --- rate limit ------------------------------------------------------------------------


async def test_api_is_limited_to_100_requests_per_window(client: httpx.AsyncClient):
    for _ in range(100):
        response = await client.get("/api/unknown")
        assert response.status_code == 404
    assert response.headers["ratelimit-remaining"] == "0"
    limited = await client.get("/api/unknown")
    assert limited.status_code == 429
    assert limited.json() == {
        "success": False,
        "message": "Too many requests, please try again later.",
    }
    assert limited.headers["ratelimit-limit"] == "100"
    assert limited.headers["ratelimit-policy"] == "100;w=900"


async def test_limit_does_not_apply_outside_api(client: httpx.AsyncClient):
    for _ in range(100):
        await client.get("/api/unknown")
    assert (await client.get("/")).status_code == 200
    assert (await client.get("/apix")).status_code == 404  # /apix is not under /api


async def test_refused_origin_is_not_counted(client: httpx.AsyncClient):
    for _ in range(101):
        await client.get("/api/unknown", headers={"Origin": "http://evil.example"})
    assert (await client.get("/api/unknown")).status_code == 404


# --- JSON body: parsing and the 10kb limit ----------------------------------------------


def _body_of_length(total: int) -> bytes:
    prefix, suffix = b'{"fullName":"', b'"}'
    return prefix + b"a" * (total - len(prefix) - len(suffix)) + suffix


async def test_body_of_exactly_10kb_is_accepted(client: httpx.AsyncClient):
    response = await client.post(
        "/api/employees/", content=_body_of_length(10240), headers=JSON_HEADERS
    )
    assert (
        response.status_code == 400
    )  # validation runs: the body was read, not refused for size


async def test_body_over_10kb_is_413(client: httpx.AsyncClient):
    response = await client.post(
        "/api/employees/", content=_body_of_length(10241), headers=JSON_HEADERS
    )
    assert response.status_code == 413
    assert response.json() == {"success": False, "message": "request entity too large"}


async def test_oversized_json_body_is_refused_even_on_get(client: httpx.AsyncClient):
    response = await client.request(
        "GET", "/", content=_body_of_length(11000), headers=JSON_HEADERS
    )
    assert response.status_code == 413


async def test_invalid_json_is_400(client: httpx.AsyncClient):
    response = await client.post(
        "/api/employees/", content=b"{bad", headers=JSON_HEADERS
    )
    assert response.status_code == 400
    assert response.json()["success"] is False


async def test_deeply_nested_json_is_400_in_the_error_shape(client: httpx.AsyncClient):
    deep = b"[" * 5000 + b"]" * 5000  # within 10kb, but deeper than the parser allows
    response = await client.post("/api/employees/", content=deep, headers=JSON_HEADERS)
    assert response.status_code == 400
    assert response.json()["success"] is False


async def test_json_scalar_body_is_400(client: httpx.AsyncClient):
    response = await client.post(
        "/api/employees/", content=b'"abc"', headers=JSON_HEADERS
    )
    assert response.status_code == 400


async def test_array_body_gets_zod_root_error(client: httpx.AsyncClient):
    response = await client.post("/api/employees/", json=[1], headers=JSON_HEADERS)
    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "message": "Expected object, received array",
        "errors": {"_errors": ["Expected object, received array"]},
    }


async def test_body_without_json_content_type_is_ignored(client: httpx.AsyncClient):
    response = await client.post(
        "/api/employees/",
        content=b'{"fullName":"x"}',
        headers={"content-type": "text/plain"},
    )
    assert response.status_code == 400
    assert response.json()["message"].startswith("Full name is required")


async def test_empty_post_body_is_treated_as_empty_object(client: httpx.AsyncClient):
    response = await client.post("/api/employees/")
    assert response.status_code == 400
    assert response.json()["message"] == (
        "Full name is required, Employee ID is required, Email is required, Phone number is required"
    )


# --- global error handler: production masks the message ---------------------------------


async def test_production_hides_error_messages(production_client: httpx.AsyncClient):
    response = await production_client.post(
        "/api/employees/", content=b"{bad", headers=JSON_HEADERS
    )
    assert response.status_code == 400
    assert response.json() == {"success": False, "message": "Internal Server Error"}


async def test_production_hides_413_message(production_client: httpx.AsyncClient):
    response = await production_client.post(
        "/api/employees/", content=_body_of_length(11000), headers=JSON_HEADERS
    )
    assert response.status_code == 413
    assert response.json() == {"success": False, "message": "Internal Server Error"}


async def test_production_still_shows_validation_messages(
    production_client: httpx.AsyncClient,
):
    response = await production_client.post("/api/employees/", json={})
    assert response.status_code == 400
    assert response.json()["message"].startswith("Full name is required")
