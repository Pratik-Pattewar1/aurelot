"""Owner Dashboard figures. Aggregates only, computed from real rows.

Confidentiality: no sealed bid is ever read. Money figures come exclusively from
public.auction_results (written by the reveal engine after verified closure).
Bid activity by hour uses bid_events timestamps (metadata, no amounts).
Unavailable data (payments, provider quotas) is reported as unavailable.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import usage
from app.ai.gemini import GeminiService

IST = "Asia/Kolkata"
PACIFIC = ZoneInfo("America/Los_Angeles")


async def _rows(session: AsyncSession, sql: str, **params) -> list[dict]:
    return [dict(r) for r in (await session.execute(text(sql), params)).mappings().all()]


async def _one(session: AsyncSession, sql: str, **params) -> dict:
    return dict((await session.execute(text(sql), params)).mappings().one())


def next_pacific_midnight(now: datetime) -> datetime:
    local = now.astimezone(PACIFIC)
    nxt = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return nxt.astimezone(UTC)


async def overview(session: AsyncSession, ai: GeminiService | None, days: int, include_demo: bool) -> dict:
    p = {"days": days, "tz": IST, "demo": include_demo}
    since = "now() - make_interval(days => :days)"
    demo = "(:demo or a.catalog_key is null)"

    traffic = await _one(session, f"""
        select count(*) as views, count(distinct visitor_id) as visitors,
               count(*) filter (where signed_in) as signed_in_views
        from public.page_views where occurred_at >= {since}""", **p)
    daily = await _rows(session, f"""
        select to_char(d, 'YYYY-MM-DD') as day,
               (select count(*) from public.page_views v where (v.occurred_at at time zone :tz)::date = d) as views,
               (select count(distinct visitor_id) from public.page_views v where (v.occurred_at at time zone :tz)::date = d) as visitors,
               (select count(*) from public.profiles pr where (pr.created_at at time zone :tz)::date = d) as registrations,
               (select count(*) from public.profiles pr where (pr.created_at at time zone :tz)::date = d
                  and pr.role = 'bidder') as registrations_users,
               (select count(*) from public.profiles pr where (pr.created_at at time zone :tz)::date = d
                  and pr.role = 'admin') as registrations_admins
        from generate_series(((now() at time zone :tz) - make_interval(days => :days - 1))::date,
                             (now() at time zone :tz)::date, interval '1 day') d""", **p)
    hourly = await _rows(session, f"""
        select h as hour,
               (select count(*) from public.page_views v where v.occurred_at >= {since}
                  and extract(hour from v.occurred_at at time zone :tz) = h) as views,
               (select count(*) from public.bid_events e where e.created_at >= {since}
                  and extract(hour from e.created_at at time zone :tz) = h) as bid_events
        from generate_series(0, 23) h""", **p)
    top_routes = await _rows(session, f"""
        select route, count(*) as views, count(distinct visitor_id) as visitors
        from public.page_views where occurred_at >= {since} group by route order by views desc limit 8""", **p)
    referrers = await _rows(session, f"""
        select referrer, count(*) as views from public.page_views
        where occurred_at >= {since} and referrer is not null group by referrer order by views desc limit 5""", **p)

    users = await _one(session, f"""
        select count(*) as total,
               count(*) filter (where role = 'bidder') as bidders,
               count(*) filter (where role = 'admin') as admins,
               count(*) filter (where role = 'owner') as owners,
               count(*) filter (where created_at >= {since}) as new_in_range,
               (select count(*) from auth.users u where u.last_sign_in_at >= now() - interval '7 days') as active_7d,
               (select count(*) from auth.users u where u.last_sign_in_at >= now() - interval '30 days') as active_30d,
               (select count(distinct bidder_id) from public.bid_events e where e.created_at >= {since}) as bidders_active
        from public.profiles""", **p)
    monthly = await _rows(session, """
        select to_char(m, 'YYYY-MM') as month,
               (select count(*) from public.profiles pr
                 where date_trunc('month', pr.created_at at time zone :tz) = m) as registrations,
               (select count(*) from public.profiles pr
                 where date_trunc('month', pr.created_at at time zone :tz) = m and pr.role = 'bidder') as users,
               (select count(*) from public.profiles pr
                 where date_trunc('month', pr.created_at at time zone :tz) = m and pr.role = 'admin') as admins
        from generate_series(date_trunc('month', now() at time zone :tz) - interval '11 months',
                             date_trunc('month', now() at time zone :tz), interval '1 month') m""", **p)

    auctions = await _one(session, f"""
        select count(*) as total,
               count(*) filter (where a.status = 'draft') as draft,
               count(*) filter (where a.status = 'scheduled') as upcoming,
               count(*) filter (where a.status = 'live') as live,
               count(*) filter (where a.status = 'closing') as closing,
               count(*) filter (where a.status = 'closed') as completed,
               count(*) filter (where a.status = 'cancelled') as cancelled,
               count(*) filter (where a.created_at >= {since}) as created_in_range,
               count(*) filter (where a.catalog_key is not null) as demo_listings
        from public.auctions a where {demo}""", **p)
    results = await _rows(session, f"""
        select a.currency, count(*) filter (where r.outcome = 'winner') as successful,
               count(*) filter (where r.outcome = 'reserve_not_met') as reserve_not_met,
               count(*) filter (where r.outcome = 'no_valid_bids') as no_valid_bids,
               count(*) filter (where r.outcome = 'no_bids') as no_bids,
               count(*) as finalised, coalesce(sum(r.clearing_price) filter (where r.outcome = 'winner'), 0) as winning_value
        from public.auction_results r join public.auctions a on a.id = r.auction_id
        where a.status = 'closed' and {demo} group by a.currency""", **p)

    ai_rows = await _rows(session, f"""
        select provider, model, (occurred_at at time zone 'UTC')::date as day,
               count(*) filter (where status <> 'cache_hit') as requests,
               count(*) filter (where status = 'ok') as ok,
               count(*) filter (where status = 'cache_hit') as cache_hits,
               count(*) filter (where status in ('rate_limited', 'quota_exhausted')) as throttled,
               count(*) filter (where status not in ('ok', 'cache_hit')) as errors,
               sum(input_tokens) as input_tokens, sum(output_tokens) as output_tokens,
               sum(thinking_tokens) as thinking_tokens, sum(total_tokens) as total_tokens,
               avg(latency_ms) filter (where status = 'ok') as avg_latency_ms
        from public.ai_usage where occurred_at >= {since} group by 1, 2, 3""", **p)
    by_model: dict[tuple[str, str], dict] = {}
    for r in ai_rows:
        key = (r["provider"], r["model"])
        m = by_model.setdefault(key, {"provider": r["provider"], "model": r["model"], "requests": 0, "ok": 0,
                                      "cache_hits": 0, "throttled": 0, "errors": 0, "input_tokens": 0,
                                      "output_tokens": 0, "thinking_tokens": 0, "total_tokens": 0,
                                      "estimated_cost_usd": 0.0, "price_known": True, "_lat": []})
        for k in ("requests", "ok", "cache_hits", "throttled", "errors"):
            m[k] += r[k]
        for k in ("input_tokens", "output_tokens", "thinking_tokens", "total_tokens"):
            m[k] += int(r[k] or 0)
        if r["avg_latency_ms"] is not None:
            m["_lat"].append(float(r["avg_latency_ms"]))
        if r["provider"] == "gemini" and (r["input_tokens"] or r["output_tokens"]):
            cost = usage.estimate_usd(r["model"], r["day"], int(r["input_tokens"] or 0),
                                      int(r["output_tokens"] or 0) + int(r["thinking_tokens"] or 0))
            if cost is None:
                m["price_known"] = False
            else:
                m["estimated_cost_usd"] += cost
    models = []
    for m in by_model.values():
        lat = m.pop("_lat")
        m["avg_latency_ms"] = round(sum(lat) / len(lat)) if lat else None
        m["estimated_cost_usd"] = round(m["estimated_cost_usd"], 6) if m["price_known"] else None
        models.append(m)
    models.sort(key=lambda m: (m["provider"] != "gemini", -m["requests"]))
    throttle_events = await _rows(session, """
        select occurred_at, model, status, retry_after_s, quota_id from public.ai_usage
        where status in ('rate_limited', 'quota_exhausted') order by occurred_at desc limit 10""")

    now = datetime.now(UTC)
    def model_rows(svc, chain):
        snap = svc.breakers.snapshot() if svc else {}
        return [{"model": m, "position": i + 1, "state": snap.get(m, "closed"),
                 "price": (lambda pr: None if pr is None else {"input_per_m": pr.input_per_m, "output_per_m": pr.output_per_m})(
                     usage.price_for(m, now.date()))} for i, m in enumerate(chain)]

    gem = getattr(ai, "gemini", ai)
    groq = getattr(ai, "groq", None)
    providers = [
        {"provider": "gemini", "label": "Google Gemini", "role": "primary", "configured": bool(gem and gem.configured),
         "models": model_rows(gem, gem.chain if gem else ())},
        {"provider": "groq", "label": "GroqCloud", "role": "secondary", "configured": bool(groq and groq.configured),
         "models": model_rows(groq, groq.chain) if groq else [],
         "note": "Image tasks use the vision model, text tasks the text model; both verified for strict JSON output."},
    ]
    return {
        "generated_at": now, "range_days": days, "include_demo": include_demo, "timezone": IST,
        "traffic": {**traffic, "daily": daily, "hourly": hourly, "top_routes": top_routes, "referrers": referrers,
                    "peak_hour": max(hourly, key=lambda h: h["views"])["hour"] if traffic["views"] else None,
                    "tracking": "First-party, anonymous; Do-Not-Track honoured. Collected since migration 015."},
        "users": {**users, "daily": [{"day": d["day"], "registrations": d["registrations"],
                                      "users": d["registrations_users"], "admins": d["registrations_admins"]}
                                     for d in daily],
                  "monthly": monthly},
        "auctions": {**auctions, "results_by_currency": results},
        "revenue": {"available": False,
                    "reason": "No payment gateway is integrated, so no money has been collected. "
                              "Winning bid value is what winners pledged to pay, not money received."},
        "ai": {
            "providers": providers, "usage": models, "throttle_events": throttle_events,
            "pricing": {"basis": "List-price equivalent in USD: what this usage WOULD cost at Google's official Standard "
                                 "(paid-tier) prices. It is not a bill: free-tier usage is not charged. GroqCloud list "
                                 "prices are not verified here, so GroqCloud shows no estimate.",
                        "currency": "USD", "source": usage.PRICING_SOURCE, "checked": usage.PRICING_CHECKED,
                        "billed_amount": None,
                        "billed_note": "Billing data unavailable: neither provider exposes billing through the API keys "
                                       "used by this app. Check Google AI Studio / Cloud Billing and the GroqCloud console."},
            "rate_limits": {"limits": None,
                            "limits_note": "Per-project limits depend on the account tier and are not exposed by the "
                                           "Gemini API; see AI Studio's usage page.",
                            "daily_reset_at": next_pacific_midnight(now),
                            "daily_reset_rule": "Requests-per-day quotas reset at midnight Pacific time.",
                            "source": usage.RATE_LIMITS_SOURCE},
        },
    }
