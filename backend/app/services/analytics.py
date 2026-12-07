"""Admin analytics: every number is computed here (SQL + Python).

Data rules:
  * Money figures come ONLY from auction_results (written at closure) and the
    public starting price. Live bids are never read; nothing is decrypted.
  * Participation uses counts (bids rows, bid_events metadata), never amounts.
  * The optional AI report receives ONLY these aggregates (no names, no ids,
    no per-bid data) and may only narrate them. A deterministic template is
    used when AI is unavailable.
"""

import json
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gemini import AIUnavailable, GeminiService


async def compute(session: AsyncSession) -> dict:
    q = lambda sql, **p: session.execute(text(sql), p)  # noqa: E731

    status = {r[0]: r[1] for r in (await q(
        "select status::text, count(*) from public.auctions group by 1")).all()}
    participation = (await q(
        """select count(*) as sealed_bids, count(distinct bidder_id) as distinct_bidders,
                  coalesce(round(avg(c)::numeric, 2), 0) as avg_bidders_per_auction
           from public.bids b
           left join (select auction_id, count(*) c from public.bids where withdrawn_at is null group by 1) x
             using (auction_id)
           where b.withdrawn_at is null  -- withdrawn bids are not participation in the outcome""")).mappings().one()
    revisions = await session.scalar(text(
        "select count(*) from public.bid_events where event in ('revised', 'resubmitted')"))

    outcomes = {r[0]: r[1] for r in (await q(
        "select outcome, count(*) from public.auction_results group by 1")).all()}
    closed_total = sum(outcomes.values())
    money = (await q(
        """select coalesce(sum(r.clearing_price), 0) as revenue,
                  coalesce(round(avg(r.clearing_price)), 0) as avg_clearing_price,
                  coalesce(round(avg(r.clearing_price::numeric / nullif(a.starting_price, 0)), 2), 0) as avg_uplift
           from public.auction_results r join public.auctions a on a.id = r.auction_id
           where r.outcome = 'winner'""")).mappings().one()

    categories = [dict(r) for r in (await q(
        """select a.category,
                  count(*) filter (where a.status <> 'draft') as published,
                  count(*) filter (where a.status = 'live') as live,
                  count(r.auction_id) as closed,
                  count(*) filter (where r.outcome = 'winner') as sold,
                  coalesce(sum(r.clearing_price) filter (where r.outcome = 'winner'), 0) as revenue,
                  coalesce(sum(r.total_bids), 0) as sealed_bids_closed
           from public.auctions a left join public.auction_results r on r.auction_id = a.id
           group by a.category order by published desc, a.category""")).mappings().all()]

    top = [dict(r) for r in (await q(
        """select a.id::text, a.title, a.category, a.starting_price, r.clearing_price, r.total_bids, r.finalized_at
           from public.auction_results r join public.auctions a on a.id = r.auction_id
           where r.outcome = 'winner' order by r.clearing_price desc limit 5""")).mappings().all()]

    activity = [{"day": str(r[0]), "events": r[1]} for r in (await q(
        """select d::date, coalesce(c, 0)
           from generate_series(current_date - 13, current_date, interval '1 day') d
           left join (select created_at::date as event_day, count(*) c from public.bid_events
                      where created_at >= current_date - 13 group by 1) e on e.event_day = d::date
           order by 1""")).all()]

    run = (await q(
        """select id, ran_at, samples, flagged from public.integrity_runs
           where not synthetic order by ran_at desc limit 1""")).mappings().one_or_none()
    integrity = {"last_run": None, "open_high": 0, "open_medium": 0}
    if run:
        counts = {r[0]: r[1] for r in (await q(
            """select risk_level, count(*) from public.integrity_flags
               where run_id = :r and review_status <> 'dismissed' group by 1""", r=run["id"])).all()}
        integrity = {"last_run": run["ran_at"].isoformat(), "pairs_analysed": run["samples"],
                     "open_high": counts.get("high", 0), "open_medium": counts.get("medium", 0)}

    published = sum(v for k, v in status.items() if k != "draft")
    return {
        "auctions": {"total": sum(status.values()), "published": published,
                     **{k: status.get(k, 0) for k in ("draft", "scheduled", "live", "closing", "closed", "cancelled")}},
        "participation": {"sealed_bids": participation["sealed_bids"], "distinct_bidders": participation["distinct_bidders"],
                          "avg_bidders_per_auction_with_bids": float(participation["avg_bidders_per_auction"]),
                          "revisions": revisions or 0},
        "completion": {"closed": closed_total, "sold": outcomes.get("winner", 0),
                       "reserve_not_met": outcomes.get("reserve_not_met", 0), "no_bids": outcomes.get("no_bids", 0),
                       "no_valid_bids": outcomes.get("no_valid_bids", 0),
                       "sell_through_rate": round(outcomes.get("winner", 0) / closed_total, 3) if closed_total else None},
        "revenue": {"total": int(money["revenue"]), "avg_clearing_price": int(money["avg_clearing_price"]),
                    "avg_clearing_vs_start": float(money["avg_uplift"]), "currency": "INR"},
        "categories": [{**c, "revenue": int(c["revenue"])} for c in categories],
        "top_auctions": [{**t, "finalized_at": t["finalized_at"].isoformat()} for t in top],
        "activity_14d": activity,
        "integrity": integrity,
    }


