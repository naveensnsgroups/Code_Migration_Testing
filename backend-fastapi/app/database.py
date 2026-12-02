"""MongoDB connection (PyMongo async client) and the collection layout Mongoose used."""

from __future__ import annotations

import logging

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

logger = logging.getLogger(__name__)

# Mongoose model 'Employee' stored in the collection named 'HR' (third argument of mongoose.model).
EMPLOYEE_COLLECTION = "HR"
# Mongoose connects to a database called 'test' when the URI names none.
FALLBACK_DATABASE = "test"


def create_client(uri: str) -> AsyncMongoClient:
    # tz_aware: BSON dates come back as UTC-aware datetimes, as Mongoose returns Date objects.
    return AsyncMongoClient(uri, tz_aware=True)


def get_database(client: AsyncMongoClient) -> AsyncDatabase:
    return client.get_default_database(default=FALLBACK_DATABASE)


async def ensure_indexes(db: AsyncDatabase) -> None:
    """Create the unique indexes Mongoose builds from `unique: true` in the schema."""
    collection = db[EMPLOYEE_COLLECTION]
    try:
        await collection.create_index(
            [("employeeId", 1)], unique=True, name="employeeId_1"
        )
        await collection.create_index([("email", 1)], unique=True, name="email_1")
    except Exception as exc:  # Mongoose logs index errors and keeps running; so do we.
        logger.error("Employee index creation failed: %s", type(exc).__name__)
