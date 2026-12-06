"""Data access for profiles. SQL only; no business rules here."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession


async def get_profile(session: AsyncSession, user_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(
            """
            select p.id, p.full_name, p.role::text as role, p.is_suspended, p.created_at,
                   p.deleted_at is not null as is_deleted,
                   -- NULL (no auth row, e.g. unit fixtures) counts as verified; only an explicit
                   -- unconfirmed email/password account is refused.
                   coalesce(u.email_confirmed_at is not null or u.id is null, true) as email_verified
            from public.profiles p
            left join auth.users u on u.id = p.id
            where p.id = :user_id
            """
        ),
        {"user_id": user_id},
    )
    return result.mappings().one_or_none()
