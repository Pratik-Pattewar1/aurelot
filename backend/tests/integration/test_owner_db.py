"""Owner Dashboard figures against the REAL database (read-only; rolled back)."""

import json
import os

import pytest
from sqlalchemy import text

from app.services import owner_analytics
from tests.integration.test_services_db import db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def test_overview_matches_independent_counts(db):
    o = await owner_analytics.overview(db, None, 30, include_demo=True)
    q = lambda sql: db.scalar(text(sql))  # noqa: E731
    assert o["users"]["total"] == await q("select count(*) from public.profiles")
    assert o["auctions"]["total"] == await q("select count(*) from public.auctions")
    assert o["auctions"]["live"] == await q("select count(*) from public.auctions where status='live'")
    assert o["auctions"]["completed"] == await q("select count(*) from public.auctions where status='closed'")
    successful = sum(r["successful"] for r in o["auctions"]["results_by_currency"])
    assert successful == await q("select count(*) from public.auction_results where outcome='winner'")
    value = sum(int(r["winning_value"]) for r in o["auctions"]["results_by_currency"])
    assert value == await q("select coalesce(sum(clearing_price),0) from public.auction_results where outcome='winner'")
    assert o["traffic"]["views"] == await q("select count(*) from public.page_views where occurred_at >= now() - interval '30 days'")
    assert len(o["traffic"]["daily"]) == 30 and len(o["traffic"]["hourly"]) == 24
    assert o["revenue"]["available"] is False


async def test_demo_filter_excludes_catalogue_listings(db):
    real = await owner_analytics.overview(db, None, 30, include_demo=False)
    assert real["auctions"]["total"] == await db.scalar(text("select count(*) from public.auctions where catalog_key is null"))
    assert real["auctions"]["demo_listings"] == 0


async def test_overview_never_contains_sealed_bid_data(db):
    payload = json.dumps(await owner_analytics.overview(db, None, 365, include_demo=True), default=str)
    for col in ("ciphertext", "commitment", "nonce", "revealed_amount", "bidder_id", "email"):
        assert col not in payload
    live_bid_ids = [str(r) for r in (await db.execute(text(
        "select b.id from public.bids b join public.auctions a on a.id=b.auction_id where a.status='live'"))).scalars()]
    assert not any(i in payload for i in live_bid_ids)
