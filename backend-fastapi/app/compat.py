"""Helpers that reproduce JavaScript semantics the Express backend relies on.

The Express code gets its exact results from JavaScript behaviour (String.trim,
parseInt, string length in UTF-16 units, Date parsing, ISO output). These helpers
keep the FastAPI port producing the same values.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

# The characters JavaScript treats as whitespace (\s, String.prototype.trim).
JS_WHITESPACE = (
    "\t\n\x0b\x0c\r \xa0\u1680"
    + "".join(chr(code) for code in range(0x2000, 0x200B))
    + "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
JS_WS_CLASS = "".join(re.escape(char) for char in JS_WHITESPACE)

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_ISO_DATE_RE = re.compile(
    r"([+-][0-9]{6}|[0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?"
    r"(?:T([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:\.([0-9]+))?)?(Z|[+-][0-9]{2}:[0-9]{2})?)?",
    re.ASCII,
)
_US_DATE_RE = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})", re.ASCII)
_DECIMAL_RE = re.compile(
    r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", re.ASCII
)
_PARSE_INT_RE = re.compile(r"[" + JS_WS_CLASS + r"]*([+-]?[0-9]+)", re.ASCII)


def js_trim(value: str) -> str:
    return value.strip(JS_WHITESPACE)


def js_length(value: str) -> int:
    """String length in UTF-16 code units, as JavaScript counts it."""
    return sum(2 if ord(char) > 0xFFFF else 1 for char in value)


def js_type_name(value: Any) -> str:
    """The type name zod reports in 'Expected X, received Y' messages."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def js_string(value: Any) -> str:
    """String(value) for values that come from a parsed query string."""
    if value is None:
        return "undefined"
    if isinstance(value, list):
        return ",".join("" if item is None else js_string(item) for item in value)
    if isinstance(value, dict):
        return "[object Object]"
    return str(value)


def js_parse_int(value: Any) -> int | None:
    """parseInt(value, 10): the leading integer, or None where JavaScript gives NaN."""
    match = _PARSE_INT_RE.match(js_string(value))
    return int(match.group(1)) if match else None


def js_iso(value: datetime) -> str:
    """Date.prototype.toISOString(): millisecond precision, UTC, trailing Z."""
    utc = value.astimezone(timezone.utc)
    return (
        f"{utc.year:04d}-{utc.month:02d}-{utc.day:02d}T{utc.hour:02d}:{utc.minute:02d}:"
        f"{utc.second:02d}.{utc.microsecond // 1000:03d}Z"
    )


def _add_month_day(year: int, month: int, day: int, **delta: int) -> datetime:
    """Build datetime(year, month, 1) + (day - 1) days + delta, letting days overflow like JS."""
    return datetime(year, month, 1) + timedelta(days=day - 1, **delta)


def _from_iso(match: re.Match[str]) -> datetime | None:
    year, month, day = int(match[1]), int(match[2] or 1), int(match[3] or 1)
    hour, minute, second = int(match[4] or 0), int(match[5] or 0), int(match[6] or 0)
    millis = int((match[7] or "0")[:3].ljust(3, "0"))
    if not (
        1 <= month <= 12
        and 1 <= day <= 31
        and hour <= 24
        and minute <= 59
        and second <= 59
    ):
        return None
    if hour == 24 and (minute or second or millis):
        return None
    offset = match[8]
    try:
        naive = _add_month_day(
            year,
            month,
            day,
            hours=hour,
            minutes=minute,
            seconds=second,
            milliseconds=millis,
        )
    except (ValueError, OverflowError):
        return None
    if offset == "Z":
        return naive.replace(tzinfo=timezone.utc)
    if offset:
        sign = -1 if offset[0] == "-" else 1
        hours, minutes = int(offset[1:3]), int(offset[4:6])
        tz = timezone(sign * timedelta(hours=hours, minutes=minutes))
        return naive.replace(tzinfo=tz)
    if match[4] is None:  # a date-only form is UTC
        return naive.replace(tzinfo=timezone.utc)
    return (
        naive.astimezone()
    )  # a date-time without an offset is local time, as in JavaScript


def _js_number(text: str) -> float | None:
    """Number(text) for the decimal forms; None where JavaScript gives NaN."""
    stripped = js_trim(text)
    if stripped == "":
        return 0.0
    if _DECIMAL_RE.fullmatch(stripped):
        return float(stripped)
    return None


def cast_date(value: Any) -> datetime | None:
    """Mongoose's Date cast for a string: '' or null -> None, invalid -> ValueError.

    Covers ISO 8601 (with JavaScript's day overflow), M/D/YYYY (local time) and
    numeric millisecond strings. Other free-form strings that JavaScript's
    Date.parse also accepts are rejected here (see README).
    """
    if value is None or value == "":
        return None
    text = str(value)
    number = _js_number(text)
    if number is not None and (number >= 275761 or number < -271820):
        try:
            moment = _EPOCH + timedelta(milliseconds=number)
        except OverflowError as exc:
            raise ValueError(text) from exc
        return moment
    result: datetime | None = None
    iso = _ISO_DATE_RE.fullmatch(text)
    if iso:
        result = _from_iso(iso)
    else:
        us = _US_DATE_RE.fullmatch(text)
        if us and 1 <= int(us[1]) <= 12 and 1 <= int(us[2]) <= 31:
            result = _add_month_day(int(us[3]), int(us[1]), int(us[2])).astimezone()
    if result is None:
        raise ValueError(text)
    # BSON dates keep milliseconds only.
    return result.replace(microsecond=(result.microsecond // 1000) * 1000)
