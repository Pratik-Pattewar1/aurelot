"""Sealed bidding endpoints for signed-in users."""

from uuid import UUID

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from app.api.deps import BidCipherDep, CurrentUserDep, SessionDep, StorageDep
from app.schemas.bid import (
    AuctionResult, BidReceipt, BidSubmit, MarkAllReadResult, MyBid, MyBidHistory, MyBidSummary, Notification,
    NotificationPage, WithdrawalReceipt,
)
from app.schemas.common import Page
from app.services import bidding, my_bids, notifications, results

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


@router.post("/auctions/{auction_id}/bid/withdraw", response_model=WithdrawalReceipt,
             summary="Withdraw your current sealed bid while the auction is live (no amount involved)")
async def withdraw_bid(
    auction_id: UUID, user: CurrentUserDep, session: SessionDep, cipher: BidCipherDep, request: Request,
) -> WithdrawalReceipt:
    return await bidding.withdraw_bid(
        session, cipher, user, auction_id,
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@router.get("/me/bids", response_model=Page[MyBidSummary],
            summary="Auctions you have bid on (never an amount before official closure)")
async def list_my_bids(
    user: CurrentUserDep, session: SessionDep, storage: StorageDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[MyBidSummary]:
    return await my_bids.list_my_bids(session, storage, user, limit, offset)


@router.get("/me/bids/{auction_id}/events", response_model=MyBidHistory,
            summary="Your own bid history for one auction (commitments and times only)")
async def my_bid_events(auction_id: UUID, user: CurrentUserDep, session: SessionDep) -> MyBidHistory:
    return await my_bids.my_bid_history(session, user, auction_id)


@router.get("/auctions/{auction_id}/my-bid", response_model=MyBid, summary="Your current sealed bid receipt")
async def my_bid(auction_id: UUID, user: CurrentUserDep, session: SessionDep) -> MyBid:
    return await bidding.get_my_bid(session, user, auction_id)


@router.get("/auctions/{auction_id}/results", response_model=AuctionResult,
            summary="Revealed results (only after the auction closes; bidder identities withheld)")
async def auction_results(auction_id: UUID, user: CurrentUserDep, session: SessionDep) -> AuctionResult:
    return await results.public_result(session, user, auction_id)


@router.get("/me/notifications", response_model=list[Notification], summary="Your latest notifications (bell)")
async def my_notifications(user: CurrentUserDep, session: SessionDep) -> list[Notification]:
    return await notifications.latest(session, user.id)


@router.get("/me/notifications/page", response_model=NotificationPage,
            summary="Your notifications, paged newest first, with the unread count")
async def my_notifications_page(
    user: CurrentUserDep, session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    unread_only: bool = False,
) -> NotificationPage:
    return await notifications.page(session, user.id, limit, offset, unread_only)


@router.post("/me/notifications/read-all", response_model=MarkAllReadResult,
             summary="Mark all of your unread notifications as read")
async def mark_all_read(user: CurrentUserDep, session: SessionDep) -> MarkAllReadResult:
    return MarkAllReadResult(updated=await notifications.mark_all_read(session, user.id))


@router.post("/me/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT,
             summary="Mark one of your notifications as read")
async def mark_read(notification_id: UUID, user: CurrentUserDep, session: SessionDep) -> Response:
    await notifications.mark_read(session, user.id, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
