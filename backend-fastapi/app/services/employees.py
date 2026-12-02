"""Employee workflows, the same as backend/controllers/employeeController.js."""

from __future__ import annotations

import asyncio
import math
import re
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.compat import cast_date, js_trim
from app.database import EMPLOYEE_COLLECTION
from app.errors import ApiError
from app.schemas import EmployeeRecord
from app.validation.employee_model import cast_dates, validation_messages

# Whitelisted fields: only these can be set through the API (prevents mass assignment).
ALLOWED_FIELDS = (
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
)
# mongoose.isValidObjectId: a 24-character hex string.
OBJECT_ID_RE = re.compile(r"[0-9a-fA-F]{24}")

INVALID_ID_MESSAGE = "Invalid employee ID format"
NOT_FOUND_MESSAGE = "Employee not found"


def pick_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Keep the allowed, non-null fields; trim strings and lowercase the email."""
    picked: dict[str, Any] = {}
    for key in ALLOWED_FIELDS:
        value = data.get(key)
        if value is None:
            continue
        if isinstance(value, str):
            trimmed = js_trim(value)
            picked[key] = trimmed.lower() if key == "email" else trimmed
        else:
            picked[key] = value
    return picked


def is_valid_id(employee_id: str) -> bool:
    return OBJECT_ID_RE.fullmatch(employee_id) is not None


def _now() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(
        microsecond=(now.microsecond // 1000) * 1000
    )  # BSON dates keep milliseconds


def _collection(db: AsyncDatabase) -> AsyncCollection[dict[str, Any]]:
    return db[EMPLOYEE_COLLECTION]


def _duplicate_error(error: DuplicateKeyError) -> ApiError:
    field = next(iter(error.details["keyValue"]))
    return ApiError(409, f"{field} already exists")


def _validate_write(fields: dict[str, Any]) -> dict[str, Any]:
    """Cast the dates and run the model validators for a create (cast errors first)."""
    values, cast_errors = cast_dates(fields, cast_date)
    messages = [str(error) for error in cast_errors] + validation_messages(values)
    if messages:
        raise ApiError(400, ", ".join(messages))
    return values


async def list_employees(
    db: AsyncDatabase, page: int, limit: int
) -> tuple[list[EmployeeRecord], int, int]:
    """Return (records, total, pages), newest first."""
    collection = _collection(db)
    skip = (page - 1) * limit
    documents, total = await asyncio.gather(
        collection.find({}).sort("createdAt", -1).skip(skip).limit(limit).to_list(),
        collection.count_documents({}),
    )
    return (
        [EmployeeRecord.model_validate(doc) for doc in documents],
        total,
        math.ceil(total / limit),
    )


async def get_employee(db: AsyncDatabase, employee_id: str) -> EmployeeRecord:
    if not is_valid_id(employee_id):
        raise ApiError(400, INVALID_ID_MESSAGE)
    document = await _collection(db).find_one({"_id": ObjectId(employee_id)})
    if document is None:
        raise ApiError(404, NOT_FOUND_MESSAGE)
    return EmployeeRecord.model_validate(document)


async def create_employee(db: AsyncDatabase, data: dict[str, Any]) -> EmployeeRecord:
    values = _validate_write(pick_fields(data))
    now = _now()
    document: dict[str, Any] = {**values, "createdAt": now, "updatedAt": now, "__v": 0}
    try:
        await _collection(db).insert_one(document)
    except DuplicateKeyError as error:
        raise _duplicate_error(error) from error
    return EmployeeRecord.model_validate(document)


async def update_employee(
    db: AsyncDatabase, employee_id: str, data: dict[str, Any]
) -> EmployeeRecord:
    if not is_valid_id(employee_id):
        raise ApiError(400, INVALID_ID_MESSAGE)
    fields = pick_fields(data)
    # Mongoose casts an update before it validates it, and a cast failure stops the update
    # with an error that is not a validation error (so the handler answers 500).
    values, cast_errors = cast_dates(fields, cast_date)
    if cast_errors:
        raise cast_errors[0]
    messages = validation_messages(values)
    if messages:
        raise ApiError(400, ", ".join(messages))
    try:
        document = await _collection(db).find_one_and_update(
            {"_id": ObjectId(employee_id)},
            {"$set": {**values, "updatedAt": _now()}},
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError as error:
        raise _duplicate_error(error) from error
    if document is None:
        raise ApiError(404, NOT_FOUND_MESSAGE)
    return EmployeeRecord.model_validate(document)


async def delete_employee(db: AsyncDatabase, employee_id: str) -> None:
    if not is_valid_id(employee_id):
        raise ApiError(400, INVALID_ID_MESSAGE)
    document = await _collection(db).find_one_and_delete({"_id": ObjectId(employee_id)})
    if document is None:
        raise ApiError(404, NOT_FOUND_MESSAGE)
