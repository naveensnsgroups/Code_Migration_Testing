"""Every /api/employees endpoint against the hr_fastapi_test database (MONGO_URI is required)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest
from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.database import EMPLOYEE_COLLECTION
from app.main import create_app
from tests.conftest import make_settings

pytestmark = pytest.mark.asyncio(loop_scope="session")

BASE = "/api/employees"
RECORD_KEYS = {
    "fullName",
    "employeeId",
    "email",
    "phone",
    "dateOfBirth",
    "gender",
    "address",
    "department",
    "position",
    "joinDate",
    "_id",
    "createdAt",
    "updatedAt",
    "__v",
}


async def create(
    client: httpx.AsyncClient, payload: dict[str, object], path: str = BASE + "/"
):
    return await client.post(path, json=payload)


async def create_ok(
    client: httpx.AsyncClient, payload: dict[str, object]
) -> dict[str, object]:
    response = await create(client, payload)
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --- POST ------------------------------------------------------------------------------


async def test_create_returns_201_with_normalised_record(api, valid_employee):
    client, _ = api
    payload = {
        **valid_employee,
        "fullName": "  Asha Kumar  ",
        "email": "  Asha.Kumar@SNSGROUPS.com ",
    }
    response = await create(client, payload)
    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Employee created successfully"
    data = body["data"]
    assert set(data) == RECORD_KEYS
    assert data["fullName"] == "Asha Kumar"
    assert data["email"] == "asha.kumar@snsgroups.com"
    assert data["dateOfBirth"] == "1990-05-15T00:00:00.000Z"
    assert data["joinDate"] == "2020-01-01T00:00:00.000Z"
    assert data["createdAt"] == data["updatedAt"]
    assert data["__v"] == 0
    assert len(data["_id"]) == 24


async def test_create_without_trailing_slash(api, valid_employee):
    client, _ = api
    response = await create(client, valid_employee, path=BASE)
    assert response.status_code == 201


async def test_create_stores_document_in_HR_collection(api, valid_employee):
    client, db = api
    assert db.name == "hr_fastapi_test"
    data = await create_ok(client, valid_employee)
    stored = await db[EMPLOYEE_COLLECTION].find_one({"employeeId": "EMP001"})
    assert stored is not None and str(stored["_id"]) == data["_id"]
    assert isinstance(stored["dateOfBirth"], datetime)
    assert stored["__v"] == 0


async def test_create_empty_date_is_stored_as_null(api, valid_employee):
    client, _ = api
    data = await create_ok(
        client, {**valid_employee, "dateOfBirth": "", "joinDate": ""}
    )
    assert data["dateOfBirth"] is None and data["joinDate"] is None


async def test_create_omits_null_optional_fields(api, valid_employee):
    client, _ = api
    data = await create_ok(
        client, {**valid_employee, "address": None, "position": None}
    )
    assert "address" not in data and "position" not in data


async def test_create_day_overflow_date_rolls_over_like_javascript(api, valid_employee):
    client, _ = api
    data = await create_ok(client, {**valid_employee, "dateOfBirth": "1990-02-30"})
    assert data["dateOfBirth"] == "1990-03-02T00:00:00.000Z"


async def test_create_empty_gender_is_rejected_with_mongoose_message(
    api, valid_employee
):
    client, _ = api
    response = await create(client, {**valid_employee, "gender": ""})
    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "message": " is not a valid gender option",
    }


async def test_create_empty_department_is_rejected_with_mongoose_message(
    api, valid_employee
):
    client, _ = api
    response = await create(client, {**valid_employee, "department": ""})
    assert response.json() == {
        "success": False,
        "message": " is not a valid department",
    }


async def test_create_bad_date_is_400_cast_error(api, valid_employee):
    client, _ = api
    response = await create(client, {**valid_employee, "joinDate": "nope"})
    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "message": 'Cast to date failed for value "nope" (type string) at path "joinDate"',
    }


async def test_create_reports_cast_errors_before_validator_errors(api, valid_employee):
    client, _ = api
    response = await create(
        client,
        {
            **valid_employee,
            "fullName": "a" * 101,
            "employeeId": "EMP" + "1" * 18,
            "email": "a" * 140 + "@snsgroups.com",
            "joinDate": "nope",
            "gender": "",
        },
    )
    assert response.json()["message"] == (
        'Cast to date failed for value "nope" (type string) at path "joinDate", '
        "Full name cannot exceed 100 characters, Employee ID cannot exceed 20 characters, "
        "Email cannot exceed 150 characters,  is not a valid gender option"
    )


async def test_create_duplicate_employee_id_is_409(api, valid_employee):
    client, _ = api
    await create_ok(client, valid_employee)
    response = await create(client, {**valid_employee, "email": "other@snsgroups.com"})
    assert response.status_code == 409
    assert response.json() == {"success": False, "message": "employeeId already exists"}


async def test_create_duplicate_email_is_409(api, valid_employee):
    client, _ = api
    await create_ok(client, valid_employee)
    response = await create(client, {**valid_employee, "employeeId": "EMP002"})
    assert response.status_code == 409
    assert response.json() == {"success": False, "message": "email already exists"}


async def test_create_validation_error_has_errors_tree(api):
    client, _ = api
    response = await create(
        client,
        {"fullName": "Ab1", "employeeId": "x", "email": "a@b.com", "phone": "12"},
    )
    body = response.json()
    assert response.status_code == 400
    assert body["errors"]["fullName"] == {
        "_errors": [
            "Full name must contain only letters and spaces (no numbers or special characters)"
        ]
    }
    assert body["errors"]["email"] == {
        "_errors": ["Email must end with @snsgroups.com domain"]
    }


async def test_create_ignores_fields_that_are_not_allowed(api, valid_employee):
    client, _ = api
    data = await create_ok(
        client, {**valid_employee, "_id": "x", "role": "admin", "$where": "1"}
    )
    assert "role" not in data and data["_id"] != "x"


# --- GET list --------------------------------------------------------------------------


async def _insert_dated(db: AsyncDatabase, count: int, start: datetime) -> None:
    """Insert documents with known createdAt values, so the newest-first order is certain."""
    docs = [
        {
            "fullName": f"Person {i}",
            "employeeId": f"EMP{i:04d}",
            "email": f"p{i}@snsgroups.com",
            "phone": "9876543210",
            "createdAt": start + timedelta(seconds=i),
            "updatedAt": start + timedelta(seconds=i),
            "__v": 0,
        }
        for i in range(count)
    ]
    await db[EMPLOYEE_COLLECTION].insert_many(docs)


async def test_list_empty(api):
    client, _ = api
    response = await client.get(BASE + "/")
    assert response.json() == {
        "success": True,
        "count": 0,
        "total": 0,
        "page": 1,
        "pages": 0,
        "data": [],
    }


async def test_list_is_newest_first_with_pagination(api):
    client, db = api
    await _insert_dated(db, 3, datetime(2024, 1, 1, tzinfo=timezone.utc))
    first = (await client.get(BASE + "/", params={"limit": 2})).json()
    assert (
        first["count"] == 2
        and first["total"] == 3
        and first["pages"] == 2
        and first["page"] == 1
    )
    assert [d["employeeId"] for d in first["data"]] == ["EMP0002", "EMP0001"]
    second = (await client.get(BASE + "/", params={"page": 2, "limit": 2})).json()
    assert [d["employeeId"] for d in second["data"]] == ["EMP0000"]


async def test_list_limit_is_capped_at_100(api):
    client, db = api
    await _insert_dated(db, 101, datetime(2024, 1, 1, tzinfo=timezone.utc))
    body = (await client.get(BASE + "/", params={"limit": 500})).json()
    assert body["count"] == 100 and body["pages"] == 2


async def test_list_bad_numbers_fall_back_to_defaults(api):
    client, db = api
    await _insert_dated(db, 1, datetime(2024, 1, 1, tzinfo=timezone.utc))
    body = (await client.get(BASE + "/", params={"page": "abc", "limit": "xyz"})).json()
    assert body["page"] == 1 and body["pages"] == 1


async def test_list_repeated_page_uses_javascript_string_value(api):
    client, db = api
    await _insert_dated(db, 3, datetime(2024, 1, 1, tzinfo=timezone.utc))
    body = (await client.get(BASE + "/?page=2&page=3&limit=1")).json()
    assert body["page"] == 2


async def test_list_negative_limit_gives_negative_skip_server_error(api):
    client, db = api
    await _insert_dated(db, 3, datetime(2024, 1, 1, tzinfo=timezone.utc))
    response = await client.get(BASE + "/?page=2&limit=-5")
    assert response.status_code == 500
    assert response.json()["success"] is False


# --- GET by id -------------------------------------------------------------------------


async def test_get_by_id(api, valid_employee):
    client, _ = api
    created = await create_ok(client, valid_employee)
    response = await client.get(f"{BASE}/{created['_id']}")
    assert response.status_code == 200
    assert response.json() == {"success": True, "data": created}


async def test_get_by_id_with_trailing_slash(api, valid_employee):
    client, _ = api
    created = await create_ok(client, valid_employee)
    assert (await client.get(f"{BASE}/{created['_id']}/")).status_code == 200


@pytest.mark.parametrize("bad_id", ["abc", "abc/", "abcdefghijkl", "g" * 24, "a" * 25])
async def test_get_invalid_id_is_400(api, bad_id: str):
    client, _ = api
    response = await client.get(f"{BASE}/{bad_id}")
    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "message": "Invalid employee ID format",
    }


async def test_get_unknown_id_is_404(api):
    client, _ = api
    response = await client.get(f"{BASE}/aaaaaaaaaaaaaaaaaaaaaaaa")
    assert response.status_code == 404
    assert response.json() == {"success": False, "message": "Employee not found"}


# --- PUT -------------------------------------------------------------------------------


async def test_update_keeps_created_at_and_changes_fields(api, valid_employee):
    client, _ = api
    created = await create_ok(client, valid_employee)
    response = await client.put(
        f"{BASE}/{created['_id']}", json={**valid_employee, "fullName": "Asha Rao"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Employee updated successfully"
    assert body["data"]["fullName"] == "Asha Rao"
    assert body["data"]["createdAt"] == created["createdAt"]
    assert body["data"]["__v"] == 0


async def test_update_null_fields_keep_stored_values(api, valid_employee):
    client, _ = api
    created = await create_ok(client, valid_employee)
    response = await client.put(
        f"{BASE}/{created['_id']}/", json={**valid_employee, "address": None}
    )
    assert response.json()["data"]["address"] == "12 Park Street"


async def test_update_validation_runs_before_the_id_check(api):
    client, _ = api
    response = await client.put(f"{BASE}/abc", json={})
    assert response.status_code == 400
    assert response.json()["message"].startswith("Full name is required")


async def test_update_invalid_id_is_400(api, valid_employee):
    client, _ = api
    response = await client.put(f"{BASE}/abc", json=valid_employee)
    assert response.json() == {
        "success": False,
        "message": "Invalid employee ID format",
    }


async def test_update_unknown_id_is_404(api, valid_employee):
    client, _ = api
    response = await client.put(f"{BASE}/aaaaaaaaaaaaaaaaaaaaaaaa", json=valid_employee)
    assert response.status_code == 404
    assert response.json() == {"success": False, "message": "Employee not found"}


async def test_update_bad_date_is_500_cast_error(api, valid_employee):
    client, _ = api
    created = await create_ok(client, valid_employee)
    response = await client.put(
        f"{BASE}/{created['_id']}", json={**valid_employee, "dateOfBirth": "abc"}
    )
    assert response.status_code == 500
    assert response.json() == {
        "success": False,
        "message": 'Cast to date failed for value "abc" (type string) at path "dateOfBirth"',
    }


async def test_update_empty_gender_is_400(api, valid_employee):
    client, _ = api
    created = await create_ok(client, valid_employee)
    response = await client.put(
        f"{BASE}/{created['_id']}", json={**valid_employee, "gender": ""}
    )
    assert response.json() == {
        "success": False,
        "message": " is not a valid gender option",
    }


async def test_update_duplicate_email_is_409(api, valid_employee):
    client, _ = api
    await create_ok(client, valid_employee)
    other = await create_ok(
        client, {**valid_employee, "employeeId": "EMP002", "email": "b@snsgroups.com"}
    )
    response = await client.put(
        f"{BASE}/{other['_id']}", json={**valid_employee, "employeeId": "EMP002"}
    )
    assert response.status_code == 409
    assert response.json() == {"success": False, "message": "email already exists"}


# --- DELETE ----------------------------------------------------------------------------


async def test_delete_then_get_is_404(api, valid_employee):
    client, _ = api
    created = await create_ok(client, valid_employee)
    response = await client.delete(f"{BASE}/{created['_id']}")
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Employee deleted successfully",
    }
    assert (await client.get(f"{BASE}/{created['_id']}")).status_code == 404


async def test_delete_unknown_id_is_404(api):
    client, _ = api
    response = await client.delete(f"{BASE}/aaaaaaaaaaaaaaaaaaaaaaaa/")
    assert response.status_code == 404
    assert response.json() == {"success": False, "message": "Employee not found"}


async def test_delete_invalid_id_is_400(api):
    client, _ = api
    response = await client.delete(f"{BASE}/xyz")
    assert response.status_code == 400


# --- documents written by other code ----------------------------------------------------


async def test_legacy_document_is_served_as_stored(api):
    client, db = api
    inserted = await db[EMPLOYEE_COLLECTION].insert_one(
        {
            "fullName": "Legacy Person",
            "employeeId": "EMP777",
            "email": "legacy@snsgroups.com",
            "phone": "9876543210",
            "dateOfBirth": "1990-05-15",
            "extraField": 1,
            "createdAt": datetime(2024, 1, 1, tzinfo=timezone.utc),
            "__v": 0,
        }
    )
    listed = (await client.get(BASE + "/")).json()["data"][0]
    assert listed["dateOfBirth"] == "1990-05-15"  # a stored string is served as it is
    assert listed["extraField"] == 1
    assert "updatedAt" not in listed and "joinDate" not in listed
    fetched = await client.get(f"{BASE}/{inserted.inserted_id}")
    assert (
        fetched.status_code == 200
        and fetched.json()["data"]["fullName"] == "Legacy Person"
    )


async def test_stored_bson_only_type_is_sent_as_text(api):
    client, db = api
    reference = ObjectId()
    await db[EMPLOYEE_COLLECTION].insert_one(
        {
            "fullName": "Ref Person",
            "employeeId": "EMP778",
            "email": "ref@snsgroups.com",
            "phone": "9876543210",
            "legacyRef": reference,
            "createdAt": datetime.now(timezone.utc),
        }
    )
    response = await client.get(BASE + "/")
    assert response.status_code == 200
    assert response.json()["data"][0]["legacyRef"] == str(reference)


# --- startup ---------------------------------------------------------------------------


async def test_lifespan_connects_and_builds_unique_indexes():
    app = create_app(make_settings())
    async with app.router.lifespan_context(app):
        db = app.state.db
        assert db.name == "hr_fastapi_test"
        indexes = await db[EMPLOYEE_COLLECTION].index_information()
    assert indexes["employeeId_1"]["unique"] is True
    assert indexes["email_1"]["unique"] is True
