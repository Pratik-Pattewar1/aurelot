"""My Bids: the signed-in bidder's own participation and history.

Before an auction is officially closed nothing here contains an amount (the
server cannot know it without decrypting, which only the reveal engine does
after closure). The bidding device shows the amount from its local receipt;
other devices show that it is unavailable there.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser
from app.core.errors import NotFoundError, PermissionDeniedError
from app.repositories import bids as repo
from app.schemas.bid import MyBidEvent, MyBidHistory, MyBidOutcome, MyBidSummary
from app.schemas.common import Page
from app.services.bidding import MAX_REVISIONS
from app.services.storage import StorageClient


def _require_bidder(user: CurrentUser) -> None:
    if user.role != "bidder":
        raise PermissionDeniedError("Only bidder accounts have bids", code="bidders_only")


def _summary(row, storage: StorageClient) -> MyBidSummary:
    path = row["primary_image_path"]
    result = None
    if row["status"] == "closed" and row["has_result"]:
        result = MyBidOutcome(
            outcome=row["outcome"], won=bool(row["won"]), my_amount=row["my_amount"], my_rank=row["my_rank"],
            my_bid_verified=row["my_bid_verified"], clearing_price=row["clearing_price"],
            finalized_at=row["finalized_at"],
        )
    return MyBidSummary(
        auction_id=row["auction_id"], title=row["title"], status=row["status"], category=row["category"],
        primary_image_url=storage.public_url(path) if path else None,
        starting_price=row["starting_price"], currency=row["currency"],
        start_time=row["start_time"], end_time=row["end_time"],
        bid_id=row["bid_id"], revision=row["revision"], commitment=row["commitment"].strip(),
        first_submitted_at=row["first_submitted_at"], submitted_at=row["submitted_at"],
        withdrawn=row["withdrawn_at"] is not None, withdrawn_at=row["withdrawn_at"],
        revisions_remaining=max(MAX_REVISIONS - row["revision"], 0),
        is_closed=row["status"] == "closed", result=result,
    )


async def list_my_bids(
    session: AsyncSession, storage: StorageClient, user: CurrentUser, limit: int, offset: int
) -> Page[MyBidSummary]:
    _require_bidder(user)
    rows, total = await repo.list_mine(session, user.id, limit, offset)
    return Page(items=[_summary(r, storage) for r in rows], total=total, limit=limit, offset=offset)


async def my_bid_history(session: AsyncSession, user: CurrentUser, auction_id: UUID) -> MyBidHistory:
    _require_bidder(user)
    rows = await repo.list_my_events(session, auction_id, user.id)
    if not rows:
        # Same answer whether the auction is missing or simply has no bid from you.
        raise NotFoundError("You have no bid on this auction", code="no_bid")
    return MyBidHistory(
        auction_id=auction_id, bid_id=rows[0]["bid_id"],
        events=[MyBidEvent(event=r["event"], revision=r["revision"], commitment=r["commitment"].strip(),
                           occurred_at=r["occurred_at"]) for r in rows],
    )
