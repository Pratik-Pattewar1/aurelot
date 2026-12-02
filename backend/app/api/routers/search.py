"""Natural-language auction search for signed-in users (public listing data only)."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import CurrentUserDep, SessionDep, StorageDep
from app.services.search import SearchResponse, search

router = APIRouter(tags=["search"])


@router.get("/search", response_model=SearchResponse,
            summary="Natural-language search, e.g. 'vintage cameras under 10000 ending this week'")
async def search_auctions(
    _: CurrentUserDep, session: SessionDep, storage: StorageDep, request: Request,
    q: Annotated[str, Query(min_length=1, max_length=300)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SearchResponse:
    return await search(session, storage, request.app.state.embedder, q, limit)
