"""Typed application settings loaded from environment variables / backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote, unquote

from pydantic import AnyHttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _encode_raw_at_in_password(rest: str) -> str:
    """Percent-encode an unescaped '@' inside the password of `user:pass@host/db`.

    Supabase passwords may contain '@'. Python's URL parser splits on the LAST
    '@', but asyncpg splits on the FIRST one and would treat part of the
    password as the hostname. Encoding makes both parsers agree.
    """
    netloc, slash, tail = rest.partition("/")
    userinfo, at, hostport = netloc.rpartition("@")
    if not at or "@" not in userinfo:
        return rest
    user, colon, password = userinfo.partition(":")
    return f"{user}{colon}{quote(unquote(password), safe='')}@{hostport}{slash}{tail}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Absolute path: works regardless of the current working directory.
        env_file=BACKEND_DIR / ".env",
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

    # --- Supabase Storage (backend only; bypasses Storage RLS) ---
    supabase_secret_key: SecretStr | None = None
    storage_bucket: str = "auction-images"

    # --- Sealed bids (AES-256-GCM keyring, backend only) ---
    # "1:<base64 32-byte key>[,2:<...>]". Old versions stay listed for decryption.
    bid_encryption_keys: SecretStr | None = None
    bid_active_key_version: int = 1

    # --- AI (Gemini; optional: every AI feature degrades gracefully without it) ---
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"  # first in the fallback chain; see app/ai/gemini.py
    ai_timeout_seconds: float = 30.0
    ai_cache_ttl_hours: int = 24 * 7
    ai_breaker_failures: int = 3          # consecutive failures that open the circuit
    ai_breaker_cooldown_seconds: int = 120

    # --- AI secondary provider: GroqCloud (OpenAI-compatible API; NOT xAI Grok) ---
    groq_api_key: SecretStr | None = None
    groq_text_model: str = "openai/gpt-oss-20b"     # verified: strict JSON-schema output
    groq_vision_model: str = "qwen/qwen3.8-27b"     # verified: image input + strict JSON-schema output
    # Free-usage protection (zero paid usage). Requests per day the app may send to each
    # provider; when reached the provider is skipped (template fallback). Unset = only the
    # provider's own 429 stops us; the Owner can also set a limit from the dashboard.
    gemini_daily_request_limit: int | None = None
    groq_daily_request_limit: int | None = None

    # --- Client IP behind a reverse proxy (e.g. Render: 1). 0 = use the socket peer. ---
    trusted_proxy_hops: int = 0
    # A header set (and overwritten) by the edge proxy in front of the API, trusted for the client IP
    # instead of X-Forwarded-For. Render public web services sit behind Cloudflare: use CF-Connecting-IP.
    # Empty = not used. Only set this when every request reaches the API through that proxy.
    trusted_client_ip_header: str = ""
    # --- Approximate registration location from IP (city/region/country only) ---
    geoip_enabled: bool = True
    geoip_url: str = "https://ipapi.co/{ip}/json/"

    # --- Google OAuth: HMAC key for the short-lived account-type intent (backend only) ---
    # Generate with: python scripts/generate_oauth_secret.py (appends to .env, never prints).
    # Empty = Google sign-in disabled (the intent endpoint answers 503).
    oauth_intent_secret: SecretStr | None = None
    oauth_intent_ttl_seconds: int = 600

    # --- Local semantic search (fastembed, no external API) ---
    embeddings_enabled: bool = True
    embeddings_cache_dir: str = str(BACKEND_DIR / ".cache" / "fastembed")

    # --- Auction lifecycle scheduler ---
    lifecycle_enabled: bool = True
    lifecycle_interval_seconds: int = 10
    # One reminder per auction to its bidders when this close to the end (0 disables).
    closing_reminder_hours: int = 24

    # --- Transactional email (Step 3) ---
    # log: render and record only (nothing leaves the server). sandbox: send through the provider
    # ONLY to EMAIL_SANDBOX_ALLOWLIST addresses. live: send to real recipients (production only;
    # refused on the isolated test database). See app/mail/modes.py.
    email_mode: Literal["log", "sandbox", "live"] = "log"
    email_worker_enabled: bool = True
    email_worker_interval_seconds: int = 15
    email_batch_size: int = 20
    email_max_attempts: int = 8
    email_from: str = "AURELOT <no-reply@example.invalid>"
    email_provider: Literal["resend"] = "resend"
    resend_api_key: SecretStr | None = None
    email_sandbox_allowlist: str = ""          # comma-separated addresses (sandbox mode only)
    email_token_secret: SecretStr | None = None  # signs unsubscribe links
    app_public_url: str = "http://localhost:3000"           # links inside emails
    api_public_url: str = "http://localhost:8000/api/v1"    # one-click unsubscribe endpoint
    email_preview_dir: str | None = None       # log mode only: write rendered previews here (dev/test)

    # --- HTTP ---
    cors_origins: str = "http://localhost:3000"

    @field_validator("database_url")
    @classmethod
    def _use_asyncpg_driver(cls, value: SecretStr) -> SecretStr:
        """Accept the plain `postgresql://` URL Supabase shows and force asyncpg."""
        url = value.get_secret_value().strip()
        for prefix in ("postgresql+asyncpg://", "postgresql://", "postgres://"):
            if url.startswith(prefix):
                return SecretStr("postgresql+asyncpg://" + _encode_raw_at_in_password(url[len(prefix):]))
        raise ValueError("DATABASE_URL must start with postgresql://")

    @field_validator("supabase_secret_key")
    @classmethod
    def _must_be_secret_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and value.get_secret_value().startswith("sb_publishable_"):
            raise ValueError("SUPABASE_SECRET_KEY must be a secret key, not the publishable key")
        return value

    @field_validator("supabase_jwt_secret", "supabase_secret_key", "bid_encryption_keys", "gemini_api_key",
                     "groq_api_key", "oauth_intent_secret", "gemini_daily_request_limit", "groq_daily_request_limit",
                     "resend_api_key", "email_token_secret", "email_preview_dir", mode="before")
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
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if self.app_env == "development" and "http://localhost:3001" not in origins:
            origins.append("http://localhost:3001")  # local verification server only; never in production
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
