"""Employee data model: collection name, enumerations and index definitions.

Documents are stored with camelCase keys, exactly as the previous Mongoose model
wrote them, so existing data in the ``HR`` collection stays readable.
"""

from enum import StrEnum

from pymongo import ASCENDING, IndexModel

COLLECTION_NAME = "HR"


class Gender(StrEnum):
    MALE = "Male"
    FEMALE = "Female"
    OTHER = "Other"


class Department(StrEnum):
    IT = "IT"
    HR = "HR"
    FINANCE = "Finance"
    MARKETING = "Marketing"
    OPERATIONS = "Operations"
    SALES = "Sales"
    ADMIN = "Admin"
    OTHER = "Other"


# Unique indexes backing the 409 Conflict responses (Mongoose created these via ``unique: true``).
EMPLOYEE_INDEXES = [
    IndexModel([("employeeId", ASCENDING)], unique=True, name="employeeId_1"),
    IndexModel([("email", ASCENDING)], unique=True, name="email_1"),
]
