"""Add licensed photos to the original SAMPLE listings from database/seed.sql that have none.

    python scripts/fix_seed_images.py candidates            # search + save candidates for review
    python scripts/fix_seed_images.py apply KEY=INDEX ...    # attach the reviewed photo(s)
    python scripts/fix_seed_images.py unpublish KEY ...      # withdraw a sample listing that has no suitable photo

Only listings inserted by database/seed.sql (identified by exact title and no catalog_key)
are eligible; user-created auctions are never touched. Photos come from the same
Openverse pipeline as the catalogue (Flickr / museum CC0, PDM, CC BY, CC BY-SA), go
through the application's image pipeline into Storage, and are recorded in
database/catalog/seed_images.json and docs/ASSET_SOURCES.md. Each change is audited.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

import httpx
from sqlalchemy import text

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.db.session import create_engine, create_session_factory, unit_of_work  # noqa: E402
from app.repositories import audit, images as image_repo  # noqa: E402
from app.services.image_processing import process_image  # noqa: E402
from app.services.storage import StorageClient  # noqa: E402
from scripts.resolve_catalog_images import HEADERS, candidate, search, write_docs  # noqa: E402

TARGETS = {
    "seed-leica-m3": ("Vintage Leica M3 Rangefinder Camera", ["Leica M3", "Leica M3 camera", "Leica rangefinder"]),
    "seed-teak-desk": ("Mid-century Teak Writing Desk", ["teak desk", "mid-century desk", "danish desk", "midcentury desk", "wooden desk"]),
    "seed-kerala-watercolour": ("Original Watercolour: Monsoon over Kerala Backwaters",
                                ["watercolor houseboat", "watercolour backwaters", "watercolor painting Kerala", "watercolor palm river painting",
                                 "Kerala backwaters painting"]),
    "seed-god-small-things": ("Signed First Edition: The God of Small Things",
                              ["The God of Small Things", "God of Small Things book", "Arundhati Roy book"]),
    "seed-kanchipuram-saree": ("Hand-woven Kanchipuram Silk Saree",
                               ["Kanchipuram saree", "Kanchipuram silk", "kanjivaram saree", "kanchipuram sari"]),
}
# Illustrative photos: they show the TYPE of item, not the listed item itself (recorded in alt text and docs).
ILLUSTRATIVE = {"seed-kerala-watercolour", "seed-god-small-things", "seed-kanchipuram-saree"}
SHEET = BACKEND / ".cache" / "seed_candidates.jpg"
CANDIDATES = BACKEND / ".cache" / "seed_candidates.json"
MANIFEST = BACKEND.parent / "database" / "catalog" / "seed_images.json"


def find_candidates(only: list[str]) -> None:
    import io

    from PIL import Image, ImageDraw

    catalog = json.loads((BACKEND.parent / "database" / "catalog" / "catalog_images.json").read_text(encoding="utf-8"))
    used = {img["image_url"] for imgs in catalog.values() for img in imgs}  # never reuse a catalogue photo
    out = {}
    with httpx.Client(headers=HEADERS, timeout=40, follow_redirects=True) as c:
        for key, (_, queries) in TARGETS.items():
            if only and key not in only:
                continue
            seen, found = set(used), []
            for q in queries:
                for hit in search(c, q):
                    cd = candidate(hit)
                    if cd and cd["image_url"] not in seen:
                        found.append(cd)
                        seen.add(cd["image_url"])
                time.sleep(0.8)
            out[key] = found[:10]
            print(f"{key}: {len(found)} candidates")
            for i, cd in enumerate(out[key]):
                print(f"  [{i}] {cd['file'][:70]} | {cd['author'][:30]} | {cd['license']}")
        CANDIDATES.parent.mkdir(parents=True, exist_ok=True)
        CANDIDATES.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
        # Numbered review sheet: one row per listing.
        sheet = Image.new("RGB", (10 * 180 + 10, len(out) * 160), "white")
        draw = ImageDraw.Draw(sheet)
        for r, (key, cds) in enumerate(out.items()):
            for i, cd in enumerate(cds):
                url = cd["image_url"].replace("_b.jpg", "_n.jpg")
                try:
                    im = Image.open(io.BytesIO(c.get(url).content)).convert("RGB")
                    im.thumbnail((170, 130))
                    sheet.paste(im, (5 + i * 180, r * 160 + 5))
                except Exception:
                    pass
                draw.text((5 + i * 180, r * 160 + 140), f"{key[5:]} #{i}", fill="red")
        sheet.save(SHEET, quality=80)
        print("review sheet:", SHEET)


async def apply(picks: dict[str, int]) -> None:
    settings = get_settings()
    cands = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    engine = create_engine(settings)
    sessions = create_session_factory(engine)
    storage = StorageClient(settings)
    try:
        async with httpx.AsyncClient(headers=HEADERS, timeout=60, follow_redirects=True) as http:
            for key, idx in picks.items():
                title = TARGETS[key][0]
                img = cands[key][idx]
                async with sessions() as s:
                    row = (await s.execute(text(
                        """select a.id, a.status::text from public.auctions a
                           where a.title = :t and a.catalog_key is null
                             and not exists (select 1 from public.auction_images i where i.auction_id = a.id)"""),
                        {"t": title})).one_or_none()
                if row is None:
                    print(f"skip {key}: not found or already has a photo")
                    continue
                aid = row[0]
                raw = (await http.get(img["image_url"])).raise_for_status().content
                processed = process_image(raw)
                path = f"{aid}/{uuid.uuid4().hex}.webp"
                await storage.upload(path, processed.data, processed.content_type)
                try:
                    async with sessions() as s, unit_of_work(s):
                        alt = f"Illustrative photo (not the listed item): {title}" if key in ILLUSTRATIVE else title
                        await image_repo.insert(s, auction_id=aid, storage_path=path, alt_text=alt[:300], is_primary=True,
                                                width=processed.width, height=processed.height,
                                                size_bytes=len(processed.data), content_type=processed.content_type)
                        await audit.record(s, actor_id=None, action="catalog.sample_photo_added", entity_type="auction",
                                           entity_id=str(aid), metadata={"via": "fix_seed_images.py", "source": img["page_url"],
                                                                         "license": img["license"]})
                except BaseException:
                    await storage.delete([path])
                    raise
                manifest[key] = [{**img, "listing": title, "illustrative": key in ILLUSTRATIVE}]
                print(f"attached {key}: {img['file'][:60]} ({img['license']})")
        MANIFEST.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    finally:
        await storage.aclose()
        await engine.dispose()
    write_docs()


UNPUBLISH_REASON = ("Withdrawn from the public marketplace: no openly licensed photograph of this specific "
                    "original artwork is available, and an unrelated photo would misrepresent it.")


async def unpublish(keys: list[str]) -> None:
    """Withdraw seed sample listings that have no suitable photo (status -> cancelled; the record is kept).

    Only bid-free, photo-less seed rows in a public status are eligible; the change is audited.
    """
    engine = create_engine(get_settings())
    sessions = create_session_factory(engine)
    try:
        for key in keys:
            title = TARGETS[key][0]
            async with sessions() as s, unit_of_work(s):
                row = (await s.execute(text(
                    """select a.id, a.status::text from public.auctions a
                       where a.title = :t and a.catalog_key is null
                         and a.status in ('scheduled', 'live')
                         and not exists (select 1 from public.auction_images i where i.auction_id = a.id)
                         and not exists (select 1 from public.bids b where b.auction_id = a.id)
                       for update"""), {"t": title})).one_or_none()
                if row is None:
                    print(f"skip {key}: not found, already withdrawn, has a photo or has bids")
                    continue
                await s.execute(text("""update public.auctions set status = 'cancelled', cancel_reason = :r
                                        where id = :id"""), {"id": row[0], "r": UNPUBLISH_REASON})
                await audit.record(s, actor_id=None, action="catalog.sample_unpublished", entity_type="auction",
                                   entity_id=str(row[0]), metadata={"via": "fix_seed_images.py", "previous_status": row[1],
                                                                    "reason": UNPUBLISH_REASON})
            print(f"unpublished {key} ({title}); record kept as 'cancelled'")
    finally:
        await engine.dispose()
    write_docs()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # titles/authors may be non-ASCII (Windows console)
    if sys.argv[1:2] == ["candidates"]:
        find_candidates(sys.argv[2:])
    elif sys.argv[1:2] == ["apply"]:
        asyncio.run(apply({k: int(v) for k, v in (a.split("=") for a in sys.argv[2:])}))
    elif sys.argv[1:2] == ["unpublish"]:
        asyncio.run(unpublish(sys.argv[2:]))
    else:
        print(__doc__)
