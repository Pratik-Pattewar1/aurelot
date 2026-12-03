"""Seed the demonstration marketplace catalogue (idempotent).

    python scripts/seed_catalog.py --dry-run   # show what would be created
    python scripts/seed_catalog.py             # create missing demo listings

Guarantees:
  * Never touches existing auctions: every demo listing carries a unique
    `catalog_key` (migration 014); keys that already exist are skipped.
  * No fake bidders and no bids: listings are created by the platform's real
    administrator account. "Closed" demo listings are inserted already past their
    end time and closed by the scheduler's own lifecycle step, so they end with
    outcome "no_bids" and never claim a winner.
  * Images go through the application's pipeline (validation, re-encode to WebP,
    metadata stripped) into the same Supabase Storage bucket; licensing and
    attribution are recorded in database/catalog/catalog_images.json and
    docs/ASSET_SOURCES.md, and a photo credit is appended to each description.
  * Dates are computed from the DATABASE clock at seed time, so the live /
    upcoming / closed mix is meaningful whenever the script is run.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import uuid
from collections import Counter
from datetime import timedelta
from pathlib import Path

import httpx
from sqlalchemy import text

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.db.session import create_engine, create_session_factory, unit_of_work  # noqa: E402
from app.repositories import audit, images as image_repo  # noqa: E402
from app.services import lifecycle  # noqa: E402
from app.services.image_processing import process_image  # noqa: E402
from app.services.storage import StorageClient  # noqa: E402
from scripts.catalog_data import ITEMS, CatalogItem, bucket  # noqa: E402

MANIFEST = BACKEND.parent / "database" / "catalog" / "catalog_images.json"
CACHE = BACKEND / ".cache" / "catalog"
HEADERS = {"User-Agent": "SilentBidNetwork-CatalogSeeder/1.0 httpx"}
SOURCE_NAMES = {"flickr": "Flickr", "rawpixel": "rawpixel", "brooklynmuseum": "Brooklyn Museum"}


def _h(key: str) -> int:
    return int(hashlib.sha256(key.encode()).hexdigest(), 16)


def schedule(item: CatalogItem, index: int, now):
    """(status to insert, start, end). Deterministic per key, relative to `now`."""
    h, kind = _h(item.key), bucket(index)
    if kind == "live":
        start = now - timedelta(days=1 + h % 9, hours=h % 7)
        end = now + timedelta(days=12 + h % 45, hours=(h >> 8) % 24)
        return "live", start, end
    if kind == "scheduled":
        start = now + timedelta(days=6 + h % 40, hours=(h >> 8) % 24)
        return "scheduled", start, start + timedelta(days=7 + h % 14)
    start = now - timedelta(days=35 + h % 25)
    return "live", start, now - timedelta(days=1 + h % 14, hours=(h >> 8) % 24)  # closed by run_tick below


def credit(images: list[dict]) -> str:
    parts = []
    for i, img in enumerate(images, 1):
        prefix = f"Photo {i}: " if len(images) > 1 else "Photo: "
        src = SOURCE_NAMES.get(img["source"], img["source"])
        parts.append(f"{prefix}“{img['file']}” by {img['author']}, {img['license']}, via {src} ({img['page_url']}).")
    return "\n\n" + " ".join(parts) + " Demonstration listing photo; the image illustrates the type of item listed."


async def image_bytes(client: httpx.AsyncClient, key: str, n: int, img: dict) -> bytes:
    cached = CACHE / f"{key}-{n}.img"
    marker = cached.with_suffix(".url")
    if cached.exists() and marker.exists() and marker.read_text() == img["image_url"]:
        return cached.read_bytes()
    r = await client.get(img["image_url"])
    r.raise_for_status()
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(r.content)
    marker.write_text(img["image_url"])
    return r.content


async def main(dry_run: bool) -> None:
    settings = get_settings()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    missing = [i.key for i in ITEMS if not manifest.get(i.key)]
    if missing:
        raise SystemExit(f"No licensed image recorded for: {missing}. Run resolve_catalog_images.py first.")

    engine = create_engine(settings)
    sessions = create_session_factory(engine)
    storage = StorageClient(settings)
    if not storage.configured and not dry_run:
        raise SystemExit("SUPABASE_SECRET_KEY is not configured; cannot upload images.")
    created, skipped = 0, 0
    try:
        async with sessions() as session:
            admin_id = await session.scalar(text(
                "select id from public.profiles where role = 'admin' and not is_suspended order by created_at limit 1"))
            if admin_id is None:
                raise SystemExit("No administrator account exists; promote one first (scripts/promote_admin.py).")
            existing = set((await session.execute(text(
                "select catalog_key from public.auctions where catalog_key is not null"))).scalars())
            now = await session.scalar(text("select now()"))

        async with httpx.AsyncClient(headers=HEADERS, timeout=60, follow_redirects=True) as http:
            for index, item in enumerate(ITEMS):
                if item.key in existing:
                    skipped += 1
                    continue
                status, start, end = schedule(item, index, now)
                imgs = manifest[item.key]
                if dry_run:
                    print(f"would create {bucket(index):9} {item.key:30} {len(imgs)} photo(s)  {item.title}")
                    created += 1
                    continue

                auction_id = uuid.uuid4()
                uploaded: list[tuple[str, object]] = []
                try:
                    for n, img in enumerate(imgs):
                        processed = await asyncio.to_thread(process_image, await image_bytes(http, item.key, n, img))
                        path = f"{auction_id}/{uuid.uuid4().hex}.webp"
                        await storage.upload(path, processed.data, processed.content_type)
                        uploaded.append((path, processed))

                    async with sessions() as session, unit_of_work(session):
                        await session.execute(text(
                            """insert into public.auctions (id, created_by, title, description, category, item_condition,
                                                            starting_price, start_time, end_time, status, catalog_key)
                               values (:id, :by, :title, :desc, :cat, :cond, :price, :start, :end,
                                       cast(:status as public.auction_status), :key)"""),
                            {"id": auction_id, "by": admin_id, "title": item.title,
                             "desc": (item.description + credit(imgs))[:5000], "cat": item.category,
                             "cond": item.condition, "price": item.price_rupees * 100,
                             "start": start, "end": end, "status": status, "key": item.key})
                        for n, (path, processed) in enumerate(uploaded):
                            await image_repo.insert(
                                session, auction_id=auction_id, storage_path=path,
                                alt_text=item.title if n == 0 else f"{item.title}, photo {n + 1}",
                                is_primary=n == 0, width=processed.width, height=processed.height,
                                size_bytes=len(processed.data), content_type=processed.content_type)
                        await audit.record(session, actor_id=None, action="catalog.demo_listing_created",
                                           entity_type="auction", entity_id=str(auction_id),
                                           metadata={"catalog_key": item.key, "via": "seed_catalog", "images": len(uploaded)})
                except BaseException:
                    if uploaded:
                        await storage.delete([p for p, _ in uploaded])  # never orphan objects
                    raise
                created += 1
                print(f"created {bucket(index):9} {item.key:30} {len(uploaded)} photo(s)", flush=True)

        if not dry_run:
            async with sessions() as session:  # close past-due demo listings with the scheduler's own step
                print("lifecycle tick:", await lifecycle.run_tick(session))
            async with sessions() as session:
                rows = (await session.execute(text(
                    """select status::text, count(*) filter (where catalog_key is not null), count(*)
                       from public.auctions group by 1 order by 1"""))).all()
                print("status   demo  all")
                for st, demo, total in rows:
                    print(f"{st:9} {demo:4} {total:4}")
    finally:
        await storage.aclose()
        await engine.dispose()
    print(f"{'planned' if dry_run else 'created'}: {created}, already present (skipped): {skipped}")
    if dry_run:
        print("mix:", Counter(bucket(i) for i, it in enumerate(ITEMS) if it.key not in existing))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    asyncio.run(main(ap.parse_args().dry_run))
