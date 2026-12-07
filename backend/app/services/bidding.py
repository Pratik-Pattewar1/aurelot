"""Sealed bid submission, revision, withdrawal and re-submission.

One transaction per submission:
  1. lock the auction row (the scheduler's closing step needs the same lock,
     so a bid and the closure can never interleave)
  2. check role, status, deadline (database clock), amount, commitment
  3. lock this bidder's existing bid; idempotent retry / replay checks
  4. encrypt (AES-256-GCM, AAD bound to the row), write, append bid_event, audit
Withdrawal follows the same lock order and checks, marks the CURRENT revision
withdrawn (nothing sealed is touched) and appends a 'withdrawn' event. A bid
after a withdrawal is a normal new revision that clears the withdrawal.
The amount is NEVER logged, audited, returned or decrypted here.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser
from app.core.bid_crypto import BidCipher, verify_commitment
from app.core.errors import (
    BusinessRuleError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ServiceUnavailableError,
)
from app.db.session import unit_of_work
from app.repositories import audit, bids as repo
from app.schemas.bid import BidReceipt, BidSubmit, MyBid, WithdrawalReceipt

MAX_REVISIONS = 50


def _receipt(row, *, duplicate: bool = False) -> BidReceipt:
    return BidReceipt(
        auction_id=row["auction_id"], bid_id=row["id"], revision=row["revision"],
        commitment=row["commitment"].strip(), submitted_at=row["submitted_at"],
        first_submitted_at=row["first_submitted_at"], duplicate=duplicate,
        withdrawn=row["withdrawn_at"] is not None, withdrawn_at=row["withdrawn_at"],
    )


def _require_cipher(cipher: BidCipher | None) -> BidCipher:
    if cipher is None:
        raise ServiceUnavailableError("Bidding is temporarily unavailable", code="bidding_unavailable")
    return cipher


def _require_bidder(user: CurrentUser) -> None:
    if user.role != "bidder":
        # Administrators and the Owner manage the platform; letting them bid would be a conflict of interest.
        raise PermissionDeniedError("Administrators cannot place bids", code="admins_cannot_bid")


def _require_open(auction) -> None:
    if auction is None or auction["status"] == "draft":
        raise NotFoundError("Auction not found")
    if auction["status"] == "scheduled":
        raise ConflictError("Bidding has not opened yet", code="bidding_not_open")
    if auction["status"] != "live" or not auction["is_open"]:
        raise ConflictError("Bidding for this auction has closed", code="bidding_closed")


async def submit_bid(
    session: AsyncSession, cipher: BidCipher | None, user: CurrentUser, auction_id: UUID,
    payload: BidSubmit, *, client_ip: str | None, user_agent: str | None,
) -> BidReceipt:
    cipher = _require_cipher(cipher)
    _require_bidder(user)

    # Cheap, lock-free check first: the commitment must match the claimed amount and nonce.
    if not verify_commitment(auction_id, user.id, payload.amount, payload.nonce, payload.commitment):
        raise BusinessRuleError("The bid commitment does not match the bid", code="commitment_mismatch")

    async with unit_of_work(session):
        auction = await repo.lock_auction_for_bidding(session, auction_id)
        _require_open(auction)
        if payload.amount < auction["starting_price"]:
            raise BusinessRuleError("Your bid must be at least the starting price", code="bid_too_low")

        existing = await repo.get_for_update(session, auction_id, user.id)
        withdrawn = existing is not None and existing["withdrawn_at"] is not None
        if existing is not None and not withdrawn and existing["commitment"].strip() == payload.commitment:
            return _receipt(existing, duplicate=True)  # retry of the current revision: no change
        # After a withdrawal, re-sending the withdrawn commitment is a replay (caught below).
        if await repo.commitment_used_before(session, auction_id, user.id, payload.commitment):
            # A previous revision being re-sent (replay). Every revision needs a fresh nonce.
            raise ConflictError("This sealed bid was already used. Submit with a fresh nonce.", code="commitment_reused")
        if existing is not None and existing["revision"] >= MAX_REVISIONS:
            # Re-submissions after a withdrawal are revisions too, so withdraw/re-bid cycles are bounded.
            raise ConflictError(f"You can revise a bid at most {MAX_REVISIONS} times", code="revision_limit")

        revision = 1 if existing is None else existing["revision"] + 1
        ciphertext, iv, key_version = cipher.encrypt(
            auction_id=auction_id, bidder_id=user.id, revision=revision,
            amount=payload.amount, nonce_hex=payload.nonce,
        )
        sealed = {"ciphertext": ciphertext, "iv": iv, "key_version": key_version, "commitment": payload.commitment}
        if existing is None:
            row = await repo.insert_bid(session, {"auction_id": auction_id, "bidder_id": user.id, **sealed})
        else:
            row = await repo.revise_bid(session, existing["id"], sealed)

        event = "submitted" if revision == 1 else ("resubmitted" if withdrawn else "revised")
        await repo.insert_event(
            session, bid_id=row["id"], auction_id=auction_id, bidder_id=user.id,
            event=event, revision=revision,
            commitment=payload.commitment, ip_hash=cipher.fingerprint(client_ip),
            ua_hash=cipher.fingerprint(user_agent),
        )
        await audit.record(
            session, actor_id=user.id, action=f"bid.{event}",
            entity_type="auction", entity_id=str(auction_id),
            metadata={"bid_id": str(row["id"]), "revision": revision},  # never the amount
        )
        # Private confirmation for the bidder only (RLS + Realtime deliver it to them alone).
        # Re-submission after a withdrawal is a "submitted" notice flagged as such.
        kind = "bid.revised" if event == "revised" else "bid.submitted"
        await repo.insert_notification(
            session, user.id, kind,
            {"auction_id": str(auction_id), "title": auction.get("title") or "", "revision": revision,
             "resubmitted": event == "resubmitted"},
            dedupe_key=f"{kind}:{row['id']}:{revision}",
        )
    return _receipt(row)


async def withdraw_bid(
    session: AsyncSession, cipher: BidCipher | None, user: CurrentUser, auction_id: UUID,
    *, client_ip: str | None, user_agent: str | None,
) -> WithdrawalReceipt:
    """Withdraw YOUR current sealed revision while the auction is live.

    The bid row, its ciphertext and every earlier event stay as they are; the
    database guard independently re-checks live status, the deadline (database
    clock) and that the account is an active bidder. Nothing is decrypted."""
    cipher = _require_cipher(cipher)  # same availability rule as bidding; also keys the IP/UA fingerprints
    _require_bidder(user)

    async with unit_of_work(session):
        # Same lock order as bidding and closure: auction row first, then the bid row.
        auction = await repo.lock_auction_for_bidding(session, auction_id)
        _require_open(auction)
        existing = await repo.get_for_update(session, auction_id, user.id)
        if existing is None:
            raise NotFoundError("You have no bid on this auction", code="no_bid")
        if existing["withdrawn_at"] is not None:
            raise ConflictError("Your bid on this auction is already withdrawn", code="already_withdrawn")

        row = await repo.mark_withdrawn(session, existing["id"])
        commitment = row["commitment"].strip()
        await repo.insert_event(
            session, bid_id=row["id"], auction_id=auction_id, bidder_id=user.id,
            event="withdrawn", revision=row["revision"], commitment=commitment,
            ip_hash=cipher.fingerprint(client_ip), ua_hash=cipher.fingerprint(user_agent),
        )
        await audit.record(
            session, actor_id=user.id, action="bid.withdrawn", entity_type="auction", entity_id=str(auction_id),
            metadata={"bid_id": str(row["id"]), "revision": row["revision"]},  # never the amount or nonce
        )
        await repo.insert_notification(
            session, user.id, "bid.withdrawn",
            {"auction_id": str(auction_id), "title": auction.get("title") or "", "revision": row["revision"]},
            dedupe_key=f"bid.withdrawn:{row['id']}:{row['revision']}",
        )
    return WithdrawalReceipt(
        auction_id=auction_id, bid_id=row["id"], withdrawn_revision=row["withdrawn_revision"],
        commitment=commitment, withdrawn_at=row["withdrawn_at"],
        revisions_remaining=max(MAX_REVISIONS - row["revision"], 0),
    )


async def get_my_bid(session: AsyncSession, user: CurrentUser, auction_id: UUID) -> MyBid:
    row = await repo.get_receipt(session, auction_id, user.id)
    return MyBid(bid=_receipt(row) if row else None)
