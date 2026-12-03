"""Administrator endpoints. Every route requires role = admin (checked server-side
by the AdminDep dependency on EACH route, never by the caller)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile, status

from app.api.deps import AdminDep, SessionDep, StorageDep
from app.core.errors import BusinessRuleError
from app.schemas.auction import (
    AuctionAdmin,
    AuctionAdminDetail,
    AuctionCreate,
    AuctionStatus,
    AuctionUpdate,
    CancelRequest,
    CloseRequest,
    ImageUpdate,
    VersionedAction,
)
from app.schemas.common import Page
from app.schemas.bid import AdminAuctionResult, AuditVerification
from app.services import analytics as analytics_service, auction_admin as svc, lifecycle, results
from app.services.image_processing import MAX_UPLOAD_BYTES

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/auctions", response_model=Page[AuctionAdmin], summary="The caller's own auctions, incl. drafts")
async def list_auctions(
    admin: AdminDep,
    session: SessionDep,
    storage: StorageDep,
    status_filter: Annotated[AuctionStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[AuctionAdmin]:
    return await svc.list_admin(session, storage, limit, offset, status_filter, (q or "").strip() or None, admin.id)


@router.post("/auctions", response_model=AuctionAdminDetail, status_code=status.HTTP_201_CREATED,
             summary="Create a draft auction")
async def create_auction(
    payload: AuctionCreate, admin: AdminDep, session: SessionDep, storage: StorageDep
) -> AuctionAdminDetail:
    return await svc.create_auction(session, storage, admin.id, payload)


@router.get("/auctions/{auction_id}", response_model=AuctionAdminDetail, summary="Auction (admin view)")
async def get_auction(
    auction_id: UUID, admin: AdminDep, session: SessionDep, storage: StorageDep
) -> AuctionAdminDetail:
    return await svc.get_detail(session, storage, auction_id, admin.id)


@router.patch("/auctions/{auction_id}", response_model=AuctionAdminDetail,
              summary="Edit fields allowed in the current status (optimistic locking via `version`)")
async def update_auction(
    auction_id: UUID, payload: AuctionUpdate, admin: AdminDep, session: SessionDep, storage: StorageDep
) -> AuctionAdminDetail:
    return await svc.update_auction(session, storage, admin.id, auction_id, payload)


@router.post("/auctions/{auction_id}/publish", response_model=AuctionAdminDetail,
             summary="Draft -> scheduled (or live if the start time has arrived)")
async def publish(
    auction_id: UUID, body: VersionedAction, admin: AdminDep, session: SessionDep, storage: StorageDep
) -> AuctionAdminDetail:
    return await svc.publish(session, storage, admin.id, auction_id, body.version)


@router.post("/auctions/{auction_id}/unpublish", response_model=AuctionAdminDetail,
             summary="Scheduled -> draft")
async def unpublish(
    auction_id: UUID, body: VersionedAction, admin: AdminDep, session: SessionDep, storage: StorageDep
) -> AuctionAdminDetail:
    return await svc.unpublish(session, storage, admin.id, auction_id, body.version)


@router.post("/auctions/{auction_id}/cancel", response_model=AuctionAdminDetail,
             summary="Cancel a draft, scheduled or live auction (reason required)")
async def cancel(
    auction_id: UUID, body: CancelRequest, admin: AdminDep, session: SessionDep, storage: StorageDep
) -> AuctionAdminDetail:
    return await svc.cancel(session, storage, admin.id, auction_id, body)


@router.post("/auctions/{auction_id}/close", response_model=AuctionAdminDetail,
             summary="Close a live auction now (stops bidding, then the normal reveal engine runs)")
async def close_now(
    auction_id: UUID, body: CloseRequest, admin: AdminDep, session: SessionDep, storage: StorageDep, request: Request,
) -> AuctionAdminDetail:
    await svc.close_now(session, admin.id, auction_id, body)
    await lifecycle.close_auction_now(request.app.state.session_factory, request.app.state.bid_cipher)
    return await svc.get_detail(session, storage, auction_id, admin.id)


@router.delete("/auctions/{auction_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="Delete a draft auction")
async def delete_auction(
    auction_id: UUID, admin: AdminDep, session: SessionDep, storage: StorageDep,
    version: Annotated[int, Query(ge=1)],
) -> Response:
    await svc.delete_draft(session, storage, admin.id, auction_id, version)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/auctions/{auction_id}/images", response_model=AuctionAdminDetail,
             status_code=status.HTTP_201_CREATED, summary="Upload an item photo (JPEG/PNG/WebP, max 5 MB)")
async def upload_image(
    auction_id: UUID, admin: AdminDep, session: SessionDep, storage: StorageDep,
    file: Annotated[UploadFile, File()],
    alt_text: Annotated[str, Form(max_length=300)] = "",
) -> AuctionAdminDetail:
    # Read at most one byte over the limit, so huge uploads are not buffered entirely.
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise BusinessRuleError("Images must be 5 MB or smaller.", code="invalid_image")
    return await svc.add_image(session, storage, admin.id, auction_id, raw, alt_text)


@router.patch("/auctions/{auction_id}/images/{image_id}", response_model=AuctionAdminDetail,
              summary="Set primary image or alt text")
async def update_image(
    auction_id: UUID, image_id: UUID, payload: ImageUpdate,
    admin: AdminDep, session: SessionDep, storage: StorageDep,
) -> AuctionAdminDetail:
    return await svc.update_image(session, storage, admin.id, auction_id, image_id, payload)


@router.delete("/auctions/{auction_id}/images/{image_id}", response_model=AuctionAdminDetail,
               summary="Remove an image")
async def delete_image(
    auction_id: UUID, image_id: UUID, admin: AdminDep, session: SessionDep, storage: StorageDep
) -> AuctionAdminDetail:
    return await svc.delete_image(session, storage, admin.id, auction_id, image_id)


@router.get("/auctions/{auction_id}/results", response_model=AdminAuctionResult,
            summary="Revealed results with bidder identities (only after closure)")
async def auction_results(auction_id: UUID, admin: AdminDep, session: SessionDep) -> AdminAuctionResult:
    return await results.admin_result(session, auction_id, admin.id)


@router.get("/audit/verify", response_model=AuditVerification, summary="Verify the audit log hash chain")
async def verify_audit(_: AdminDep, session: SessionDep) -> AuditVerification:
    return await results.verify_audit_chain(session)


# ---------------------------------------------------------------- analytics --


@router.get("/analytics", summary="Platform analytics (post-closure money figures; counts only for live auctions)")
async def analytics(_: AdminDep, session: SessionDep) -> dict:
    return await analytics_service.compute(session)


@router.post("/analytics/report", response_model=analytics_service.AnalyticsReport,
             summary="AI narrative of the computed analytics (template fallback)")
async def analytics_report(admin: AdminDep, session: SessionDep, request: Request) -> analytics_service.AnalyticsReport:
    request.app.state.ai_rate_limiter.check(admin.id)
    facts = await analytics_service.compute(session)
    narrative_facts = {k: v for k, v in facts.items() if k != "top_auctions"}  # aggregates only: no titles/ids
    return await analytics_service.report(request.app.state.ai, narrative_facts)
