"""End-to-end role model, admin independence and Owner suspension with REAL tokens.

    python scripts/e2e_roles_check.py     (backend running on :8000)

1. Registers a User and an Admin through Supabase's PUBLIC sign-up endpoint (as the
   browser does), plus a forged attempt to register as owner.
2. Obtains a short-lived session for the existing Owner via the Supabase admin
   magic-link API (no email is sent, no password needed); signed out at the end.
3. Verifies admin independence, bidding restrictions, Owner-only data and the full
   suspend / activate cycle (including reuse of an already-issued token).
Temporary users and auctions are removed afterwards. Secrets are never printed.
"""

import asyncio
import os
import secrets
import sys
import uuid
from pathlib import Path

import httpx

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))

from app.core.config import get_settings  # noqa: E402
from e2e_auth_check import API, check, connect, read_public_env, results, sign_in  # noqa: E402
from e2e_bidding_check import purge_auction, sealed  # noqa: E402


async def owner_session(http: httpx.AsyncClient, base: str, conn) -> tuple[str, str]:
    secret = get_settings().supabase_secret_key.get_secret_value()
    email = await conn.fetchval("select u.email from public.profiles p join auth.users u on u.id=p.id where p.role='owner'")
    h = {"apikey": secret, "Authorization": f"Bearer {secret}"}
    link = (await http.post(f"{base}/auth/v1/admin/generate_link", headers=h, json={"type": "magiclink", "email": email})).json()
    token_hash = link.get("hashed_token") or link.get("properties", {}).get("hashed_token")
    r = await http.post(f"{base}/auth/v1/verify", headers={"apikey": secret}, json={"type": "magiclink", "token_hash": token_hash})
    return r.json()["access_token"], email


