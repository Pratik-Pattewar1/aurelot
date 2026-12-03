"""AI provider quotas: free-usage protection, progress status and threshold alerts.

Denominators are NEVER invented. A provider's daily request limit comes from, in
order of strictness (the smallest known value is enforced):
  * the Owner's configured value (ai_quota_settings)      -> "owner_configured"
  * an environment ceiling (*_DAILY_REQUEST_LIMIT)          -> "env_configured"
  * GroqCloud's own x-ratelimit-limit-requests header (RPD)  -> "provider_reported"
Gemini does not expose per-project limits through its API, so without a configured
value its quota is "unavailable" and no percentage is shown.

Windows: Gemini requests-per-day reset at midnight Pacific time (documented).
GroqCloud reports its RPD as a continuously replenishing limit; we count a rolling
24-hour window and show the provider's own reset timer.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.repositories import bids as bid_repo

PACIFIC = ZoneInfo("America/Los_Angeles")
THRESHOLDS = (70, 85, 95, 100)
COUNTED = "status not in ('cache_hit', 'budget_blocked')"


def window_start(provider: str, now: datetime) -> datetime:
    if provider == "gemini":
        local = now.astimezone(PACIFIC).replace(hour=0, minute=0, second=0, microsecond=0)
        return local.astimezone(UTC)
    return now - timedelta(hours=24)


def next_gemini_reset(now: datetime) -> datetime:
    return (now.astimezone(PACIFIC) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def level(percent: float | None) -> str:
    if percent is None:
        return "unknown"
    return ("exhausted" if percent >= 100 else "critical" if percent >= 95 else "high" if percent >= 85
            else "warning" if percent >= 70 else "ok")


async def _limit(session: AsyncSession, settings: Settings, provider: str, since: datetime) -> tuple[int | None, str | None, dict]:
    owner = (await session.execute(text(
        "select daily_request_limit, note, updated_at from public.ai_quota_settings where provider=:p"),
        {"p": provider})).mappings().one_or_none()
    candidates: list[tuple[int, str]] = []
    if owner and owner["daily_request_limit"]:
        candidates.append((owner["daily_request_limit"], "owner_configured"))
    env = settings.gemini_daily_request_limit if provider == "gemini" else settings.groq_daily_request_limit
    if env:
        candidates.append((env, "env_configured"))
    reported = None
    if provider == "groq":
        reported = (await session.execute(text(
            """select rl_limit_requests, rl_remaining_requests, rl_reset_requests, rl_limit_tokens, rl_remaining_tokens,
                      occurred_at from public.ai_usage
               where provider='groq' and rl_limit_requests is not null order by id desc limit 1"""))).mappings().one_or_none()
        if reported and reported["occurred_at"] >= since:
            candidates.append((reported["rl_limit_requests"], "provider_reported"))
    limit, source = min(candidates) if candidates else (None, None)
    return limit, source, {"owner_setting": dict(owner) if owner else None, "provider_headers": dict(reported) if reported else None}


async def used(session: AsyncSession, provider: str, since: datetime) -> int:
    return int(await session.scalar(text(
        f"select count(*) from public.ai_usage where provider=:p and occurred_at >= :s and {COUNTED}"),
        {"p": provider, "s": since}) or 0)


async def blocked(sessions: async_sessionmaker[AsyncSession] | None, settings: Settings, provider: str) -> bool:
    """True when the free-usage ceiling is reached (or GroqCloud reports 0 requests left)."""
    if sessions is None:
        return False
    now = datetime.now(UTC)
    since = window_start(provider, now)
    async with sessions() as s:
        limit, _, extra = await _limit(s, settings, provider, since)
        if limit is not None and await used(s, provider, since) >= limit:
            return True
        hdr = extra["provider_headers"]
        if provider == "groq" and hdr and hdr["rl_remaining_requests"] == 0 and hdr["occurred_at"] >= now - timedelta(minutes=5):
            return True
    return False


async def check_alerts(sessions: async_sessionmaker[AsyncSession] | None, settings: Settings, provider: str) -> None:
    """Notify the Owner once per provider/day/threshold (70/85/95/100%) of a REAL denominator."""
    if sessions is None:
        return
    now = datetime.now(UTC)
    since = window_start(provider, now)
    try:
        async with sessions() as s:
            limit, source, _ = await _limit(s, settings, provider, since)
            if not limit:
                return
            n = await used(s, provider, since)
            pct = n * 100 / limit
            owner = await s.scalar(text("select id from public.profiles where role='owner'"))
            for t in THRESHOLDS:
                if pct < t or owner is None:
                    continue
                inserted = await s.scalar(text(
                    """insert into public.ai_quota_alerts (provider, day, threshold) values (:p, :d, :t)
                       on conflict do nothing returning threshold"""),
                    {"p": provider, "d": since.astimezone(PACIFIC).date() if provider == "gemini" else now.date(), "t": t})
                if inserted:
                    await bid_repo.insert_notification(s, owner, "ai.quota_threshold", {
                        "provider": provider, "threshold": t, "used": n, "limit": limit, "limit_source": source})
            await s.commit()
    except Exception:
        return  # alerts must never break an AI feature


async def configure(session: AsyncSession, owner_id: UUID, provider: str, limit: int | None, note: str | None) -> None:
    await session.execute(text(
        """insert into public.ai_quota_settings (provider, daily_request_limit, note, updated_by, updated_at)
           values (:p, :l, :n, :o, now())
           on conflict (provider) do update set daily_request_limit = excluded.daily_request_limit,
             note = excluded.note, updated_by = excluded.updated_by, updated_at = now()"""),
        {"p": provider, "l": limit, "n": note, "o": owner_id})
    await session.execute(text(
        """insert into public.audit_logs (actor_id, action, entity_type, entity_id, metadata)
           values (:o, 'ai.quota_configured', 'ai_provider', :p, jsonb_build_object('daily_request_limit', cast(:l as integer)))"""),
        {"o": owner_id, "p": provider, "l": limit})
    await session.commit()


async def status(session: AsyncSession, settings: Settings) -> dict:
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    out = []
    for provider, role, configured in (("gemini", "primary", settings.gemini_api_key is not None),
                                       ("groq", "secondary", settings.groq_api_key is not None)):
        since = window_start(provider, now)
        limit, source, extra = await _limit(session, settings, provider, since)
        n = await used(session, provider, since)
        agg = (await session.execute(text(f"""
            select count(*) filter (where {COUNTED} and occurred_at >= :m) as month_requests,
                   coalesce(sum(input_tokens) filter (where occurred_at >= :s), 0) as input_tokens_window,
                   coalesce(sum(output_tokens) filter (where occurred_at >= :s), 0) as output_tokens_window,
                   coalesce(sum(total_tokens) filter (where occurred_at >= :m), 0) as total_tokens_month,
                   count(*) filter (where status in ('rate_limited','quota_exhausted') and occurred_at >= :s) as throttled_window,
                   count(*) filter (where status not in ('ok','cache_hit','budget_blocked') and occurred_at >= :s) as errors_window,
                   count(*) filter (where status = 'budget_blocked' and occurred_at >= :s) as blocked_window
            from public.ai_usage where provider = :p"""), {"p": provider, "s": since, "m": month_start})).mappings().one()
        recent = (await session.execute(text(
            """select occurred_at, model, status, retry_after_s, quota_id from public.ai_usage
               where provider=:p and status not in ('ok','cache_hit') order by id desc limit 5"""), {"p": provider})).mappings().all()
        hdr = extra["provider_headers"]
        app_requests = n
        if source == "provider_reported" and hdr and hdr["rl_remaining_requests"] is not None:
            # GroqCloud's own count for the whole organisation (x-ratelimit-limit/remaining-requests = RPD),
            # as of its latest response. More complete than counting only this app's requests.
            n = max(limit - hdr["rl_remaining_requests"], 0)
        percent = round(n * 100 / limit, 1) if limit else None
        out.append({
            "provider": provider, "label": "Google Gemini" if provider == "gemini" else "GroqCloud", "role": role,
            "configured": configured,
            "window": ("Per day, Pacific time (Google documents requests-per-day resets at midnight Pacific)"
                       if provider == "gemini" else
                       "Requests per day (RPD) as reported by GroqCloud; it replenishes continuously, so the provider's "
                       "reset timer is the time until the daily allowance is fully restored"),
            "requests_used": n, "app_requests_in_window": app_requests,
            "daily_request_limit": limit, "limit_source": source,
            "remaining": (max(limit - n, 0) if limit else None), "percent": percent, "level": level(percent),
            "next_reset": next_gemini_reset(now) if provider == "gemini" else None,
            "provider_reset_timer": hdr["rl_reset_requests"] if hdr else None,
            "provider_reported": ({"requests_per_day": hdr["rl_limit_requests"], "remaining_requests": hdr["rl_remaining_requests"],
                                   "tokens_per_minute": hdr["rl_limit_tokens"], "remaining_tokens": hdr["rl_remaining_tokens"],
                                   "observed_at": hdr["occurred_at"]} if hdr else None),
            "owner_setting": extra["owner_setting"],
            **dict(agg), "recent_errors": [dict(r) for r in recent],
        })
    return {
        "generated_at": now, "providers": out,
        "policy": ("Zero paid usage: only the configured models are used (never upgraded automatically). A provider is "
                   "skipped once its known daily limit is reached, and the template fallback is used instead. Neither "
                   "provider's API reports whether usage is billed; check billing in Google AI Studio / GroqCloud console."),
    }
