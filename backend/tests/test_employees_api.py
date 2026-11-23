from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.dependencies import get_employee_repository
from app.repositories.employee_repository import EmployeeRepository
from tests.conftest import VALID_EMPLOYEE, create_employee

UNKNOWN_ID = "64b7f0c2a1b2c3d4e5f60718"


async def test_health_check(client: httpx.AsyncClient) -> None:
    response = await client.get("/")
    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "Personal Details API is running."}


async def test_unknown_route_returns_json_404(client: httpx.AsyncClient) -> None:
    response = await client.get("/nope")
    assert response.status_code == 404
    assert response.json() == {"success": False, "message": "Route not found"}


# --- create -----------------------------------------------------------------


async def test_create_returns_201_with_expected_shape(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/employees", json=VALID_EMPLOYEE)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Employee created successfully"
    data = body["data"]
    assert len(data["_id"]) == 24
    assert data["fullName"] == "Naveen Kumar"
    assert data["department"] == "IT"
    assert data["createdAt"].endswith("Z") and "." in data["createdAt"]
    assert "gender" not in data and "dateOfBirth" not in data


async def test_create_trims_and_lowercases_email(client: httpx.AsyncClient) -> None:
    data = await create_employee(client, fullName="  Priya Sharma ", email="  Priya@SNSGroups.com ")
    assert data["fullName"] == "Priya Sharma"
    assert data["email"] == "priya@snsgroups.com"


async def test_create_accepts_blank_optionals_and_dates(client: httpx.AsyncClient) -> None:
    data = await create_employee(
        client, gender="", department="", address="", dateOfBirth="", joinDate="2024-03-15"
    )
    assert "gender" not in data and "department" not in data and "dateOfBirth" not in data
    assert data["joinDate"] == "2024-03-15T00:00:00.000Z"


async def test_create_ignores_unknown_fields(client: httpx.AsyncClient) -> None:
    data = await create_employee(client, isAdmin=True, createdAt="1999-01-01T00:00:00Z", _id="x")
    assert "isAdmin" not in data
    assert data["createdAt"].startswith("20")
    assert data["_id"] != "x"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("fullName", "Naveen123", "Full name must contain only letters and spaces"),
        ("fullName", "N" * 101, "Full name cannot exceed 100 characters"),
        ("fullName", "   ", "Full name is required"),
        ("employeeId", "emp101", "Employee ID must start with capital EMP followed by numbers"),
        ("employeeId", "EMP" + "1" * 18, "Employee ID cannot exceed 20 characters"),
        ("email", "naveen@gmail.com", "Email must be in lowercase and end with @snsgroups.com"),
        ("email", "not-an-email", "Email must be in lowercase and end with @snsgroups.com"),
        ("email", "a..b@snsgroups.com", "Email must be in lowercase and end with @snsgroups.com"),
        ("email", ".a@snsgroups.com", "Email must be in lowercase and end with @snsgroups.com"),
        ("phone", "12345", "Phone number must be exactly 10 digits"),
        ("phone", "98765432ab", "Phone number must be exactly 10 digits"),
        ("phone", "98765432101", "Phone number must be exactly 10 digits"),
        ("gender", "Robot", "Robot is not a valid gender option"),
        ("department", "Legal", "Legal is not a valid department"),
        ("address", "a" * 501, "Address cannot exceed 500 characters"),
        ("position", "p" * 101, "Position cannot exceed 100 characters"),
        ("joinDate", "not-a-date", "joinDate"),
        ("joinDate", 1700000000, "joinDate must be a date string"),
        ("dateOfBirth", "0001-01-01T00:00:00+05:00", "date is out of the supported range"),
    ],
)
async def test_create_rejects_invalid_field(
    client: httpx.AsyncClient, field: str, value: str | int, message: str
) -> None:
    response = await client.post("/api/employees", json={**VALID_EMPLOYEE, field: value})

    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert message in body["message"]
    assert field in body["errors"]


