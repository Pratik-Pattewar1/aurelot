"""End-to-end manual "Close Auction" + admin results through the REAL API with REAL tokens.

    python scripts/e2e_close_check.py     (backend running on :8000)

Creates temporary users and ONE temporary live auction (ending in 1 day), bids via
HTTP, verifies that nobody (including admins) can see amounts or identities while
it is live, closes it early as an admin, and verifies the reveal, the tie-break,
the admin results, the public results' anonymity and the role checks.
Cleanup purges the temporary auction and users exactly like e2e_bidding_check.py.
"""

import asyncio
import os
import secrets
import sys
from pathlib import Path

import httpx

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))

from e2e_auth_check import API, check, connect, create_user, read_public_env, results, sign_in  # noqa: E402
from e2e_bidding_check import purge_auction, sealed  # noqa: E402


async def main() -> int:
    base, key = read_public_env()
    conn = await connect()
    tag = secrets.token_hex(4)
    users: dict[str, tuple] = {}
    auction_id = None
    real_before = await conn.fetchval("select count(*) from public.auctions")
    try:
        for name in ("admin", "a", "b", "c"):
            email, pw = f"e2e-close-{name}-{tag}@example.invalid", secrets.token_urlsafe(24)
            users[name] = (await create_user(conn, email, pw), email, pw)
        await conn.execute("update public.profiles set role='admin' where id=$1", users["admin"][0])
        auction_id = await conn.fetchval(
            """insert into public.auctions (created_by, title, description, category, starting_price, reserve_price,
                                            start_time, end_time, status)
               values ($1, $2, 'Temporary auction for manual-close verification.', 'Test', 10000, 15000,
                       now() - interval '1 minute', now() + interval '1 day', 'live') returning id""",
            users["admin"][0], f"E2E manual close {tag}")
        aid = str(auction_id)

        async with httpx.AsyncClient(timeout=120) as http:
            tok = {n: {"Authorization": f"Bearer {await sign_in(http, base, key, u[1], u[2])}"} for n, u in users.items()}
            uid = {n: str(u[0]) for n, u in users.items()}
            bid = lambda who, amount: http.post(f"{API}/auctions/{aid}/bid", headers=tok[who], json=sealed(aid, uid[who], amount))  # noqa: E731

            print("Bidding while live:")
            check((await bid("a", 30000)).status_code == 201, "A bids 300.00")
            await asyncio.sleep(0.2)
            check((await bid("b", 30000)).status_code == 201, "B bids 300.00 (tie, later)")
            check((await bid("c", 12000)).status_code == 201, "C bids 120.00")
            check((await bid("c", 20000)).json().get("revision") == 2, "C revises to 200.00 (revision 2)")

            print("\nConfidentiality before closure:")
            r = await http.get(f"{API}/admin/auctions/{aid}/results", headers=tok["admin"])
            check(r.status_code == 409, f"admin results while live -> {r.status_code} (expected 409)")
            r = await http.get(f"{API}/admin/auctions/{aid}", headers=tok["admin"])
            body = r.text
            check(r.status_code == 200 and r.json()["bid_count"] == 3, "admin detail shows sealed bid COUNT (3)")
            check(all(x not in body for x in ("30000", "20000", users["a"][1], users["b"][1])),
                  "admin detail contains no amounts or bidder emails")
            r = await http.get(f"{API}/auctions/{aid}/results", headers=tok["a"])
            check(r.status_code == 409, f"bidder results while live -> {r.status_code}")

            print("\nWho may close:")
            v = (await http.get(f"{API}/admin/auctions/{aid}", headers=tok["admin"])).json()["version"]
            r = await http.post(f"{API}/admin/auctions/{aid}/close", headers=tok["a"], json={"version": v, "confirm": True})
            check(r.status_code == 403, f"bidder close -> {r.status_code}")
            r = await http.post(f"{API}/admin/auctions/{aid}/close", json={"version": v, "confirm": True})
            check(r.status_code == 401, f"anonymous close -> {r.status_code}")
            r = await http.post(f"{API}/admin/auctions/{aid}/close", headers=tok["admin"], json={"version": v, "confirm": False})
            check(r.status_code == 422, f"admin close without confirmation -> {r.status_code}")
            r = await http.post(f"{API}/admin/auctions/{aid}/close", headers=tok["admin"], json={"version": v + 7, "confirm": True})
            check(r.status_code == 409, f"admin close with stale version -> {r.status_code}")

            print("\nClose now (admin):")
            r = await http.post(f"{API}/admin/auctions/{aid}/close", headers=tok["admin"], json={"version": v, "confirm": True})
            check(r.status_code == 200 and r.json()["status"] == "closed", f"admin close -> {r.status_code}, status {r.json().get('status')}")
            check((await bid("c", 50000)).status_code in (409, 422), "bid after closure is rejected")
            r = await http.post(f"{API}/admin/auctions/{aid}/close", headers=tok["admin"], json={"version": r.json()["version"], "confirm": True})
            check(r.status_code == 409, f"second close (idempotent) -> {r.status_code}")

            print("\nAdmin results after verified closure:")
            r = await http.get(f"{API}/admin/auctions/{aid}/results", headers=tok["admin"])
            res = r.json()
            check(r.status_code == 200 and res["outcome"] == "winner", f"admin results -> {r.status_code}, outcome {res.get('outcome')}")
            check(res["winner_id"] == uid["a"] and res["clearing_price"] == 30000, "tie -> earliest final submission (A) wins at 300.00")
            check(res.get("winner_email") == users["a"][1], "winner email shown to admin")
            s = res["summary"]
            check((s["unique_bidders"], s["valid_bids"], s["total_revisions"]) == (3, 3, 1), f"summary counts {s['unique_bidders'], s['valid_bids'], s['total_revisions']}")
            check((s["highest_valid_bid"], s["second_highest_valid_bid"], s["reserve_met"], s["closed_early_by_admin"]) == (30000, 30000, True, True),
                  "highest / second-highest / reserve / closed-early")
            check({b["bidder_email"] for b in res["bids"]} == {users[n][1] for n in "abc"} and all(b["verified"] for b in res["bids"]),
                  "every participant listed with email and verified commitment")
            r = await http.get(f"{API}/admin/auctions/{aid}/results", headers=tok["b"])
            check(r.status_code == 403, f"bidder requests admin results -> {r.status_code}")

            print("\nPublic results:")
            r = await http.get(f"{API}/auctions/{aid}/results", headers=tok["b"])
            pub = r.text
            check(r.status_code == 200 and all(e not in pub for e in (users["a"][1], users["c"][1], uid["a"], uid["c"])),
                  "public results reveal no other bidder identities")
            me = r.json()["my_result"]
            check(me and me["amount"] == 30000 and not me["won"], "B sees only their own result (not won)")
            notes = await conn.fetch("select user_id::text, type from public.notifications where payload->>'auction_id'=$1", aid)
            kinds = {n["user_id"]: n["type"] for n in notes}
            check(kinds.get(uid["a"]) == "auction.won" and kinds.get(uid["b"]) == kinds.get(uid["c"]) == "auction.ended",
                  "winner/loser notifications sent")
            audit = [r_["action"] for r_ in await conn.fetch("select action from public.audit_logs where entity_id=$1 order by chain_seq", aid)]
            check("auction.closed_early" in audit and audit[-1] == "auction.closed", "audit: closed_early then auction.closed")
    finally:
        if auction_id:
            await purge_auction(conn, auction_id)
        for uid_, _, _ in users.values():
            await conn.execute("delete from auth.users where id=$1", uid_)
            await conn.execute("""insert into public.audit_logs (action, entity_type, entity_id, metadata)
                                  values ('e2e.temp_user_deleted','profile',$1,'{"via":"e2e_close_check.py"}')""", str(uid_))
        real_after = await conn.fetchval("select count(*) from public.auctions")
        left = await conn.fetchval("select count(*) from auth.users where email like 'e2e-%@example.invalid'")
        chain = await conn.fetchrow("select * from public.audit_chain_verify()")
        print(f"\nCleanup: auctions {real_before}/{real_after}, temporary users left {left}, "
              f"audit chain intact {chain['first_broken_seq'] is None}")
        await conn.close()
    passed = sum(ok for ok, _ in results)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
