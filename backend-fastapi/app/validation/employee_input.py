"""Request body validation, equal to backend/middleware/validateEmployee.js (zod 3.25).

zod runs every check of a field and reports each failing message, in schema order; the
response joins them with ', ' and returns the ZodError.format() tree in `errors`. This
module reproduces those messages, their order and that tree.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.compat import JS_WS_CLASS, js_length, js_trim, js_type_name

_DOT = r"[^\n\r\u2028\u2029]"  # JavaScript's '.' (not every Python '.' matches these)
# zod's email() check (zod/v3/types.js), which is case-insensitive with ASCII letters only.
EMAIL_RE = re.compile(
    r"(?!\.)(?!"
    + _DOT
    + r"*\.\.)([A-Z0-9_'+\-.]*)[A-Z0-9_+-]@([A-Z0-9][A-Z0-9-]*\.)+[A-Z]{2,}",
    re.IGNORECASE | re.ASCII,
)
FULL_NAME_RE = re.compile(rf"[A-Za-z{JS_WS_CLASS}]+")
EMPLOYEE_ID_RE = re.compile(r"EMP[0-9]+")
EMAIL_DOMAIN_RE = re.compile(r"[a-z0-9._%+-]+@snsgroups\.com")
PHONE_RE = re.compile(r"[0-9]{10}")

GENDER_OPTIONS = ("Male", "Female", "Other", "")
DEPARTMENT_OPTIONS = (
    "IT",
    "HR",
    "Finance",
    "Marketing",
    "Operations",
    "Sales",
    "Admin",
    "Other",
    "",
)

Issue = tuple[str | None, str]  # (field name or None for the whole body, message)


@dataclass(frozen=True)
class _Check:
    kind: str  # 'min1' | 'max' | 'email' | 'regex'
    message: str
    arg: Any = None


@dataclass(frozen=True)
class _StringRule:
    """z.string(): `required_message` None means optional and nullable."""

    required_message: str | None = None
    trim: bool = False
    lower: bool = False
    checks: tuple[_Check, ...] = ()


@dataclass(frozen=True)
class _EnumRule:
    options: tuple[str, ...]


def _joined_options(options: tuple[str, ...]) -> str:
    return " | ".join(f"'{option}'" for option in options)


FIELD_RULES: tuple[tuple[str, _StringRule | _EnumRule], ...] = (
    (
        "fullName",
        _StringRule(
            required_message="Full name is required",
            trim=True,
            checks=(
                _Check("min1", "Full name is required"),
                _Check(
                    "regex",
                    "Full name must contain only letters and spaces (no numbers or special characters)",
                    FULL_NAME_RE,
                ),
            ),
        ),
    ),
    (
        "employeeId",
        _StringRule(
            required_message="Employee ID is required",
            trim=True,
            checks=(
                _Check("min1", "Employee ID is required"),
                _Check(
                    "regex",
                    "Employee ID must start with capital EMP followed by numbers (e.g. EMP001)",
                    EMPLOYEE_ID_RE,
                ),
            ),
        ),
    ),
    (
        "email",
        _StringRule(
            required_message="Email is required",
            trim=True,
            lower=True,
            checks=(
                _Check("min1", "Email is required"),
                _Check("email", "Invalid email format"),
                _Check(
                    "regex",
                    "Email must end with @snsgroups.com domain",
                    EMAIL_DOMAIN_RE,
                ),
            ),
        ),
    ),
    (
        "phone",
        _StringRule(
            required_message="Phone number is required",
            trim=True,
            checks=(
                _Check("min1", "Phone number is required"),
                _Check("regex", "Phone number must be exactly 10 digits", PHONE_RE),
            ),
        ),
    ),
    ("dateOfBirth", _StringRule()),
    ("gender", _EnumRule(GENDER_OPTIONS)),
    (
        "address",
        _StringRule(
            trim=True,
            checks=(_Check("max", "Address cannot exceed 500 characters", 500),),
        ),
    ),
    ("department", _EnumRule(DEPARTMENT_OPTIONS)),
    (
        "position",
        _StringRule(
            trim=True,
            checks=(_Check("max", "Position cannot exceed 100 characters", 100),),
        ),
    ),
    ("joinDate", _StringRule()),
)


def _run_string(rule: _StringRule, value: str) -> tuple[str, list[str]]:
    text = js_trim(value) if rule.trim else value
    if rule.lower:
        text = text.lower()
    messages: list[str] = []
    for check in rule.checks:
        if check.kind == "min1" and js_length(text) < 1:
            messages.append(check.message)
        elif check.kind == "max" and js_length(text) > check.arg:
            messages.append(check.message)
        elif check.kind == "email" and not EMAIL_RE.fullmatch(text):
            messages.append(check.message)
        elif check.kind == "regex" and not check.arg.fullmatch(text):
            messages.append(check.message)
    return text, messages


def _check_field(rule: _StringRule | _EnumRule, value: Any) -> tuple[Any, list[str]]:
    if isinstance(rule, _EnumRule):
        if value is None:
            return None, []
        if not isinstance(value, str):
            return None, [
                f"Expected {_joined_options(rule.options)}, received {js_type_name(value)}"
            ]
        if value not in rule.options:
            return None, [
                f"Invalid enum value. Expected {_joined_options(rule.options)}, received '{value}'"
            ]
        return value, []
    if value is None:
        if rule.required_message is None:
            return None, []
        return None, [f"Expected string, received {js_type_name(value)}"]
    if not isinstance(value, str):
        return None, [f"Expected string, received {js_type_name(value)}"]
    return _run_string(rule, value)


def validate_employee_body(body: Any) -> tuple[dict[str, Any], list[Issue]]:
    """Return (validated data, issues). The data is only meaningful when there are no issues."""
    if not isinstance(body, dict):
        return {}, [(None, f"Expected object, received {js_type_name(body)}")]
    data: dict[str, Any] = {}
    issues: list[Issue] = []
    for name, rule in FIELD_RULES:
        if name not in body:
            if isinstance(rule, _StringRule) and rule.required_message is not None:
                issues.append((name, rule.required_message))
            continue
        output, messages = _check_field(rule, body[name])
        issues.extend((name, message) for message in messages)
        if not messages:
            data[name] = output
    return data, issues


def issue_message(issues: list[Issue]) -> str:
    return ", ".join(message for _, message in issues)


def issue_tree(issues: list[Issue]) -> dict[str, Any]:
    """ZodError.format(): '_errors' at the top and under each field that has issues."""
    tree: dict[str, Any] = {"_errors": []}
    for field, message in issues:
        if field is None:
            tree["_errors"].append(message)
        else:
            tree.setdefault(field, {"_errors": []})["_errors"].append(message)
    return tree
