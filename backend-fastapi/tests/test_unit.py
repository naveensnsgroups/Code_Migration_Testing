"""Unit tests for the rules and helpers: no database, no HTTP."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.compat import cast_date, js_iso, js_length, js_parse_int, js_trim, js_type_name
from app.config import Settings, with_database_name
from app.query_params import pagination, parse_query, sanitize
from app.services.employees import pick_fields
from app.validation.employee_input import (
    issue_message,
    issue_tree,
    validate_employee_body,
)
from app.validation.employee_model import CastError, cast_dates, validation_messages

GOOD = {
    "fullName": "Asha Kumar",
    "employeeId": "EMP001",
    "email": "asha@snsgroups.com",
    "phone": "9876543210",
}


def messages_for(body: object) -> str:
    _, issues = validate_employee_body(body)
    return issue_message(issues)


# --- zod-equivalent request validation -------------------------------------------------


def test_valid_body_produces_no_issues_and_keeps_present_keys_only():
    data, issues = validate_employee_body({**GOOD, "address": None, "gender": ""})
    assert issues == []
    assert data == {**GOOD, "address": None, "gender": ""}


def test_empty_body_reports_each_required_field_in_schema_order():
    assert messages_for({}) == (
        "Full name is required, Employee ID is required, Email is required, Phone number is required"
    )


def test_array_body_is_rejected_at_root():
    _, issues = validate_employee_body([1])
    assert issue_tree(issues) == {"_errors": ["Expected object, received array"]}


def test_empty_required_string_reports_every_failing_check():
    assert messages_for({**GOOD, "email": "", "phone": ""}) == (
        "Email is required, Invalid email format, Email must end with @snsgroups.com domain, "
        "Phone number is required, Phone number must be exactly 10 digits"
    )


def test_blank_full_name_gives_both_messages():
    assert messages_for({**GOOD, "fullName": "   "}) == (
        "Full name is required, Full name must contain only letters and spaces (no numbers or special characters)"
    )


def test_wrong_types_use_zod_received_names_in_schema_order():
    body = {
        **GOOD,
        "fullName": 1,
        "employeeId": None,
        "email": True,
        "phone": ["x"],
        "dateOfBirth": 12,
        "address": {"a": 1},
        "gender": 5,
    }
    assert messages_for(body) == (
        "Expected string, received number, Expected string, received null, "
        "Expected string, received boolean, Expected string, received array, "
        "Expected string, received number, Expected 'Male' | 'Female' | 'Other' | '', received number, "
        "Expected string, received object"
    )


def test_unknown_enum_value_message():
    assert messages_for({**GOOD, "department": "Foo"}) == (
        "Invalid enum value. Expected 'IT' | 'HR' | 'Finance' | 'Marketing' | 'Operations' | "
        "'Sales' | 'Admin' | 'Other' | '', received 'Foo'"
    )


def test_empty_gender_and_department_pass_zod():
    data, issues = validate_employee_body({**GOOD, "gender": "", "department": ""})
    assert issues == [] and data["gender"] == "" and data["department"] == ""


@pytest.mark.parametrize(
    "email", ["a..b@snsgroups.com", "a@x.com", "a%b@snsgroups.com"]
)
def test_email_rules(email: str):
    assert messages_for({**GOOD, "email": email}) != ""


def test_email_is_trimmed_and_lowercased():
    data, issues = validate_employee_body({**GOOD, "email": "  Asha.K@SNSGROUPS.com "})
    assert issues == [] and data["email"] == "asha.k@snsgroups.com"


def test_phone_is_trimmed_before_the_digit_check():
    assert messages_for({**GOOD, "phone": "1234567890\n"}) == ""
    assert (
        messages_for({**GOOD, "phone": "12345 67890"})
        == "Phone number must be exactly 10 digits"
    )


def test_employee_id_must_be_upper_case_emp():
    assert messages_for({**GOOD, "employeeId": "emp1"}) == (
        "Employee ID must start with capital EMP followed by numbers (e.g. EMP001)"
    )


def test_address_and_position_length_limits_use_trimmed_text():
    assert (
        messages_for({**GOOD, "address": "x" * 501})
        == "Address cannot exceed 500 characters"
    )
    assert messages_for({**GOOD, "position": " " + "p" * 100 + " "}) == ""
    assert (
        messages_for({**GOOD, "position": "p" * 101})
        == "Position cannot exceed 100 characters"
    )


def test_issue_tree_matches_zod_format_shape():
    _, issues = validate_employee_body({"email": "", "fullName": "x"})
    tree = issue_tree(issues)
    assert list(tree) == ["_errors", "employeeId", "email", "phone"]
    assert tree["_errors"] == []
    assert tree["email"] == {
        "_errors": [
            "Email is required",
            "Invalid email format",
            "Email must end with @snsgroups.com domain",
        ]
    }


# --- mongoose-equivalent model rules ---------------------------------------------------


def test_model_length_and_enum_messages():
    values = {
        "fullName": "a" * 101,
        "employeeId": "EMP" + "1" * 18,
        "email": "a" * 140 + "@snsgroups.com",
        "gender": "",
        "department": "Foo",
    }
    assert validation_messages(values) == [
        "Full name cannot exceed 100 characters",
        "Employee ID cannot exceed 20 characters",
        "Email cannot exceed 150 characters",
        " is not a valid gender option",
        "Foo is not a valid department",
    ]


def test_model_skips_absent_and_null_fields():
    assert validation_messages({"gender": None, "address": None}) == []


def test_bad_dates_are_cast_errors_and_good_ones_are_cast():
    values, errors = cast_dates(
        {"dateOfBirth": "abc", "joinDate": "2020-01-01", "gender": "Male"}, cast_date
    )
    assert [str(e) for e in errors] == [
        'Cast to date failed for value "abc" (type string) at path "dateOfBirth"'
    ]
    assert isinstance(errors[0], CastError)
    assert values["joinDate"] == datetime(2020, 1, 1, tzinfo=timezone.utc)


def test_extreme_date_that_overflows_is_a_cast_error_not_a_crash():
    def overflowing_cast(_: object) -> datetime:
        raise OverflowError

    _, errors = cast_dates({"joinDate": "0001-01-01"}, overflowing_cast)
    assert [str(error) for error in errors] == [
        'Cast to date failed for value "0001-01-01" (type string) at path "joinDate"'
    ]


def test_pick_fields_drops_null_and_normalises_email():
    picked = pick_fields(
        {"fullName": " Asha ", "email": " A@SNSGROUPS.com", "address": None, "extra": 1}
    )
    assert picked == {"fullName": "Asha", "email": "a@snsgroups.com"}


# --- JavaScript-compatible helpers -----------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("1990-05-15", datetime(1990, 5, 15, tzinfo=timezone.utc)),
        ("1990-02-30", datetime(1990, 3, 2, tzinfo=timezone.utc)),
        (
            "1990-05-15T10:20:30.123+02:00",
            datetime(1990, 5, 15, 8, 20, 30, 123000, tzinfo=timezone.utc),
        ),
        (
            "1990-05-15T10:20:30Z",
            datetime(1990, 5, 15, 10, 20, 30, tzinfo=timezone.utc),
        ),
        ("2000", datetime(2000, 1, 1, tzinfo=timezone.utc)),
        ("05/15/1990", datetime(1990, 5, 15).astimezone()),
        (
            "12345678901234",
            datetime(1970, 1, 1, tzinfo=timezone.utc)
            + timedelta(milliseconds=12345678901234),
        ),
    ],
)
def test_cast_date_accepts_what_mongoose_accepts(text: str, expected: datetime):
    assert cast_date(text) == expected


@pytest.mark.parametrize(
    "text", ["abc", "1990-13-01", "1990-02-00", "1990-05-15T25:00", "nope"]
)
def test_cast_date_rejects_invalid(text: str):
    with pytest.raises(ValueError):
        cast_date(text)


def test_cast_date_empty_is_null():
    assert cast_date("") is None


def test_js_iso_pads_years_below_1000():
    assert (
        js_iso(datetime(500, 1, 2, tzinfo=timezone.utc)) == "0500-01-02T00:00:00.000Z"
    )


def test_js_iso_is_millisecond_utc():
    assert (
        js_iso(datetime(1990, 5, 15, 10, 20, 30, 5000, tzinfo=timezone.utc))
        == "1990-05-15T10:20:30.005Z"
    )


def test_js_parse_int_matches_parseint():
    assert js_parse_int(" 12px") == 12
    assert js_parse_int("-5") == -5
    assert js_parse_int("1e2") == 1
    assert js_parse_int("abc") is None
    assert js_parse_int(None) is None
    assert js_parse_int(["2", "3"]) == 2


def test_js_string_length_counts_utf16_units_and_trim_uses_js_whitespace():
    assert js_length("😀") == 2
    assert js_trim("\u00a0\ufeff x \u2028") == "x"
    assert js_type_name(1.5) == "number" and js_type_name(None) == "null"


# --- query string, sanitizer and pagination --------------------------------------------


def test_sanitizer_removes_dollar_and_dotted_keys():
    query = sanitize(parse_query("page[$gt]=2&a.b=3&limit=1"))
    assert query == {"page": {}, "limit": "1"}
    assert pagination(query) == (1, 1)


def test_repeated_and_bracket_list_parameters_follow_express():
    assert pagination(parse_query("page=2&page=3")) == (2, 50)
    assert pagination(parse_query("page[]=2&limit=5")) == (2, 5)


def test_pagination_defaults_and_clamps():
    assert pagination({}) == (1, 50)
    assert pagination({"page": "0", "limit": "500"}) == (1, 100)
    assert pagination({"page": "-3", "limit": "0"}) == (1, 50)


# --- configuration ---------------------------------------------------------------------


def test_database_name_is_replaced_and_options_kept():
    assert with_database_name(
        "mongodb+srv://u:p@cluster.example.net/personal_details_db?retryWrites=true",
        "hr_fastapi_test",
    ) == ("mongodb+srv://u:p@cluster.example.net/hr_fastapi_test?retryWrites=true")
    assert (
        with_database_name("mongodb://h:27017", "hr_fastapi_test")
        == "mongodb://h:27017/hr_fastapi_test"
    )


def test_database_name_rejects_a_non_mongodb_uri():
    with pytest.raises(ValueError):
        with_database_name("http://example.test/db", "hr_fastapi_test")


def test_client_url_list_strips_one_trailing_slash_per_origin():
    settings = Settings(
        mongo_uri=None,
        client_url="http://a.test/, http://b.test ",
        port=5000,
        node_env="x",
    )
    assert settings.allowed_origins == ["http://a.test", "http://b.test"]
