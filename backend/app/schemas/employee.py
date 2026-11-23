"""Request/response schemas for the employee resource.

Validation rules and messages mirror the former Zod middleware and Mongoose schema.
"""

import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, NamedTuple

from bson import ObjectId
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    ValidationInfo,
    field_validator,
)
from pydantic.alias_generators import to_camel

from app.models.employee import Department, Gender


class _Rule(NamedTuple):
    label: str
    pattern: re.Pattern[str] | None
    pattern_message: str
    max_length: int
    max_message: str
    required: bool


def _rule(
    label: str,
    max_length: int,
    pattern: str | None = None,
    pattern_message: str = "",
    *,
    required: bool = False,
) -> _Rule:
    return _Rule(
        label,
        re.compile(pattern) if pattern else None,
        pattern_message,
        max_length,
        f"{label} cannot exceed {max_length} characters",
        required,
    )


_RULES: dict[str, _Rule] = {
    "full_name": _rule(
        "Full name",
        100,
        r"[A-Za-z ]+",
        "Full name must contain only letters and spaces (no numbers or special characters)",
        required=True,
    ),
    "employee_id": _rule(
        "Employee ID",
        20,
        r"EMP[0-9]+",
        "Employee ID must start with capital EMP followed by numbers (e.g. EMP001)",
        required=True,
    ),
    "email": _rule(
        "Email",
        150,
        r"[a-z0-9_%+-]+(?:\.[a-z0-9_%+-]+)*@snsgroups\.com",
        "Email must be in lowercase and end with @snsgroups.com domain",
        required=True,
    ),
    "phone": _rule(
        "Phone number",
        10,
        r"[0-9]{10}",
        "Phone number must be exactly 10 digits (numbers only)",
        required=True,
    ),
    "address": _rule("Address", 500),
    "position": _rule("Position", 100),
}

# Message for a required field that is absent from the payload (keyed by the JSON field name).
REQUIRED_MESSAGES: dict[str, str] = {
    to_camel(name): f"{rule.label} is required" for name, rule in _RULES.items() if rule.required
}


def _iso_millis(value: datetime) -> str:
    """Serialise like JavaScript's ``Date.toISOString()`` (UTC, milliseconds, ``Z``)."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


UtcDatetime = Annotated[datetime, PlainSerializer(_iso_millis, return_type=str, when_used="json")]


class EmployeeIn(BaseModel):
    """Payload for creating (POST) or updating (PUT) an employee.

    Required fields must always be sent. For optional fields, ``null`` or ``""``
    means "no value": omitted on create, cleared on update. Unknown keys are ignored
    (mass-assignment guard).
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        str_strip_whitespace=True,
        use_enum_values=True,
        extra="ignore",
    )

    full_name: str = Field(examples=["Naveen Kumar"])
    employee_id: str = Field(examples=["EMP101"])
    email: str = Field(examples=["naveen@snsgroups.com"])
    phone: str = Field(examples=["9876543210"])
    date_of_birth: UtcDatetime | None = None
    gender: Gender | None = None
    address: str | None = None
    department: Department | None = None
    position: str | None = None
    join_date: UtcDatetime | None = None

    @field_validator("email", mode="before")
    @classmethod
    def _lowercase_email(cls, value: Any) -> Any:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("date_of_birth", "join_date", mode="before")
    @classmethod
    def _check_date_input(cls, value: Any, info: ValidationInfo) -> Any:
        """Accept date strings only (blank means "no value"); numbers are not timestamps here."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if not isinstance(value, str):
            raise ValueError(
                f"{to_camel(str(info.field_name))} must be a date string (YYYY-MM-DD or ISO 8601)"
            )
        return value

    @field_validator("gender", "department", mode="before")
    @classmethod
    def _check_enum(cls, value: Any, info: ValidationInfo) -> Any:
        """Treat blank as "no value" and give an explicit message for unknown values."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        enum_type: type[StrEnum] = Gender if info.field_name == "gender" else Department
        if value not in [member.value for member in enum_type]:
            noun = "gender option" if info.field_name == "gender" else "department"
            raise ValueError(f"{value} is not a valid {noun}")
        return value

    @field_validator("date_of_birth", "join_date", mode="after")
    @classmethod
    def _to_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        try:
            return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        except OverflowError:  # e.g. 0001-01-01T00:00:00+05:00 cannot be shifted to UTC
            raise ValueError("date is out of the supported range") from None

    @field_validator("full_name", "employee_id", "email", "phone", "address", "position", mode="after")
    @classmethod
    def _check_rules(cls, value: str | None, info: ValidationInfo) -> str | None:
        rule = _RULES[str(info.field_name)]
        if value is None:
            return None
        if rule.required and not value:
            raise ValueError(f"{rule.label} is required")
        if rule.pattern and not rule.pattern.fullmatch(value):
            raise ValueError(rule.pattern_message)
        if len(value) > rule.max_length:
            raise ValueError(rule.max_message)
        return value


class EmployeeOut(BaseModel):
    """An employee document as returned by the API (``_id`` + camelCase keys)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: str = Field(alias="_id")
    full_name: str
    employee_id: str
    email: str
    phone: str
    date_of_birth: UtcDatetime | None = None
    # Plain strings on output so legacy documents with unexpected values never break a list call.
    gender: str | None = None
    address: str | None = None
    department: str | None = None
    position: str | None = None
    join_date: UtcDatetime | None = None
    created_at: UtcDatetime
    updated_at: UtcDatetime

    @field_validator("id", mode="before")
    @classmethod
    def _object_id_to_str(cls, value: Any) -> Any:
        return str(value) if isinstance(value, ObjectId) else value


class EmployeeResponse(BaseModel):
    """Envelope for a single employee (``message`` is omitted when empty)."""

    success: bool = True
    message: str | None = None
    data: EmployeeOut


class EmployeeListResponse(BaseModel):
    """Envelope for a page of employees."""

    success: bool = True
    count: int
    total: int
    page: int
    pages: int
    data: list[EmployeeOut]


class MessageResponse(BaseModel):
    """Envelope for responses that only carry a message."""

    success: bool = True
    message: str


class ErrorResponse(BaseModel):
    """Envelope for every error response."""

    success: bool = False
    message: str
    errors: dict[str, list[str]] | None = None
