"""Scheduler-driven lifecycle: scheduled -> live -> closing -> closed (no bids).

Runs every few seconds. Each step is a single idempotent statement, so running
it twice, concurrently, or after downtime is safe. Auctions WITH bids remain in
'closing' until the sealed-bid reveal engine (Phase 2) finalizes them.
"""

import logging
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import unit_of_work
from app.core.bid_crypto import BidCipher
from app.repositories import audit, bids as bids_repo, lifecycle as repo, notification_events as events
from app.services import bid_reveal, search as search_service

logger = logging.getLogger("app.lifecycle")


DEFAULT_REMINDER_LEAD = timedelta(hours=24)


async def run_tick(session: AsyncSession, reminder_lead: timedelta | None = DEFAULT_REMINDER_LEAD) -> dict[str, int]:
    async with unit_of_work(session):
        went_live = await repo.activate_due(session)
        closing = await repo.begin_closing_due(session)
        closed = await repo.finalize_without_bids(session)
        for action, ids, extra in (
            ("auction.went_live", went_live, {}),
            ("auction.closing", closing, {}),
            ("auction.closed", closed, {"result": "no_bids"}),
        ):
            for auction_id in ids:
                await audit.record(
                    session, actor_id=None, action=action, entity_type="auction",
                    entity_id=str(auction_id), metadata={"via": "scheduler", **extra},
                )
        # Closed with no ACTIVE bids: any bids it had were all withdrawn -> neutral notice to those bidders.
        for auction_id in closed:
            await bids_repo.notify_withdrawn_at_close(session, auction_id)
        # The creating Admin hears about each transition (exactly once per auction and kind).
        await events.notify_admin(session, events.ADMIN_LIVE, went_live)
        await events.notify_admin(session, events.ADMIN_CLOSING, closing)
        await events.notify_admin(session, events.ADMIN_RESULTS, closed)
        reminders = await events.send_closing_reminders(session, reminder_lead) if reminder_lead else 0
    return {"went_live": len(went_live), "closing": len(closing), "closed": len(closed), "reminders": reminders}


async def check_milestones(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Owner milestone notices, in their own transaction: a failure here never blocks the lifecycle."""
    async with session_factory() as session, unit_of_work(session):
        return await events.notify_owner_milestones(session)


async def scheduled_job(session_factory: async_sessionmaker[AsyncSession], cipher: BidCipher | None = None,
                        embedder=None, reminder_lead: timedelta | None = DEFAULT_REMINDER_LEAD) -> None:
    try:
        async with session_factory() as session:
            counts = await run_tick(session, reminder_lead)
        # Auctions WITH bids: decrypt, verify and pick the winner (reveal engine).
        counts["revealed"] = await bid_reveal.finalize_due(session_factory, cipher)
        try:
            counts["milestones"] = await check_milestones(session_factory)
        except Exception:
            logger.warning("Milestone check failed; retried next tick")
        if embedder is not None:  # keep search embeddings fresh (public text only)
            try:
                counts["embedded"] = await search_service.refresh_embeddings(session_factory, embedder)
            except Exception:
                logger.warning("Embedding refresh failed; search falls back to keywords")
        if any(counts.values()):
            logger.info("Lifecycle tick: %s", counts)
    except Exception:  # never let one failed tick kill the scheduler
        logger.exception("Lifecycle tick failed")


async def close_auction_now(session_factory: async_sessionmaker[AsyncSession], cipher: BidCipher | None) -> dict[str, int]:
    """Manual closure, step 2: run the SAME closing pipeline the scheduler runs every tick.

    No-bid auctions are closed by run_tick; auctions with bids are revealed by the
    unchanged reveal engine (commitment verification, reserve, deterministic ties,
    notifications). Both use SKIP LOCKED on 'closing' rows, so a concurrent scheduler
    tick cannot double-finalize. If the reveal fails, the auction stays 'closing'
    and the scheduler retries it on its next tick.
    """
    async with session_factory() as session:
        counts = await run_tick(session)
    counts["revealed"] = await bid_reveal.finalize_due(session_factory, cipher)
    return counts
