"""Post-closure results. Reveal columns are only populated after closure (DB
trigger), and these functions additionally refuse to answer before 'closed'."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser
from app.core.errors import ConflictError, NotFoundError
from app.repositories import auctions as auction_repo, bids as repo
from app.schemas.auction import PUBLIC_STATUSES
from app.schemas.bid import AdminAuctionResult, AdminResultSummary, AdminRevealedBid, AuctionResult, AuditVerification, MyResult, RevealedBid


async def _load(session: AsyncSession, auction_id: UUID, *, admin: bool, actor_id: UUID | None = None):
    if admin:
        exists = await auction_repo.get_admin(session, auction_id)
        if exists is not None and actor_id is not None and exists["created_by"] != actor_id:
            exists = None  # another administrator's auction: not visible
    else:
        exists = await auction_repo.get_by_id_with_status(session, auction_id, PUBLIC_STATUSES)
    if exists is None:
        raise NotFoundError("Auction not found")
    result = await repo.get_result(session, auction_id)
    if result is None or result["status"] != "closed":
        raise ConflictError("Results are published after the auction closes", code="results_not_available")
    return result, await repo.list_revealed(session, auction_id)


def _common(result) -> dict:
    return {
        "auction_id": result["auction_id"], "outcome": result["outcome"],
        "clearing_price": result["clearing_price"], "currency": result["currency"],
        "total_bids": result["total_bids"], "valid_bids": result["valid_bids"],
        "reserve_met": result["reserve_met"],
        "commitments_root": result["commitments_root"].strip() if result["commitments_root"] else None,
        "finalized_at": result["finalized_at"],
    }


def _public_bid(row, winner_bid_id) -> dict:
    return {
        "commitment": row["commitment"].strip(), "amount": row["revealed_amount"],
        "nonce": row["revealed_nonce"].strip() if row["revealed_nonce"] else None,
        "verified": row["commitment_verified"], "invalid_reason": row["invalid_reason"],
        "is_winner": row["id"] == winner_bid_id,
    }


async def public_result(session: AsyncSession, user: CurrentUser, auction_id: UUID) -> AuctionResult:
    result, rows = await _load(session, auction_id, admin=False)
    bids = [RevealedBid(**_public_bid(r, result["winner_bid_id"])) for r in rows]  # no identities

    my_result = None
    valid_rank = [r for r in rows if r["commitment_verified"]]
    for r in rows:
        if r["bidder_id"] == user.id:
            rank = next((i + 1 for i, v in enumerate(valid_rank) if v["id"] == r["id"]), None)
            my_result = MyResult(commitment=r["commitment"].strip(), amount=r["revealed_amount"],
                                 verified=r["commitment_verified"], rank=rank,
                                 won=r["id"] == result["winner_bid_id"])
    return AuctionResult(**_common(result), bids=bids, my_result=my_result)


async def admin_result(session: AsyncSession, auction_id: UUID, actor_id: UUID | None = None) -> AdminAuctionResult:
    """Only reachable after verified closure (_load refuses otherwise): admins never see live amounts."""
    result, rows = await _load(session, auction_id, admin=True, actor_id=actor_id)
    bids = [
        AdminRevealedBid(**_public_bid(r, result["winner_bid_id"]), bidder_id=r["bidder_id"],
                         bidder_name=r["bidder_name"] or "", bidder_email=r["bidder_email"],
                         revision=r["revision"], submitted_at=r["submitted_at"])
        for r in rows
    ]
    valid_amounts = sorted((r["revealed_amount"] for r in rows if r["commitment_verified"]), reverse=True)
    summary = AdminResultSummary(
        unique_bidders=len({r["bidder_id"] for r in rows}),
        valid_bids=len(valid_amounts),
        total_submissions=sum(r["revision"] for r in rows),
        total_revisions=sum(r["revision"] - 1 for r in rows),
        highest_valid_bid=valid_amounts[0] if valid_amounts else None,
        second_highest_valid_bid=valid_amounts[1] if len(valid_amounts) > 1 else None,
        winning_bid=result["clearing_price"],
        reserve_price=result["reserve_price"],
        reserve_met=bool(result["reserve_met"]),
        closed_early_by_admin=bool(result["closed_early"]),
    )
    return AdminAuctionResult(**_common(result), bids=bids, winner_id=result["winner_id"],
                              winner_name=result["winner_name"], winner_email=result["winner_email"],
                              summary=summary)


async def verify_audit_chain(session: AsyncSession) -> AuditVerification:
    row = (await session.execute(text("select * from public.audit_chain_verify()"))).mappings().one()
    return AuditVerification(checked=row["checked"], intact=row["first_broken_seq"] is None,
                             first_broken_seq=row["first_broken_seq"],
                             head_hash=row["head_hash"].strip() if row["head_hash"] else None)
