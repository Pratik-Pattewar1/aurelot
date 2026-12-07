"""Smart auction search over PUBLIC listing data, plus the embedding refresher."""

import logging

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.concurrency import run_in_threadpool

from app.ai.search import MODEL_NAME, Embedder, ParsedQuery, listing_text, parse_query, text_hash, to_pgvector
from app.schemas.auction import PUBLIC_STATUSES, AuctionPublic
from app.services.storage import StorageClient

logger = logging.getLogger("app.search")
MIN_SIMILARITY = 0.3            # raw cosine similarity needed to count as a match
MIN_SIMILARITY_IN_CATEGORY = 0.1  # lower bar when the listing is in a category the user named
CATEGORY_BOOST = 0.12

_PUBLIC = """
    a.id, a.title, a.description, a.category, a.item_condition, a.starting_price, a.currency,
    a.start_time, a.end_time, a.status::text as status, a.created_at,
    case when a.show_bid_count then (select count(*) from public.bids b where b.auction_id = a.id and b.withdrawn_at is null) end as bid_count,
    (select i.storage_path from public.auction_images i where i.auction_id = a.id
     order by i.is_primary desc, i.sort_order, i.created_at limit 1) as primary_image_path,
    (select coalesce(array_agg(x.storage_path), '{}') from (
       select i2.storage_path from public.auction_images i2 where i2.auction_id = a.id
       order by i2.is_primary desc, i2.sort_order, i2.created_at limit 5) x) as image_paths
"""


class SearchHit(AuctionPublic):
    relevance: float | None = None


class Interpretation(BaseModel):
    text: str
    min_price: int | None
    max_price: int | None
    ending_before: str | None
    statuses: list[str]
    categories: list[str]
    notes: list[str]


class SearchResponse(BaseModel):
    query: str
    mode: str  # semantic | keyword | filters
    interpreted: Interpretation
    items: list[SearchHit]


def _filters(p: ParsedQuery) -> tuple[str, dict]:
    statuses = [s for s in p.statuses if s in PUBLIC_STATUSES] or ["live", "scheduled"]
    sql, params = ["a.status::text = any(:statuses)"], {"statuses": statuses}
    if p.max_price is not None:
        sql.append("a.starting_price <= :max_price"); params["max_price"] = p.max_price
    if p.min_price is not None:
        sql.append("a.starting_price >= :min_price"); params["min_price"] = p.min_price
    if p.ending_before is not None:
        sql.append("a.end_time <= :ending_before"); params["ending_before"] = p.ending_before
    return " and ".join(sql), params


def _hit(row, storage: StorageClient, relevance: float | None) -> SearchHit:
    data = dict(row)
    path = data.pop("primary_image_path", None)
    data["image_urls"] = [storage.public_url(x) for x in (data.pop("image_paths", None) or [])]
    data.pop("similarity", None)
    data.pop("rank", None)
    data["primary_image_url"] = storage.public_url(path) if path else None
    return SearchHit(**data, relevance=None if relevance is None else round(relevance, 3))


