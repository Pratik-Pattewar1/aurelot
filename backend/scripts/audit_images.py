"""Audit every public listing's photos end to end.

    python scripts/audit_images.py

For each public auction (live / scheduled / closing / closed) via the PUBLIC API:
  * the listing has at least one photo (a public listing without one is a problem);
  * every photo URL answers 200 with an image content type and decodes as an image;
For demonstration listings, every catalogue photo has an allowed licence and its
credit (source page) appears in the listing description.
Exit code 1 if any problem is found.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
API = "http://127.0.0.1:8000/api/v1"
ALLOWED = ("CC0", "Public Domain Mark", "CC BY ", "CC BY-SA ")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    catalog = json.loads((ROOT / "database" / "catalog" / "catalog_images.json").read_text(encoding="utf-8"))
    problems, placeholders, checked = [], [], 0
    with httpx.Client(timeout=60) as c:
        items, off = [], 0
        while True:
            page = c.get(f"{API}/auctions", params={"limit": 100, "offset": off}).json()
            items += page["items"]
            off += len(page["items"])
            if off >= page["total"] or not page["items"]:
                break
        for a in items:
            urls = a.get("image_urls") or []
            if not urls:
                placeholders.append(f"{a['title']} ({a['status']})")
                problems.append(f"no photo on public listing '{a['title']}' ({a['status']})")
                continue
            for u in urls:
                r = c.get(u)
                ok = r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")
                if ok:
                    try:
                        Image.open(io.BytesIO(r.content)).verify()
                    except Exception:
                        ok = False
                checked += 1
                if not ok:
                    problems.append(f"broken image on '{a['title']}': {r.status_code} {u[-40:]}")
    sys.path.insert(0, str(ROOT / "backend"))
    from scripts.catalog_data import ITEMS  # noqa: PLC0415

    by_title = {a["title"]: a for a in items}
    credited = 0
    for item in ITEMS:
        listing = by_title.get(item.title)
        for img in catalog.get(item.key, []):
            if not img["license"].startswith(ALLOWED) and img["license"] not in ("CC0", "Public Domain Mark"):
                problems.append(f"{item.key}: licence not allowed ({img['license']})")
            if listing is None:
                continue
            if img["page_url"] in (listing.get("description") or ""):
                credited += 1
            else:
                problems.append(f"{item.key}: photo credit missing from the description")
    print(f"catalogue photo credits found in public descriptions: {credited}")
    print(f"public listings: {len(items)} | photos checked: {checked} | catalogue entries: {len(catalog)}")
    print(f"public listings without a photo ({len(placeholders)}): {placeholders}")
    print("problems:", problems or "none")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
