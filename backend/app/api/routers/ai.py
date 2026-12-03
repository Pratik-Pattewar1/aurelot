"""Admin-only AI endpoints. Every route depends on AdminDep."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from app.ai.listing import ListingSuggestion, suggest_listing
from app.api.deps import AdminDep, SessionDep
from app.services import integrity as integrity_service
from app.core.errors import BusinessRuleError
from app.services.image_processing import MAX_UPLOAD_BYTES, process_image

router = APIRouter(prefix="/admin/ai", tags=["ai"])


@router.get("/status", summary="AI availability (no secrets): configured, model chain, breaker states")
async def ai_status(_: AdminDep, request: Request) -> dict:
    ai = request.app.state.ai
    return {"configured": ai.configured, "model_chain": list(ai.chain), "breakers": ai.breakers.snapshot()}


@router.post("/listing-suggestions", response_model=ListingSuggestion,
             summary="Draft a listing from a photo (editable suggestion; never saved automatically)")
async def listing_suggestions(
    admin: AdminDep, request: Request, file: Annotated[UploadFile, File()],
) -> ListingSuggestion:
    request.app.state.ai_rate_limiter.check(admin.id)
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise BusinessRuleError("Images must be 5 MB or smaller.", code="invalid_image")
    sanitized = await run_in_threadpool(process_image, raw)  # same pipeline as uploads: sniff, strip EXIF, re-encode
    return await suggest_listing(request.app.state.ai, sanitized.data)


# ---------------------------------------------------------------- integrity --

# Real platform activity only. The labelled synthetic dataset is used exclusively by the
# automated model-evaluation tests (tests/test_integrity.py), never exposed through the API.
@router.post("/integrity/runs", summary="Run the Bid Integrity Monitor on real activity (metadata only)")
async def integrity_run(admin: AdminDep, session: SessionDep) -> dict:
    return await integrity_service.run(session, synthetic=False, admin_id=admin.id)


@router.get("/integrity/latest", summary="Latest integrity run on real activity, with flags and relationship graph")
async def integrity_latest(_: AdminDep, session: SessionDep) -> dict:
    return await integrity_service.latest(session, synthetic=False)


@router.patch("/integrity/flags/{flag_id}", summary="Record a human review decision (no automatic action)")
async def integrity_review(flag_id: UUID, body: integrity_service.FlagReview, admin: AdminDep, session: SessionDep) -> dict:
    return await integrity_service.review(session, flag_id=flag_id, admin_id=admin.id, payload=body)
