"""End-to-end permission check with REAL Supabase-issued tokens.

    python scripts/e2e_auth_check.py            (backend must be running on :8000)

1. Creates two temporary, pre-confirmed users directly in Supabase Auth
   (no confirmation email is sent): one bidder, one admin.
2. Signs both in via Supabase's password grant -> genuine ES256 access tokens.
3. Exercises FastAPI and Supabase's public REST API as each user.
4. Always deletes the temporary users (and their profiles) afterwards.

Passwords and tokens live only in memory and are never printed.
Exit code 0 = every check passed.
"""

import asyncio
import base64
import json
import os
import secrets
import sys
import uuid
from pathlib import Path

import httpx

os.chdir(Path(__file__).resolve().parents[1])
from _db import connect  # noqa: E402

API = os.getenv("E2E_API_URL", "http://127.0.0.1:8000/api/v1")
FRONTEND = os.getenv("E2E_FRONTEND_URL", "http://localhost:3000")
FRONTEND_ENV = Path(__file__).resolve().parents[2] / "frontend" / ".env.local"

results: list[tuple[bool, str]] = []


def check(ok: bool, label: str) -> None:
    results.append((ok, label))
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}")


def read_public_env() -> tuple[str, str]:
    env = dict(
        line.split("=", 1)
        for line in FRONTEND_ENV.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.startswith("#")
    )
    return env["NEXT_PUBLIC_SUPABASE_URL"].rstrip("/"), env["NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"]


async def create_user(conn, email: str, password: str) -> uuid.UUID:
    uid = uuid.uuid4()
    async with conn.transaction():
        await conn.execute(
            """
            insert into auth.users (
              instance_id, id, aud, role, email, encrypted_password, email_confirmed_at,
              raw_app_meta_data, raw_user_meta_data, created_at, updated_at,
              confirmation_token, recovery_token, email_change_token_new, email_change,
              email_change_token_current, phone_change, phone_change_token, reauthentication_token)
            values ('00000000-0000-0000-0000-000000000000', $1, 'authenticated', 'authenticated', $2,
                    extensions.crypt($3, extensions.gen_salt('bf')), now(),
                    '{"provider":"email","providers":["email"]}', $4::jsonb, now(), now(),
                    '', '', '', '', '', '', '', '')
            """,
            uid, email, password, json.dumps({"full_name": "E2E Temporary User"}),
        )
        await conn.execute(
            """
            insert into auth.identities (provider_id, user_id, identity_data, provider, created_at, updated_at)
            values ($1, $2, $3::jsonb, 'email', now(), now())
            """,
            str(uid), uid, json.dumps({"sub": str(uid), "email": email, "email_verified": True}),
        )
        await conn.execute(
            """insert into public.audit_logs (action, entity_type, entity_id, metadata)
               values ('e2e.temp_user_created', 'profile', $1, '{"via":"e2e_auth_check.py"}')""",
            str(uid),
        )
    return uid


async def sign_in(client: httpx.AsyncClient, base: str, key: str, email: str, password: str) -> str:
    r = await client.post(
        f"{base}/auth/v1/token?grant_type=password",
        headers={"apikey": key},
        json={"email": email, "password": password},
    )
    if r.status_code != 200:
        raise RuntimeError(f"Supabase sign-in failed: HTTP {r.status_code}")
    return r.json()["access_token"]