async def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    base, key = read_public_env()
    conn = await connect()
    tag = secrets.token_hex(4)
    created: list[uuid.UUID] = []
    auctions: list[uuid.UUID] = []
    owner_tok = None
    try:
        async with httpx.AsyncClient(timeout=120) as http:
            print("Public registration (Supabase sign-up endpoint):")
            accounts = {}
            for name, meta in (("user", {"account_type": "user"}), ("admin_a", {"account_type": "admin"}),
                               ("admin_b", {"account_type": "admin"}), ("forged", {"account_type": "owner", "role": "owner"})):
                email, pw = f"e2e-roles-{name.replace('_', '')}-{tag}@example.com", secrets.token_urlsafe(24)
                r = await http.post(f"{base}/auth/v1/signup", headers={"apikey": key},
                                    json={"email": email, "password": pw, "data": {"full_name": f"E2E {name}", **meta}})
                body = r.json()
                uid = (body.get("user") or body).get("id")
                if uid:
                    created.append(uuid.UUID(uid))
                accounts[name] = (uid, email, pw, (body.get("access_token")))
            roles = {n: await conn.fetchval("select role::text from public.profiles where id=$1", uuid.UUID(a[0])) for n, a in accounts.items() if a[0]}
            check(roles.get("user") == "bidder", f"'Continue as User' -> role {roles.get('user')}")
            check(roles.get("admin_a") == "admin" and roles.get("admin_b") == "admin", "'Continue as Admin' -> admin immediately (no approval)")
            check(roles.get("forged") == "bidder", f"forged owner sign-up -> {roles.get('forged')} (never owner)")
            check(await conn.fetchval("select count(*) from public.profiles where role='owner'") == 1, "still exactly one Owner")

            tok = {n: {"Authorization": f"Bearer {await sign_in(http, base, key, a[1], a[2])}"} for n, a in accounts.items()}
            r = await http.post(f"{API}/me/registration-context", headers=tok["user"])
            rc = await conn.fetchrow("select ip_address, geo_status from public.registration_context where user_id=$1", uuid.UUID(accounts["user"][0]))
            check(r.status_code == 200 and rc is not None and rc["geo_status"] in ("private_ip", "ok", "lookup_failed"),
                  f"sign-up IP captured server-side (geo: {rc['geo_status'] if rc else None}; never invented)")

            print("\nAdmin independence:")
            body = {"title": f"E2E roles {tag} A", "description": "Temporary auction for role verification.", "category": "Test",
                    "starting_price": 10000, "start_time": "2026-12-30T10:00:00Z", "end_time": "2026-12-31T10:00:00Z"}
            ra = await http.post(f"{API}/admin/auctions", headers=tok["admin_a"], json=body)
            rb = await http.post(f"{API}/admin/auctions", headers=tok["admin_b"], json={**body, "title": f"E2E roles {tag} B"})
            check(ra.status_code == rb.status_code == 201, f"both admins create their own auctions ({ra.status_code}, {rb.status_code})")
            a_id, b_id = ra.json()["id"], rb.json()["id"]
            auctions += [uuid.UUID(a_id), uuid.UUID(b_id)]
            v = rb.json()["version"]
            for label, method, path, payload in (
                ("view", "GET", f"/admin/auctions/{b_id}", None),
                ("edit", "PATCH", f"/admin/auctions/{b_id}", {"version": v, "title": "Hijacked by A"}),
                ("publish", "POST", f"/admin/auctions/{b_id}/publish", {"version": v}),
                ("cancel", "POST", f"/admin/auctions/{b_id}/cancel", {"version": v, "reason": "not my auction"}),
                ("close", "POST", f"/admin/auctions/{b_id}/close", {"version": v, "confirm": True}),
                ("delete", "DELETE", f"/admin/auctions/{b_id}?version={v}", None),
                ("results", "GET", f"/admin/auctions/{b_id}/results", None),
            ):
                r = await http.request(method, f"{API}{path}", headers=tok["admin_a"], json=payload)
                check(r.status_code == 404, f"Admin A cannot {label} Admin B's auction -> {r.status_code}")
            r = await http.patch(f"{API}/admin/auctions/{a_id}", headers=tok["admin_b"], json={"version": 1, "title": "Hijacked by B"})
            check(r.status_code == 404, f"Admin B cannot edit Admin A's auction -> {r.status_code}")
            lst = (await http.get(f"{API}/admin/auctions?limit=100", headers=tok["admin_a"])).json()
            check({x["id"] for x in lst["items"]} == {a_id}, f"Admin A's list shows only A's auctions ({lst['total']})")
            r = await http.patch(f"{API}/admin/auctions/{a_id}", headers=tok["admin_a"], json={"version": 1, "title": f"E2E roles {tag} A edited"})
            check(r.status_code == 200, f"Admin A edits own auction -> {r.status_code}")
            check(await conn.fetchval("select title from public.auctions where id=$1", uuid.UUID(b_id)) == f"E2E roles {tag} B", "B's auction unchanged")

            print("\nOnly users bid:")
            live = await conn.fetchval("""select id from public.auctions where status='live' and catalog_key is not null
                                          and end_time > now() + interval '1 day' limit 1""")
            lid = str(live)
            for who in ("admin_a",):
                r = await http.post(f"{API}/auctions/{lid}/bid", headers=tok[who], json=sealed(lid, accounts[who][0], 99999999))
                check(r.status_code == 403, f"admin bid -> {r.status_code}")

            print("\nOwner-only data and suspension:")
            owner_tok, _ = await owner_session(http, base, conn)
            oh = {"Authorization": f"Bearer {owner_tok}"}
            r = await http.post(f"{API}/auctions/{lid}/bid", headers=oh, json=sealed(lid, str(uuid.uuid4()), 99999999))
            check(r.status_code in (403, 422), f"owner bid -> {r.status_code}")
            for who in ("user", "admin_a"):
                r = await http.get(f"{API}/owner/accounts?role=bidder", headers=tok[who])
                check(r.status_code == 403, f"{who} cannot read the registration directory -> {r.status_code}")
                r = await http.post(f"{API}/owner/accounts/{accounts['admin_b'][0]}/suspend", headers=tok[who], json={"reason": "trying to suspend"})
                check(r.status_code == 403, f"{who} cannot suspend accounts -> {r.status_code}")
            d = (await http.get(f"{API}/owner/accounts?role=bidder&period=7&limit=200", headers=oh)).json()
            row = next((x for x in d["items"] if x["id"] == accounts["user"][0]), None)
            check(row is not None and "ip_address" in row and row["email"] == accounts["user"][1], "Owner directory lists the new user with IP field")
            ad = (await http.get(f"{API}/owner/accounts?role=admin&period=7&limit=200", headers=oh)).json()
            check({accounts["admin_a"][0], accounts["admin_b"][0]} <= {x["id"] for x in ad["items"]}
                  and all(x["role"] == "admin" for x in ad["items"]), "Admins directory is separate and complete")
            owner_id = await conn.fetchval("select id::text from public.profiles where role='owner'")
            r = await http.post(f"{API}/owner/accounts/{owner_id}/suspend", headers=oh, json={"reason": "suspend myself"})
            check(r.status_code == 403, f"Owner cannot suspend themselves -> {r.status_code}")

            for who in ("user", "admin_a"):
                uid, email, pw, _ = accounts[who]
                r = await http.post(f"{API}/owner/accounts/{uid}/suspend", headers=oh, json={"reason": "E2E suspension test"})
                check(r.status_code == 204, f"Owner suspends {who} -> {r.status_code}")
                r = await http.get(f"{API}/me", headers=tok[who])  # token issued BEFORE suspension
                check(r.status_code == 403 and r.json()["error"]["code"] == "account_suspended", f"{who}'s existing token refused -> {r.status_code}")
                login = await http.post(f"{base}/auth/v1/token?grant_type=password", headers={"apikey": key}, json={"email": email, "password": pw})
                check(login.status_code >= 400 and "ban" in login.text.lower(), f"{who} cannot sign in while suspended -> {login.status_code}")
                sessions = await conn.fetchval("select count(*) from auth.sessions where user_id=$1", uuid.UUID(uid))
                check(sessions == 0, f"{who}'s sessions/refresh tokens revoked")
            r = await http.post(f"{API}/admin/auctions", headers=tok["admin_a"], json={**body, "title": "while suspended"})
            check(r.status_code == 403, f"suspended admin cannot create auctions -> {r.status_code}")
            r = await http.post(f"{API}/auctions/{lid}/bid", headers=tok["user"], json=sealed(lid, accounts["user"][0], 50000))
            check(r.status_code == 403, f"suspended user cannot bid -> {r.status_code}")

            for who in ("user", "admin_a"):
                uid, email, pw, _ = accounts[who]
                r = await http.post(f"{API}/owner/accounts/{uid}/activate", headers=oh)
                check(r.status_code == 204, f"Owner activates {who} -> {r.status_code}")
                fresh = {"Authorization": f"Bearer {await sign_in(http, base, key, email, pw)}"}
                me = (await http.get(f"{API}/me", headers=fresh)).json()
                check(me.get("role") == ("bidder" if who == "user" else "admin"), f"{who} signs in again with the SAME role ({me.get('role')})")
                tok[who] = fresh
            r = await http.patch(f"{API}/admin/auctions/{a_id}", headers=tok["admin_a"], json={"version": 2, "title": f"E2E roles {tag} A again"})
            check(r.status_code == 200, f"reactivated admin manages own auction again -> {r.status_code}")
            hist = (await http.get(f"{API}/owner/accounts/{accounts['admin_a'][0]}", headers=oh)).json()["status_history"]
            check([h["action"] for h in hist] == ["activated", "suspended"], "suspension history recorded")

            print("\nAI providers (Owner):")
            q = (await http.get(f"{API}/owner/ai-quotas", headers=oh)).json()
            prov = {p["provider"]: p for p in q["providers"]}
            check(prov["groq"]["configured"] and prov["groq"]["label"] == "GroqCloud", "GroqCloud detected as configured")
            check(prov["gemini"]["percent"] is None or prov["gemini"]["daily_request_limit"], "no percentage without a real denominator")
            o = (await http.get(f"{API}/owner/overview", headers=oh)).json()
            check(o["ai"]["pricing"]["billed_amount"] is None and "unavailable" in o["ai"]["pricing"]["billed_note"].lower(),
                  "estimate is never shown as an actual bill")
            await http.post(f"{base}/auth/v1/logout", headers={"apikey": key, **oh})
            owner_tok = None
    finally:
        for aid in auctions:
            await purge_auction(conn, aid)
        for uid in created:
            await conn.execute("delete from auth.users where id=$1", uid)
            await conn.execute("""insert into public.audit_logs (action, entity_type, entity_id, metadata)
                                  values ('e2e.temp_user_deleted','profile',$1,'{"via":"e2e_roles_check.py"}')""", str(uid))
        left = await conn.fetchval("select count(*) from auth.users where email like 'e2e-roles-%'")
        chain = await conn.fetchrow("select * from public.audit_chain_verify()")
        owners = await conn.fetchval("select count(*) from public.profiles where role='owner' and not is_suspended")
        print(f"\nCleanup: temporary users left {left}, owner intact {owners == 1}, audit chain intact {chain['first_broken_seq'] is None}")
        await conn.close()
    passed = sum(ok for ok, _ in results)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
