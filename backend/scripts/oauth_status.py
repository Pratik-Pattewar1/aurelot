"""Read-only check of the Google OAuth setup and of Google-linked accounts (no secrets printed).

    python scripts/oauth_status.py              -> provider settings + Google-linked accounts
    python scripts/oauth_status.py "<pattern>"  -> also show accounts whose email matches a LIKE pattern
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._db import connect  # noqa: E402
from scripts.e2e_auth_check import read_public_env  # noqa: E402


async def main(pattern: str | None) -> None:
    base, key = read_public_env()
    async with httpx.AsyncClient(timeout=20) as http:
        s = (await http.get(f"{base}/auth/v1/settings", headers={"apikey": key})).json()
    print("google provider enabled:", s.get("external", {}).get("google"),
          "| email signup:", s.get("external", {}).get("email"), "| autoconfirm:", s.get("mailer_autoconfirm"))
    conn = await connect()
    try:
        rows = await conn.fetch(
            """select u.email, p.role::text role, p.is_suspended,
                      (select string_agg(i.provider, ',' order by i.provider) from auth.identities i where i.user_id = u.id) providers,
                      (u.encrypted_password is not null and u.encrypted_password <> '') has_password,
                      c.account_type confirmed_type, u.created_at
               from auth.users u join public.profiles p on p.id = u.id
               left join public.oauth_role_confirmations c on c.user_id = u.id
               where exists (select 1 from auth.identities i where i.user_id = u.id and i.provider = 'google')
                  or ($1::text is not null and u.email like $1)
               order by u.created_at""", pattern)
        for r in rows:
            print(dict(r))
        print(f"{len(rows)} account(s) listed")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))
