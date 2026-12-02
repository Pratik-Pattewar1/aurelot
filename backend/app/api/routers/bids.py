"""Sealed bidding endpoints for signed-in users."""

from uuid import UUID

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text

from app.api.deps import BidCipherDep, CurrentUserDep, SessionDep
from app.core.errors import NotFoundError
from app.schemas.bid import AuctionResult, BidReceipt, BidSubmit, MyBid, Notification
from app.services import bidding, results

router = APIRouter(tags=["bidding"])


@router.post("/auctions/{auction_id}/bid", response_model=BidReceipt, status_code=status.HTTP_201_CREATED,
             summary="Submit or revise your sealed bid (returns a receipt, never the amount)")
async def submit_bid(
    auction_id: UUID, payload: BidSubmit, user: CurrentUserDep, session: SessionDep,
    cipher: BidCipherDep, request: Request, response: Response,
) -> BidReceipt:
    receipt = await bidding.submit_bid(
        session, cipher, user, auction_id, payload,
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    if receipt.duplicate:
        response.status_code = status.HTTP_200_OK
    return receipt


@router.get("/auctions/{auction_id}/my-bid", response_model=MyBid, summary="Your current sealed bid receipt")
async def my_bid(auction_id: UUID, user: CurrentUserDep, session: SessionDep) -> MyBid:
    return await bidding.get_my_bid(session, user, auction_id)


@router.get("/auctions/{auction_id}/results", response_model=AuctionResult,
            summary="Revealed results (only after the auction closes; bidder identities withheld)")
async def auction_results(auction_id: UUID, user: CurrentUserDep, session: SessionDep) -> AuctionResult:
    return await results.public_result(session, user, auction_id)


@router.get("/me/notifications", response_model=list[Notification], summary="Your notifications")
async def my_notifications(user: CurrentUserDep, session: SessionDep) -> list[Notification]:
    rows = await session.execute(
        text("""select id, type, payload, read_at, created_at from public.notifications
                where user_id = :u order by created_at desc limit 50"""),
        {"u": user.id},
    )
    return [Notification.model_validate(dict(r)) for r in rows.mappings()]


@router.post("/me/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT,
             summary="Mark one of your notifications as read")
async def mark_read(notification_id: UUID, user: CurrentUserDep, session: SessionDep) -> Response:
    result = await session.execute(
        text("""update public.notifications set read_at = coalesce(read_at, now())
                where id = :id and user_id = :u"""),
        {"id": notification_id, "u": user.id},
    )
    if result.rowcount == 0:
        raise NotFoundError("Notification not found")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
