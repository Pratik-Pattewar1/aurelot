"""Typed application settings loaded from environment variables / backend/.env."""

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Silent Bid Network API"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    # --- Database (Supabase Postgres, Session pooler recommended) ---
    database_url: SecretStr
    db_pool_size: int = 5
    db_max_overflow: int = 5

    # --- Supabase Auth ---
    supabase_url: AnyHttpUrl
    # Only needed if the project still signs tokens with the legacy shared
    # secret (HS256). Projects using asymmetric signing keys leave this empty.
    supabase_jwt_secret: SecretStr | None = None
    jwt_audience: str = "authenticated"
    jwt_leeway_seconds: int = 30
    jwks_cache_seconds: int = 600

    # --- HTTP ---
    cors_origins: str = "http://localhost:3000"

    @field_validator("database_url")
    @classmethod
    def _use_asyncpg_driver(cls, value: SecretStr) -> SecretStr:
        """Accept the plain `postgresql://` URL Supabase shows and force asyncpg."""
        url = value.get_secret_value().strip()
        for prefix in ("postgresql+asyncpg://", "postgresql://", "postgres://"):
            if url.startswith(prefix):
                return SecretStr("postgresql+asyncpg://" + url[len(prefix):])
        raise ValueError("DATABASE_URL must start with postgresql://")

    @field_validator("supabase_jwt_secret", mode="before")
    @classmethod
    def _empty_secret_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value

    @property
    def supabase_base_url(self) -> str:
        return str(self.supabase_url).rstrip("/")

    @property
    def jwt_issuer(self) -> str:
        return f"{self.supabase_base_url}/auth/v1"

    @property
    def jwks_url(self) -> str:
        return f"{self.supabase_base_url}/auth/v1/.well-known/jwks.json"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
