"""Sealed-bid API schemas.

Strict types on input (no coercion: "100" or 1.5 are rejected, never guessed).
Receipts never contain the bid amount; amounts are returned only after closure.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from app.core.bid_crypto import MAX_AMOUNT

HEX64 = r"^[0-9a-f]{64}$"


class BidSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: StrictInt = Field(ge=0, le=MAX_AMOUNT, description="Bid in minor units (paise)")
    nonce: str = Field(pattern=HEX64, description="32 random bytes, lowercase hex, fresh for every revision")
    commitment: str = Field(pattern=HEX64, description="SHA-256 commitment computed by the client")


class BidReceipt(BaseModel):
    """Proof of a sealed submission. Deliberately contains no amount."""

    auction_id: UUID
    bid_id: UUID
    revision: int
    commitment: str
    submitted_at: datetime
    first_submitted_at: datetime
    duplicate: bool = Field(default=False, description="True when the same commitment was re-sent (idempotent retry)")
    withdrawn: bool = Field(default=False, description="True when the current revision has been withdrawn")
    withdrawn_at: datetime | None = None


class MyBid(BaseModel):
    bid: BidReceipt | None


class WithdrawalReceipt(BaseModel):
    """Proof that a sealed revision was withdrawn. Contains no amount and no nonce."""

    auction_id: UUID
    bid_id: UUID
    withdrawn_revision: int
    commitment: str = Field(description="Commitment of the withdrawn revision (matches that revision's receipt)")
    withdrawn_at: datetime
    revisions_remaining: int = Field(description="New sealed bids still allowed on this auction")


BidEventType = Literal["submitted", "revised", "withdrawn", "resubmitted"]


class MyBidEvent(BaseModel):
    """One entry of YOUR bid history. No amount, nonce, IP or device data."""

    event: BidEventType
    revision: int
    commitment: str
    occurred_at: datetime


class MyBidHistory(BaseModel):
    auction_id: UUID
    bid_id: UUID
    events: list[MyBidEvent]


class MyBidOutcome(BaseModel):
    """Only present after the auction is officially closed (reveal engine finished)."""

    outcome: Literal["winner", "reserve_not_met", "no_valid_bids", "no_bids"]
    won: bool
    my_amount: int | None = Field(description="Your revealed amount; null if your bid was withdrawn or invalid")
    my_rank: int | None = Field(description="Rank among verified bids; null if not ranked")
    my_bid_verified: bool | None
    clearing_price: int | None
    finalized_at: datetime


class MyBidSummary(BaseModel):
    """One auction you have bid on. Before closure this NEVER contains an amount:
    the amount lives only in the local receipt on the device used to bid."""

    auction_id: UUID
    title: str
    status: str
    category: str
    primary_image_url: str | None
    starting_price: int
    currency: str
    start_time: datetime
    end_time: datetime
    bid_id: UUID
    revision: int = Field(description="Latest accepted revision (the receipt to look up locally)")
    commitment: str = Field(description="Commitment of the latest revision (matches the local receipt)")
    first_submitted_at: datetime
    submitted_at: datetime
    withdrawn: bool
    withdrawn_at: datetime | None
    revisions_remaining: int
    is_closed: bool
    result: MyBidOutcome | None = None


Outcome = Literal["winner", "reserve_not_met", "no_valid_bids", "no_bids"]


class RevealedBid(BaseModel):
    """One revealed bid, anonymised: anyone can recompute its commitment only if
    they also know the bidder id, which is never published."""

    commitment: str
    amount: int | None
    nonce: str | None
    verified: bool
    invalid_reason: str | None
    is_winner: bool


class MyResult(BaseModel):
    commitment: str
    amount: int | None
    verified: bool
    rank: int | None
    won: bool


class AuctionResult(BaseModel):
    auction_id: UUID
    outcome: Outcome
    clearing_price: int | None
    currency: str
    total_bids: int
    valid_bids: int
    reserve_met: bool
    commitments_root: str | None
    finalized_at: datetime
    bids: list[RevealedBid]
    my_result: MyResult | None = None


class AdminRevealedBid(RevealedBid):
    bidder_id: UUID
    bidder_name: str
    bidder_email: str | None = None
    revision: int
    submitted_at: datetime


class AdminResultSummary(BaseModel):
    """Computed from verified, revealed bids only (never estimated)."""
    unique_bidders: int
    valid_bids: int
    total_submissions: int  # sum of each bidder's revision number
    total_revisions: int    # submissions beyond each bidder's first
    highest_valid_bid: int | None
    second_highest_valid_bid: int | None
    winning_bid: int | None
    reserve_price: int | None
    reserve_met: bool
    closed_early_by_admin: bool


class AdminAuctionResult(AuctionResult):
    winner_id: UUID | None
    winner_name: str | None
    winner_email: str | None = None
    bids: list[AdminRevealedBid]  # type: ignore[assignment]
    summary: AdminResultSummary


class AuditVerification(BaseModel):
    checked: int
    intact: bool
    first_broken_seq: int | None
    head_hash: str | None


class Notification(BaseModel):
    id: UUID
    type: str
    payload: dict
    read_at: datetime | None
    created_at: datetime


class NotificationPage(BaseModel):
    """A page of the caller's own notifications, newest first."""
    items: list[Notification]
    total: int    # rows matching the filter (all, or unread only)
    unread: int   # the caller's unread count overall
    limit: int
    offset: int


class MarkAllReadResult(BaseModel):
    updated: int
