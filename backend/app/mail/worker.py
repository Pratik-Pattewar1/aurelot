"""Email worker (Phase B): drains public.email_outbox.

Each tick:
  1. CLAIM (own transaction): due rows ('queued' / 'failed_retrying' whose time has come, or
     'sending' rows whose lease expired after a crash) are locked with FOR UPDATE SKIP LOCKED,
     flipped to 'sending' with a short lease and attempts + 1. Several workers or processes
     can run at once: a row is only ever claimed by one of them.
  2. For each claimed row, RE-CHECK the recipient at send time: deleted / suspended /
     suppressed / no address / optional category switched off since enqueue -> 'cancelled'.
     The address is read from auth.users now and never stored.
  3. Render and SEND through the mode's provider, then record the result:
       sent                 -> 'sent' (provider + message id)
       TransientEmailError  -> 'failed_retrying' with exponential backoff, or 'dead' at the limit
       PermanentEmailError  -> 'dead'
       HeldBack (sandbox)   -> 'cancelled' (not on the allowlist)
     Every update is guarded by status = 'sending', so a row is finished exactly once.
Duplicate safety: one outbox row per notification (migration 022) + the provider
Idempotency-Key per row (a re-send after a crash is ignored by the provider).
"""

import hashlib
import logging
import random
from datetime import timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import unit_of_work
from app.mail import render as renderer
from app.mail.modes import MailConfig
from app.mail.providers import (EmailProvider, HeldBack, OutgoingEmail, PermanentEmailError,
                                TransientEmailError)

logger = logging.getLogger("app.mail")

BASE_DELAY_SECONDS = 30
MAX_DELAY_SECONDS = 6 * 60 * 60
LEASE = timedelta(minutes=2)


def backoff(attempt: int, jitter: float | None = None) -> timedelta:
    """30 s, 60 s, 120 s ... capped at 6 h, plus up to 10 % jitter."""
    base = min(BASE_DELAY_SECONDS * 2 ** max(attempt - 1, 0), MAX_DELAY_SECONDS)
    j = random.uniform(0, 0.1) if jitter is None else jitter
    return timedelta(seconds=base * (1 + j))


async def claim(session: AsyncSession, batch: int, lease: timedelta = LEASE) -> list[dict]:
    async with unit_of_work(session):
        rows = await session.execute(text(
            """
            with due as (
              select id from public.email_outbox
              where (status in ('queued', 'failed_retrying') and next_attempt_at <= clock_timestamp())
                 or (status = 'sending' and locked_until < clock_timestamp())
              order by next_attempt_at
              limit :n
              for update skip locked
            )
            update public.email_outbox o
               set status = 'sending', attempts = o.attempts + 1,
                   locked_until = clock_timestamp() + cast(:lease as interval)
            from due where o.id = due.id
            returning o.id, o.user_id, o.template, o.category, o.params, o.attempts
            """), {"n": batch, "lease": lease})
        return [dict(r._mapping) for r in rows]


async def _recipient(session: AsyncSession, user_id: UUID, category: str) -> tuple[str | None, str | None]:
    """(address, None) when sendable, else (None, reason). Checked at SEND time."""
    row = (await session.execute(text(
        """
        select u.email, p.deleted_at is not null as deleted, coalesce(p.is_suspended, false) as suspended,
               case :c when 'bid_receipts' then ep.bid_receipts
                       when 'closing_reminders' then ep.closing_reminders
                       when 'admin_lifecycle' then ep.admin_lifecycle
                       when 'owner_alerts' then ep.owner_alerts end as allowed
        from public.profiles p
        join auth.users u on u.id = p.id
        left join public.email_preferences ep on ep.user_id = p.id
        where p.id = :u
        """), {"u": user_id, "c": category})).mappings().one_or_none()
    if row is None or row["deleted"]:
        return None, "deleted"
    if row["suspended"]:
        return None, "suspended"
    email = (row["email"] or "").strip()
    if not email:
        return None, "no_address"
    digest = hashlib.sha256(email.lower().encode()).hexdigest()
    if await session.scalar(text("select exists (select 1 from public.email_suppressions where email_sha256 = :h)"),
                            {"h": digest}):
        return None, "suppressed"
    if category != "essential" and row["allowed"] is False:
        return None, "preference"
    return email, None


async def _finish(session: AsyncSession, outbox_id: UUID, sql_set: str, params: dict) -> None:
    async with unit_of_work(session):
        await session.execute(text(
            f"update public.email_outbox set {sql_set}, locked_until = null "
            "where id = :id and status = 'sending'"), {"id": outbox_id, **params})


async def process_batch(session: AsyncSession, provider: EmailProvider, config: MailConfig,
                        token_secret: str | None, batch: int = 20) -> dict[str, int]:
    counts = {"sent": 0, "retrying": 0, "dead": 0, "cancelled": 0}
    for row in await claim(session, batch):
        oid = row["id"]
        email, reason = await _recipient(session, row["user_id"], row["category"])
        if reason:
            await _finish(session, oid, "status = 'cancelled', last_error = :e", {"e": f"recipient_{reason}"})
            counts["cancelled"] += 1
            continue
        try:
            rendered = renderer.render(row["template"], row["category"], row["params"], user_id=row["user_id"],
                                       app_url=config.app_url, api_url=config.api_url, token_secret=token_secret)
            result = await provider.send(OutgoingEmail(oid, row["template"], email, rendered.subject,
                                                       rendered.html, rendered.text, rendered.headers))
        except HeldBack:
            await _finish(session, oid, "status = 'cancelled', last_error = 'sandbox_not_allowlisted'", {})
            counts["cancelled"] += 1
        except TransientEmailError as exc:
            if row["attempts"] >= config.max_attempts:
                await _finish(session, oid, "status = 'dead', last_error = :e", {"e": exc.code})
                counts["dead"] += 1
            else:
                await _finish(session, oid,
                              "status = 'failed_retrying', last_error = :e, "
                              "next_attempt_at = clock_timestamp() + cast(:d as interval)",
                              {"e": exc.code, "d": backoff(row["attempts"])})
                counts["retrying"] += 1
        except (PermanentEmailError, renderer.UnknownTemplate) as exc:
            code = exc.code if isinstance(exc, PermanentEmailError) else "unknown_template"
            await _finish(session, oid, "status = 'dead', last_error = :e", {"e": code})
            counts["dead"] += 1
        except Exception:   # never let one email stop the batch; the lease lets it be retried
            logger.exception("Email %s failed unexpectedly; it will be retried", oid)
            await _finish(session, oid,
                          "status = 'failed_retrying', last_error = 'internal_error', "
                          "next_attempt_at = clock_timestamp() + cast(:d as interval)",
                          {"d": backoff(row["attempts"])})
            counts["retrying"] += 1
        else:
            await _finish(session, oid,
                          "status = 'sent', sent_at = clock_timestamp(), last_error = null, "
                          "provider = :p, provider_message_id = :m", {"p": result.provider, "m": result.message_id})
            counts["sent"] += 1
    return counts


async def scheduled_job(session_factory: async_sessionmaker[AsyncSession], provider: EmailProvider,
                        config: MailConfig, token_secret: str | None, batch: int) -> None:
    try:
        async with session_factory() as session:
            counts = await process_batch(session, provider, config, token_secret, batch)
        if any(counts.values()):
            logger.info("Email tick (%s mode): %s", config.mode, counts)
    except Exception:   # never kill the scheduler
        logger.exception("Email tick failed")
