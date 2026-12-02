"""Live image-upload verification against the real API + Supabase Storage.

    python scripts/e2e_image_check.py         (backend must be running on :8000)

Creates temporary admin/bidder users and ONE temporary draft auction, exercises
the upload pipeline, then deletes everything it created (users, draft, images,
storage objects). Real auctions are counted before/after and never touched.
Secrets and tokens are never printed.
"""

import asyncio
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))

from app.core.config import get_settings  # noqa: E402
from e2e_auth_check import API, check, connect, create_user, read_public_env, results, sign_in  # noqa: E402


def jpeg_with_gps(size=(4000, 3000)) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"
    exif[0x8825] = {1: "N", 2: (IFDRational(12), IFDRational(58), IFDRational(17)),
                    3: "E", 4: (IFDRational(77), IFDRational(35), IFDRational(40))}
    buf = BytesIO()
    Image.new("RGB", size, (180, 120, 60)).save(buf, format="JPEG", quality=90, exif=exif.tobytes())
    return buf.getvalue()


async def list_objects(http: httpx.AsyncClient, settings, prefix: str) -> list[str]:
    key = settings.supabase_secret_key.get_secret_value()
    r = await http.post(f"{settings.supabase_base_url}/storage/v1/object/list/{settings.storage_bucket}",
                        headers={"apikey": key, "Authorization": f"Bearer {key}"},
                        json={"prefix": prefix, "limit": 100})
    return [o["name"] for o in r.json()] if r.status_code == 200 else []


