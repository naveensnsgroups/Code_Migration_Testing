"""Application settings, loaded from environment variables / a local ``.env`` file."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Every value can be overridden via the environment."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # MongoDB connection string. Kept as SecretStr so it never leaks into logs/reprs.
    mongo_uri: SecretStr
    # Only needed when the URI does not name a database.
    mongo_db_name: str | None = None

    environment: Literal["development", "production", "test"] = "development"

    # Comma-separated list of allowed browser origins (``*`` allows any origin).
    client_url: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    @field_validator("client_url", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()  # mongo_uri is read from the environment
