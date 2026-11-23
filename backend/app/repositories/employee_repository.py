"""Data access for the ``HR`` collection."""

import re
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING, ReturnDocument
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import DuplicateKeyError

from app.errors import DuplicateFieldError
from app.models.employee import EMPLOYEE_INDEXES

Document = dict[str, Any]


def _duplicate_field(exc: DuplicateKeyError) -> str:
    """Name the field behind a duplicate-key error (e.g. ``email``)."""
    details = exc.details or {}
    key_pattern = details.get("keyPattern") or details.get("keyValue")
    if key_pattern:
        return str(next(iter(key_pattern)))
    match = re.search(r"index: (\w+?)_\d+", str(exc))
    return match.group(1) if match else "value"


class EmployeeRepository:
    """CRUD operations on employee documents (camelCase keys, as stored in MongoDB)."""

    def __init__(self, collection: AsyncCollection[Document]) -> None:
        self._collection = collection

    async def ensure_indexes(self) -> None:
        """Create the unique indexes if they do not exist yet (idempotent)."""
        await self._collection.create_indexes(EMPLOYEE_INDEXES)

    async def list(self, *, skip: int, limit: int) -> tuple[list[Document], int]:
        """Return one page of employees (newest first) and the total count."""
        cursor = self._collection.find().sort([("createdAt", DESCENDING), ("_id", DESCENDING)])
        documents = await cursor.skip(skip).limit(limit).to_list(length=None)
        total = await self._collection.count_documents({})
        return documents, total

    async def get(self, employee_id: ObjectId) -> Document | None:
        return await self._collection.find_one({"_id": employee_id})

    async def create(self, data: Document) -> Document:
        now = datetime.now(UTC)
        document = {**data, "createdAt": now, "updatedAt": now}
        try:
            result = await self._collection.insert_one(document)
        except DuplicateKeyError as exc:
            raise DuplicateFieldError(_duplicate_field(exc)) from exc
        return {**document, "_id": result.inserted_id}

    async def update(self, employee_id: ObjectId, changes: Document) -> Document | None:
        """Apply ``changes``; keys whose value is ``None`` are removed from the document."""
        to_set = {key: value for key, value in changes.items() if value is not None}
        to_set["updatedAt"] = datetime.now(UTC)
        operations: Document = {"$set": to_set}
        to_unset = {key: "" for key, value in changes.items() if value is None}
        if to_unset:
            operations["$unset"] = to_unset
        try:
            return await self._collection.find_one_and_update(
                {"_id": employee_id}, operations, return_document=ReturnDocument.AFTER
            )
        except DuplicateKeyError as exc:
            raise DuplicateFieldError(_duplicate_field(exc)) from exc

    async def delete(self, employee_id: ObjectId) -> bool:
        result = await self._collection.delete_one({"_id": employee_id})
        return result.deleted_count == 1
