"""Read-only inventory for the email-auth and account-deletion work (no secrets, no emails printed).

    python scripts/auth_inventory.py
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._db import connect  # noqa: E402
from scripts.e2e_auth_check import read_public_env  # noqa: E402


async def main() -> None:
    base, key = read_public_env()
    async with httpx.AsyncClient(timeout=20) as http:
        s = (await http.get(f"{base}/auth/v1/settings", headers={"apikey": key})).json()
    print("auth settings:", {k: s.get(k) for k in ("mailer_autoconfirm", "disable_signup", "phone_autoconfirm")},
          "| providers on:", sorted(k for k, v in s.get("external", {}).items() if v))
    conn = await connect()
    try:
        print("accounts by role / confirmed / providers:")
        for r in await conn.fetch(
            """select p.role::text role, (u.email_confirmed_at is not null) confirmed,
                      coalesce((select string_agg(distinct i.provider, ',') from auth.identities i where i.user_id=u.id), '-') providers,
                      count(*) n
               from auth.users u join public.profiles p on p.id=u.id group by 1,2,3 order by 1,2,3"""):
            print("  ", dict(r))
        print("foreign keys that reference profiles / auth.users:")
        for r in await conn.fetch(
            """select c.conrelid::regclass::text tbl, a.attname col, c.confrelid::regclass::text ref,
                      case c.confdeltype when 'c' then 'cascade' when 'n' then 'set null' when 'r' then 'restrict'
                                         when 'a' then 'no action' when 'd' then 'default' end on_delete
               from pg_constraint c join pg_attribute a on a.attrelid=c.conrelid and a.attnum = any(c.conkey)
               where c.contype='f' and c.confrelid in ('public.profiles'::regclass, 'auth.users'::regclass)
                 and c.connamespace = 'public'::regnamespace
               order by 1"""):
            print("  ", dict(r))
        print("profile columns:", [r[0] for r in await conn.fetch(
            "select column_name from information_schema.columns where table_schema='public' and table_name='profiles' order by ordinal_position")])
        print("public tables with a user/profile id column:")
        for r in await conn.fetch(
            """select table_name, string_agg(column_name, ',') cols from information_schema.columns
               where table_schema='public' and column_name in ('user_id','bidder_id','created_by','actor_id','owner_id','winner_id','winning_bidder_id','suspended_by','profile_id','viewer_id')
               group by 1 order by 1"""):
            print("  ", dict(r))
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
