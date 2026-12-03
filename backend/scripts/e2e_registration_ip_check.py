"""Registration IP capture and geolocation, end to end against the real database and ipapi.co.

    python scripts/e2e_registration_ip_check.py

Simulates the request a deployed backend sees behind Render/Cloudflare (CF-Connecting-IP),
checks spoofing protection when no proxy is trusted, IPv6, private/loopback handling and the
real geolocation lookup. Temporary users are removed afterwards.
"""

import asyncio
import json
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.db.session import create_engine, create_session_factory  # noqa: E402
from app.services.accounts import capture_registration  # noqa: E402
from scripts._db import connect  # noqa: E402

results: list[bool] = []


def check(ok: bool, label: str) -> None:
    results.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}")


def request(peer: str, headers: dict) -> SimpleNamespace:
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers={k.lower(): v for k, v in headers.items()})


async def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    base = get_settings()
    engine = create_engine(base)
    sessions = create_session_factory(engine)
    conn = await connect()
    users: list[uuid.UUID] = []

    async def new_user() -> tuple[uuid.UUID, object]:
        uid = uuid.uuid4()
        await conn.execute("""insert into auth.users (id, aud, role, email, raw_user_meta_data, created_at, updated_at)
                              values ($1, 'authenticated', 'authenticated', $2, $3::jsonb, now(), now())""",
                           uid, f"e2e-ip-{uid.hex[:8]}@example.invalid", json.dumps({"full_name": "IP check"}))
        users.append(uid)
        return uid, await conn.fetchval("select created_at from public.profiles where id=$1", uid)

    async def row(uid):
        return await conn.fetchrow("select host(ip_address) ip, city, region, country, geo_status from public.registration_context where user_id=$1", uid)

    try:
        print("Spoofing protection (no trusted proxy configured):")
        uid, created = await new_user()
        settings = base.model_copy(update={"trusted_proxy_hops": 0, "trusted_client_ip_header": ""})
        async with sessions() as s:
            await capture_registration(s, settings, request("127.0.0.1", {"X-Forwarded-For": "8.8.8.8", "CF-Connecting-IP": "8.8.4.4"}), uid, created)
        r = await row(uid)
        check(r["ip"] == "127.0.0.1" and r["geo_status"] == "private_ip",
              f"forged X-Forwarded-For/CF-Connecting-IP ignored; socket peer recorded as local/private ({r['ip']}, {r['geo_status']})")

        print("\nBehind Render + Cloudflare (TRUSTED_CLIENT_IP_HEADER=CF-Connecting-IP):")
        settings = base.model_copy(update={"trusted_client_ip_header": "cf-connecting-ip"})
        uid, created = await new_user()
        async with sessions() as s:
            await capture_registration(s, settings, request("10.0.0.7", {"CF-Connecting-IP": "8.8.8.8", "X-Forwarded-For": "1.2.3.4, 10.0.0.1"}), uid, created)
        r = await row(uid)
        check(r["ip"] == "8.8.8.8", f"client IP taken from the trusted edge header ({r['ip']}), not X-Forwarded-For")
        check(r["geo_status"] in ("ok", "lookup_failed"),
              f"geolocation: {r['geo_status']} -> {', '.join(x for x in (r['city'], r['region'], r['country']) if x) or 'Unavailable (IP kept)'}")
        uid, created = await new_user()
        async with sessions() as s:
            await capture_registration(s, settings, request("10.0.0.7", {"CF-Connecting-IP": "2001:4860:4860::8888"}), uid, created)
        r = await row(uid)
        check(r["ip"] == "2001:4860:4860::8888", f"IPv6 recorded ({r['ip']}, geo {r['geo_status']})")

        print("\nIdempotent and never invented:")
        async with sessions() as s:
            again = await capture_registration(s, settings, request("10.0.0.7", {"CF-Connecting-IP": "1.1.1.1"}), uid, created)
        check(again["recorded"] is False and (await row(uid))["ip"] == "2001:4860:4860::8888", "a second request never overwrites the registration IP")
        uid, _ = await new_user()
        async with sessions() as s:
            old = await capture_registration(s, settings, request("10.0.0.7", {"CF-Connecting-IP": "1.1.1.1"}), uid,
                                             await conn.fetchval("select now() - interval '3 days'"))
        check(old["recorded"] is False and await row(uid) is None, "an account older than the registration window gets NO row ('Not recorded at registration')")
    finally:
        for uid in users:
            await conn.execute("delete from auth.users where id=$1", uid)
        left = await conn.fetchval("select count(*) from auth.users where email like 'e2e-ip-%'")
        print(f"\nCleanup: temporary users left {left}")
        await conn.close()
        await engine.dispose()
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
