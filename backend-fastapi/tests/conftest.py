"""Shared fixtures.

The database tests use the cluster in MONGO_URI with only the database name replaced by
`hr_fastapi_test`. They never touch the database the URI names. Without MONGO_URI they
are skipped; the validation and unit tests always run.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.config import Settings, with_database_name
from app.database import (
    EMPLOYEE_COLLECTION,
    create_client,
    ensure_indexes,
    get_database,
)
from app.main import create_app

TEST_DATABASE = "hr_fastapi_test"
CLIENT_URL = (
    "http://localhost:5173, http://localhost:4173/"  # two origins, one with a slash
)


def make_settings(node_env: str = "development") -> Settings:
    uri = os.environ.get("MONGO_URI")
    if not uri:
        pytest.skip("MONGO_URI is not set; database tests skipped")
    return Settings(
        mongo_uri=with_database_name(uri, TEST_DATABASE),
        client_url=CLIENT_URL,
        port=5000,
        node_env=node_env,
    )


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def test_db() -> AsyncIterator[AsyncDatabase]:
    """One client for the whole run (opening a client per test is slow); the test database only."""
    settings = make_settings()
    client = create_client(settings.mongo_uri or "")
    db = get_database(client)
    # Safety: only ever write to the test database.
    assert db.name == TEST_DATABASE, (
        "tests must run against the hr_fastapi_test database"
    )
    await ensure_indexes(db)
    try:
        await db.command("ping")
    except (
        PyMongoError
    ) as error:  # the message can name the cluster host: report the type only
        pytest.fail(
            f"cannot reach the test database ({type(error).__name__})", pytrace=False
        )
    yield db
    await client.close()


@pytest_asyncio.fixture(loop_scope="session")
async def api(
    test_db: AsyncDatabase,
) -> AsyncIterator[tuple[httpx.AsyncClient, AsyncDatabase]]:
    """A fresh app (fresh rate-limit counters) on the test database, with an empty collection."""
    await test_db[EMPLOYEE_COLLECTION].delete_many({})
    app = create_app(make_settings())
    app.state.db = (
        test_db  # the lifespan (connect + ping) is not needed: the client is shared
    )
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, test_db
    await test_db[EMPLOYEE_COLLECTION].delete_many({})


@pytest.fixture
def valid_employee() -> dict[str, object]:
    return {
        "fullName": "Asha Kumar",
        "employeeId": "EMP001",
        "email": "asha.kumar@snsgroups.com",
        "phone": "9876543210",
        "dateOfBirth": "1990-05-15",
        "gender": "Female",
        "address": "12 Park Street",
        "department": "IT",
        "position": "Developer",
        "joinDate": "2020-01-01",
    }
