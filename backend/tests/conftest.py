from collections.abc import AsyncIterator
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI
from mongomock_motor import AsyncMongoMockClient

from app.config import Settings
from app.dependencies import get_employee_repository
from app.main import create_app
from app.repositories.employee_repository import EmployeeRepository

VALID_EMPLOYEE: dict[str, Any] = {
    "fullName": "Naveen Kumar",
    "employeeId": "EMP101",
    "email": "naveen@snsgroups.com",
    "phone": "9876543210",
    "department": "IT",
    "position": "Software Engineer",
}


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "mongo_uri": "mongodb://localhost:27017/test",
        "environment": "test",
        "client_url": "http://localhost:5173",
    }
    return Settings(_env_file=None, **{**values, **overrides})


@pytest.fixture
async def repository() -> EmployeeRepository:
    repo = EmployeeRepository(cast(Any, AsyncMongoMockClient()["test"]["HR"]))
    await repo.ensure_indexes()
    return repo


@pytest.fixture
def app(repository: EmployeeRepository) -> FastAPI:
    application = create_app(make_settings())
    application.dependency_overrides[get_employee_repository] = lambda: repository
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


async def create_employee(client: httpx.AsyncClient, **overrides: Any) -> dict[str, Any]:
    response = await client.post("/api/employees", json={**VALID_EMPLOYEE, **overrides})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()["data"]
    return data