async def main() -> int:
    settings = get_settings()
    base, key = read_public_env()
    conn = await connect()
    users, auction_id = [], None
    real_before = await conn.fetchval("select count(*) from public.auctions")
    tag = secrets.token_hex(4)
    admin_email, bidder_email = f"e2e-img-admin-{tag}@example.invalid", f"e2e-img-bidder-{tag}@example.invalid"
    admin_pw, bidder_pw = secrets.token_urlsafe(24), secrets.token_urlsafe(24)

    try:
        admin_id = await create_user(conn, admin_email, admin_pw)
        users.append(admin_id)
        await conn.execute("update public.profiles set role='admin' where id=$1", admin_id)
        users.append(await create_user(conn, bidder_email, bidder_pw))

        async with httpx.AsyncClient(timeout=120) as http:
            admin = {"Authorization": f"Bearer {await sign_in(http, base, key, admin_email, admin_pw)}"}
            bidder = {"Authorization": f"Bearer {await sign_in(http, base, key, bidder_email, bidder_pw)}"}

            now = datetime.now(UTC)
            r = await http.post(f"{API}/admin/auctions", headers=admin, json={
                "title": f"E2E image test {tag}", "description": "Temporary auction for image pipeline verification.",
                "category": "Test", "starting_price": 1000,
                "start_time": (now + timedelta(days=1)).isoformat(), "end_time": (now + timedelta(days=2)).isoformat()})
            check(r.status_code == 201, f"temporary draft auction created -> {r.status_code}")
            auction_id = r.json()["id"]
            version = r.json()["version"]
            up = f"{API}/admin/auctions/{auction_id}/images"

            print("\nAuthorization (checked before any Storage operation):")
            r = await http.post(up, files={"file": ("a.jpg", jpeg_with_gps((100, 100)), "image/jpeg")})
            check(r.status_code == 401, f"no token -> {r.status_code}")
            r = await http.post(up, headers={"Authorization": "Bearer forged.token.value"},
                                files={"file": ("a.jpg", jpeg_with_gps((100, 100)), "image/jpeg")})
            check(r.status_code == 401, f"invalid token -> {r.status_code}")
            r = await http.post(up, headers=bidder, files={"file": ("a.jpg", jpeg_with_gps((100, 100)), "image/jpeg")})
            check(r.status_code == 403, f"bidder token -> {r.status_code}")
            check(await list_objects(http, settings, auction_id) == [], "no Storage object created by rejected requests")

            print("\nContent validation:")
            r = await http.post(up, headers=admin, files={"file": ("photo.jpg", b"#!/bin/sh\nrm -rf /\n", "image/jpeg")})
            check(r.status_code == 422 and r.json()["error"]["code"] == "invalid_image",
                  f"script disguised as .jpg -> {r.status_code} {r.json()['error']['code']}")
            r = await http.post(up, headers=admin, files={"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image/png")})
            check(r.status_code == 422, f"corrupt PNG -> {r.status_code}")
            big_valid_header = b"\xff\xd8\xff\xe0" + os.urandom(5 * 1024 * 1024 + 100)
            r = await http.post(up, headers=admin, files={"file": ("big.jpg", big_valid_header, "image/jpeg")})
            check(r.status_code == 422 and "5 MB" in r.json()["error"]["message"], f"5.0 MB+ file -> {r.status_code} (size limit)")
            r = await http.post(up, headers=admin, files={"file": ("huge.jpg", os.urandom(8 * 1024 * 1024), "image/jpeg")})
            check(r.status_code == 413, f"8 MB request -> {r.status_code} (rejected before parsing)")
            check(await list_objects(http, settings, auction_id) == [], "no Storage object created by invalid uploads")

            print("\nValid upload (4000x3000 JPEG with EXIF + GPS):")
            source = jpeg_with_gps()
            check(bool(Image.open(BytesIO(source)).getexif().get_ifd(0x8825)), "source file really contains GPS data")
            r = await http.post(up, headers=admin, data={"alt_text": "Test photo"},
                                files={"file": ("camera.jpg", source, "image/jpeg")})
            check(r.status_code == 201, f"upload -> {r.status_code}")
            detail = r.json()
            img = detail["images"][0]
            check((img["width"], img["height"]) == (1600, 1200), f"resized to {img['width']}x{img['height']} (max edge 1600, aspect kept)")
            check(img["is_primary"], "first image became the cover")
            check(img["url"].startswith(f"{settings.supabase_base_url}/storage/v1/object/public/{settings.storage_bucket}/{auction_id}/"),
                  "public URL points at this project's bucket, under the auction's folder")

            print("\nPublic read (anonymous, as a browser would):")
            r = await http.get(img["url"])
            check(r.status_code == 200, f"GET public URL without credentials -> {r.status_code}")
            check(r.headers.get("content-type") == "image/webp", f"served as {r.headers.get('content-type')}")
            check("max-age=300" in (r.headers.get("cache-control") or ""),
                  f"CDN cache window is 5 minutes (cache-control: {r.headers.get('cache-control')})")
            stored = Image.open(BytesIO(r.content))
            check(stored.format == "WEBP" and stored.size == (1600, 1200), f"stored file is {stored.format} {stored.size}")
            check(not stored.getexif() and b"SecretCameraMaker" not in r.content, "EXIF + GPS removed from stored file")
            check(len(r.content) < len(source), f"size {len(source)//1024} KB -> {len(r.content)//1024} KB")

            print("\nImage management:")
            r2 = await http.post(up, headers=admin, files={"file": ("second.png", (lambda b: (Image.new("RGBA", (300, 200)).save(b, "PNG"), b.getvalue())[1])(BytesIO()), "image/png")})
            check(r2.status_code == 201 and len(r2.json()["images"]) == 2, "second image (PNG, transparency) uploaded")
            second = next(i for i in r2.json()["images"] if not i["is_primary"])
            r = await http.patch(f"{up}/{second['id']}", headers=admin, json={"is_primary": True})
            check(r.status_code == 200 and next(i for i in r.json()["images"] if i["is_primary"])["id"] == second["id"],
                  "set second image as cover")
            r = await http.delete(f"{up}/{second['id']}", headers=bidder)
            check(r.status_code == 403, f"bidder delete image -> {r.status_code}")
            r = await http.delete(f"{up}/{second['id']}", headers=admin)
            check(r.status_code == 200 and len(r.json()["images"]) == 1 and r.json()["images"][0]["is_primary"],
                  "deleted cover; remaining image promoted to cover")
            r = await http.get(second["url"] + f"?verify={secrets.token_hex(4)}")  # bypass CDN cache, hit storage
            check(r.status_code in (400, 404), f"deleted object gone from storage -> {r.status_code} (CDN copies expire within 5 min)")

            print("\nVisibility:")
            r = await http.get(f"{API}/auctions/{auction_id}", headers=bidder)
            check(r.status_code == 404, f"bidder cannot see the draft's details/images via API -> {r.status_code}")
            version = (await http.get(f"{API}/admin/auctions/{auction_id}", headers=admin)).json()["version"]

            print("\nCleanup:")
            r = await http.delete(f"{API}/admin/auctions/{auction_id}?version={version}", headers=admin)
            check(r.status_code == 204, f"temporary draft deleted via API -> {r.status_code}")
            auction_id = None if r.status_code == 204 else auction_id
            check(await list_objects(http, settings, detail["id"]) == [], "all Storage objects of the temporary draft removed")
            r = await http.get(img["url"] + f"?verify={secrets.token_hex(4)}")
            check(r.status_code in (400, 404), f"first image gone from storage -> {r.status_code}")
    except Exception as exc:  # noqa: BLE001
        check(False, f"unexpected error: {type(exc).__name__}: {str(exc)[:200]}")
    finally:
        if auction_id:  # failure path: remove the temporary draft directly
            paths = [r[0] for r in await conn.fetch("select storage_path from public.auction_images where auction_id=$1::uuid", auction_id)]
            await conn.execute("delete from public.auctions where id=$1::uuid and status='draft'", auction_id)
            if paths:
                k = settings.supabase_secret_key.get_secret_value()
                async with httpx.AsyncClient() as http:
                    await http.request("DELETE", f"{settings.supabase_base_url}/storage/v1/object/{settings.storage_bucket}",
                                       headers={"apikey": k, "Authorization": f"Bearer {k}"}, json={"prefixes": paths})
        for uid in users:
            await conn.execute("delete from auth.users where id=$1", uid)
            await conn.execute("""insert into public.audit_logs (action, entity_type, entity_id, metadata)
                                  values ('e2e.temp_user_deleted','profile',$1,'{"via":"e2e_image_check.py"}')""", str(uid))
        real_after = await conn.fetchval("select count(*) from public.auctions")
        left = await conn.fetchval("select count(*) from auth.users where email like 'e2e-%@example.invalid'")
        print(f"  real auctions before/after: {real_before}/{real_after} | temporary users remaining: {left}")
        check(real_before == real_after and left == 0, "no real data changed, no temporary data left")
        await conn.close()

    failed = [label for ok, label in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
