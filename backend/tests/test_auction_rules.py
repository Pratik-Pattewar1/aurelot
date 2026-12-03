"""Pure lifecycle/validation rules (no database)."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.errors import BusinessRuleError, ConflictError
from app.domain import auction_rules as rules
from app.schemas.auction import AuctionUpdate, CancelRequest

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def auction(**overrides):
    base = {
        "status": "draft", "title": "Lot", "description": "A sufficiently long description.",
        "category": "Art", "starting_price": 1000, "reserve_price": None,
        "start_time": NOW + timedelta(hours=1), "end_time": NOW + timedelta(days=1),
    }
    base.update(overrides)
    return base


# --- editability ------------------------------------------------------------
@pytest.mark.parametrize("status", ["draft", "scheduled"])
def test_everything_editable_before_live(status):
    rules.ensure_editable(status, rules.ALL_EDITABLE)


@pytest.mark.parametrize("field", ["title", "starting_price", "reserve_price", "start_time", "end_time", "show_bid_count"])
def test_live_terms_locked(field):
    with pytest.raises(ConflictError) as exc:
        rules.ensure_editable("live", [field])
    assert exc.value.code == "fields_locked"


def test_live_presentation_editable():
    rules.ensure_editable("live", ["description", "category", "item_condition"])


@pytest.mark.parametrize("status", ["closing", "closed", "cancelled"])
def test_finished_not_editable(status):
    with pytest.raises(ConflictError) as exc:
        rules.ensure_editable(status, ["description"])
    assert exc.value.code == "invalid_state"


@pytest.mark.parametrize("status, ok", [("draft", True), ("scheduled", True), ("live", True),
                                        ("closing", False), ("closed", False), ("cancelled", False)])
def test_image_editability(status, ok):
    if ok:
        rules.ensure_images_editable(status)
    else:
        with pytest.raises(ConflictError):
            rules.ensure_images_editable(status)


def test_version_mismatch_is_conflict():
    with pytest.raises(ConflictError) as exc:
        rules.ensure_version(3, 2)
    assert exc.value.code == "version_conflict"


# --- transitions -------------------------------------------------------------
@pytest.mark.parametrize("action, allowed", [
    ("publish", {"draft"}), ("unpublish", {"scheduled"}),
    ("cancel", {"draft", "scheduled", "live"}), ("close", {"live"}), ("delete", {"draft"}),
])
def test_transition_matrix(action, allowed):
    for status in ("draft", "scheduled", "live", "closing", "closed", "cancelled"):
        if status in allowed:
            rules.ensure_transition(status, action)
        else:
            with pytest.raises(ConflictError):
                rules.ensure_transition(status, action)


def test_publish_target():
    assert rules.publish_target(NOW - timedelta(minutes=1), NOW) == "live"
    assert rules.publish_target(NOW, NOW) == "live"
    assert rules.publish_target(NOW + timedelta(minutes=1), NOW) == "scheduled"


# --- schedule & price validation -------------------------------------------
@pytest.mark.parametrize("start, end, must_future, fragment", [
    (NOW + timedelta(hours=2), NOW + timedelta(hours=1), False, "after the start"),
    (NOW + timedelta(hours=1), NOW + timedelta(hours=1, minutes=2), False, "at least 5 minutes"),
    (NOW, NOW + timedelta(days=31), False, "more than 30 days"),
    (NOW - timedelta(days=1), NOW + timedelta(minutes=2), False, "5 minutes in the future"),
    (NOW - timedelta(minutes=1), NOW + timedelta(days=1), True, "start time must be in the future"),
    (NOW + timedelta(days=400), NOW + timedelta(days=401), False, "a year ahead"),
])
def test_schedule_problems(start, end, must_future, fragment):
    problems = rules.schedule_problems(start, end, NOW, start_must_be_future=must_future)
    assert any(fragment in p for p in problems), problems


def test_valid_schedule_has_no_problems():
    assert rules.schedule_problems(NOW + timedelta(hours=1), NOW + timedelta(days=2), NOW, start_must_be_future=True) == []


def test_reserve_below_start_rejected():
    with pytest.raises(BusinessRuleError):
        rules.validate_terms(auction(reserve_price=500), NOW)


def test_scheduled_auction_cannot_move_start_into_past():
    with pytest.raises(BusinessRuleError):
        rules.validate_terms(auction(status="scheduled", start_time=NOW - timedelta(minutes=1)), NOW)


def test_live_auction_schedule_not_revalidated():
    # Times are locked when live; editing the description must not fail because start is past.
    rules.validate_terms(auction(status="live", start_time=NOW - timedelta(hours=5)), NOW)


# --- publish checklist -------------------------------------------------------
def test_publish_checklist_ok():
    assert rules.publish_checklist(auction(), NOW) == []


def test_publish_checklist_reports_all_problems():
    problems = rules.publish_checklist(
        auction(description="short", category=" ", end_time=NOW + timedelta(minutes=1)), NOW
    )
    assert len(problems) >= 3


def test_publish_with_past_start_uses_now_as_effective_start():
    # Draft whose start passed: publishing goes live now; valid if it still ends >= 5 min from now.
    assert rules.publish_checklist(auction(start_time=NOW - timedelta(days=2)), NOW) == []


# --- request schemas ---------------------------------------------------------
def test_update_requires_version():
    with pytest.raises(ValidationError):
        AuctionUpdate(title="x" * 10)


@pytest.mark.parametrize("field", ["title", "description", "starting_price", "start_time", "end_time"])
def test_update_rejects_null_for_required(field):
    with pytest.raises(ValidationError):
        AuctionUpdate(version=1, **{field: None})


def test_update_allows_clearing_reserve():
    u = AuctionUpdate(version=1, reserve_price=None)
    assert "reserve_price" in u.model_fields_set and u.reserve_price is None


def test_cancel_requires_reason():
    with pytest.raises(ValidationError):
        CancelRequest(version=1, reason="  ")
