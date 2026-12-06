"""Pick a freely licensed photo for every catalogue item via the Openverse API.

    python scripts/resolve_catalog_images.py            # resolve items missing from the manifest
    python scripts/resolve_catalog_images.py --only demo-sitar demo-tabla   # re-resolve some
    python scripts/resolve_catalog_images.py --docs     # regenerate docs/ASSET_SOURCES.md only

Openverse (openverse.org, run by WordPress.org) indexes openly licensed media with
machine-readable license metadata. Only CC0, Public Domain Mark, CC BY and CC BY-SA
images (all allow commercial and educational reuse) from Flickr and museum
open-access collections are accepted; never auction or retail sites.
Each image is used once. Results go to database/catalog/catalog_images.json and the
human-readable record to docs/ASSET_SOURCES.md. No API key is needed.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.catalog_data import ITEMS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "database" / "catalog" / "catalog_images.json"
DOCS = ROOT / "docs" / "ASSET_SOURCES.md"
API = "https://api.openverse.org/v1/images/"
HEADERS = {"User-Agent": "SilentBidNetwork-CatalogSeeder/1.0 httpx"}
LICENSES = {"cc0", "pdm", "by", "by-sa"}
# Wikimedia-hosted files are excluded: its servers require operator contact details in the User-Agent.
SOURCES = {"flickr", "smithsonian", "met", "clevelandmuseum", "brooklynmuseum", "nappy", "rawpixel"}
LICENSE_NAMES = {"cc0": "CC0", "pdm": "Public Domain Mark", "by": "CC BY", "by-sa": "CC BY-SA"}
TITLE_BAD = re.compile(r"logo|icon|diagram|\bmap\b|svg|drawing|patent|advert|poster|banknote|screenshot|nude", re.I)


def clean(value: str | None) -> str:
    text = re.sub(r"<[^>]+>", "", value or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def search(client: httpx.Client, query: str) -> list[dict]:
    params = {"q": query, "license": ",".join(sorted(LICENSES)), "page_size": 20, "mature": "false",
              "extension": "jpg,jpeg,png"}
    for attempt in range(3):
        r = client.get(API, params=params)
        if r.status_code in (403, 429):  # rate limit or edge block: back off and retry
            time.sleep(10 * (attempt + 1))
            continue
        r.raise_for_status()
        return r.json().get("results", [])
    print(f"   ! query blocked or rate-limited, skipped: {query!r}", flush=True)
    return []


def candidate(hit: dict) -> dict | None:
    source = hit.get("source") or ""
    if hit.get("license") not in LICENSES or not any(source.startswith(s) for s in SOURCES):
        return None
    if hit.get("mature") or TITLE_BAD.search(hit.get("title") or ""):
        return None
    w, h = hit.get("width") or 0, hit.get("height") or 0
    if min(w, h) < 500:
        return None
    lic = LICENSE_NAMES[hit["license"]] + (f" {hit['license_version']}" if hit.get("license_version") and hit["license"] != "pdm" else "")
    return {
        "id": hit["id"],
        "file": clean(hit.get("title")) or hit["id"],
        "source": source,
        "page_url": hit.get("foreign_landing_url") or hit["url"],
        "image_url": hit["url"],
        "author": clean(hit.get("creator")) or "Unknown author",
        "license": lic,
        "license_url": hit.get("license_url"),
        "width": w, "height": h,
    }


def resolve(only: set[str] | None) -> None:
    manifest: dict = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    used = {img["image_url"] for key, imgs in manifest.items() if not only or key not in only for img in imgs}
    with httpx.Client(headers=HEADERS, timeout=30) as client:
        for item in ITEMS:
            if (only and item.key not in only) or (not only and item.key in manifest):
                continue
            chosen: list[dict] = []
            for query in item.queries:
                for hit in search(client, query):
                    c = candidate(hit)
                    if c and c["image_url"] not in used:
                        chosen.append(c)
                        used.add(c["image_url"])
                        if len(chosen) >= item.photos:
                            break
                time.sleep(0.8)  # stay well under the anonymous 100/min limit
                if len(chosen) >= item.photos:
                    break
            manifest[item.key] = chosen
            status = "OK " if len(chosen) >= item.photos else ("PART" if chosen else "MISS")
            print(f"{status} {item.key:28} {' | '.join(c['file'] for c in chosen)[:110]}", flush=True)
            MANIFEST.parent.mkdir(parents=True, exist_ok=True)
            MANIFEST.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")


def write_docs() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    titles = {i.key: i.title for i in ITEMS}
    lines = [
        "# Image asset sources",
        "",
        "Every photo used by the demonstration marketplace catalogue (`backend/scripts/seed_catalog.py`) was found",
        "through [Openverse](https://openverse.org/) (WordPress.org's index of openly licensed media) and comes from",
        "Flickr or a museum open-access collection, under a license that permits commercial and",
        "educational reuse: **CC0**, **Public Domain Mark**, **CC BY** or **CC BY-SA**. The license was read from",
        "machine-readable metadata by `backend/scripts/resolve_catalog_images.py`; no image comes from an auction or",
        "retail website. Candidates were then reviewed by eye and the final photo for each listing was chosen manually",
        "(relevant object, no identifiable people, no famous museum artworks). The source page linked below is the",
        "authoritative record of each license.",
        "",
        "Attribution: each listing's description ends with a photo credit (author, license, source),",
        "and this table records the source page of every file. Images are resized and re-encoded to WebP with",
        "metadata stripped by the application's image pipeline; no other modification is made.",
        "CC BY-SA images remain under CC BY-SA.",
        "",
        "Photos illustrate the type of item listed. Demonstration listings are marked internally",
        "(`auctions.catalog_key`) and are not genuine consignments.",
        "",
        "| Listing | Image (source page) | Source | Author | License |",
        "|---|---|---|---|---|",
    ]
    for key, imgs in manifest.items():
        for img in imgs:
            lic = f"[{img['license']}]({img['license_url']})" if img.get("license_url") else img["license"]
            author = img["author"].replace("|", "/")[:80]
            name = img["file"].replace("|", "/")[:70]
            lines.append(f"| {titles.get(key, key)} | [{name}]({img['page_url']}) | {img['source']} | {author} | {lic} |")
    seed_file = MANIFEST.parent / "seed_images.json"
    seed = json.loads(seed_file.read_text(encoding="utf-8")) if seed_file.exists() else {}
    if seed:
        lines += ["", "## Original sample listings (database/seed.sql)", "",
                  "Photos added by `backend/scripts/fix_seed_images.py` to sample listings that had none. These listings",
                  "are not demonstration-catalogue rows; their credit is recorded here. Rows marked *(illustrative)*",
                  "show the type of item, not the listed item itself (their alt text says so).", "",
                  "Withdrawn from the public marketplace: **Original Watercolour: Monsoon over Kerala Backwaters**. It is a",
                  "specific original artwork; repeated Openverse searches (Flickr and museum sources, CC0 / PDM / CC BY /",
                  "CC BY-SA) found no openly licensed image of it, and a backwaters photograph or another artist's painting",
                  "would misrepresent the item. It had no bids, so it was set to `cancelled` with a reason",
                  "(`fix_seed_images.py unpublish seed-kerala-watercolour`, audited as `catalog.sample_unpublished`).",
                  "The database record is kept; it no longer appears in the marketplace.", "",
                  "| Listing | Image (source page) | Source | Author | License |", "|---|---|---|---|---|"]
        for imgs in seed.values():
            for img in imgs:
                lic = f"[{img['license']}]({img['license_url']})" if img.get("license_url") else img["license"]
                tag = " *(illustrative)*" if img.get("illustrative") else ""
                lines.append(f"| {img['listing']}{tag} | [{img['file'].replace('|', '/')[:70]}]({img['page_url']}) | {img['source']} | "
                             f"{img['author'].replace('|', '/')[:80]} | {lic} |")
    DOCS.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {DOCS.relative_to(ROOT)} ({sum(len(v) for v in manifest.values()) + sum(len(v) for v in seed.values())} images)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", help="catalog keys to (re-)resolve")
    ap.add_argument("--docs", action="store_true", help="only regenerate docs/ASSET_SOURCES.md")
    args = ap.parse_args()
    if not args.docs:
        resolve(set(args.only) if args.only else None)
    write_docs()
