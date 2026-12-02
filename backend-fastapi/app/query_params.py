"""Query string handling: qs-style parsing, the NoSQL sanitizer and list pagination.

express-mongo-sanitize (applied by server.js) removes keys that start with `$` or contain
`.` from the parsed query. The Express app runs it before the JSON body parser, so the
request body is not sanitized there; zod drops unknown body keys instead (see README).
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl

from app.compat import js_parse_int

PROHIBITED_KEY = re.compile(r"^\$|\.")
BRACKET_SEGMENT = re.compile(r"\[([^\]]*)\]")


def parse_query(query_string: str) -> dict[str, Any]:
    """Parse the query the way Express's default `qs` parser does, for the shapes the API reads.

    `a=1&a=2` and `a[]=1&a[]=2` give a list; `a[key]=1` gives an object.
    """
    result: dict[str, Any] = {}
    for key, value in parse_qsl(query_string, keep_blank_values=True):
        base = key.split("[", 1)[0]
        brackets = BRACKET_SEGMENT.findall(key[len(base) :])
        if not brackets:
            _add_value(result, base, value)
        elif all(segment == "" or segment.isdigit() for segment in brackets):
            _add_item(result, base, value)
        else:
            nested = result.get(base)
            if not isinstance(nested, dict):
                nested = result[base] = {}
            nested[brackets[0]] = value
    return result


def _add_value(result: dict[str, Any], key: str, value: str) -> None:
    if key not in result:
        result[key] = value
    elif isinstance(result[key], list):
        result[key].append(value)
    else:
        result[key] = [result[key], value]


def _add_item(result: dict[str, Any], key: str, value: str) -> None:
    if not isinstance(result.get(key), list):
        result[key] = []
    result[key].append(value)


def sanitize(value: Any) -> Any:
    """Remove prohibited keys recursively, as express-mongo-sanitize does (in place)."""
    if isinstance(value, list):
        for item in value:
            sanitize(item)
    elif isinstance(value, dict):
        for key in list(value.keys()):
            if PROHIBITED_KEY.search(key):
                del value[key]
            else:
                sanitize(value[key])
    return value


def pagination(query: dict[str, Any]) -> tuple[int, int]:
    """page and limit exactly as getAllEmployees computes them."""
    page = max(1, js_parse_int(query.get("page")) or 1)
    limit = min(100, js_parse_int(query.get("limit")) or 50)
    return page, limit
