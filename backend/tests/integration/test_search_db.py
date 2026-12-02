"""Smart search against the REAL database with the REAL local model (rolled back)."""

import os
from pathlib import Path

import pytest
from sqlalchemy import text

from app.ai.search import MODEL_NAME, Embedder, listing_text, text_hash, to_pgvector
from app.core.config import get_settings
from app.services.search import search
from tests.integration.test_services_db import STORAGE, _user, db  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]

EMBEDDER = Embedder(Path(get_settings().embeddings_cache_dir)) if os.getenv("RUN_DB_TESTS") == "1" else None
LOTS = [
    ("SRCH Antique brass pocket watch", "Watches", "A Victorian brass pocket watch with chain.", 800_000, "live", "2 days"),
    ("SRCH Vintage film camera", "Cameras", "A 1970s 35mm film camera with original lens.", 900_000, "live", "3 days"),
    ("SRCH Expensive medium format camera", "Cameras", "A medium format film camera body.", 5_000_000, "live", "3 days"),
    ("SRCH Handloom silk saree", "Textiles", "Hand-woven silk saree with zari border.", 1_200_000, "scheduled", "6 days"),
    ("SRCH Draft camera (hidden)", "Cameras", "Draft listing of a vintage camera.", 100_000, "draft", "3 days"),
    ("SRCH Cancelled camera", "Cameras", "A cancelled vintage camera listing.", 100_000, "cancelled", "3 days"),
]


async def _seed(db):
    admin = await _user(db, "admin")
    ids = {}
    for title, cat, desc, price, status, ends in LOTS:
        aid = await db.scalar(text(
            f"""insert into public.auctions (created_by, title, description, category, starting_price, start_time, end_time, status)
                values (:a, :t, :d, :c, :p, now() - interval '1 hour', now() + interval '{ends}',
                        cast(:s as public.auction_status)) returning id"""),
            {"a": admin, "t": title, "d": desc, "c": cat, "p": price, "s": status})
        body = listing_text(title, cat, None, desc)
        vec = EMBEDDER.embed([body])[0]
        await db.execute(text("""insert into public.auction_embeddings (auction_id, embedding, model, text_hash)
                                 values (:i, cast(:v as extensions.vector), :m, :h)"""),
                         {"i": aid, "v": to_pgvector(vec), "m": MODEL_NAME, "h": text_hash(body)})
        ids[title] = aid
    return ids


def titles(resp):
    return [i.title for i in resp.items if i.title.startswith("SRCH")]


async def test_semantic_match_with_price_filter(db):
    await _seed(db)
    r = await search(db, STORAGE, EMBEDDER, "old film cameras under ₹10,000")
    assert r.mode == "semantic"
    assert titles(r)[0] == "SRCH Vintage film camera"
    assert "SRCH Expensive medium format camera" not in titles(r)  # ₹50,000 > ₹10,000


async def test_meaning_not_keywords(db):
    await _seed(db)
    r = await search(db, STORAGE, EMBEDDER, "timepiece")  # word appears in no listing
    assert titles(r)[0] == "SRCH Antique brass pocket watch"


async def test_drafts_and_cancelled_never_returned(db):
    await _seed(db)
    r = await search(db, STORAGE, EMBEDDER, "vintage camera")
    assert not any("Draft" in t or "Cancelled" in t for t in titles(r))


async def test_status_and_deadline_filters(db):
    await _seed(db)
    upcoming = titles(await search(db, STORAGE, EMBEDDER, "upcoming silk saree"))
    assert upcoming == ["SRCH Handloom silk saree"]
    soon = titles(await search(db, STORAGE, EMBEDDER, "cameras ending this week"))
    assert "SRCH Handloom silk saree" not in soon


async def test_keyword_fallback_when_model_unavailable(db):
    await _seed(db)
    offline = Embedder(Path("unused"), enabled=False)
    r = await search(db, STORAGE, offline, "silk saree")
    assert r.mode == "keyword" and "SRCH Handloom silk saree" in titles(r)


async def test_response_contains_no_confidential_fields(db):
    await _seed(db)
    r = await search(db, STORAGE, EMBEDDER, "camera")
    dumped = r.model_dump_json()
    assert "reserve_price" not in dumped and "embedding" not in dumped


async def test_category_only_query_returns_only_that_category(db):
    await _seed(db)
    r = await search(db, STORAGE, EMBEDDER, "Find electronics currently available for bidding")
    assert all(i.category == "Electronics" for i in r.items)  # none seeded: empty, not "closest" noise


async def test_unrelated_query_returns_nothing_rather_than_noise(db):
    await _seed(db)
    r = await search(db, STORAGE, EMBEDDER, "garden lawnmower")
    assert titles(r) == []
