"""Auction API schemas.

Separate public and admin shapes so confidential fields (reserve_price) can
never leak into bidder responses by accident.
"""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

AuctionStatus = Literal["draft", "scheduled", "live", "closing", "closed", "cancelled"]

# Statuses a bidder may ever see.
PUBLIC_STATUSES: tuple[AuctionStatus, ...] = ("scheduled", "live", "closing", "closed")

# Upper bound on prices (minor units) to reject absurd input: 1e12 paise = ₹10 billion.
MAX_PRICE = 1_000_000_000_000


class AuctionPublic(BaseModel):
    """What bidders see. Prices are in minor units (e.g. paise)."""

    id: UUID
    title: str
    description: str
    category: str
    item_condition: str | None
    starting_price: int
    currency: str
    start_time: datetime
    end_time: datetime
    status: AuctionStatus
    bid_count: int | None = Field(
        default=None, description="Number of sealed bids; null when hidden by the admin."
    )
    created_at: datetime


class AuctionAdmin(AuctionPublic):
    reserve_price: int | None
    show_bid_count: bool
    created_by: UUID
    updated_at: datetime
    bid_count: int  # type: ignore[assignment]  # admins always see the count (never amounts)


class AuctionCreate(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(default="", max_length=5000)
    category: str = Field(default="general", min_length=1, max_length=60)
    item_condition: str | None = Field(default=None, max_length=60)
    starting_price: int = Field(ge=0, le=MAX_PRICE)
    reserve_price: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    currency: Literal["INR"] = "INR"
    start_time: datetime
    end_time: datetime
    status: Literal["draft", "scheduled"] = "draft"
    show_bid_count: bool = True

    @field_validator("title", "description", "category", "item_condition")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("start_time", "end_time")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("must include a timezone offset (e.g. 2026-12-01T10:00:00Z)")
        return value

    @model_validator(mode="after")
    def _check_consistency(self) -> "AuctionCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        if self.end_time <= datetime.now(UTC):
            raise ValueError("end_time must be in the future")
        if self.reserve_price is not None and self.reserve_price < self.starting_price:
            raise ValueError("reserve_price cannot be lower than starting_price")
        return self
