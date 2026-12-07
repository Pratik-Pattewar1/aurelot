"""The signed-in user's own in-app notifications: list, page, mark one read, mark all read.

Every query is scoped to `user_id = :u` (the authenticated caller), on top of the
notifications_select_own / notifications_mark_read_own RLS policies. Notifications never
carry another bidder's identity or an unrevealed amount; this module only reads and
timestamps rows that the closing pipeline already wrote, and never changes a payload.
"""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.session import unit_of_work
from app.schemas.bid import Notification, NotificationPage

_COLUMNS = "id, type, payload, read_at, created_at"


async def latest(session: AsyncSession, user_id: UUID, limit: int = 50) -> list[Notification]:
    rows = await session.execute(
        text(f"""select {_COLUMNS} from public.notifications
                 where user_id = :u order by created_at desc, id desc limit :l"""),
        {"u": user_id, "l": limit},
    )
    return [Notification.model_validate(dict(r)) for r in rows.mappings()]


async def page(session: AsyncSession, user_id: UUID, limit: int, offset: int,
               unread_only: bool = False) -> NotificationPage:
    """A stable, newest-first page plus the total for this filter and the overall unread count."""
    where = "user_id = :u" + (" and read_at is null" if unread_only else "")
    counts = (await session.execute(
        text("""select count(*) as total_all, count(*) filter (where read_at is null) as unread
                from public.notifications where user_id = :u"""),
        {"u": user_id},
    )).one()
    total = counts.unread if unread_only else counts.total_all
    rows = await session.execute(
        text(f"""select {_COLUMNS} from public.notifications where {where}
                 order by created_at desc, id desc limit :l offset :o"""),
        {"u": user_id, "l": limit, "o": offset},
    )
    return NotificationPage(
        items=[Notification.model_validate(dict(r)) for r in rows.mappings()],
        total=total, unread=counts.unread, limit=limit, offset=offset,
    )


async def mark_read(session: AsyncSession, user_id: UUID, notification_id: UUID) -> None:
    async with unit_of_work(session):
        result = await session.execute(
            text("""update public.notifications set read_at = coalesce(read_at, now())
                    where id = :id and user_id = :u"""),
            {"id": notification_id, "u": user_id},
        )
        if result.rowcount == 0:  # unknown, or someone else's: indistinguishable on purpose
            raise NotFoundError("Notification not found")


async def mark_all_read(session: AsyncSession, user_id: UUID) -> int:
    """Mark every unread notification of the caller as read; returns how many changed.
    Already-read rows keep their original read_at."""
    async with unit_of_work(session):
        result = await session.execute(
            text("update public.notifications set read_at = now() where user_id = :u and read_at is null"),
            {"u": user_id},
        )
    return result.rowcount or 0
