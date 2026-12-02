"""Admin analytics against the REAL database (rolled back)."""

import json
import os

import pytest
from sqlalchemy import text

from app.ai.gemini import GeminiService
from app.services import analytics
from tests.conftest import make_settings
from tests.integration.test_services_db import _user, db  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def _closed_auction(db, admin, *, start, clearing, outcome, bids):
    aid = await db.scalar(text(
        """insert into public.auctions (created_by, title, description, category, starting_price, start_time, end_time, status)
           values (:a, 'ANALYTICS lot', 'x', 'AnalyticsTest', :s, now() - interval '2 days', now() - interval '1 day', 'closing')
           returning id"""), {"a": admin, "s": start})
    await db.execute(text(
        """insert into public.auction_results (auction_id, clearing_price, total_bids, valid_bids, reserve_met, outcome)
           values (:a, :c, :n, :n, :m, :o)"""), {"a": aid, "c": clearing, "n": bids, "m": outcome == "winner", "o": outcome})
    await db.execute(text("update public.auctions set status = 'closed' where id = :a"), {"a": aid})
    return aid


async def test_post_closure_figures_are_computed_from_results(db):
    admin = await _user(db, "admin")
    before = await analytics.compute(db)
    await _closed_auction(db, admin, start=10_000, clearing=30_000, outcome="winner", bids=3)
    await _closed_auction(db, admin, start=10_000, clearing=None, outcome="reserve_not_met", bids=1)
    after = await analytics.compute(db)
    assert after["completion"]["closed"] == before["completion"]["closed"] + 2
    assert after["completion"]["sold"] == before["completion"]["sold"] + 1
    assert after["revenue"]["total"] == before["revenue"]["total"] + 30_000
    cat = next(c for c in after["categories"] if c["category"] == "AnalyticsTest")
    assert (cat["closed"], cat["sold"], cat["revenue"], cat["sealed_bids_closed"]) == (2, 1, 30_000, 4)


async def test_live_bids_contribute_counts_only(db):
    admin, bidder = await _user(db, "admin"), await _user(db)
    aid = await db.scalar(text(
        """insert into public.auctions (created_by, title, description, category, starting_price, start_time, end_time, status)
           values (:a, 'ANALYTICS live', 'x', 'AnalyticsLive', 100, now() - interval '1 hour', now() + interval '1 day', 'live')
           returning id"""), {"a": admin})
    await db.execute(text(
        """insert into public.bids (auction_id, bidder_id, ciphertext, iv, key_version, commitment)
           values (:a, :b, '\\x01', '\\x02', 1, repeat('d', 64))"""), {"a": aid, "b": bidder})
    facts = await analytics.compute(db)
    cat = next(c for c in facts["categories"] if c["category"] == "AnalyticsLive")
    assert cat["live"] == 1 and cat["revenue"] == 0 and cat["closed"] == 0  # nothing about the sealed amount
    assert facts["participation"]["sealed_bids"] >= 1


async def test_report_falls_back_to_template_and_uses_aggregates_only(db):
    admin = await _user(db, "admin")
    await _closed_auction(db, admin, start=10_000, clearing=30_000, outcome="winner", bids=3)
    facts = await analytics.compute(db)
    narrative_facts = {k: v for k, v in facts.items() if k != "top_auctions"}
    assert "ANALYTICS lot" not in json.dumps(narrative_facts, default=str)  # no titles/ids reach the AI
    r = await analytics.report(GeminiService(make_settings(), None), narrative_facts)
    assert r.source == "template" and r.fallback_reason == "not_configured" and r.highlights
