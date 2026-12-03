"""List the Owner account's Supabase sessions (no tokens printed); optionally end ONE by id.

    python scripts/owner_sessions.py
    python scripts/owner_sessions.py --end <session-id>   # e.g. a test session created by an E2E script
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._db import connect  # noqa: E402


async def main() -> None:
    conn = await connect()
    try:
        if "--end" in sys.argv:
            sid = sys.argv[sys.argv.index("--end") + 1]
            n = await conn.execute(
                """delete from auth.sessions s using public.profiles p
                   where s.id = $1::uuid and p.id = s.user_id and p.role = 'owner'""", sid)
            print("ended:", n)
        rows = await conn.fetch(
            """select s.id, s.created_at, s.updated_at, s.user_agent
               from auth.sessions s join public.profiles p on p.id = s.user_id
               where p.role = 'owner' order by s.created_at""")
        for r in rows:
            print(r["id"], r["created_at"], r["updated_at"], (r["user_agent"] or "")[:60])
        print(f"{len(rows)} owner session(s)")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
