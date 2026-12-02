"""Mongoose rules of the Employee model (backend/models/Employee.js), checked before a write.

Mongoose casts the Date fields first (a cast failure is reported before the validators),
then runs the validators in schema order. For each field it reports only the first
failing rule. The trim and lowercase setters do nothing here: pickFields and the zod
step have already trimmed the values and lowercased the email.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

from app.compat import JS_WS_CLASS, js_length

DATE_FIELDS = ("dateOfBirth", "joinDate")


class CastError(Exception):
    """Mongoose CastError: a value that cannot be stored in a Date field."""

    def __init__(self, path: str, value: str) -> None:
        super().__init__(
            f'Cast to date failed for value "{value}" (type string) at path "{path}"'
        )


@dataclass(frozen=True)
class _Rule:
    path: str
    max_length: int | None = None
    max_length_message: str = ""
    pattern: re.Pattern[str] | None = None
    pattern_message: str = ""
    enum: tuple[str, ...] | None = None
    enum_message: str = ""


MODEL_RULES: tuple[_Rule, ...] = (
    _Rule(
        "fullName",
        100,
        "Full name cannot exceed 100 characters",
        re.compile(rf"[A-Za-z{JS_WS_CLASS}]+"),
        "Full name must contain only letters and spaces (no numbers or special characters)",
    ),
    _Rule(
        "employeeId",
        20,
        "Employee ID cannot exceed 20 characters",
        re.compile(r"EMP[0-9]+"),
        "Employee ID must start with EMP in capital letters followed by numbers (e.g. EMP001)",
    ),
    _Rule(
        "email",
        150,
        "Email cannot exceed 150 characters",
        re.compile(r"[a-z0-9._%+-]+@snsgroups\.com"),
        "Email must be in lowercase and end with @snsgroups.com domain",
    ),
    _Rule(
        "phone",
        10,
        "Phone number cannot exceed 10 digits",
        re.compile(r"[0-9]{10}"),
        "Phone number must be exactly 10 digits (numbers only)",
    ),
    _Rule(
        "gender",
        enum=("Male", "Female", "Other"),
        enum_message="{VALUE} is not a valid gender option",
    ),
    _Rule("address", 500, "Address cannot exceed 500 characters"),
    _Rule(
        "department",
        enum=(
            "IT",
            "HR",
            "Finance",
            "Marketing",
            "Operations",
            "Sales",
            "Admin",
            "Other",
        ),
        enum_message="{VALUE} is not a valid department",
    ),
    _Rule("position", 100, "Position cannot exceed 100 characters"),
)


def cast_dates(
    fields: dict[str, Any], cast_date: Callable[[Any], Any]
) -> tuple[dict[str, Any], list[CastError]]:
    """Cast the Date fields; return the values with the cast errors, in field order."""
    values = dict(fields)
    errors: list[CastError] = []
    for path in DATE_FIELDS:
        if path in fields:
            try:
                values[path] = cast_date(fields[path])
            except (
                ValueError,
                OverflowError,
            ):  # an extreme date is a cast error, not a 500
                errors.append(CastError(path, fields[path]))
    return values, errors


def _first_failure(rule: _Rule, value: Any) -> str | None:
    if value is None:
        return None
    if rule.enum is not None:
        if value not in rule.enum:
            return rule.enum_message.replace("{VALUE}", str(value))
        return None
    if rule.max_length is not None and js_length(value) > rule.max_length:
        return rule.max_length_message
    if rule.pattern is not None and not rule.pattern.fullmatch(value):
        return rule.pattern_message
    return None


def validation_messages(values: dict[str, Any]) -> list[str]:
    """The validator messages for the fields being written, in schema order."""
    messages: list[str] = []
    for rule in MODEL_RULES:
        if rule.path in values:
            message = _first_failure(rule, values[rule.path])
            if message is not None:
                messages.append(message)
    return messages
