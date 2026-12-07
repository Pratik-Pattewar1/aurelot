"""Natural-language auction search. PUBLIC (listing data only), rate-limited per client IP."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import SessionDep, StorageDep
from app.schemas.auction import Category
from app.services.search import SearchResponse, search

router = APIRouter(tags=["search"])


@router.get("/search", response_model=SearchResponse,
            summary="Natural-language search, e.g. 'vintage cameras under 10000 ending this week'")
async def search_auctions(
    session: SessionDep, storage: StorageDep, request: Request,
    q: Annotated[str, Query(min_length=1, max_length=300)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    category: Annotated[Category | None, Query(description="Restrict results to one exact category")] = None,
) -> SearchResponse:
    request.app.state.search_rate_limiter.check(request.client.host if request.client else "unknown")
    return await search(session, storage, request.app.state.embedder, q, limit, category=category)
