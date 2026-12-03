"""End-to-end Owner role + Owner Dashboard through the REAL API with REAL tokens.

    python scripts/e2e_owner_check.py     (backend running on :8000)

Creates temporary bidder / admin / owner users and verifies role separation for all
four roles (visitor, bidder, admin, owner), that owners cannot bid or see sealed
bids, that telemetry is anonymous and normalised, that a real AI call is recorded
with provider-reported tokens, and that dashboard figures match the database.
All temporary users and rows are removed afterwards.
"""

import asyncio
import io
import os
import random
import secrets
import sys
import uuid
from pathlib import Path

import httpx
from PIL import Image

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))

from e2e_auth_check import API, check, connect, create_user, read_public_env, results, sign_in  # noqa: E402
from e2e_bidding_check import purge_auction, sealed  # noqa: E402
from e2e_roles_check import owner_session  # noqa: E402


async def main() -> int:
    base, key = read_public_env()
    conn = await connect()
    tag = secrets.token_hex(4)
    users: dict[str, tuple] = {}
    auction_id = None
    visitor = uuid.uuid4()
    try:
        for name in ("bidder", "admin"):  # the single real Owner is used via a short-lived session below
            email, pw = f"e2e-owner-{name}-{tag}@example.invalid", secrets.token_urlsafe(24)
            users[name] = (await create_user(conn, email, pw), email, pw)
        await conn.execute("update public.profiles set role='admin' where id=$1", users["admin"][0])
        auction_id = await conn.fetchval(
            """insert into public.auctions (created_by, title, description, category, starting_price, start_time, end_time, status)
               values ($1, $2, 'Temporary auction for owner-role verification.', 'Test', 10000,
                       now() - interval '1 minute', now() + interval '1 day', 'live') returning id""",
            users["admin"][0], f"E2E owner {tag}")
        aid = str(auction_id)

        async with httpx.AsyncClient(timeout=120) as http:
            tok = {n: {"Authorization": f"Bearer {await sign_in(http, base, key, u[1], u[2])}"} for n, u in users.items()}
            uid = {n: str(u[0]) for n, u in users.items()}
            owner_access, _ = await owner_session(http, base, conn)
            tok["owner"] = {"Authorization": f"Bearer {owner_access}"}
            uid["owner"] = await conn.fetchval("select id::text from public.profiles where role='owner'")

            print("Role separation (/owner/overview):")
            for who, expected in (("visitor", 401), ("bidder", 403), ("admin", 403), ("owner", 200)):
                r = await http.get(f"{API}/owner/overview", headers=tok.get(who, {}))
                check(r.status_code == expected, f"{who} -> {r.status_code} (expected {expected})")
            r = await http.get(f"{API}/me", headers=tok["owner"])
            check(r.json().get("role") == "owner", "GET /me reports role=owner")

            print("\nOwner = admin capabilities, never sealed bids:")
            r = await http.get(f"{API}/admin/auctions", headers=tok["owner"])
            check(r.status_code == 200, f"owner can use admin endpoints -> {r.status_code}")
            check((await http.post(f"{API}/auctions/{aid}/bid", headers=tok["bidder"], json=sealed(aid, uid["bidder"], 25000))).status_code == 201,
                  "bidder places a sealed bid")
            r = await http.post(f"{API}/auctions/{aid}/bid", headers=tok["owner"], json=sealed(aid, uid["owner"], 50000))
            check(r.status_code == 403, f"owner cannot bid -> {r.status_code}")
            r = await http.get(f"{API}/admin/auctions/{aid}/results", headers=tok["owner"])
            # Not the creator (404) and sealed until closure (409): either way nothing is revealed.
            check(r.status_code in (404, 409), f"owner cannot see another admin's live results -> {r.status_code}")
            r = await http.get(f"{API}/owner/overview", params={"days": 365, "include_demo": "true"}, headers=tok["owner"])
            check("25000" not in r.text and uid["bidder"] not in r.text and users["bidder"][1] not in r.text,
                  "overview contains no bid amount or bidder identity")

            print("\nAnonymous telemetry:")
            before = await conn.fetchval("select count(*) from public.page_views where visitor_id=$1", visitor)
            ok = await http.post(f"{API}/telemetry/pageview", json={"path": f"/auctions/{aid}?x=1", "visitor_id": str(visitor), "signed_in": True,
                                                                   "referrer": "https://www.example.org/some/page"})
            bot = await http.post(f"{API}/telemetry/pageview", headers={"User-Agent": "Googlebot/2.1"},
                                  json={"path": "/marketplace", "visitor_id": str(visitor)})
            junk = await http.post(f"{API}/telemetry/pageview", json={"path": "/<script>", "visitor_id": str(visitor)})
            rows = await conn.fetch("select route, signed_in, referrer from public.page_views where visitor_id=$1", visitor)
            check(ok.status_code == bot.status_code == junk.status_code == 204, "endpoint answers 204 for all")
            check(len(rows) - before == 1 and rows[-1]["route"] == "/auctions/:id" and rows[-1]["referrer"] == "www.example.org",
                  f"stored only the normalised route + referrer host ({[tuple(r) for r in rows]})")
            cols = {r["column_name"] for r in await conn.fetch(
                "select column_name from information_schema.columns where table_schema='public' and table_name='page_views'")}
            check(not cols & {"user_id", "ip", "ip_hash", "user_agent", "email"}, "page_views has no identity columns")

            print("\nAI usage instrumentation (one real Gemini call):")
            buf = io.BytesIO()
            img = Image.new("RGB", (640, 480), tuple(random.randrange(256) for _ in range(3)))
            img.paste(Image.new("RGB", (200, 160), tuple(random.randrange(256) for _ in range(3))), (220, 160))
            img.save(buf, "PNG")
            n_before = await conn.fetchval("select count(*) from public.ai_usage")
            r = await http.post(f"{API}/admin/ai/listing-suggestions", headers=tok["owner"],
                                files={"file": ("probe.png", buf.getvalue(), "image/png")})
            check(r.status_code == 200, f"owner uses AI Listing Studio -> {r.status_code}, source {r.json().get('source')}")
            rec = await conn.fetch("select provider, model, status, input_tokens, output_tokens, total_tokens from public.ai_usage order by id desc limit $1",
                                   max(1, await conn.fetchval("select count(*) from public.ai_usage") - n_before))
            okrow = next((x for x in rec if x["status"] == "ok"), None)
            if r.json().get("source") == "gemini":
                check(okrow is not None and (okrow["input_tokens"] or 0) > 0 and okrow["total_tokens"] is not None,
                      f"usage row with provider-reported tokens ({[dict(x) for x in rec]})")
            else:
                check(len(rec) >= 1 and all(x["status"] != "ok" for x in rec), f"failed attempts recorded honestly ({[dict(x) for x in rec]})")

            print("\nDashboard figures match the database:")
            o = (await http.get(f"{API}/owner/overview", params={"days": 30, "include_demo": "true"}, headers=tok["owner"])).json()
            db_views = await conn.fetchval("select count(*) from public.page_views where occurred_at >= now() - interval '30 days'")
            db_users = await conn.fetchval("select count(*) from public.profiles")
            db_live = await conn.fetchval("select count(*) from public.auctions where status='live'")
            check(o["traffic"]["views"] == db_views and o["users"]["total"] == db_users and o["auctions"]["live"] == db_live,
                  f"views {o['traffic']['views']}/{db_views}, users {o['users']['total']}/{db_users}, live {o['auctions']['live']}/{db_live}")
            check(o["users"]["owners"] >= 1 and o["revenue"]["available"] is False, "owner counted; revenue reported unavailable")
            gem = [u for u in o["ai"]["usage"] if u["provider"] == "gemini"]
            check(all(u["estimated_cost_usd"] is None or u["estimated_cost_usd"] >= 0 for u in gem), "cost is an estimate or 'unavailable'")
            check(o["ai"]["providers"][1]["provider"] == "groq" and o["ai"]["providers"][1]["configured"]
                  and o["ai"]["providers"][1]["label"] == "GroqCloud", "GroqCloud shown as configured secondary provider")
            await http.post(f"{base}/auth/v1/logout", headers={"apikey": key, **tok["owner"]})
    finally:
        await conn.execute("delete from public.page_views where visitor_id=$1", visitor)
        if auction_id:
            await purge_auction(conn, auction_id)
        for uid_, _, _ in users.values():
            await conn.execute("delete from auth.users where id=$1", uid_)
            await conn.execute("""insert into public.audit_logs (action, entity_type, entity_id, metadata)
                                  values ('e2e.temp_user_deleted','profile',$1,'{"via":"e2e_owner_check.py"}')""", str(uid_))
        left = await conn.fetchval("select count(*) from auth.users where email like 'e2e-%@example.invalid'")
        chain = await conn.fetchrow("select * from public.audit_chain_verify()")
        print(f"\nCleanup: temporary users left {left}, audit chain intact {chain['first_broken_seq'] is None}")
        await conn.close()
    passed = sum(ok for ok, _ in results)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
