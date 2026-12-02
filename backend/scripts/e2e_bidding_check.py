"""End-to-end sealed bidding through the REAL API with REAL Supabase tokens.

    python scripts/e2e_bidding_check.py     (backend with BID_ENCRYPTION_KEYS running on :8000)

Creates temporary users and ONE short-lived temporary auction (~75 s), places,
revises and races bids via HTTP, waits for the running scheduler to close and
reveal it, and verifies results, anonymity, notifications and the audit chain.

Cleanup: bids/results are undeletable by design. The temporary auction is purged
in ONE maintenance transaction that disables the guard triggers only inside that
transaction and only deletes rows of this auction (rolled back on any error).
The audit log is never modified; the purge itself is audited.
"""

import asyncio
import hashlib
import os
import secrets
import sys
import time
from pathlib import Path

import httpx

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))

from e2e_auth_check import API, check, connect, create_user, read_public_env, results, sign_in  # noqa: E402

DURATION_S = 75


def commit(aid: str, uid: str, amount: int, nonce: str) -> str:
    return hashlib.sha256(f"sbn-bid-v1|{aid}|{uid}|{amount}|{nonce}".encode()).hexdigest()


def sealed(aid: str, uid: str, amount: int) -> dict:
    nonce = secrets.token_hex(32)
    return {"amount": amount, "nonce": nonce, "commitment": commit(aid, uid, amount, nonce)}


async def purge_auction(conn, auction_id, attempts: int = 5) -> None:
    """Retries on deadlock: ALTER TABLE takes table locks that can collide with the
    running scheduler. Each attempt is one transaction, so a failed attempt leaves
    every guard trigger enabled."""
    import asyncpg

    for attempt in range(attempts):
        try:
            await _purge_once(conn, auction_id)
            return
        except asyncpg.DeadlockDetectedError:
            if attempt == attempts - 1:
                raise
            await asyncio.sleep(1.5 * (attempt + 1))


async def _purge_once(conn, auction_id) -> None:
    async with conn.transaction():
        await conn.execute("set local lock_timeout = '10s'")
        for t, trg in (("bid_events", "bid_events_append_only"), ("bids", "bids_guard_write"),
                       ("auction_results", "auction_results_append_only"), ("auctions", "auctions_guard_delete")):
            await conn.execute(f"alter table public.{t} disable trigger {trg}")
        await conn.execute("delete from public.notifications where payload->>'auction_id' = $1", str(auction_id))
        # FK order: results reference the winning bid; events reference bids.
        await conn.execute("delete from public.auction_results where auction_id = $1", auction_id)
        await conn.execute("delete from public.bid_events where auction_id = $1", auction_id)
        await conn.execute("delete from public.bids where auction_id = $1", auction_id)
        await conn.execute("delete from public.auctions where id = $1", auction_id)
        for t, trg in (("bid_events", "bid_events_append_only"), ("bids", "bids_guard_write"),
                       ("auction_results", "auction_results_append_only"), ("auctions", "auctions_guard_delete")):
            await conn.execute(f"alter table public.{t} enable trigger {trg}")
        await conn.execute(
            """insert into public.audit_logs (action, entity_type, entity_id, metadata)
               values ('e2e.test_auction_purged', 'auction', $1, '{"via":"e2e_bidding_check.py"}')""", str(auction_id))


