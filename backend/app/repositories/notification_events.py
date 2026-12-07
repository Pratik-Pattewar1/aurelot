"""Set-based writers for event notifications (Step 2): Admin auction events, closing
reminders and Owner platform milestones.

Rules every statement here follows:
  * exactly once: each row carries a dedupe_key and uses
    `on conflict (user_id, dedupe_key) where dedupe_key is not null do nothing`
    (unique index from migration 021), so retries, overlapping scheduler ticks and
    several workers can never notify twice;
  * sealed-bid confidentiality: nothing here reads ciphertext, nonces, amounts or
    revealed amounts. Payloads hold public auction data (id, title, end time), the
    recipient's OWN state, or aggregate counts. No other user's id or name is ever
    written into a payload or key;
  * deleted (tombstoned) and suspended accounts are skipped.
"""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

ON_CONFLICT = "on conflict (user_id, dedupe_key) where dedupe_key is not null do nothing"

# ---------------------------------------------------------------------------
# Admin: the auction's creator hears when it goes live, closes and has results.
# ---------------------------------------------------------------------------
ADMIN_LIVE = "admin.auction_live"
ADMIN_CLOSING = "admin.auction_closing"
ADMIN_RESULTS = "admin.results_available"
ADMIN_TYPES = (ADMIN_LIVE, ADMIN_CLOSING, ADMIN_RESULTS)

# Only staff accounts that still exist and are active (a creator later demoted to
# bidder, suspended or deleted is not notified about the platform's auctions).
_ADMIN_RECIPIENT = """
    join public.profiles p on p.id = a.created_by
     and p.role in ('admin', 'owner') and p.deleted_at is null and not p.is_suspended
"""


async def notify_admin(session: AsyncSession, kind: str, auction_ids: list[UUID]) -> int:
    """Notify each auction's creating Admin that it went live / closed for bidding / has results.

    Results carry only the public outcome code (the same value the public results endpoint
    returns after close; "winner" means "sold") and the number of bids considered. Never an
    amount, the winner's identity or any other bidder identity."""
    if kind not in ADMIN_TYPES:
        raise ValueError(kind)
    if not auction_ids:
        return 0
    if kind == ADMIN_RESULTS:
        payload = """jsonb_build_object('auction_id', a.id::text, 'title', a.title,
                                        'outcome', r.outcome, 'total_bids', r.total_bids)"""
        source = "public.auctions a join public.auction_results r on r.auction_id = a.id"
    else:
        payload = """jsonb_build_object('auction_id', a.id::text, 'title', a.title,
                                        'end_time', a.end_time)"""
        source = "public.auctions a"
    rows = await session.execute(
        text(f"""
            insert into public.notifications (user_id, type, payload, dedupe_key)
            select a.created_by, cast(:t as text), {payload}, cast(:t as text) || ':' || a.id::text
            from {source}
            {_ADMIN_RECIPIENT}
            where a.id = any(:ids)
            {ON_CONFLICT}
            returning id
        """),
        {"t": kind, "ids": list(auction_ids)},
    )
    return len(rows.all())


# ---------------------------------------------------------------------------
# Bidders: one closing reminder per auction.
# ---------------------------------------------------------------------------
CLOSING_REMINDER = "auction.closing_soon"
# A bid placed shortly before the window opens does not need a reminder moments later:
# the first submission must be at least this long before the window.
REMINDER_GRACE = timedelta(hours=1)


async def send_closing_reminders(session: AsyncSession, lead: timedelta) -> int:
    """Remind eligible bidders once that a live auction closes within `lead`.

    Eligible: the bidder has a bid on the auction (active, or withdrawn and so able to
    re-submit), their account is active, and their FIRST submission was made at least
    REMINDER_GRACE before the reminder window opened; a bidder who has only just bid does
    not need a reminder. The payload tells the recipient about their own bid state only."""
    rows = await session.execute(
        text(f"""
            insert into public.notifications (user_id, type, payload, dedupe_key)
            select b.bidder_id, cast(:t as text),
                   jsonb_build_object('auction_id', a.id::text, 'title', a.title, 'end_time', a.end_time,
                                      'bid_active', b.withdrawn_at is null),
                   'reminder.closing:' || a.id::text
            from public.auctions a
            join public.bids b on b.auction_id = a.id
            join public.profiles p on p.id = b.bidder_id
             and p.role = 'bidder' and p.deleted_at is null and not p.is_suspended
            where a.status = 'live'
              and a.end_time > clock_timestamp()
              and a.end_time <= clock_timestamp() + cast(:lead as interval)
              and b.first_submitted_at < a.end_time - cast(:lead as interval) - cast(:grace as interval)
            {ON_CONFLICT}
            returning id
        """),
        {"t": CLOSING_REMINDER, "lead": lead, "grace": REMINDER_GRACE},
    )
    return len(rows.all())


# ---------------------------------------------------------------------------
# Owner: platform milestones (real counts only).
# ---------------------------------------------------------------------------
OWNER_MILESTONE = "owner.milestone"
MILESTONE_THRESHOLDS = (10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000)
# Demonstration catalogue listings (catalog_key set) never count toward milestones.
MILESTONE_METRICS = {
    "registered_accounts": "select count(*) from public.profiles where deleted_at is null",
    "sealed_bids": """select count(*) from public.bids b join public.auctions a on a.id = b.auction_id
                      where a.catalog_key is null""",
    "auctions_sold": """select count(*) from public.auctions a join public.auction_results r on r.auction_id = a.id
                        where a.status = 'closed' and r.outcome = 'winner' and a.catalog_key is null""",
}


def highest_threshold(count: int) -> int | None:
    reached = [t for t in MILESTONE_THRESHOLDS if count >= t]
    return reached[-1] if reached else None


async def notify_owner_milestones(session: AsyncSession) -> int:
    """Notify every active Owner when a metric reaches a new milestone.

    Only the HIGHEST threshold reached is written, so a platform that already has
    e.g. 120 accounts gets one "100 accounts" notice rather than a burst of 10/25/50/100.
    Each (metric, threshold) is delivered at most once per Owner, even if the count
    later drops and rises again. Values are aggregate counts; no user is identified."""
    sent = 0
    for metric, count_sql in MILESTONE_METRICS.items():
        count = (await session.execute(text(count_sql))).scalar_one()
        threshold = highest_threshold(count)
        if threshold is None:
            continue
        rows = await session.execute(
            text(f"""
                insert into public.notifications (user_id, type, payload, dedupe_key)
                select p.id, cast(:t as text), jsonb_build_object('metric', cast(:m as text), 'threshold', cast(:n as int)),
                       'owner.milestone:' || cast(:m as text) || ':' || cast(:n as text)
                from public.profiles p
                where p.role = 'owner' and p.deleted_at is null and not p.is_suspended
                {ON_CONFLICT}
                returning id
            """),
            {"t": OWNER_MILESTONE, "m": metric, "n": threshold},
        )
        sent += len(rows.all())
    return sent
