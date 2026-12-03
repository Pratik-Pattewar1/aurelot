"""List (and optionally delete) Storage objects whose auction no longer exists.

    python scripts/storage_orphans.py            # list only
    python scripts/storage_orphans.py --delete   # delete exactly the listed orphans

An object is an orphan only if its folder name is an auction id with NO row in
public.auctions and the object is referenced by no auction_images row. Objects of
existing auctions are never touched.
"""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.db.session import create_engine, create_session_factory  # noqa: E402
from app.services.storage import StorageClient  # noqa: E402


async def main(delete: bool) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    try:
        async with create_session_factory(engine)() as s:
            orphans = list((await s.execute(text(
                """select o.name from storage.objects o
                   where o.bucket_id = :b
                     and split_part(o.name, '/', 1) ~ '^[0-9a-f-]{36}$'
                     and not exists (select 1 from public.auctions a where a.id::text = split_part(o.name, '/', 1))
                     and not exists (select 1 from public.auction_images i where i.storage_path = o.name)
                   order by o.name"""), {"b": settings.storage_bucket})).scalars())
        print(f"orphaned objects: {len(orphans)}")
        for name in orphans:
            print("  ", name)
        if delete and orphans:
            storage = StorageClient(settings)
            try:
                await storage.delete(orphans)
            finally:
                await storage.aclose()
            print("deleted")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main("--delete" in sys.argv[1:]))