async def main() -> int:
    base, key = read_public_env()
    conn = await connect()
    created: list[uuid.UUID] = []
    tag = secrets.token_hex(4)
    bidder_email, admin_email = f"e2e-bidder-{tag}@example.invalid", f"e2e-admin-{tag}@example.invalid"
    bidder_pw, admin_pw = secrets.token_urlsafe(24), secrets.token_urlsafe(24)

    try:
        draft_id = await conn.fetchval("select id from public.auctions where status='draft' limit 1")
        live_id = await conn.fetchval("select id from public.auctions where status='live' limit 1")
        published = await conn.fetchval(
            "select count(*) from public.auctions where status in ('scheduled','live','closing','closed')"
        )
        total = await conn.fetchval("select count(*) from public.auctions")

        created.append(await create_user(conn, bidder_email, bidder_pw))
        admin_id = await create_user(conn, admin_email, admin_pw)
        created.append(admin_id)
        await conn.execute("update public.profiles set role='admin' where id=$1", admin_id)

        async with httpx.AsyncClient(timeout=20) as client:
            bidder = await sign_in(client, base, key, bidder_email, bidder_pw)
            admin = await sign_in(client, base, key, admin_email, admin_pw)
            check(True, "Supabase issued real access tokens for both temporary users")

            def h(token: str) -> dict:
                return {"Authorization": f"Bearer {token}"}

            print("\nBidder (real Supabase JWT -> FastAPI -> PostgreSQL):")
            r = await client.get(f"{API}/me", headers=h(bidder))
            check(r.status_code == 200 and r.json()["role"] == "bidder" and r.json()["email"] == bidder_email,
                  f"GET /me -> {r.status_code}, role={r.json().get('role') if r.status_code == 200 else '-'}")

            r = await client.get(f"{API}/auctions", headers=h(bidder))
            body = r.json()
            check(r.status_code == 200 and body["total"] == published,
                  f"GET /auctions -> {r.status_code}, {body.get('total')} visible (expected {published} published)")
            check(all(a["status"] != "draft" for a in body.get("items", [])), "no draft auctions in marketplace")
            check(all("reserve_price" not in a for a in body.get("items", [])), "no reserve_price in marketplace items")

            r = await client.get(f"{API}/auctions", params={"status": "draft"}, headers=h(bidder))
            check(r.status_code == 200 and r.json()["total"] == 0, "GET /auctions?status=draft -> empty")

            r = await client.get(f"{API}/auctions/{draft_id}", headers=h(bidder))
            check(r.status_code == 404, f"GET /auctions/<draft id> -> {r.status_code} (expected 404)")

            r = await client.get(f"{API}/auctions/{live_id}", headers=h(bidder))
            check(r.status_code == 200 and "reserve_price" not in r.json(), f"GET /auctions/<live id> -> {r.status_code}, no reserve")

            r = await client.get(f"{API}/admin/auctions", headers=h(bidder))
            check(r.status_code == 403, f"GET /admin/auctions as bidder -> {r.status_code} (expected 403)")

            r = await client.post(f"{API}/admin/auctions", headers=h(bidder), json={"title": "x"})
            check(r.status_code in (403, 422) and r.status_code != 201,
                  f"POST /admin/auctions as bidder -> {r.status_code} (must not be 201)")

            writes = [
                ("GET", f"/admin/auctions/{draft_id}", None),
                ("PATCH", f"/admin/auctions/{live_id}", {"version": 1, "starting_price": 1}),
                ("POST", f"/admin/auctions/{draft_id}/publish", {"version": 1}),
                ("POST", f"/admin/auctions/{live_id}/cancel", {"version": 1, "reason": "attack attempt"}),
                ("DELETE", f"/admin/auctions/{draft_id}?version=1", None),
            ]
            for method, path, body in writes:
                r = await client.request(method, f"{API}{path}", headers=h(bidder), json=body)
                check(r.status_code == 403, f"{method} {path.split('?')[0].replace(str(draft_id), '<draft>').replace(str(live_id), '<live>')} as bidder -> {r.status_code}")
            r = await client.post(f"{API}/admin/auctions/{draft_id}/images", headers=h(bidder),
                                  files={"file": ("x.jpg", bytes([0xFF, 0xD8, 0xFF]), "image/jpeg")})
            check(r.status_code == 403, f"POST /admin/auctions/<draft>/images as bidder -> {r.status_code}")

            print("\nBidder token against Supabase's public REST API (RLS with a real user JWT):")
            rest = {"apikey": key, **h(bidder)}
            for table in ("bids", "bid_events", "audit_logs"):
                r = await client.get(f"{base}/rest/v1/{table}?select=*&limit=1", headers=rest)
                check(r.status_code in (401, 403), f"REST {table} -> {r.status_code} (denied)")
            r = await client.get(f"{base}/rest/v1/auctions?select=reserve_price&limit=1", headers=rest)
            check(r.status_code in (401, 403), f"REST auctions.reserve_price -> {r.status_code} (column denied)")
            r = await client.get(f"{base}/rest/v1/auctions?select=id,status", headers=rest)
            statuses = [a["status"] for a in r.json()] if r.status_code == 200 else []
            check(r.status_code == 200 and "draft" not in statuses and len(statuses) == published,
                  f"REST auctions (allowed columns) -> {len(statuses)} rows, no drafts")
            r = await client.patch(f"{base}/rest/v1/profiles?id=eq.{created[0]}", headers=rest, json={"role": "admin"})
            role_now = await conn.fetchval("select role::text from public.profiles where id=$1", created[0])
            check(role_now == "bidder", f"REST self-promotion attempt -> {r.status_code}, role still '{role_now}'")

            print("\nAdmin (real Supabase JWT, role from PostgreSQL):")
            r = await client.get(f"{API}/me", headers=h(admin))
            check(r.status_code == 200 and r.json()["role"] == "admin", f"GET /me -> {r.status_code}, role=admin")
            # Every admin manages ONLY their own auctions (migration 016): create one, list, then delete it.
            own = await client.post(f"{API}/admin/auctions", headers=h(admin), json={
                "title": "E2E auth own draft", "description": "Temporary draft created by the auth end-to-end check.",
                "category": "Test", "starting_price": 10000, "reserve_price": 20000,
                "start_time": "2026-12-30T10:00:00Z", "end_time": "2026-12-31T10:00:00Z"})
            own_id = own.json().get("id") if own.status_code == 201 else None
            r = await client.get(f"{API}/admin/auctions", params={"limit": 100}, headers=h(admin))
            items = r.json().get("items", []) if r.status_code == 200 else []
            check(r.status_code == 200 and [a["id"] for a in items] == [own_id],
                  f"GET /admin/auctions -> {r.status_code}, only the admin's own auction ({len(items)} of {total} in total)")
            r = await client.get(f"{API}/admin/auctions/{draft_id}", headers=h(admin))
            check(r.status_code == 404, f"another account's draft is not visible to this admin -> {r.status_code}")
            check(all("reserve_price" in a for a in items), "admin sees reserve prices of own auctions")
            if own_id:
                await client.delete(f"{API}/admin/auctions/{own_id}?version={own.json()['version']}", headers=h(admin))
            r = await client.post(f"{API}/admin/auctions", headers=h(admin), json={"title": "x"})
            check(r.status_code == 422, f"POST /admin/auctions invalid payload -> {r.status_code} (validated, nothing created)")

            print("\nServer-rendered admin pages (real session cookies):")
            ref = base.split("//")[1].split(".")[0]
            # Values a bidder must never receive: draft titles and every reserve price (raw and formatted).
            private_markers = [r_["title"] for r_ in await conn.fetch("select title from public.auctions where status='draft'")]
            for (reserve,) in await conn.fetch("select reserve_price from public.auctions where reserve_price is not null"):
                rupees = reserve // 100
                indian = f"{rupees:,}" if rupees < 100_000 else None  # en-IN grouping == western below 1 lakh
                private_markers += [f'"reserve_price":{reserve}', f"₹{indian}" if indian else f'"reserve_price":{reserve}']
            private_markers = [m for m in private_markers if len(m) >= 4]
            for who, email, pw in (("admin", admin_email, admin_pw), ("bidder", bidder_email, bidder_pw)):
                sess = (await client.post(f"{base}/auth/v1/token?grant_type=password", headers={"apikey": key},
                                          json={"email": email, "password": pw})).json()
                value = "base64-" + base64.urlsafe_b64encode(json.dumps(sess).encode()).decode().rstrip("=")
                cookies = ({f"sb-{ref}-auth-token": value} if len(value) <= 3180 else
                           {f"sb-{ref}-auth-token.{i}": value[i * 3180:(i + 1) * 3180]
                            for i in range((len(value) + 3179) // 3180)})
                for page, marker in (("/admin", "Auction control room"),
                                     ("/admin/auctions/new", "Create a listing"),
                                     (f"/admin/auctions/{draft_id}", "Control room")):
                    label = page.replace(str(draft_id), "<draft>")
                    try:
                        r = await client.get(f"{FRONTEND}{page}", cookies=cookies, timeout=180)
                    except httpx.HTTPError:
                        check(False, f"SSR {label} as {who}: frontend not reachable at {FRONTEND}")
                        continue
                    if who == "admin":
                        check(r.status_code == 200 and marker in r.text and "Administrators only" not in r.text,
                              f"SSR {label} as admin -> {r.status_code}, admin UI rendered")
                    else:
                        leaked = [t for t in private_markers if t in r.text]
                        check(r.status_code == 200 and "Administrators only" in r.text and marker not in r.text and not leaked,
                              f"SSR {label} as bidder -> HTTP {r.status_code}, forbidden view, "
                              f"no admin markup, private values leaked: {len(leaked)}")

            print("\nToken tampering:")
            r = await client.get(f"{API}/me")
            check(r.status_code == 401, f"no token -> {r.status_code}")
            head, payload, sig = bidder.split(".")
            forged_payload = payload[:-4] + ("AAAA" if payload[-4:] != "AAAA" else "BBBB")
            r = await client.get(f"{API}/me", headers=h(f"{head}.{forged_payload}.{sig}"))
            check(r.status_code == 401, f"modified payload, original signature -> {r.status_code}")
    except Exception as exc:  # noqa: BLE001
        check(False, f"unexpected error: {type(exc).__name__}: {str(exc)[:160]}")
    finally:
        for uid in created:
            await conn.execute("delete from auth.users where id=$1", uid)  # cascades identities + profile
            await conn.execute(
                """insert into public.audit_logs (action, entity_type, entity_id, metadata)
                   values ('e2e.temp_user_deleted', 'profile', $1, '{"via":"e2e_auth_check.py"}')""",
                str(uid),
            )
        left = await conn.fetchval("select count(*) from auth.users where email like 'e2e-%@example.invalid'")
        print(f"\nCleanup: temporary users remaining = {left}")
        await conn.close()

    failed = [label for ok, label in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
