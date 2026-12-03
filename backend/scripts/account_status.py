"""Show status + recent history for accounts whose email matches a pattern (no secrets).

    python scripts/account_status.py "e2e-ui-regip-%"
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._db import connect  # noqa: E402


async def main(pattern: str) -> None:
    conn = await connect()
    try:
        for r in await conn.fetch(
            """select u.email, p.role::text, p.is_suspended, p.suspension_reason,
                      (select string_agg(e.action, ',' order by e.id) from public.account_status_events e where e.user_id = p.id) h
               from auth.users u join public.profiles p on p.id = u.id where u.email like $1""", pattern):
            print(dict(r))
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
