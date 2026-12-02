"""Employee endpoints under /api/employees (backend/routes/employeeRoutes.js).

Every path is also registered with its trailing slash: Express matches both forms and
the frontend calls /api/employees/ for the list.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pymongo.asynchronous.database import AsyncDatabase

from app.errors import ApiError, ExpressJSONResponse
from app.query_params import pagination, parse_query, sanitize
from app.services import employees as services
from app.validation.employee_input import (
    issue_message,
    issue_tree,
    validate_employee_body,
)

router = APIRouter(prefix="/api/employees")


def get_db(request: Request) -> AsyncDatabase:
    return request.app.state.db


async def validated_employee_body(request: Request) -> dict[str, Any]:
    """Validate the JSON body with the zod rules; runs before the handler, as the middleware did."""
    data, issues = validate_employee_body(request.state.json_body)
    if issues:
        raise ApiError(400, issue_message(issues), errors=issue_tree(issues))
    return data


Db = Annotated[AsyncDatabase, Depends(get_db)]
ValidBody = Annotated[dict[str, Any], Depends(validated_employee_body)]


@router.get("/")
@router.get("", include_in_schema=False)
async def list_employees(request: Request, db: Db) -> ExpressJSONResponse:
    query = sanitize(parse_query(request.scope["query_string"].decode("latin-1")))
    page, limit = pagination(query)
    records, total, pages = await services.list_employees(db, page, limit)
    return ExpressJSONResponse(
        {
            "success": True,
            "count": len(records),
            "total": total,
            "page": page,
            "pages": pages,
            "data": [record.to_json() for record in records],
        }
    )


@router.post("/", status_code=201)
@router.post("", status_code=201, include_in_schema=False)
async def create_employee(data: ValidBody, db: Db) -> ExpressJSONResponse:
    record = await services.create_employee(db, data)
    return ExpressJSONResponse(
        {
            "success": True,
            "message": "Employee created successfully",
            "data": record.to_json(),
        },
        status_code=201,
    )


@router.get("/{employee_id}")
@router.get("/{employee_id}/", include_in_schema=False)
async def get_employee(employee_id: str, db: Db) -> ExpressJSONResponse:
    record = await services.get_employee(db, employee_id)
    return ExpressJSONResponse({"success": True, "data": record.to_json()})


@router.put("/{employee_id}")
@router.put("/{employee_id}/", include_in_schema=False)
async def update_employee(
    employee_id: str, data: ValidBody, db: Db
) -> ExpressJSONResponse:
    record = await services.update_employee(db, employee_id, data)
    return ExpressJSONResponse(
        {
            "success": True,
            "message": "Employee updated successfully",
            "data": record.to_json(),
        }
    )


@router.delete("/{employee_id}")
@router.delete("/{employee_id}/", include_in_schema=False)
async def delete_employee(employee_id: str, db: Db) -> ExpressJSONResponse:
    await services.delete_employee(db, employee_id)
    return ExpressJSONResponse(
        {"success": True, "message": "Employee deleted successfully"}
    )
