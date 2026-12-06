"""Which redirect URLs does Supabase accept for email links? Uses a TEMPORARY user and
admin generate_link (sends no email); prints only the redirect target Supabase kept.

    python scripts/email_redirect_probe.py <url> [<url> ...]
"""

import asyncio
import secrets
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings  # noqa: E402
from scripts.e2e_auth_check import read_public_env  # noqa: E402


async def main(urls: list[str]) -> None:
    base, _ = read_public_env()
    secret = get_settings().supabase_secret_key.get_secret_value()
    h = {"apikey": secret, "Authorization": f"Bearer {secret}"}
    email = f"e2e-probe-{secrets.token_hex(3)}@example.invalid"
    async with httpx.AsyncClient(timeout=30) as http:
        u = (await http.post(f"{base}/auth/v1/admin/users", headers=h,
                             json={"email": email, "password": secrets.token_urlsafe(18), "email_confirm": True})).json()
        try:
            for url in urls:
                r = (await http.post(f"{base}/auth/v1/admin/generate_link", headers=h,
                                     json={"type": "recovery", "email": email, "redirect_to": url})).json()
                link = r.get("action_link") or r.get("properties", {}).get("action_link", "")
                kept = parse_qs(urlparse(link).query).get("redirect_to", [""])[0]
                print(f"{url}\n  -> kept: {kept} ({'ACCEPTED' if kept == url else 'REPLACED'})")
        finally:
            await http.delete(f"{base}/auth/v1/admin/users/{u['id']}", headers=h)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
