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

# Canonical marketplace categories: the exact values stored in auctions.category
# (same spelling as the admin form and the AI listing assistant).
Category = Literal[
    "Art", "Cameras", "Books", "Collectibles", "Electronics", "Furniture", "Textiles", "Antiques",
    "Musical Instruments", "Handcrafted", "Home Decor", "Jewellery", "Tech Accessories", "Vintage",
    "Watches", "Fashion", "Sports",
]
CATEGORIES: tuple[str, ...] = Category.__args__  # type: ignore[attr-defined]


class CategoryList(BaseModel):
    items: list[str]

# Upper bound on prices (minor units) to reject absurd input: 1e12 paise = ₹10 billion.
MAX_PRICE = 1_000_000_000_000


class AuctionImage(BaseModel):
    id: UUID
    url: str
    alt_text: str
    is_primary: bool
    sort_order: int
    width: int | None = None
    height: int | None = None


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
    primary_image_url: str | None = None
    image_urls: list[str] = Field(default_factory=list, description="Up to 5 photo URLs, cover first")
    created_at: datetime


class AuctionPublicDetail(AuctionPublic):
    images: list[AuctionImage] = []


class AuctionAdmin(AuctionPublic):
    reserve_price: int | None
    show_bid_count: bool
    created_by: UUID
    updated_at: datetime
    version: int
    is_demo: bool = Field(default=False, description="Demonstration catalogue listing (admin-only flag)")
    bid_count: int  # type: ignore[assignment]  # admins always see the count (never amounts)


class AuctionAdminDetail(AuctionAdmin):
    cancel_reason: str | None = None
    images: list[AuctionImage] = []


# ---------------------------------------------------------------------------
# Write models
# ---------------------------------------------------------------------------
def _strip(value: str | None) -> str | None:
    return value.strip() if isinstance(value, str) else value


def _require_tz(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("must include a timezone offset (e.g. 2026-12-01T10:00:00Z)")
    return value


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
    status: Literal["draft"] = "draft"  # publishing is a separate, checked action
    show_bid_count: bool = True

    _strip_text = field_validator("title", "description", "category", "item_condition")(_strip)
    _tz = field_validator("start_time", "end_time")(_require_tz)

    @model_validator(mode="after")
    def _check_consistency(self) -> "AuctionCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        if self.end_time <= datetime.now(UTC):
            raise ValueError("end_time must be in the future")
        if self.reserve_price is not None and self.reserve_price < self.starting_price:
            raise ValueError("reserve_price cannot be lower than starting_price")
        return self


class AuctionUpdate(BaseModel):
    """Partial update. Only fields present in the request body are changed.
    `version` must match the current version (optimistic locking)."""

    version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    item_condition: str | None = Field(default=None, max_length=60)
    starting_price: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    reserve_price: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    start_time: datetime | None = None
    end_time: datetime | None = None
    show_bid_count: bool | None = None

    _strip_text = field_validator("title", "description", "category", "item_condition")(_strip)
    _tz = field_validator("start_time", "end_time")(_require_tz)

    @model_validator(mode="after")
    def _no_null_for_required_columns(self) -> "AuctionUpdate":
        # reserve_price and item_condition may be cleared with null; the rest may not.
        for name in ("title", "description", "category", "starting_price", "start_time",
                     "end_time", "show_bid_count"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class VersionedAction(BaseModel):
    version: int = Field(ge=1)


class CancelRequest(VersionedAction):
    reason: str = Field(min_length=5, max_length=500)

    _strip_reason = field_validator("reason")(_strip)


class CloseRequest(VersionedAction):
    """Manual early closure. `confirm` must be true: closing stops bidding immediately."""
    confirm: bool = Field(description="Explicit confirmation that bidding stops now")
    note: str | None = Field(default=None, max_length=500)

    _strip_note = field_validator("note")(_strip)


class ImageUpdate(BaseModel):
    is_primary: bool | None = None
    alt_text: str | None = Field(default=None, max_length=300)
