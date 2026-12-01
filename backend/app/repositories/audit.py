"""Append-only audit log writes.

Must be called inside the same transaction as the action being audited, so an
action and its audit record commit (or roll back) together.
Never put confidential values (bid amounts, secrets) into `metadata`.
"""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def record(
    session: AsyncSession,
    *,
    actor_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    metadata: dict | None = None,
) -> None:
    await session.execute(
        text(
            """
            insert into public.audit_logs (actor_id, action, entity_type, entity_id, metadata)
            values (:actor_id, :action, :entity_type, :entity_id, cast(:metadata as jsonb))
            """
        ),
        {
            "actor_id": actor_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "metadata": json.dumps(metadata or {}, default=str),
        },
    )
