"""Settings read from environment variables (the same names the Express backend uses)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLIENT_URL = "http://localhost:5173"
DEFAULT_PORT = 5000


def _strip_one_trailing_slash(value: str) -> str:
    # Express uses url.replace(/\/$/, ''): only one trailing slash is removed.
    return re.sub(r"/$", "", value)


def with_database_name(uri: str, database_name: str) -> str:
    """Return the URI with only its database name replaced (credentials and options kept)."""
    match = re.fullmatch(r"(mongodb(?:\+srv)?://[^/]*)(/[^?]*)?(\?.*)?", uri)
    if match is None:
        raise ValueError("MONGO_URI is not a mongodb:// or mongodb+srv:// URI")
    return f"{match.group(1)}/{database_name}{match.group(3) or ''}"


@dataclass(frozen=True)
class Settings:
    mongo_uri: str | None
    client_url: str
    port: int
    node_env: str

    @property
    def is_production(self) -> bool:
        return self.node_env == "production"

    @property
    def allowed_origins(self) -> list[str]:
        """CLIENT_URL may hold several comma-separated origins; trailing slashes are dropped."""
        return [
            _strip_one_trailing_slash(part.strip())
            for part in self.client_url.split(",")
        ]

    @classmethod
    def from_env(cls) -> Settings:
        # Like dotenv.config() in server.js: a .env file fills in only variables not already set.
        load_dotenv(BACKEND_ROOT / ".env", override=False)
        return cls(
            mongo_uri=os.environ.get("MONGO_URI") or None,
            client_url=os.environ.get("CLIENT_URL") or DEFAULT_CLIENT_URL,
            port=int(os.environ.get("PORT") or DEFAULT_PORT),
            node_env=os.environ.get("NODE_ENV") or "development",
        )
