"""Promote an existing (signed-up) user to the OWNER role (highest privilege).

    python scripts/promote_owner.py someone@example.com

This is deliberately a server-side operation that needs the database credentials
in backend/.env: roles can never be set from the browser (clients have no privilege
on profiles.role), so nobody can promote themselves. The change is audited.
Owners hold every administrator capability plus the Owner Dashboard; like admins,
they can never place bids or see sealed bids before an auction closes.
"""

import asyncio
import os
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])

from _db import connect  # noqa: E402


async def main(email: str) -> int:
    conn = await connect()
    try:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                update public.profiles p
                set role = 'owner'
                from auth.users u
                where u.id = p.id and lower(u.email) = lower($1)
                returning p.id
                """,
                email,
            )
            if row is None:
                print(f"No signed-up user with email {email!r}. Register in the app first.")
                return 1
            await conn.execute(
                """
                insert into public.audit_logs (actor_id, action, entity_type, entity_id, metadata)
                values (null, 'profile.role_changed', 'profile', $1::text,
                        jsonb_build_object('new_role', 'owner', 'via', 'promote_owner.py'))
                """,
                str(row["id"]),
            )
        print(f"{email} is now an owner. Sign out and back in on the frontend.")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] != "--yes":
        print("Usage: python scripts/promote_owner.py someone@example.com --yes")
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(main(sys.argv[1])))
