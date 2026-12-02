"""Deterministic natural-language query parsing (no model, no network)."""

from datetime import UTC, datetime

import pytest

from app.ai.search import parse_query

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)  # a Wednesday


def test_example_vintage_cameras_under_10000_this_week():
    p = parse_query("Find vintage cameras under ₹10,000 ending this week.", NOW)
    assert p.max_price == 1_000_000 and p.min_price is None
    assert p.ending_before is not None and p.ending_before > NOW
    assert p.ending_before.astimezone().date() >= NOW.date()
    assert p.statuses == ("live",) and p.categories == ["Cameras"]
    assert "vintage" in p.text and "cameras" in p.text and "10" not in p.text


def test_example_handmade_textiles_and_collectibles():
    p = parse_query("Show handmade textiles and collectibles.", NOW)
    assert set(p.categories) == {"Textiles", "Collectibles"}
    assert p.statuses == ("live", "scheduled") and p.max_price is None
    assert p.text.split() == ["handmade", "textiles", "collectibles"]


def test_example_electronics_available_for_bidding():
    p = parse_query("Find electronics currently available for bidding.", NOW)
    assert p.statuses == ("live",) and p.categories == ["Electronics"]


@pytest.mark.parametrize("q, lo, hi", [
    ("between 2k and 5k", 200_000, 500_000),
    ("between ₹5,000 to ₹2,000", 200_000, 500_000),
    ("over 1 lakh", 10_000_000, None),
    ("below rs 750.50", None, 75_050),
    ("max 15000", None, 1_500_000),
])
def test_price_phrases(q, lo, hi):
    p = parse_query(q, NOW)
    assert (p.min_price, p.max_price) == (lo, hi)


@pytest.mark.parametrize("q, status", [("upcoming art", "scheduled"), ("closed books", "closed"), ("live watches", "live")])
def test_status_phrases(q, status):
    assert parse_query(q, NOW).statuses == (status,)


def test_ending_today_is_end_of_day_india_time():
    p = parse_query("cameras ending today", NOW)
    assert p.ending_before.isoformat().startswith("2026-12-02T18:29:59")  # 23:59:59 IST


def test_filters_only_query_falls_back_to_category_text():
    p = parse_query("cameras under 5000", NOW)
    assert p.text in ("cameras",)


def test_hostile_input_is_just_text():
    p = parse_query("'; drop table auctions; -- <script>", NOW)
    assert "drop" in p.text and p.max_price is None  # parameterised downstream, never interpolated
