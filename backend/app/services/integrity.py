"""Integrity Monitor service: load metadata, run analysis, persist, review.

The ONLY bid-related columns read are event times, auction/bidder ids and the
keyed ip/ua fingerprints from bid_events. No amounts, ciphertexts or commitments.
"""

import json
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.ai import integrity as core
from app.core.errors import NotFoundError
from app.db.session import unit_of_work
from app.repositories import audit

MAX_FLAGS = 200

# Kept as a constant so a test can assert it never touches confidential columns.
LIVE_EVENTS_SQL = """
    select e.auction_id::text as auction_id, e.bidder_id::text as bidder_id,
           extract(epoch from e.created_at)::float8 as at, e.ip_hash as ip, e.ua_hash as ua
    from public.bid_events e
"""


class FlagReview(BaseModel):
    review_status: str = Field(pattern="^(open|dismissed|needs_follow_up)$")
    resolution_note: str | None = Field(default=None, max_length=1000)


def _run_analysis(events, auctions, created, labels=None):
    samples = core.build_samples(events, auctions, created)
    info = core.score(samples)
    metrics = core.evaluate(samples, labels) if labels else {}
    return samples, info, metrics


async def run(session: AsyncSession, *, synthetic: bool, admin_id: UUID) -> dict:
    names: dict[str, str] = {}
    closed: set[str] = set()
    if synthetic:
        events, auctions, created, labels = core.synthetic_dataset()
    else:
        labels = None
        rows = (await session.execute(text(LIVE_EVENTS_SQL))).mappings().all()
        events = [core.Event(r["auction_id"], r["bidder_id"], r["at"], r["ip"], r["ua"]) for r in rows]
        a_rows = (await session.execute(text(
            """select id::text, extract(epoch from start_time)::float8 s, extract(epoch from end_time)::float8 e,
                      status::text from public.auctions where id in (select distinct auction_id from public.bid_events)"""
        ))).all()
        auctions = {r[0]: core.AuctionWindow(r[1], r[2]) for r in a_rows}
        closed = {r[0] for r in a_rows if r[3] == "closed"}
        p_rows = (await session.execute(text(
            """select id::text, extract(epoch from created_at)::float8, full_name from public.profiles
               where id in (select distinct bidder_id from public.bid_events)"""
        ))).all()
        created = {r[0]: r[1] for r in p_rows}
        names = {r[0]: (r[2] or "Unnamed bidder") for r in p_rows}

    samples, info, metrics = await run_in_threadpool(_run_analysis, events, auctions, created, labels)
    graph = await run_in_threadpool(core.relationship_graph, events, samples, (lambda b: b) if synthetic else core.pseudonym)
    flagged = sorted((s for s in samples if s.risk_level != "low"), key=lambda s: -s.anomaly_score)[:MAX_FLAGS]

    async with unit_of_work(session):
        run_id = await session.scalar(text(
            """insert into public.integrity_runs (synthetic, model_version, ran_by, samples, flagged, metrics, graph)
               values (:syn, :mv, :by, :n, :f, cast(:m as jsonb), cast(:g as jsonb)) returning id"""),
            {"syn": synthetic, "mv": core.MODEL_VERSION, "by": admin_id, "n": len(samples), "f": len(flagged),
             "m": json.dumps({**metrics, **info}), "g": json.dumps(graph)})
        for s in flagged:
            if synthetic:
                label, aid, bid = f"{s.bidder_id} @ {s.auction_id} (synthetic)", None, None
            else:
                # Identities are pseudonymous while an auction is still running.
                label = names.get(s.bidder_id, "Unnamed bidder") if s.auction_id in closed else core.pseudonym(s.bidder_id)
                aid, bid = s.auction_id, s.bidder_id
            await session.execute(text(
                """insert into public.integrity_flags (run_id, synthetic, auction_id, bidder_id, subject_label, risk_level,
                                                      anomaly_score, indicators, features)
                   values (:r, :syn, :a, :b, :l, :rl, :sc, cast(:ind as jsonb), cast(:feat as jsonb))"""),
                {"r": run_id, "syn": synthetic, "a": aid, "b": bid, "l": label, "rl": s.risk_level,
                 "sc": s.anomaly_score, "ind": json.dumps(s.indicators), "feat": json.dumps(s.features)})
        await audit.record(session, actor_id=admin_id, action="integrity.run", entity_type="integrity_run",
                           entity_id=str(run_id), metadata={"synthetic": synthetic, "samples": len(samples), "flagged": len(flagged)})
    return await latest(session, synthetic=synthetic)


async def latest(session: AsyncSession, *, synthetic: bool) -> dict:
    run_row = (await session.execute(text(
        """select id, synthetic, model_version, ran_at, samples, flagged, metrics, graph
           from public.integrity_runs where synthetic = :syn order by ran_at desc limit 1"""), {"syn": synthetic})).mappings().one_or_none()
    if run_row is None:
        return {"run": None, "flags": []}
    flags = (await session.execute(text(
        """select f.id, f.subject_label, f.risk_level, f.anomaly_score, f.indicators, f.features, f.review_status::text,
                  f.resolution_note, f.reviewed_at, a.title as auction_title, a.status::text as auction_status
           from public.integrity_flags f left join public.auctions a on a.id = f.auction_id
           where f.run_id = :r order by f.anomaly_score desc"""), {"r": run_row["id"]})).mappings().all()
    return {"run": dict(run_row), "flags": [dict(f) for f in flags]}


async def review(session: AsyncSession, *, flag_id: UUID, admin_id: UUID, payload: FlagReview) -> dict:
    async with unit_of_work(session):
        row = await session.scalar(text(
            """update public.integrity_flags set review_status = cast(:st as public.integrity_review_status),
                      resolution_note = :note, reviewed_by = :by, reviewed_at = now()
               where id = :id returning id"""),
            {"st": payload.review_status, "note": payload.resolution_note, "by": admin_id, "id": flag_id})
        if row is None:
            raise NotFoundError("Flag not found")
        await audit.record(session, actor_id=admin_id, action="integrity.flag_reviewed", entity_type="integrity_flag",
                           entity_id=str(flag_id), metadata={"review_status": payload.review_status})
    return {"id": str(flag_id), "review_status": payload.review_status}
