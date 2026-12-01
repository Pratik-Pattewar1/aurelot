"""Data access for auction images (metadata only; bytes live in Supabase Storage)."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

_COLUMNS = "id, auction_id, storage_path, alt_text, is_primary, sort_order, width, height"


async def list_for_auction(session: AsyncSession, auction_id: UUID) -> list[RowMapping]:
    rows = await session.execute(
        text(
            f"""select {_COLUMNS} from public.auction_images
                where auction_id = :id order by is_primary desc, sort_order, created_at"""
        ),
        {"id": auction_id},
    )
    return list(rows.mappings().all())


async def count_for_auction(session: AsyncSession, auction_id: UUID) -> int:
    return int(await session.scalar(
        text("select count(*) from public.auction_images where auction_id = :id"), {"id": auction_id}
    ) or 0)


async def get(session: AsyncSession, auction_id: UUID, image_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(f"select {_COLUMNS} from public.auction_images where id = :img and auction_id = :id"),
        {"img": image_id, "id": auction_id},
    )
    return result.mappings().one_or_none()


async def insert(
    session: AsyncSession, *, auction_id: UUID, storage_path: str, alt_text: str,
    is_primary: bool, width: int, height: int, size_bytes: int, content_type: str,
) -> UUID:
    return await session.scalar(
        text(
            """
            insert into public.auction_images
              (auction_id, storage_path, alt_text, is_primary, sort_order, width, height, size_bytes, content_type)
            values (:auction_id, :path, :alt, :primary,
                    (select coalesce(max(sort_order), -1) + 1 from public.auction_images where auction_id = :auction_id),
                    :w, :h, :size, :ctype)
            returning id
            """
        ),
        {"auction_id": auction_id, "path": storage_path, "alt": alt_text, "primary": is_primary,
         "w": width, "h": height, "size": size_bytes, "ctype": content_type},
    )


async def set_primary(session: AsyncSession, auction_id: UUID, image_id: UUID) -> None:
    # Two statements because of the partial unique index on (auction_id) where is_primary.
    await session.execute(
        text("update public.auction_images set is_primary = false where auction_id = :id and is_primary"),
        {"id": auction_id},
    )
    await session.execute(
        text("update public.auction_images set is_primary = true where id = :img and auction_id = :id"),
        {"img": image_id, "id": auction_id},
    )


async def set_alt_text(session: AsyncSession, image_id: UUID, alt_text: str) -> None:
    await session.execute(
        text("update public.auction_images set alt_text = :alt where id = :img"), {"alt": alt_text, "img": image_id}
    )


async def delete(session: AsyncSession, image_id: UUID) -> None:
    await session.execute(text("delete from public.auction_images where id = :img"), {"img": image_id})


async def promote_first_if_no_primary(session: AsyncSession, auction_id: UUID) -> None:
    await session.execute(
        text(
            """
            update public.auction_images set is_primary = true
            where id = (select id from public.auction_images where auction_id = :id
                        order by sort_order, created_at limit 1)
              and not exists (select 1 from public.auction_images where auction_id = :id and is_primary)
            """
        ),
        {"id": auction_id},
    )