# ------------------------------------------------------------------ report --
class AnalyticsReportAI(BaseModel):
    headline: str
    highlights: list[str]
    concerns: list[str]
    recommendations: list[str]


class AnalyticsReport(AnalyticsReportAI):
    source: Literal["gemini", "template"]
    model: str | None = None
    cached: bool = False
    fallback_reason: str | None = None


PROMPT = """You write a short, factual performance report for the administrator of a charity silent-auction platform.
Use ONLY the JSON facts below. Do not invent numbers, names or trends that are not in the facts.
Money values are in paise (divide by 100 for rupees, write as ₹ with Indian digit grouping).
If a metric is zero or missing, say so plainly. Keep each list item to one sentence.
headline: one sentence. highlights: 2-4 items. concerns: 0-3 items (e.g. unsold lots, open integrity flags).
recommendations: 1-3 practical, non-financial-advice items.

FACTS:
"""


def _rupees(paise: int) -> str:
    return f"₹{paise / 100:,.0f}"


def template_report(facts: dict, reason: str) -> AnalyticsReport:
    a, c, p, r, i = facts["auctions"], facts["completion"], facts["participation"], facts["revenue"], facts["integrity"]
    highlights = [
        f"{a['published']} published auctions: {a['live']} live, {a['scheduled']} scheduled, {a['closed']} closed.",
        f"{p['sealed_bids']} sealed bids from {p['distinct_bidders']} distinct bidders ({p['revisions']} revisions).",
    ]
    if c["closed"]:
        highlights.append(f"{c['sold']} of {c['closed']} closed auctions sold, raising {_rupees(r['total'])}.")
    concerns = []
    if c["reserve_not_met"]:
        concerns.append(f"{c['reserve_not_met']} auction(s) closed without meeting the reserve price.")
    if c["no_bids"]:
        concerns.append(f"{c['no_bids']} auction(s) closed without any bids.")
    if i["open_high"] or i["open_medium"]:
        concerns.append(f"{i['open_high']} high and {i['open_medium']} medium integrity flags await review.")
    return AnalyticsReport(
        source="template", fallback_reason=reason,
        headline=f"{a['live']} auctions are live and {c['sold']} have sold so far.",
        highlights=highlights, concerns=concerns,
        recommendations=["Review open integrity flags before closing high-value auctions."] if (i["open_high"] or i["open_medium"])
        else ["Add photos and detailed descriptions to scheduled auctions to attract bidders."],
    )


async def report(ai: GeminiService, facts: dict) -> AnalyticsReport:
    try:
        result = await ai.generate_json(task="analytics_report.v1", schema=AnalyticsReportAI,
                                        prompt=PROMPT + json.dumps(facts, sort_keys=True, default=str),
                                        temperature=0.3, max_output_tokens=1200)
    except AIUnavailable as exc:
        return template_report(facts, exc.reason)
    return AnalyticsReport(**result.data.model_dump(), source="gemini", model=result.model, cached=result.cached)
