"""EMAIL_MODE safety guards. Fail closed: when in doubt, nothing is sent.

  log      render + record only. Nothing leaves the server. The default everywhere.
  sandbox  send through the provider ONLY to EMAIL_SANDBOX_ALLOWLIST addresses; every
           other recipient is held back (recorded, never delivered).
  live     send to real recipients. Allowed only when ALL of these hold:
             * APP_ENV=production
             * a provider API key is configured
             * EMAIL_FROM is a real sender (not the placeholder)
             * the database is NOT the isolated test project (aurelot_test.marker absent)
           Otherwise the application refuses to start the email worker.
"""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

PLACEHOLDER_DOMAIN = "example.invalid"


class EmailModeError(RuntimeError):
    """Raised at startup when the configured mode is unsafe for this environment."""


@dataclass(frozen=True)
class MailConfig:
    mode: str
    sender: str
    allowlist: frozenset[str]
    app_url: str
    api_url: str
    max_attempts: int
    preview_dir: str | None


def parse_allowlist(raw: str) -> frozenset[str]:
    return frozenset(a.strip().lower() for a in raw.split(",") if a.strip())


def static_problems(settings) -> list[str]:
    """Checks that need no database. Returns human-readable problems (never secret values)."""
    mode = settings.email_mode
    problems: list[str] = []
    if mode in ("sandbox", "live") and settings.resend_api_key is None:
        problems.append(f"EMAIL_MODE={mode} needs a provider API key")
    if mode == "sandbox" and not parse_allowlist(settings.email_sandbox_allowlist):
        problems.append("EMAIL_MODE=sandbox needs EMAIL_SANDBOX_ALLOWLIST")
    if mode == "live":
        if settings.app_env != "production":
            problems.append("EMAIL_MODE=live is only allowed with APP_ENV=production")
        if PLACEHOLDER_DOMAIN in settings.email_from:
            problems.append("EMAIL_MODE=live needs a real EMAIL_FROM sender")
        if settings.email_preview_dir:
            problems.append("EMAIL_PREVIEW_DIR is a development aid and is not allowed in live mode")
    if mode != "log" and settings.email_preview_dir:
        problems.append("EMAIL_PREVIEW_DIR is only allowed in log mode")
    return problems


async def is_test_database(session: AsyncSession) -> bool:
    return bool(await session.scalar(text("select to_regclass('aurelot_test.marker') is not null")))


async def validate(settings, session: AsyncSession) -> MailConfig:
    """Startup validation. Raises EmailModeError for any unsafe combination."""
    problems = static_problems(settings)
    if settings.email_mode == "live" and await is_test_database(session):
        problems.append("EMAIL_MODE=live is refused on the isolated test database")
    if problems:
        raise EmailModeError("; ".join(problems))
    return MailConfig(
        mode=settings.email_mode,
        sender=settings.email_from,
        allowlist=parse_allowlist(settings.email_sandbox_allowlist),
        app_url=settings.app_public_url.rstrip("/"),
        api_url=settings.api_public_url.rstrip("/"),
        max_attempts=max(1, settings.email_max_attempts),
        preview_dir=settings.email_preview_dir,
    )
