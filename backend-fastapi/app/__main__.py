"""Run the API: `python -m app` (listens on PORT, like server.js)."""

import asyncio
import logging
import sys

import uvicorn

from app.config import Settings
from app.database import create_client
from app.main import create_app

logger = logging.getLogger(__name__)


async def _can_connect(settings: Settings) -> bool:
    client = None
    try:
        client = create_client(settings.mongo_uri or "")
        await client.admin.command("ping")
    except Exception as exc:
        # Only the error type is logged: error messages can contain the connection host.
        logger.error("MongoDB Connection Error: %s", type(exc).__name__)
        return False
    finally:
        if client is not None:
            await client.close()
    return True


def main() -> None:
    settings = Settings.from_env()
    logging.basicConfig(level=logging.INFO)
    app = create_app(settings)  # exits when MONGO_URI is not set
    # Checked before the server starts, so a failed connection exits without a traceback.
    if not asyncio.run(_can_connect(settings)):
        sys.exit(1)
    # Like app.listen(PORT): all interfaces, and no Server header (Express sends none).
    uvicorn.run(
        app,
        host="0.0.0.0",  # noqa: S104
        port=settings.port,
        server_header=False,
    )


if __name__ == "__main__":
    main()
