"""AI usage instrumentation and cost estimation.

Every provider call (and cache hit) is recorded in public.ai_usage with the token
counts the PROVIDER reported in its response usage metadata. Nothing is estimated
at record time; when a provider reports no usage the columns stay NULL.

Cost is an ESTIMATE at official list prices (Standard, paid tier). The actual bill
depends on the account's tier (the free tier is not charged) and is only known to
Google Cloud Billing. Models without a verified price are shown as "unavailable".
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)

STATUSES = {"ok", "cache_hit", "rate_limited", "quota_exhausted", "timeout", "upstream_error",
            "invalid_response", "rejected", "budget_blocked"}

PRICING_SOURCE = "https://ai.google.dev/gemini-api/docs/pricing"
PRICING_CHECKED = "2026-12-03"
RATE_LIMITS_SOURCE = "https://ai.google.dev/gemini-api/docs/rate-limits"


@dataclass(frozen=True)
class Price:
    input_per_m: float   # USD per 1M input tokens
    output_per_m: float  # USD per 1M output tokens (includes thinking tokens)
    valid_until: date | None = None


# Official Standard (paid-tier) list prices, verified on PRICING_CHECKED.
PRICES: dict[str, list[Price]] = {
    "gemini-3.8-flash": [Price(0.75, 3.75, date(2026, 12, 31)), Price(1.50, 7.50)],  # introductory, then standard
    "gemini-3.5-flash-lite": [Price(0.30, 2.50)],
}


def price_for(model: str, on: date) -> Price | None:
    for p in PRICES.get(model, []):
        if p.valid_until is None or on <= p.valid_until:
            return p
    return None


def estimate_usd(model: str, on: date, input_tokens: int, output_tokens: int) -> float | None:
    p = price_for(model, on)
    if p is None:
        return None
    return input_tokens / 1e6 * p.input_per_m + output_tokens / 1e6 * p.output_per_m


@dataclass
class UsageEvent:
    provider: str
    model: str
    task: str
    status: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: int | None = None
    retry_after_s: int | None = None
    quota_id: str | None = None
    rl_limit_requests: int | None = None
    rl_remaining_requests: int | None = None
    rl_reset_requests: str | None = None
    rl_limit_tokens: int | None = None
    rl_remaining_tokens: int | None = None


def from_usage_metadata(meta) -> dict:
    """Token counts exactly as the Gemini response reported them (None when absent)."""
    if meta is None:
        return {}
    get = lambda name: getattr(meta, name, None)  # noqa: E731
    return {"input_tokens": get("prompt_token_count"), "output_tokens": get("candidates_token_count"),
            "thinking_tokens": get("thoughts_token_count"), "total_tokens": get("total_token_count")}


def rate_limit_details(exc) -> tuple[int | None, str | None]:
    """RetryInfo.retryDelay and QuotaFailure quotaId from a Gemini 429, when the provider supplied them."""
    retry, quota = None, None
    details = getattr(exc, "details", None) or {}
    items = (details.get("error", {}) or {}).get("details", []) if isinstance(details, dict) else []
    for d in items if isinstance(items, list) else []:
        kind = str(d.get("@type", ""))
        if kind.endswith("RetryInfo"):
            m = re.match(r"^(\d+)(?:\.\d+)?s$", str(d.get("retryDelay", "")))
            retry = int(m.group(1)) if m else None
        elif kind.endswith("QuotaFailure"):
            for v in d.get("violations", []) or []:
                quota = str(v.get("quotaId") or v.get("quotaMetric") or "")[:200] or None
    return retry, quota


async def record(sessions: async_sessionmaker[AsyncSession] | None, event: UsageEvent) -> None:
    """Best effort: instrumentation must never break an AI feature."""
    if sessions is None:
        return
    try:
        async with sessions() as s:
            await s.execute(text(
                """insert into public.ai_usage (provider, model, task, status, input_tokens, output_tokens,
                                                thinking_tokens, total_tokens, latency_ms, retry_after_s, quota_id,
                                                rl_limit_requests, rl_remaining_requests, rl_reset_requests,
                                                rl_limit_tokens, rl_remaining_tokens)
                   values (:provider, :model, :task, :status, :input_tokens, :output_tokens,
                           :thinking_tokens, :total_tokens, :latency_ms, :retry_after_s, :quota_id,
                           :rl_limit_requests, :rl_remaining_requests, :rl_reset_requests,
                           :rl_limit_tokens, :rl_remaining_tokens)"""),
                {**event.__dict__, "model": event.model[:80], "task": event.task[:80],
                 "rl_reset_requests": (event.rl_reset_requests or None) and event.rl_reset_requests[:40]})
            await s.commit()
    except Exception:
        logger.warning("AI usage record failed (continuing)")
