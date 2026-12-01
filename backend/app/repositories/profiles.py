"""Data access for profiles. SQL only; no business rules here."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession


async def get_profile(session: AsyncSession, user_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(
            """
            select id, full_name, role::text as role, is_suspended, created_at
            from public.profiles
            where id = :user_id
            """
        ),
        {"user_id": user_id},
    )
    return result.mappings().one_or_none()
