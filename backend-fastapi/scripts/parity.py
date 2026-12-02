"""Parity check: send the same requests to the Express backend and to the FastAPI backend.

For each scenario the script runs the requests against one server, then resets the test
collection and runs them against the other server. It compares, step by step, the status
code, the JSON body (ids and timestamps normalised) and the security, CORS and rate-limit
headers. Steps listed as status-only differ on purpose (see README).

Both servers use the cluster in MONGO_URI with the database name replaced by
`hr_fastapi_test`. The real database is never read, written or dropped.

Usage (from backend-fastapi/, using the virtualenv):
    .venv/bin/python scripts/parity.py [--express-modules PATH_TO_NODE_MODULES]

Run `npm ci` in ../backend first, or pass --express-modules pointing at an installed
node_modules folder. Server output is discarded so that no connection detail is printed.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from pymongo import MongoClient
from pymongo.errors import PyMongoError

BACKEND_FASTAPI = Path(__file__).resolve().parents[1]
EXPRESS_BACKEND = BACKEND_FASTAPI.parent / "backend"
sys.path.insert(0, str(BACKEND_FASTAPI))

from app.config import with_database_name  # noqa: E402

TEST_DATABASE = "hr_fastapi_test"
CLIENT_URL = "http://localhost:5173, http://localhost:4173/"
ORIGIN = "http://localhost:5173"
TIMESTAMP_KEYS = {"createdAt", "updatedAt"}
COMPARED_HEADERS = [
    "content-type",
    "vary",
    "access-control-allow-origin",
    "access-control-allow-methods",
    "access-control-allow-headers",
    "ratelimit-policy",
    "ratelimit-limit",
    "ratelimit-remaining",
    "ratelimit-reset",
    "content-security-policy",
    "cross-origin-opener-policy",
    "cross-origin-resource-policy",
    "origin-agent-cluster",
    "referrer-policy",
    "strict-transport-security",
    "x-content-type-options",
    "x-dns-prefetch-control",
    "x-download-options",
    "x-frame-options",
    "x-permitted-cross-domain-policies",
    "x-xss-protection",
    "server",
    "x-powered-by",
]


@dataclass
class Step:
    name: str
    method: str
    path: str
    json: Any = None
    content: bytes | None = None
    headers: dict[str, str] = field(default_factory=dict)
    capture: str | None = None  # remember data._id under this label for later steps
    status_only: str | None = None  # the bodies differ on purpose; the reason is given


def big_body(total: int) -> bytes:
    prefix, suffix = b'{"fullName":"', b'"}'
    return prefix + b"a" * (total - len(prefix) - len(suffix)) + suffix


JSON_HEADERS = {"Content-Type": "application/json"}
V8_MESSAGE = (
    "JSON parse error text comes from the JavaScript and Python parsers and differs"
)
SKIP_MESSAGE = "MongoDB server error text for a negative skip differs by driver"

MAIN_SCENARIO: list[Step] = [
    # Health check, routing and CORS
    Step("health", "GET", "/"),
    Step("unknown path", "GET", "/nope"),
    Step("POST to health", "POST", "/"),
    Step("PATCH to item (405 becomes 404)", "PATCH", "/api/employees/abc"),
    Step("api root without slash", "GET", "/api"),
    Step(
        "preflight allowed",
        "OPTIONS",
        "/api/employees/",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "PUT"},
    ),
    Step(
        "preflight refused origin",
        "OPTIONS",
        "/",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "PUT",
        },
    ),
    Step(
        "GET refused origin",
        "GET",
        "/api/employees/",
        headers={"Origin": "http://evil.example"},
    ),
    Step(
        "GET allowed origin with slash",
        "GET",
        "/",
        headers={"Origin": "http://localhost:4173/"},
    ),
    Step("GET list, empty", "GET", "/api/employees/"),
    # Create validation
    Step("create empty body", "POST", "/api/employees/", json={}),
    Step("create array body", "POST", "/api/employees/", json=[1]),
    Step(
        "create invalid json",
        "POST",
        "/api/employees/",
        content=b"{bad",
        headers=JSON_HEADERS,
        status_only=V8_MESSAGE,
    ),
    Step(
        "create scalar json",
        "POST",
        "/api/employees/",
        content=b'"abc"',
        headers=JSON_HEADERS,
        status_only=V8_MESSAGE,
    ),
    Step(
        "create text/plain body ignored",
        "POST",
        "/api/employees/",
        content=b'{"fullName":"x"}',
        headers={"Content-Type": "text/plain"},
    ),
    Step(
        "create wrong types",
        "POST",
        "/api/employees/",
        json={
            "fullName": 1,
            "employeeId": None,
            "email": True,
            "phone": ["x"],
            "dateOfBirth": 12,
            "gender": 5,
            "address": {"a": 1},
            "department": "Foo",
        },
    ),
    Step(
        "create empty email and phone",
        "POST",
        "/api/employees/",
        json={"fullName": "A", "employeeId": "EMP1", "email": "", "phone": ""},
    ),
    Step(
        "create bad email domain",
        "POST",
        "/api/employees/",
        json={
            "fullName": "A",
            "employeeId": "EMP1",
            "email": "a@x.com",
            "phone": "1234567890",
        },
    ),
    Step(
        "create valid",
        "POST",
        "/api/employees/",
        capture="emp1",
        json={
            "fullName": "  Asha Kumar ",
            "employeeId": "EMP001",
            "email": " Asha.Kumar@SNSGROUPS.com ",
            "phone": "9876543210",
            "dateOfBirth": "1990-05-15",
            "gender": "Female",
            "address": " 12 Park Street ",
            "department": "IT",
            "position": "Developer",
            "joinDate": "2020-01-01",
        },
    ),
    Step(
        "create duplicate employeeId",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Asha Two",
            "employeeId": "EMP001",
            "email": "two@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "create duplicate email",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Asha Three",
            "employeeId": "EMP003",
            "email": "asha.kumar@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "create empty gender",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Gen",
            "employeeId": "EMP010",
            "email": "g@snsgroups.com",
            "phone": "9876543210",
            "gender": "",
        },
    ),
    Step(
        "create empty department",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Dep",
            "employeeId": "EMP011",
            "email": "d@snsgroups.com",
            "phone": "9876543210",
            "department": "",
        },
    ),
    Step(
        "create empty date stores null",
        "POST",
        "/api/employees/",
        capture="dob_empty",
        json={
            "fullName": "Dob Empty",
            "employeeId": "EMP012",
            "email": "e@snsgroups.com",
            "phone": "9876543210",
            "dateOfBirth": "",
            "joinDate": "",
        },
    ),
    Step(
        "create bad date cast",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Dob Bad",
            "employeeId": "EMP013",
            "email": "b@snsgroups.com",
            "phone": "9876543210",
            "dateOfBirth": "abc",
        },
    ),
    Step(
        "create day overflow date",
        "POST",
        "/api/employees/",
        capture="feb",
        json={
            "fullName": "Feb Person",
            "employeeId": "EMP014",
            "email": "f@snsgroups.com",
            "phone": "9876543210",
            "dateOfBirth": "1990-02-30",
        },
    ),
    Step(
        "create datetime with time",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Time Person",
            "employeeId": "EMP015",
            "email": "t@snsgroups.com",
            "phone": "9876543210",
            "dateOfBirth": "1990-05-15T10:20:30Z",
        },
    ),
    Step(
        "create bad joinDate",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Join Bad",
            "employeeId": "EMP016",
            "email": "j@snsgroups.com",
            "phone": "9876543210",
            "joinDate": "nope",
        },
    ),
    Step(
        "create long fullName",
        "POST",
        "/api/employees/",
        json={
            "fullName": "a" * 101,
            "employeeId": "EMP017",
            "email": "l@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "create long email",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Long Mail",
            "employeeId": "EMP018",
            "email": "a" * 140 + "@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "create long employeeId",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Long Id",
            "employeeId": "EMP" + "1" * 18,
            "email": "li@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "create combined messages",
        "POST",
        "/api/employees/",
        json={
            "fullName": "a" * 101,
            "employeeId": "EMP" + "1" * 18,
            "email": "a" * 140 + "@snsgroups.com",
            "phone": "9876543210",
            "joinDate": "nope",
            "gender": "",
        },
    ),
    Step(
        "create bad address and position",
        "POST",
        "/api/employees/",
        json={
            "fullName": "Long Addr",
            "employeeId": "EMP019",
            "email": "la@snsgroups.com",
            "phone": "9876543210",
            "address": "x" * 501,
            "position": "p" * 101,
        },
    ),
    Step(
        "create ignores unknown and reserved fields",
        "POST",
        "/api/employees/",
        capture="extra",
        json={
            "fullName": "Extra Fields",
            "employeeId": "EMP020",
            "email": "x@snsgroups.com",
            "phone": "9876543210\n",
            "_id": "x",
            "role": "admin",
            "$where": "1",
        },
    ),
    Step(
        "create at exactly 10240 bytes",
        "POST",
        "/api/employees/",
        content=big_body(10240),
        headers=JSON_HEADERS,
    ),
    Step(
        "create at 10241 bytes",
        "POST",
        "/api/employees/",
        content=big_body(10241),
        headers=JSON_HEADERS,
    ),
    Step(
        "GET with json body over 10kb",
        "GET",
        "/",
        content=big_body(11000),
        headers=JSON_HEADERS,
    ),
    # Reads
    Step("list default", "GET", "/api/employees/"),
    Step("list page 2 limit 2", "GET", "/api/employees/?page=2&limit=2"),
    Step("list limit capped", "GET", "/api/employees/?limit=500"),
    Step("list bad numbers", "GET", "/api/employees/?page=abc&limit=xyz"),
    Step("list repeated page", "GET", "/api/employees/?page=2&page=3&limit=1"),
    Step("list nested page sanitized", "GET", "/api/employees/?page[$gt]=2&limit=1"),
    Step("list limit zero", "GET", "/api/employees/?limit=0"),
    Step("list negative limit", "GET", "/api/employees/?limit=-5"),
    Step(
        "list negative skip",
        "GET",
        "/api/employees/?page=2&limit=-5",
        status_only=SKIP_MESSAGE,
    ),
    Step("list without trailing slash", "GET", "/api/employees"),
    Step("get by id", "GET", "/api/employees/{emp1}"),
    Step("get by id with trailing slash", "GET", "/api/employees/{emp1}/"),
    Step("get invalid id", "GET", "/api/employees/abc"),
    Step("get 12 character id", "GET", "/api/employees/abcdefghijkl"),
    Step("get unknown id", "GET", "/api/employees/aaaaaaaaaaaaaaaaaaaaaaaa"),
    # Update
    Step(
        "update valid",
        "PUT",
        "/api/employees/{emp1}",
        json={
            "fullName": "Asha Rao",
            "employeeId": "EMP001",
            "email": "asha.rao@snsgroups.com",
            "phone": "9876543210",
            "address": None,
            "department": "HR",
            "position": "",
        },
    ),
    Step(
        "update empty gender",
        "PUT",
        "/api/employees/{emp1}",
        json={
            "fullName": "Asha Rao",
            "employeeId": "EMP001",
            "email": "asha.rao@snsgroups.com",
            "phone": "9876543210",
            "gender": "",
        },
    ),
    Step("update validation before id check", "PUT", "/api/employees/abc", json={}),
    Step(
        "update invalid id",
        "PUT",
        "/api/employees/abc",
        json={
            "fullName": "A B",
            "employeeId": "EMP001",
            "email": "a@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "update unknown id",
        "PUT",
        "/api/employees/aaaaaaaaaaaaaaaaaaaaaaaa",
        json={
            "fullName": "A B",
            "employeeId": "EMP001",
            "email": "a@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "update bad date cast is 500",
        "PUT",
        "/api/employees/{emp1}",
        json={
            "fullName": "Asha Rao",
            "employeeId": "EMP001",
            "email": "asha.rao@snsgroups.com",
            "phone": "9876543210",
            "dateOfBirth": "abc",
        },
    ),
    Step(
        "update duplicate email",
        "PUT",
        "/api/employees/{extra}",
        json={
            "fullName": "Extra Fields",
            "employeeId": "EMP020",
            "email": "asha.rao@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "update with trailing slash",
        "PUT",
        "/api/employees/{emp1}/",
        json={
            "fullName": "Asha Rao",
            "employeeId": "EMP001",
            "email": "asha.rao@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    Step(
        "update long email",
        "PUT",
        "/api/employees/{emp1}",
        json={
            "fullName": "Ab",
            "employeeId": "EMP001",
            "email": "a" * 140 + "@snsgroups.com",
            "phone": "9876543210",
        },
    ),
    # Delete
    Step("delete", "DELETE", "/api/employees/{emp1}"),
    Step("get after delete", "GET", "/api/employees/{emp1}"),
    Step("delete again", "DELETE", "/api/employees/{emp1}"),
    Step("delete invalid id", "DELETE", "/api/employees/xyz"),
    Step("delete invalid id with slash", "DELETE", "/api/employees/xyz/"),
    Step("list after changes", "GET", "/api/employees/"),
]

RATE_LIMIT_SCENARIO: list[Step] = [
    *(Step(f"request {i}", "GET", "/api/employees/") for i in range(1, 102)),
    Step("health after limit", "GET", "/"),
    Step("api after limit", "GET", "/api/employees/"),
]


class Server:
    """A server process whose output is discarded (it prints the connection host)."""

    def __init__(
        self, name: str, command: list[str], cwd: Path, env: dict[str, str], port: int
    ) -> None:
        self.name, self.port = name, port
        self.process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def wait_ready(self, timeout: float = 40.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(
                    f"{self.name} exited with code {self.process.returncode}"
                )
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=1):
                    return
            except OSError:
                time.sleep(0.3)
        raise RuntimeError(f"{self.name} did not start on port {self.port}")

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()


def reset_collection(test_uri: str) -> None:
    with MongoClient(test_uri) as client:
        db = client.get_default_database()
        if db.name != TEST_DATABASE:  # never touch any other database
            raise RuntimeError(
                "refusing to reset a database other than hr_fastapi_test"
            )
        db["HR"].delete_many({})


def normalise_body(value: Any, id_tokens: dict[str, str]) -> Any:
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in TIMESTAMP_KEYS:
                out[key] = "<timestamp>"
            elif key == "_id" and isinstance(item, str):
                out[key] = id_tokens.setdefault(item, f"<id{len(id_tokens) + 1}>")
            else:
                out[key] = normalise_body(item, id_tokens)
        return out
    if isinstance(value, list):
        return [normalise_body(item, id_tokens) for item in value]
    return value


def _parse_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def run_steps(base_url: str, steps: list[Step]) -> list[dict[str, Any]]:
    ids: dict[str, str] = {}
    id_tokens: dict[str, str] = {}
    results: list[dict[str, Any]] = []
    with httpx.Client(base_url=base_url, timeout=30) as client:
        for step in steps:
            path = step.path.format_map(_IdLookup(ids))
            response = client.request(
                step.method,
                path,
                json=step.json,
                content=step.content,
                headers=step.headers or None,
            )
            payload = _parse_json(response)
            body: Any = (
                normalise_body(payload, id_tokens)
                if payload is not None
                else response.text
            )
            if (
                step.capture
                and isinstance(payload, dict)
                and isinstance(payload.get("data"), dict)
            ):
                if "_id" in payload["data"]:
                    ids[step.capture] = payload["data"]["_id"]
            headers = {name: response.headers.get(name) for name in COMPARED_HEADERS}
            if headers.get("ratelimit-reset") is not None:
                headers["ratelimit-reset"] = "<seconds>"  # counts down with the clock
            results.append(
                {
                    "name": step.name,
                    "status": response.status_code,
                    "body": body,
                    "headers": headers,
                    "status_only": step.status_only,
                }
            )
    return results


class _IdLookup(dict):
    """Lets paths refer to ids captured earlier, e.g. /api/employees/{emp1}."""

    def __init__(self, ids: dict[str, str]) -> None:
        super().__init__()
        self._ids = ids

    def __missing__(self, key: str) -> str:
        return self._ids.get(key, "aaaaaaaaaaaaaaaaaaaaaaaa")


def compare(express: list[dict[str, Any]], fastapi: list[dict[str, Any]]) -> list[str]:
    problems: list[str] = []
    for ref, got in zip(express, fastapi, strict=True):
        name = ref["name"]
        if ref["status"] != got["status"]:
            problems.append(
                f"{name}: status express={ref['status']} fastapi={got['status']}"
            )
            continue
        if ref["status_only"]:
            continue
        if ref["body"] != got["body"]:
            problems.append(
                f"{name}: body differs\n    express={json.dumps(ref['body'])[:400]}\n"
                f"    fastapi={json.dumps(got['body'])[:400]}"
            )
        if ref["headers"] != got["headers"]:
            diff = {
                k: (ref["headers"][k], got["headers"][k])
                for k in ref["headers"]
                if ref["headers"][k] != got["headers"][k]
            }
            problems.append(f"{name}: headers differ {diff}")
    return problems


def start_pair(
    node_env: str, express_modules: str | None, port_base: int, uri: str
) -> tuple[Server, Server]:
    common = {
        **os.environ,
        "MONGO_URI": uri,
        "NODE_ENV": node_env,
        "CLIENT_URL": CLIENT_URL,
    }
    express_env = dict(common, PORT=str(port_base))
    if express_modules:
        express_env["NODE_PATH"] = express_modules
    fastapi_env = dict(common, PORT=str(port_base + 1))
    servers: list[Server] = []
    try:
        servers.append(
            Server(
                "express",
                ["node", "server.js"],
                EXPRESS_BACKEND,
                express_env,
                port_base,
            )
        )
        servers.append(
            Server(
                "fastapi",
                [sys.executable, "-m", "app"],
                BACKEND_FASTAPI,
                fastapi_env,
                port_base + 1,
            )
        )
        for server in servers:
            server.wait_ready()
    except Exception:
        for server in servers:
            server.stop()  # never leave a half-started pair running
        raise
    return servers[0], servers[1]


def free_port_base() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1] % 20000 + 20000


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--express-modules", help="node_modules folder for the Express backend"
    )
    args = parser.parse_args()

    raw_uri = os.environ.get("MONGO_URI")
    if not raw_uri:
        print("MONGO_URI is not set: parity check skipped.")
        return 2
    uri = with_database_name(raw_uri, TEST_DATABASE)  # only the database name changes
    scenarios: list[tuple[str, list[Step]]] = [
        ("main", MAIN_SCENARIO),
        ("rate limit", RATE_LIMIT_SCENARIO),
    ]
    failures = 0
    for node_env in ("development", "production"):
        for scenario_name, steps in scenarios:
            outcome: dict[str, list[dict[str, Any]]] = {}
            for target in ("express", "fastapi"):
                port_base = free_port_base()
                express, fastapi = start_pair(
                    node_env, args.express_modules, port_base, uri
                )
                try:
                    reset_collection(uri)
                    base = f"http://127.0.0.1:{express.port if target == 'express' else fastapi.port}"
                    outcome[target] = run_steps(base, steps)
                finally:
                    express.stop()
                    fastapi.stop()
            problems = compare(outcome["express"], outcome["fastapi"])
            total = len(steps)
            status_only = sum(1 for s in steps if s.status_only)
            label = f"[{node_env} / {scenario_name}] {total} requests ({status_only} status-only)"
            if problems:
                failures += len(problems)
                print(f"{label}: {len(problems)} difference(s)")
                for problem in problems:
                    print("  - " + problem)
            else:
                print(f"{label}: all match")
    reset_collection(uri)
    print("parity: " + ("PASS" if failures == 0 else f"FAIL ({failures} differences)"))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PyMongoError as error:
        # Report the error type only: the message can name the cluster host.
        print(
            f"MongoDB error: {type(error).__name__}. Check MONGO_URI and network access."
        )
        raise SystemExit(1) from None
