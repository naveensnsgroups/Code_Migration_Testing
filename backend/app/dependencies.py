"""FastAPI dependencies shared by the routers."""

from typing import Annotated

from bson import ObjectId
from fastapi import Depends, Request

from app.errors import ApiError
from app.models.employee import COLLECTION_NAME
from app.repositories.employee_repository import EmployeeRepository


def get_employee_repository(request: Request) -> EmployeeRepository:
    """Build the repository for the database opened at application startup."""
    return EmployeeRepository(request.app.state.database[COLLECTION_NAME])


def parse_employee_id(id: str) -> ObjectId:  # noqa: A002 - the name is the URL path parameter
    """Validate the ``{id}`` path parameter as a MongoDB ObjectId."""
    if not ObjectId.is_valid(id):
        raise ApiError(400, "Invalid employee ID format")
    return ObjectId(id)


EmployeeRepositoryDep = Annotated[EmployeeRepository, Depends(get_employee_repository)]
EmployeeIdDep = Annotated[ObjectId, Depends(parse_employee_id)]