async def search(session: AsyncSession, storage: StorageClient, embedder: Embedder, raw: str, limit: int = 20,
                 *, category: str | None = None) -> SearchResponse:
    p = parse_query(raw)
    where, params = _filters(p)
    if category is not None:  # explicit marketplace filter (?category=); visibility rules still apply
        where += " and a.category = :category"
        params["category"] = category
    category_only = bool(p.categories) and p.text == " ".join(p.categories).lower()
    if category_only:  # e.g. "electronics available for bidding": the category IS the request
        where += " and a.category = any(:cats)"
        params["cats"] = p.categories
    interpreted = Interpretation(text=p.text, min_price=p.min_price, max_price=p.max_price,
                                 ending_before=p.ending_before.isoformat() if p.ending_before else None,
                                 statuses=list(p.statuses), categories=p.categories, notes=p.notes)

    vectors = await run_in_threadpool(embedder.embed, [p.text]) if (p.text and embedder.available) else None
    if vectors:
        rows = (await session.execute(text(
            f"""select {_PUBLIC}, 1 - (e.embedding operator(extensions.<=>) cast(:q as extensions.vector)) as similarity
                from public.auctions a join public.auction_embeddings e on e.auction_id = a.id
                where {where}
                order by e.embedding operator(extensions.<=>) cast(:q as extensions.vector)
                limit 60"""), {**params, "q": to_pgvector(vectors[0])})).mappings().all()
        scored = []
        for r in rows:
            similarity, in_category = float(r["similarity"]), r["category"] in p.categories
            if category_only or similarity >= MIN_SIMILARITY or (in_category and similarity >= MIN_SIMILARITY_IN_CATEGORY):
                scored.append((similarity + (CATEGORY_BOOST if in_category else 0.0), r))
        scored.sort(key=lambda x: -x[0])
        items = [_hit(r, storage, s) for s, r in scored[:limit]]
        return SearchResponse(query=p.raw, mode="semantic", interpreted=interpreted, items=items)

    # Fallback: Postgres full-text search (or filters only when no text remains).
    if p.text:
        rows = (await session.execute(text(
            f"""select {_PUBLIC},
                       ts_rank(to_tsvector('english', coalesce(a.title,'') || ' ' || coalesce(a.category,'') || ' ' ||
                               coalesce(a.item_condition,'') || ' ' || coalesce(a.description,'')),
                               websearch_to_tsquery('english', :text)) as rank
                from public.auctions a
                where {where} and (
                  to_tsvector('english', coalesce(a.title,'') || ' ' || coalesce(a.category,'') || ' ' ||
                              coalesce(a.item_condition,'') || ' ' || coalesce(a.description,''))
                    @@ websearch_to_tsquery('english', :text)
                  or a.category = any(:cats))
                order by rank desc, a.end_time limit :limit"""),
            {**params, "text": p.text, "cats": p.categories, "limit": limit})).mappings().all()
        return SearchResponse(query=p.raw, mode="keyword", interpreted=interpreted,
                              items=[_hit(r, storage, float(r["rank"])) for r in rows])
    rows = (await session.execute(text(
        f"select {_PUBLIC} from public.auctions a where {where} order by a.end_time limit :limit"),
        {**params, "limit": limit})).mappings().all()
    return SearchResponse(query=p.raw, mode="filters", interpreted=interpreted, items=[_hit(r, storage, None) for r in rows])


async def refresh_embeddings(session_factory: async_sessionmaker[AsyncSession], embedder: Embedder, batch: int = 16) -> int:
    """Embed new/edited listings (public text only). Never touches the auctions row."""
    if not embedder.available:
        return 0
    async with session_factory() as s:
        rows = (await s.execute(text(
            """select a.id, a.title, a.category, a.item_condition, a.description, e.text_hash
               from public.auctions a left join public.auction_embeddings e on e.auction_id = a.id
               where a.status <> 'cancelled'
               order by a.updated_at desc limit 500"""))).mappings().all()
    todo = []
    for r in rows:
        t = listing_text(r["title"], r["category"], r["item_condition"], r["description"])
        if (r["text_hash"] or "").strip() != text_hash(t):
            todo.append((r["id"], t))
        if len(todo) >= batch:
            break
    if not todo:
        return 0
    vectors = await run_in_threadpool(embedder.embed, [t for _, t in todo])
    if not vectors:
        return 0
    async with session_factory() as s:
        for (auction_id, t), v in zip(todo, vectors, strict=True):
            await s.execute(text(
                """insert into public.auction_embeddings (auction_id, embedding, model, text_hash)
                   values (:id, cast(:v as extensions.vector), :m, :h)
                   on conflict (auction_id) do update set embedding = excluded.embedding, model = excluded.model,
                     text_hash = excluded.text_hash, embedded_at = now()"""),
                {"id": auction_id, "v": to_pgvector(v), "m": MODEL_NAME, "h": text_hash(t)})
        await s.commit()
    return len(todo)
