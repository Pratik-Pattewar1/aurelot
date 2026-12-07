"""Email preferences, unsubscribe and the Owner's delivery view (Phase D backend).

Preferences only cover OPTIONAL categories; essential emails are listed for transparency
but cannot be switched off. Which categories a user sees depends on their role. The
Owner's delivery view shows templates, statuses and error codes only: never an address,
a user id or any email content.
"""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser
from app.core.errors import ConflictError, NotFoundError
from app.db.session import unit_of_work
from app.mail import tokens
from app.repositories import audit

OPTIONAL = {
    "bid_receipts": ("Bid receipts", "A confirmation when you submit, revise, withdraw or re-submit a sealed bid."),
    "closing_reminders": ("Closing reminders", "One reminder when an auction you bid on closes within 24 hours."),
    "admin_lifecycle": ("Auction lifecycle", "When your auctions go live, close for bidding and have results."),
    "owner_alerts": ("Owner alerts", "Early AI-usage warnings and platform milestones."),
}
OPTIONAL_BY_ROLE = {
    "bidder": ("bid_receipts", "closing_reminders"),
    "admin": ("admin_lifecycle",),
    "owner": ("admin_lifecycle", "owner_alerts"),
}
ESSENTIAL_BY_ROLE = {
    "bidder": ["Auction results for auctions you bid on", "Cancellation of an auction you bid on"],
    "admin": [],
    "owner": ["An AI provider reaching its daily limit"],
}
SIGN_IN_EMAILS = "Email verification and password reset (sent by the sign-in system)"


def _role(user: CurrentUser) -> str:
    return user.role if user.role in OPTIONAL_BY_ROLE else "bidder"


async def _current(session: AsyncSession, user_id: UUID) -> dict[str, bool]:
    row = (await session.execute(text(
        "select bid_receipts, closing_reminders, admin_lifecycle, owner_alerts "
        "from public.email_preferences where user_id = :u"), {"u": user_id})).mappings().one_or_none()
    return {k: (True if row is None else bool(row[k])) for k in OPTIONAL}   # no row = all on


async def get_preferences(session: AsyncSession, user: CurrentUser) -> dict:
    values = await _current(session, user.id)
    role = _role(user)
    return {
        "essential": [SIGN_IN_EMAILS, *ESSENTIAL_BY_ROLE[role]],
        "optional": [{"key": k, "label": OPTIONAL[k][0], "description": OPTIONAL[k][1], "enabled": values[k]}
                     for k in OPTIONAL_BY_ROLE[role]],
    }


async def _upsert(session: AsyncSession, user_id: UUID, changes: dict[str, bool]) -> None:
    cols = ", ".join(changes)
    vals = ", ".join(f":{k}" for k in changes)
    sets = ", ".join(f"{k} = excluded.{k}" for k in changes)
    await session.execute(text(
        f"insert into public.email_preferences (user_id, {cols}) values (:u, {vals}) "
        f"on conflict (user_id) do update set {sets}"), {"u": user_id, **changes})


async def update_preferences(session: AsyncSession, user: CurrentUser, changes: dict[str, bool]) -> dict:
    allowed = set(OPTIONAL_BY_ROLE[_role(user)])
    unknown = set(changes) - allowed
    if unknown:
        raise ConflictError("These email categories cannot be changed for your account", code="category_not_allowed")
    if changes:
        async with unit_of_work(session):
            await _upsert(session, user.id, changes)
    return await get_preferences(session, user)


async def describe_unsubscribe(secret: str | None, token: str) -> dict:
    parsed = tokens.read_token(secret, token)
    if parsed is None:
        raise NotFoundError("This unsubscribe link is not valid", code="invalid_token")
    return {"category": parsed[1], "label": OPTIONAL[parsed[1]][0]}


async def unsubscribe(session: AsyncSession, secret: str | None, token: str) -> dict:
    """Switch ONE optional category off for the token's user. Idempotent; needs no sign-in."""
    parsed = tokens.read_token(secret, token)
    if parsed is None:
        raise NotFoundError("This unsubscribe link is not valid", code="invalid_token")
    user_id, category = parsed
    async with unit_of_work(session):
        exists = await session.scalar(text("select exists (select 1 from public.profiles where id = :u)"), {"u": user_id})
        if not exists:
            raise NotFoundError("This unsubscribe link is not valid", code="invalid_token")
        await _upsert(session, user_id, {category: False})
    return {"category": category, "label": OPTIONAL[category][0], "unsubscribed": True}


# ---------------------------------------------------------------------------
# Owner: delivery dashboard
# ---------------------------------------------------------------------------
STATUSES = ("queued", "sending", "sent", "failed_retrying", "dead", "skipped", "cancelled")


async def delivery_overview(session: AsyncSession, mode: str, days: int = 30) -> dict:
    p = {"d": days}
    by_status = dict((await session.execute(text(
        "select status, count(*) from public.email_outbox "
        "where created_at >= now() - make_interval(days => :d) group by status"), p)).all())
    by_template = [dict(r._mapping) for r in await session.execute(text(
        """select template, count(*) as total, count(*) filter (where status = 'sent') as sent,
                  count(*) filter (where status in ('failed_retrying', 'dead')) as failing
           from public.email_outbox where created_at >= now() - make_interval(days => :d)
           group by template order by total desc, template"""), p)]
    problems = [dict(r._mapping) for r in await session.execute(text(
        """select id, template, category, status, attempts, last_error, next_attempt_at, created_at
           from public.email_outbox where status in ('failed_retrying', 'dead')
           order by (status = 'dead') desc, created_at desc limit 50"""))]
    return {
        "mode": mode, "range_days": days,
        "by_status": {s: int(by_status.get(s, 0)) for s in STATUSES},
        "by_template": by_template,
        "problems": problems,
    }


async def retry(session: AsyncSession, owner_id: UUID, outbox_id: UUID) -> dict:
    async with unit_of_work(session):
        row = (await session.execute(text(
            """update public.email_outbox
                  set status = 'queued', attempts = 0, next_attempt_at = clock_timestamp(),
                      last_error = null, locked_until = null
                where id = :id and status in ('dead', 'failed_retrying')
                returning template"""), {"id": outbox_id})).one_or_none()
        if row is None:
            raise NotFoundError("No failed email with this id", code="not_retryable")
        await audit.record(session, actor_id=owner_id, action="email.retried", entity_type="email",
                           entity_id=str(outbox_id), metadata={"template": row[0]})
    return {"id": str(outbox_id), "status": "queued"}
