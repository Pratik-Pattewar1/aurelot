"""In-app notification list, paging and read state against a REAL database.
Everything runs in a transaction that is rolled back.

Run ONLY against an isolated test database or local Supabase, never production:
    RUN_DB_TESTS=1 pytest tests/integration/test_notifications_db.py
"""

import os
import uuid

import pytest
from sqlalchemy import text

from app.core.errors import NotFoundError
from app.repositories import bids as bids_repo
from app.services import notifications
from tests.integration.test_services_db import _user, db  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def _notify(db, user_id, n: int, prefix: str = "a") -> list[str]:
    """n notifications with strictly increasing created_at (oldest first)."""
    titles = []
    for i in range(n):
        title = f"{prefix}{i}"
        await bids_repo.insert_notification(db, user_id, "auction.published", {"auction_id": str(uuid.uuid4()), "title": title})
        await db.execute(text("""update public.notifications set created_at = now() - make_interval(mins => :m)
                                 where user_id = :u and payload->>'title' = :t"""),
                         {"m": 1000 - i, "u": user_id, "t": title})
        titles.append(title)
    return titles


async def test_page_is_newest_first_with_totals_and_unread_count(db):
    me = await _user(db)
    titles = await _notify(db, me, 5)
    first = await notifications.page(db, me, limit=2, offset=0)
    second = await notifications.page(db, me, limit=2, offset=2)
    last = await notifications.page(db, me, limit=2, offset=4)
    assert [n.payload["title"] for n in first.items] == [titles[4], titles[3]]
    assert [n.payload["title"] for n in second.items] == [titles[2], titles[1]]
    assert [n.payload["title"] for n in last.items] == [titles[0]]
    assert (first.total, first.unread, first.limit, first.offset) == (5, 5, 2, 0)


async def test_unread_only_filter_and_counts(db):
    me = await _user(db)
    await _notify(db, me, 4)
    oldest = (await notifications.page(db, me, limit=10, offset=0)).items[-1]
    await notifications.mark_read(db, me, oldest.id)
    unread = await notifications.page(db, me, limit=10, offset=0, unread_only=True)
    assert unread.total == 3 and unread.unread == 3
    assert oldest.id not in {n.id for n in unread.items}
    everything = await notifications.page(db, me, limit=10, offset=0)
    assert everything.total == 4 and everything.unread == 3


async def test_mark_all_read_changes_only_the_callers_unread_rows(db):
    me, other = await _user(db), await _user(db)
    await _notify(db, me, 3)
    await _notify(db, other, 2, prefix="o")
    first = (await notifications.page(db, me, limit=10, offset=0)).items[0]
    await notifications.mark_read(db, me, first.id)
    original_read_at = await db.scalar(text("select read_at from public.notifications where id = :i"), {"i": first.id})

    assert await notifications.mark_all_read(db, me) == 2
    assert (await notifications.page(db, me, limit=10, offset=0)).unread == 0
    # Already-read rows keep their original timestamp.
    assert await db.scalar(text("select read_at from public.notifications where id = :i"), {"i": first.id}) == original_read_at
    # Another user's notifications are untouched.
    assert (await notifications.page(db, other, limit=10, offset=0)).unread == 2
    # Idempotent.
    assert await notifications.mark_all_read(db, me) == 0


async def test_a_user_never_sees_or_marks_someone_elses_notifications(db):
    me, other = await _user(db), await _user(db)
    await _notify(db, other, 2, prefix="secret")
    page = await notifications.page(db, me, limit=10, offset=0)
    assert page.items == [] and page.total == 0 and page.unread == 0
    assert await notifications.latest(db, me) == []
    theirs = (await notifications.page(db, other, limit=10, offset=0)).items[0]
    with pytest.raises(NotFoundError):
        await notifications.mark_read(db, me, theirs.id)
    assert await db.scalar(text("select read_at from public.notifications where id = :i"), {"i": theirs.id}) is None


async def test_mark_read_unknown_id_is_not_found(db):
    me = await _user(db)
    with pytest.raises(NotFoundError):
        await notifications.mark_read(db, me, uuid.uuid4())


async def test_latest_keeps_the_bell_contract(db):
    me = await _user(db)
    titles = await _notify(db, me, 3)
    latest = await notifications.latest(db, me)
    assert [n.payload["title"] for n in latest] == list(reversed(titles))
    assert all(n.read_at is None for n in latest)