async def main() -> int:
    base, key = read_public_env()
    conn = await connect()
    tag = secrets.token_hex(4)
    users: dict[str, tuple] = {}
    auction_id = None
    real_before = await conn.fetchval("select count(*) from public.auctions")
    try:
        for name in ("admin", "a", "b", "c", "d"):
            email, pw = f"e2e-bid-{name}-{tag}@example.invalid", secrets.token_urlsafe(24)
            uid = await create_user(conn, email, pw)
            users[name] = (uid, email, pw)
        await conn.execute("update public.profiles set role='admin' where id=$1", users["admin"][0])

        auction_id = await conn.fetchval(
            f"""insert into public.auctions (created_by, title, description, category, starting_price, reserve_price,
                                             start_time, end_time, status)
                values ($1, 'E2E sealed bidding {tag}', 'Temporary auction for end-to-end bidding verification.',
                        'Test', 10000, 15000, now() - interval '1 minute',
                        clock_timestamp() + interval '{DURATION_S} seconds', 'live') returning id""",
            users["admin"][0])
        aid = str(auction_id)
        ends_at = time.monotonic() + DURATION_S

        async with httpx.AsyncClient(timeout=60) as http:
            tok = {n: {"Authorization": f"Bearer {await sign_in(http, base, key, u[1], u[2])}"} for n, u in users.items()}
            uid = {n: str(u[0]) for n, u in users.items()}
            url = f"{API}/auctions/{aid}/bid"

            print("Submission rules (real API):")
            r = await http.post(url, headers=tok["admin"], json=sealed(aid, uid["admin"], 20000))
            check(r.status_code == 403 and r.json()["error"]["code"] == "admins_cannot_bid", f"admin bid -> {r.status_code}")
            r = await http.post(url, json=sealed(aid, uid["a"], 20000))
            check(r.status_code == 401, f"anonymous bid -> {r.status_code}")
            first = sealed(aid, uid["a"], 20000)
            r = await http.post(url, headers=tok["a"], json=first)
            check(r.status_code == 201 and r.json()["revision"] == 1 and "amount" not in r.json(),
                  f"A first bid -> {r.status_code}, revision 1, receipt has no amount")
            check(r.json()["commitment"] == first["commitment"], "receipt commitment equals the client-computed one")
            second = sealed(aid, uid["a"], 30000)
            r = await http.post(url, headers=tok["a"], json=second)
            check(r.status_code == 201 and r.json()["revision"] == 2, f"A revision -> {r.status_code}, revision 2")
            r = await http.post(url, headers=tok["a"], json=second)
            check(r.status_code == 200 and r.json()["duplicate"] and r.json()["revision"] == 2, f"A resend same -> {r.status_code} duplicate")
            r = await http.post(url, headers=tok["a"], json=first)
            check(r.status_code == 409 and r.json()["error"]["code"] == "commitment_reused", f"A replays old revision -> {r.status_code}")
            r = await http.post(url, headers=tok["b"], json=sealed(aid, uid["a"], 99999))
            check(r.status_code == 422 and r.json()["error"]["code"] == "commitment_mismatch", f"B submits A-bound payload -> {r.status_code}")
            r = await http.post(url, headers=tok["b"], json=sealed(aid, uid["b"], 9999))
            check(r.status_code == 422 and r.json()["error"]["code"] == "bid_too_low", f"below starting price -> {r.status_code}")
            secret = sealed(aid, uid["b"], 30000)
            r = await http.post(url, headers=tok["b"], json={**secret, "amount": "30000"})
            check(r.status_code == 422 and "30000" not in r.text, f"string amount -> {r.status_code}, amount not echoed")
            r = await http.post(url, headers=tok["b"], json=secret)  # tie with A, but later
            check(r.status_code == 201, f"B bids (tie, later) -> {r.status_code}")

            print("\nConcurrency:")
            payloads = [sealed(aid, uid["c"], 11000 + i) for i in range(5)]
            rs = await asyncio.gather(*(http.post(url, headers=tok["c"], json=p) for p in payloads))
            revs = sorted(x.json()["revision"] for x in rs if x.status_code == 201)
            c_final_amount = next((p["amount"] for p, x in zip(payloads, rs) if x.status_code == 201 and x.json()["revision"] == 5), None)
            check([x.status_code for x in rs].count(201) == 5 and revs == [1, 2, 3, 4, 5],
                  f"5 parallel revisions by C -> {[x.status_code for x in rs]}, revisions {revs}")
            same = sealed(aid, uid["d"], 12000)
            rs = await asyncio.gather(*(http.post(url, headers=tok["d"], json=same) for _ in range(4)))
            codes = sorted(x.status_code for x in rs)
            check(codes == [200, 200, 200, 201], f"4 parallel identical submissions by D -> {codes} (one stored)")

            print("\nConfidentiality while live:")
            r = await http.get(f"{API}/auctions/{aid}/my-bid", headers=tok["a"])
            check(r.status_code == 200 and r.json()["bid"]["revision"] == 2 and "amount" not in r.json()["bid"], "my-bid: receipt only")
            r = await http.get(f"{API}/auctions/{aid}/my-bid", headers=tok["b"])
            check(r.json()["bid"]["commitment"] != second["commitment"], "B's my-bid never returns A's bid")
            for who in ("a", "admin"):
                r = await http.get(f"{API}/auctions/{aid}/results", headers=tok[who])
                check(r.status_code == 409, f"results as {who} before close -> {r.status_code}")
            r = await http.get(f"{API}/admin/auctions/{aid}/results", headers=tok["admin"])
            check(r.status_code == 409, f"admin results before close -> {r.status_code}")
            r = await http.get(f"{API}/admin/auctions/{aid}", headers=tok["admin"])
            body = r.text
            check(r.json()["bid_count"] == 4 and not any(s in body for s in ("30000", "20000", "11004", "12000")),
                  f"admin view: bid_count={r.json()['bid_count']}, no amounts in response")
            r = await http.get(f"{API}/admin/auctions/{aid}/results", headers=tok["a"])
            check(r.status_code == 403, f"bidder on admin results -> {r.status_code}")
            rest = {"apikey": key, **tok["a"]}
            r = await http.get(f"{base}/rest/v1/bids?select=*&auction_id=eq.{aid}", headers=rest)
            check(r.status_code in (401, 403), f"Supabase REST bids with bidder token -> {r.status_code}")

            print(f"\nWaiting {max(0, int(ends_at - time.monotonic()))}s for the auction to end ...")
            await asyncio.sleep(max(0.0, ends_at - time.monotonic()) + 1.5)
            r = await http.post(url, headers=tok["b"], json=sealed(aid, uid["b"], 50000))
            check(r.status_code == 409 and r.json()["error"]["code"] == "bidding_closed", f"late bid -> {r.status_code}")

            print("Waiting for the scheduler to reveal ...")
            for _ in range(30):
                r = await http.get(f"{API}/auctions/{aid}/results", headers=tok["b"])
                if r.status_code == 200:
                    break
                await asyncio.sleep(2)
            check(r.status_code == 200, f"results published by the scheduler -> {r.status_code}")
            res = r.json()

            print("\nResults:")
            check(res["outcome"] == "winner" and res["clearing_price"] == 30000, f"outcome={res['outcome']} clearing={res['clearing_price']}")
            check(res["total_bids"] == 4 and res["valid_bids"] == 4, f"total={res['total_bids']} valid={res['valid_bids']}")
            check(res["my_result"]["rank"] == 2 and not res["my_result"]["won"], "B: rank 2 (tie lost to A's earlier final revision)")
            check(not any(u in r.text for u in uid.values()), "public results contain no bidder ids")
            known = {uid[n] for n in ("a", "b", "c", "d")}
            ok = all(any(commit(aid, u, x["amount"], x["nonce"]) == x["commitment"] for u in known) for x in res["bids"])
            check(ok, "every revealed amount+nonce recomputes to its published commitment")
            c_amount = next(x["amount"] for x in res["bids"] if commit(aid, uid["c"], x["amount"], x["nonce"]) == x["commitment"])
            check(c_amount == c_final_amount, f"C: only the latest revision counts (revealed {c_amount}, revision-5 payload {c_final_amount})")
            r = await http.get(f"{API}/admin/auctions/{aid}/results", headers=tok["admin"])
            check(r.status_code == 200 and r.json()["winner_id"] == uid["a"], "admin results: winner is A")
            ra = (await http.get(f"{API}/me/notifications", headers=tok["a"])).json()
            rb_ = (await http.get(f"{API}/me/notifications", headers=tok["b"])).json()
            check(any(n["type"] == "auction.won" and n["payload"]["auction_id"] == aid for n in ra), "A notified: auction.won")
            check(any(n["type"] == "auction.ended" and n["payload"]["auction_id"] == aid for n in rb_), "B notified: auction.ended")
            check(not any(n["payload"].get("auction_id") == aid for n in rb_ if n["type"] == "auction.won"), "B not told they won")
            r = await http.get(f"{API}/admin/audit/verify", headers=tok["admin"])
            check(r.status_code == 200 and r.json()["intact"], f"audit hash chain intact ({r.json().get('checked')} rows)")
    except Exception as exc:  # noqa: BLE001
        check(False, f"unexpected error: {type(exc).__name__}: {str(exc)[:200]}")
    finally:
        if auction_id:
            await purge_auction(conn, auction_id)
        for uid_, _, _ in users.values():
            await conn.execute("delete from auth.users where id=$1", uid_)
            await conn.execute("""insert into public.audit_logs (action, entity_type, entity_id, metadata)
                                  values ('e2e.temp_user_deleted','profile',$1,'{"via":"e2e_bidding_check.py"}')""", str(uid_))
        real_after = await conn.fetchval("select count(*) from public.auctions")
        left = await conn.fetchval("select count(*) from auth.users where email like 'e2e-%@example.invalid'")
        triggers_on = await conn.fetchval(
            """select bool_and(tgenabled = 'O') from pg_trigger
               where tgname in ('bid_events_append_only','bids_guard_write','auction_results_append_only','auctions_guard_delete')""")
        chain = await conn.fetchrow("select * from public.audit_chain_verify()")
        print(f"\nCleanup: real auctions {real_before}/{real_after}, temporary users left {left}, "
              f"guard triggers re-enabled {triggers_on}, audit chain intact {chain['first_broken_seq'] is None}")
        check(real_before == real_after and left == 0 and triggers_on and chain["first_broken_seq"] is None,
              "cleanup complete; real data untouched; guards and audit chain intact")
        await conn.close()

    failed = [label for ok, label in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
