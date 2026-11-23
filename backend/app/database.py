"""MongoDB connection lifecycle (PyMongo async driver)."""

import logging
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.config import Settings

logger = logging.getLogger(__name__)


async def connect(
    settings: Settings,
) -> tuple[AsyncMongoClient[dict[str, Any]], AsyncDatabase[dict[str, Any]]]:
    """Open the client and verify the server is reachable.

    Raises on failure so the application refuses to start without a database.
    """
    client: AsyncMongoClient[dict[str, Any]] = AsyncMongoClient(
        settings.mongo_uri.get_secret_value(), tz_aware=True
    )
    try:
        await client.admin.command("ping")
        database = client.get_default_database(default=settings.mongo_db_name)
    except Exception:
        await client.close()
        raise
    logger.info("MongoDB connected (database: %s)", database.name)
    return client, database
