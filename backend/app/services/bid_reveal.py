"""Reveal engine: the ONLY code allowed to decrypt sealed bids (enforced by an
AST test). Runs from the lifecycle scheduler, one auction per transaction:

  1. lock the 'closing' auction, then its bids (same lock order as bidding)
  2. compute commitments_root over the final commitments BEFORE decrypting
  3. decrypt each bid (AES-GCM, AAD-bound) and re-verify its commitment;
     failures are excluded and recorded as tamper evidence
  4. deterministic first-price winner:
        highest amount -> earliest final revision time -> lowest bid id
     no winner if the reserve price is not met
  5. write the result (write-once), reveal columns, status 'closed',
     audit entries and notifications, all atomically

No AI, heuristic or external service participates in winner selection.
If anything fails, the transaction rolls back and the auction stays in
'closing' to be retried on the next tick.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.bid_crypto import BidCipher, BidDecryptionError, commitments_root, verify_commitment
from app.db.session import unit_of_work
from app.repositories import audit, bids as repo, notification_events as events

logger = logging.getLogger("app.reveal")
MAX_AUCTIONS_PER_TICK = 10


@dataclass(frozen=True, slots=True)
class RevealedBid:
    bid_id: UUID
    bidder_id: UUID
    amount: int | None
    nonce: str | None
    submitted_at: datetime
    valid: bool
    invalid_reason: str | None


def _reveal_one(cipher: BidCipher, auction_id: UUID, starting_price: int, row) -> RevealedBid:
    commitment = row["commitment"].strip()
    try:
        amount, nonce = cipher.decrypt(
            auction_id=auction_id, bidder_id=row["bidder_id"], revision=row["revision"],
            ciphertext=row["ciphertext"], iv=row["iv"], key_version=row["key_version"],
        )
    except BidDecryptionError:
        return RevealedBid(row["id"], row["bidder_id"], None, None, row["submitted_at"], False, "decryption_failed")
    if not verify_commitment(auction_id, row["bidder_id"], amount, nonce, commitment):
        return RevealedBid(row["id"], row["bidder_id"], amount, nonce, row["submitted_at"], False, "commitment_mismatch")
    if amount < starting_price:
        return RevealedBid(row["id"], row["bidder_id"], amount, nonce, row["submitted_at"], False, "below_starting_price")
    return RevealedBid(row["id"], row["bidder_id"], amount, nonce, row["submitted_at"], True, None)


def select_winner(bids: list[RevealedBid], reserve_price: int | None) -> tuple[RevealedBid | None, str]:
    """Pure, deterministic first-price selection. Returns (winner, outcome)."""
    valid = sorted((b for b in bids if b.valid), key=lambda b: (-b.amount, b.submitted_at, str(b.bid_id)))
    if not valid:
        return None, "no_valid_bids"
    top = valid[0]
    if reserve_price is not None and top.amount < reserve_price:
        return None, "reserve_not_met"
    return top, "winner"


async def finalize_one(session: AsyncSession, cipher: BidCipher, exclude: list[UUID] | None = None) -> UUID | None:
    """Finalize the next closing auction that has bids. Returns its id, or None."""
    async with unit_of_work(session):
        auction = await repo.lock_next_closing_auction_with_bids(session, exclude)
        if auction is None:
            return None
        auction_id = auction["id"]
        try:
            await _finalize_locked(session, cipher, auction)
        except Exception as exc:
            raise FinalizeError(auction_id) from exc
    return auction_id


class FinalizeError(Exception):
    def __init__(self, auction_id: UUID):
        super().__init__(f"finalize failed for {auction_id}")
        self.auction_id = auction_id


async def _finalize_locked(session: AsyncSession, cipher: BidCipher, auction) -> None:
    auction_id = auction["id"]
    sealed = await repo.load_sealed_for_reveal(session, auction_id)

    root = commitments_root(r["commitment"] for r in sealed)  # fixed before any decryption
    revealed = [_reveal_one(cipher, auction_id, auction["starting_price"], r) for r in sealed]
    winner, outcome = select_winner(revealed, auction["reserve_price"])

    for b in revealed:
        await repo.record_reveal(session, b.bid_id, amount=b.amount, nonce=b.nonce,
                                 verified=b.valid, invalid_reason=b.invalid_reason)
        if b.invalid_reason in ("decryption_failed", "commitment_mismatch"):
            await audit.record(session, actor_id=None, action="bid.tamper_detected", entity_type="auction",
                               entity_id=str(auction_id),
                               metadata={"bid_id": str(b.bid_id), "reason": b.invalid_reason})

    valid_count = sum(b.valid for b in revealed)
    await repo.insert_result(session, {
        "auction_id": auction_id,
        "winner_bid_id": winner.bid_id if winner else None,
        "winner_id": winner.bidder_id if winner else None,
        "clearing_price": winner.amount if winner else None,
        "total_bids": len(revealed),
        "valid_bids": valid_count,
        "reserve_met": winner is not None,
        "commitments_root": root,
        "outcome": outcome,
    })
    await repo.mark_closed(session, auction_id)
    await audit.record(
        session, actor_id=None, action="auction.closed", entity_type="auction", entity_id=str(auction_id),
        metadata={"via": "reveal_engine", "outcome": outcome, "total_bids": len(revealed),
                  "valid_bids": valid_count, "commitments_root": root},
    )

    base = {"auction_id": str(auction_id), "title": auction["title"]}
    for b in revealed:
        if winner and b.bid_id == winner.bid_id:
            await repo.insert_notification(session, b.bidder_id, "auction.won",
                                           {**base, "amount": b.amount, "currency": auction["currency"]})
        else:
            await repo.insert_notification(session, b.bidder_id, "auction.ended",
                                           {**base, "outcome": outcome, "your_bid_valid": b.valid})
    # Bidders whose bid was still withdrawn: neutral notice, never won/lost (their bid was not opened).
    await repo.notify_withdrawn_at_close(session, auction_id)
    # The creating Admin: outcome and bid count only (never an amount or a bidder).
    await events.notify_admin(session, events.ADMIN_RESULTS, [auction_id])


async def finalize_due(session_factory: async_sessionmaker[AsyncSession], cipher: BidCipher | None) -> int:
    if cipher is None:
        return 0
    done, failed = 0, []
    for _ in range(MAX_AUCTIONS_PER_TICK):
        async with session_factory() as session:
            try:
                auction_id = await finalize_one(session, cipher, failed)
            except FinalizeError as exc:
                failed.append(exc.auction_id)  # skip it for the rest of this tick; retried next tick
                logger.exception("Reveal failed for auction %s; it stays in 'closing'", exc.auction_id)
                continue
        if auction_id is None:
            break
        done += 1
        logger.info("Auction %s finalized by the reveal engine", auction_id)
    return done
