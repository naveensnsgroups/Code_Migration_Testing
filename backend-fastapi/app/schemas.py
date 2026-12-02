"""Pydantic model for an Employee record as the Express API returns it."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.compat import js_iso


class EmployeeRecord(BaseModel):
    """An Employee document, serialized like Mongoose's toJSON().

    Fields that are not stored are left out (exclude_unset), a stored null stays null, and
    dates use JavaScript's ISO format. Values are kept as stored, as Express returns them,
    so a document written by other code is still served. Unknown stored fields are kept too.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    fullName: Any = None
    employeeId: Any = None
    email: Any = None
    phone: Any = None
    dateOfBirth: Any = None
    gender: Any = None
    address: Any = None
    department: Any = None
    position: Any = None
    joinDate: Any = None
    id: str | None = Field(default=None, alias="_id")
    createdAt: Any = None
    updatedAt: Any = None
    version: Any = Field(default=None, alias="__v")

    @field_validator("id", mode="before")
    @classmethod
    def _object_id_to_str(cls, value: Any) -> str | None:
        return None if value is None else str(value)

    @field_serializer("dateOfBirth", "joinDate", "createdAt", "updatedAt")
    def _serialize_date(self, value: Any) -> Any:
        return js_iso(value) if isinstance(value, datetime) else value

    def to_json(self) -> dict[str, Any]:
        # fallback: a value stored with a BSON-only type (for example an ObjectId) is sent as text.
        return self.model_dump(
            by_alias=True, exclude_unset=True, mode="json", fallback=str
        )
