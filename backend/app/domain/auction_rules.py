"""Auction lifecycle rules: pure functions, no I/O.

The same rules are enforced again by database triggers (migration 004);
this module produces clear, user-facing errors before the database has to.
"""

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

from app.core.errors import BusinessRuleError, ConflictError

MIN_DURATION = timedelta(minutes=5)
MAX_DURATION = timedelta(days=30)
MAX_SCHEDULE_AHEAD = timedelta(days=365)
MIN_PUBLISH_DESCRIPTION = 20

ALL_EDITABLE = frozenset(
    {"title", "description", "category", "item_condition", "starting_price",
     "reserve_price", "start_time", "end_time", "show_bid_count"}
)
# Once bidding has started, only presentational details may change.
LIVE_EDITABLE = frozenset({"description", "category", "item_condition"})

EDITABLE_BY_STATUS: Mapping[str, frozenset[str]] = {
    "draft": ALL_EDITABLE,
    "scheduled": ALL_EDITABLE,
    "live": LIVE_EDITABLE,
    "closing": frozenset(),
    "closed": frozenset(),
    "cancelled": frozenset(),
}

# Images can be managed until the auction finishes.
IMAGE_EDITABLE_STATUSES = frozenset({"draft", "scheduled", "live"})


def ensure_version(current: int, expected: int) -> None:
    if current != expected:
        raise ConflictError(
            "This auction was changed by someone else. Reload to see the latest version.",
            code="version_conflict",
        )


def ensure_editable(status: str, fields: Iterable[str]) -> None:
    allowed = EDITABLE_BY_STATUS.get(status, frozenset())
    blocked = sorted(set(fields) - allowed)
    if not blocked:
        return
    if not allowed:
        raise ConflictError(f"A {status} auction can no longer be edited", code="invalid_state")
    raise ConflictError(
        f"These fields are locked while the auction is {status}: {', '.join(blocked)}",
        code="fields_locked",
    )


def ensure_images_editable(status: str) -> None:
    if status not in IMAGE_EDITABLE_STATUSES:
        raise ConflictError(f"Images of a {status} auction can no longer be changed", code="invalid_state")


def schedule_problems(start: datetime, end: datetime, now: datetime, *, start_must_be_future: bool) -> list[str]:
    problems: list[str] = []
    if end <= start:
        problems.append("The end time must be after the start time.")
    elif end - start < MIN_DURATION:
        problems.append("An auction must run for at least 5 minutes.")
    elif end - start > MAX_DURATION:
        problems.append("An auction cannot run for more than 30 days.")
    if end <= now + MIN_DURATION:
        problems.append("The end time must be at least 5 minutes in the future.")
    if start_must_be_future and start <= now:
        problems.append("The start time must be in the future for a scheduled auction.")
    if start > now + MAX_SCHEDULE_AHEAD:
        problems.append("Auctions cannot be scheduled more than a year ahead.")
    return problems


def price_problems(starting_price: int, reserve_price: int | None) -> list[str]:
    if reserve_price is not None and reserve_price < starting_price:
        return ["The reserve price cannot be lower than the starting price."]
    return []


def validate_terms(auction: Mapping[str, Any], now: datetime) -> None:
    """Validate the merged state of an auction after an edit."""
    problems = price_problems(auction["starting_price"], auction["reserve_price"])
    if auction["status"] in ("draft", "scheduled"):
        problems += schedule_problems(
            auction["start_time"], auction["end_time"], now,
            start_must_be_future=auction["status"] == "scheduled",
        )
    if problems:
        raise BusinessRuleError("The auction details are not valid", problems=problems)


def publish_checklist(auction: Mapping[str, Any], now: datetime) -> list[str]:
    problems: list[str] = []
    if len((auction["description"] or "").strip()) < MIN_PUBLISH_DESCRIPTION:
        problems.append(f"Add a description of at least {MIN_PUBLISH_DESCRIPTION} characters.")
    if not (auction["category"] or "").strip():
        problems.append("Choose a category.")
    problems += price_problems(auction["starting_price"], auction["reserve_price"])
    effective_start = max(auction["start_time"], now)
    problems += schedule_problems(effective_start, auction["end_time"], now, start_must_be_future=False)
    return problems


def publish_target(start_time: datetime, now: datetime) -> str:
    """Publishing goes straight to live when the start time has arrived."""
    return "live" if start_time <= now else "scheduled"


def ensure_transition(status: str, action: str) -> None:
    allowed = {
        "publish": {"draft"},
        "unpublish": {"scheduled"},
        "cancel": {"draft", "scheduled", "live"},
        "close": {"live"},  # manual early closure: only a live auction, via the normal reveal pipeline
        "delete": {"draft"},
    }[action]
    if status not in allowed:
        raise ConflictError(f"Cannot {action} an auction that is {status}", code="invalid_state")