async def test_create_reports_missing_required_fields(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/employees", json={"department": "IT"})

    assert response.status_code == 400
    message = response.json()["message"]
    for expected in (
        "Full name is required",
        "Employee ID is required",
        "Email is required",
        "Phone number is required",
    ):
        assert expected in message


async def test_create_with_empty_body_lists_required_fields(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/employees")
    assert response.status_code == 400
    assert "Full name is required" in response.json()["message"]
    assert set(response.json()["errors"]) == {"fullName", "employeeId", "email", "phone"}


@pytest.mark.parametrize("content", ["{not json", "[]", '"text"'])
async def test_create_rejects_malformed_body(client: httpx.AsyncClient, content: str) -> None:
    response = await client.post(
        "/api/employees", content=content, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 400
    assert response.json()["success"] is False


async def test_create_rejects_nosql_operator_objects(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/employees", json={**VALID_EMPLOYEE, "email": {"$ne": ""}})
    assert response.status_code == 400


@pytest.mark.parametrize(("field", "other"), [("employeeId", "EMP999"), ("email", "other@snsgroups.com")])
async def test_create_duplicate_returns_409(client: httpx.AsyncClient, field: str, other: str) -> None:
    await create_employee(client)
    second = {**VALID_EMPLOYEE, "employeeId": "EMP999", "email": "other@snsgroups.com"}
    second[field] = VALID_EMPLOYEE[field]  # collide on exactly one field

    response = await client.post("/api/employees", json=second)

    assert response.status_code == 409
    assert response.json() == {"success": False, "message": f"{field} already exists"}


async def test_trailing_slash_is_supported(client: httpx.AsyncClient) -> None:
    created = await client.post("/api/employees/", json=VALID_EMPLOYEE)
    assert created.status_code == 201
    listed = await client.get("/api/employees/")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


# --- list -------------------------------------------------------------------


async def test_list_empty(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/employees")
    assert response.json() == {
        "success": True,
        "count": 0,
        "total": 0,
        "page": 1,
        "pages": 0,
        "data": [],
    }


async def test_list_is_newest_first_and_paginated(client: httpx.AsyncClient) -> None:
    for number in range(1, 6):
        await create_employee(client, employeeId=f"EMP{number}", email=f"user{number}@snsgroups.com")

    first = (await client.get("/api/employees", params={"page": 1, "limit": 2})).json()
    last = (await client.get("/api/employees", params={"page": 3, "limit": 2})).json()

    assert [e["employeeId"] for e in first["data"]] == ["EMP5", "EMP4"]
    assert (first["count"], first["total"], first["pages"]) == (2, 5, 3)
    assert [e["employeeId"] for e in last["data"]] == ["EMP1"]


async def test_list_omits_absent_optional_fields(client: httpx.AsyncClient) -> None:
    await create_employee(client)
    item = (await client.get("/api/employees")).json()["data"][0]
    assert "gender" not in item and "dateOfBirth" not in item
    assert item["position"] == "Software Engineer"


async def test_list_caps_limit_at_100(app: FastAPI, client: httpx.AsyncClient) -> None:
    seen: dict[str, int] = {}

    class SpyRepository:
        async def list(self, *, skip: int, limit: int) -> tuple[list[dict[str, Any]], int]:
            seen.update(skip=skip, limit=limit)
            return [], 0

    app.dependency_overrides[get_employee_repository] = lambda: SpyRepository()
    response = await client.get("/api/employees", params={"limit": 5000, "page": 3})

    assert response.status_code == 200
    assert seen == {"skip": 200, "limit": 100}


async def test_list_tolerates_legacy_documents(
    client: httpx.AsyncClient, repository: EmployeeRepository
) -> None:
    now = datetime.now(UTC)
    await repository._collection.insert_one(
        {
            "fullName": "Old Record",
            "employeeId": "EMP1",
            "email": "old@snsgroups.com",
            "phone": "9876543210",
            "gender": "",
            "department": "Legacy",
            "dateOfBirth": None,
            "createdAt": now,
            "updatedAt": now,
        }
    )
    response = await client.get("/api/employees")
    assert response.status_code == 200
    assert response.json()["data"][0]["department"] == "Legacy"


@pytest.mark.parametrize("params", [{"page": 0}, {"limit": 0}, {"page": "abc"}])
async def test_list_rejects_invalid_pagination(client: httpx.AsyncClient, params: dict[str, Any]) -> None:
    response = await client.get("/api/employees", params=params)
    assert response.status_code == 400
    assert response.json()["success"] is False


# --- get --------------------------------------------------------------------


async def test_get_returns_employee(client: httpx.AsyncClient) -> None:
    created = await create_employee(client)
    response = await client.get(f"/api/employees/{created['_id']}")
    assert response.status_code == 200
    assert response.json() == {"success": True, "data": created}


async def test_get_invalid_id_returns_400(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/employees/not-an-object-id")
    assert response.status_code == 400
    assert response.json() == {"success": False, "message": "Invalid employee ID format"}


async def test_get_unknown_id_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/api/employees/{UNKNOWN_ID}")
    assert response.status_code == 404
    assert response.json() == {"success": False, "message": "Employee not found"}


# --- update -----------------------------------------------------------------


async def test_update_changes_fields_and_bumps_updated_at(client: httpx.AsyncClient) -> None:
    created = await create_employee(client)

    response = await client.put(
        f"/api/employees/{created['_id']}",
        json={**VALID_EMPLOYEE, "fullName": "Naveen K", "department": "HR", "gender": "Male"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Employee updated successfully"
    assert body["data"]["fullName"] == "Naveen K"
    assert body["data"]["department"] == "HR"
    assert body["data"]["gender"] == "Male"
    assert body["data"]["createdAt"] == created["createdAt"]
    assert body["data"]["updatedAt"] >= created["updatedAt"]


async def test_update_leaves_omitted_optional_fields_and_clears_blank_ones(
    client: httpx.AsyncClient,
) -> None:
    created = await create_employee(client, gender="Female", address="Chennai")
    required = {k: VALID_EMPLOYEE[k] for k in ("fullName", "employeeId", "email", "phone")}

    kept = await client.put(f"/api/employees/{created['_id']}", json=required)
    assert kept.json()["data"]["gender"] == "Female"
    assert kept.json()["data"]["department"] == "IT"

    cleared = await client.put(
        f"/api/employees/{created['_id']}", json={**required, "gender": "", "address": None}
    )
    data = cleared.json()["data"]
    assert "gender" not in data and "address" not in data
    assert data["department"] == "IT"


async def test_update_clears_dates(client: httpx.AsyncClient) -> None:
    created = await create_employee(client, dateOfBirth="1990-05-01", joinDate="2024-01-02")
    required = {k: VALID_EMPLOYEE[k] for k in ("fullName", "employeeId", "email", "phone")}

    response = await client.put(
        f"/api/employees/{created['_id']}", json={**required, "dateOfBirth": "", "joinDate": None}
    )

    data = response.json()["data"]
    assert "dateOfBirth" not in data and "joinDate" not in data


async def test_update_validates_payload(client: httpx.AsyncClient) -> None:
    created = await create_employee(client)
    response = await client.put(f"/api/employees/{created['_id']}", json={**VALID_EMPLOYEE, "phone": "1"})
    assert response.status_code == 400


async def test_update_invalid_and_unknown_id(client: httpx.AsyncClient) -> None:
    invalid = await client.put("/api/employees/bad", json=VALID_EMPLOYEE)
    unknown = await client.put(f"/api/employees/{UNKNOWN_ID}", json=VALID_EMPLOYEE)
    assert invalid.status_code == 400
    assert unknown.status_code == 404


async def test_update_to_existing_email_returns_409(client: httpx.AsyncClient) -> None:
    await create_employee(client)
    other = await create_employee(client, employeeId="EMP102", email="other@snsgroups.com")

    response = await client.put(
        f"/api/employees/{other['_id']}",
        json={**VALID_EMPLOYEE, "employeeId": "EMP102", "email": VALID_EMPLOYEE["email"]},
    )

    assert response.status_code == 409
    # mongomock names the wrong field on updates (a real server says "email"): check the shape only.
    assert response.json()["message"].endswith(" already exists")


# --- delete -----------------------------------------------------------------


async def test_delete_removes_employee(client: httpx.AsyncClient) -> None:
    created = await create_employee(client)

    deleted = await client.delete(f"/api/employees/{created['_id']}")
    again = await client.delete(f"/api/employees/{created['_id']}")

    assert deleted.status_code == 200
    assert deleted.json() == {"success": True, "message": "Employee deleted successfully"}
    assert again.status_code == 404
    assert (await client.get(f"/api/employees/{created['_id']}")).status_code == 404


async def test_delete_invalid_id_returns_400(client: httpx.AsyncClient) -> None:
    response = await client.delete("/api/employees/123")
    assert response.status_code == 400
