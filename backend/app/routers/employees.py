"""``/api/employees`` routes."""

import math
from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from app.dependencies import EmployeeIdDep, EmployeeRepositoryDep
from app.errors import ApiError
from app.schemas.employee import (
    EmployeeIn,
    EmployeeListResponse,
    EmployeeResponse,
    ErrorResponse,
    MessageResponse,
)

router = APIRouter(prefix="/api/employees", tags=["employees"])

_MAX_PAGE_SIZE = 100

_ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse, "description": "Invalid input or employee ID"},
    404: {"model": ErrorResponse, "description": "Employee not found"},
    409: {"model": ErrorResponse, "description": "employeeId or email already exists"},
}


@router.get(
    "",
    response_model=EmployeeListResponse,
    response_model_exclude_none=True,
    summary="List employees (paginated)",
)
@router.get(
    "/", response_model=EmployeeListResponse, response_model_exclude_none=True, include_in_schema=False
)
async def list_employees(
    repo: EmployeeRepositoryDep,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, description="Page size (capped at 100)")] = 50,
) -> EmployeeListResponse:
    limit = min(limit, _MAX_PAGE_SIZE)
    documents, total = await repo.list(skip=(page - 1) * limit, limit=limit)
    return EmployeeListResponse.model_validate(
        {
            "count": len(documents),
            "total": total,
            "page": page,
            "pages": math.ceil(total / limit),
            "data": documents,
        }
    )


@router.get(
    "/{id}",
    response_model=EmployeeResponse,
    response_model_exclude_none=True,
    responses={400: _ERRORS[400], 404: _ERRORS[404]},
    summary="Get one employee",
)
async def get_employee(id: EmployeeIdDep, repo: EmployeeRepositoryDep) -> EmployeeResponse:  # noqa: A002
    document = await repo.get(id)
    if document is None:
        raise ApiError(404, "Employee not found")
    return EmployeeResponse.model_validate({"data": document})


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=EmployeeResponse,
    response_model_exclude_none=True,
    responses=_ERRORS,
    summary="Create an employee",
)
@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=EmployeeResponse,
    response_model_exclude_none=True,
    include_in_schema=False,
)
async def create_employee(payload: EmployeeIn, repo: EmployeeRepositoryDep) -> EmployeeResponse:
    document = await repo.create(payload.model_dump(by_alias=True, exclude_none=True))
    return EmployeeResponse.model_validate({"message": "Employee created successfully", "data": document})


@router.put(
    "/{id}",
    response_model=EmployeeResponse,
    response_model_exclude_none=True,
    responses=_ERRORS,
    summary="Update an employee",
)
async def update_employee(
    id: EmployeeIdDep,  # noqa: A002
    payload: EmployeeIn,
    repo: EmployeeRepositoryDep,
) -> EmployeeResponse:
    # Optional fields that were omitted stay untouched; null/"" clears them.
    changes = payload.model_dump(by_alias=True, include=payload.model_fields_set)
    document = await repo.update(id, changes)
    if document is None:
        raise ApiError(404, "Employee not found")
    return EmployeeResponse.model_validate({"message": "Employee updated successfully", "data": document})


@router.delete(
    "/{id}",
    response_model=MessageResponse,
    responses={400: _ERRORS[400], 404: _ERRORS[404]},
    summary="Delete an employee",
)
async def delete_employee(id: EmployeeIdDep, repo: EmployeeRepositoryDep) -> MessageResponse:  # noqa: A002
    if not await repo.delete(id):
        raise ApiError(404, "Employee not found")
    return MessageResponse(message="Employee deleted successfully")
