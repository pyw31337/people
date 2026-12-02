#!/usr/bin/env python3
"""Give people without a Wikidata image (P18) a portrait from their Wikipedia article.

The canonical photo comes from Wikidata's P18 claim. Many Korean figures have a
Wikipedia article whose lead image is a Commons portrait but no P18, which is why
only 15% of published profiles had a photo. This script asks the Korean Wikipedia
first, then the English one, for the article's page image (`prop=pageimages`) and
stores it when the file is a Commons upload (`/wikipedia/commons/`) of usable size,
so the licence story stays the same as P18. Wikidata is not written.

Usage:
    python3 scripts/backfill_photos.py --limit 2000 --apply
    python3 scripts/backfill_photos.py --limit 200 --dry-run
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "people_master.db"
UA = "LetsPeopleBot/1.0 (https://github.com/pyw31337/people; photo backfill)"
BATCH = 50
MIN_WIDTH = 120
SITES = ("ko", "en")  # Korean article first: its lead image is chosen for that person.


def article_title(url: str, site: str) -> str:
    prefix = f"https://{site}.wikipedia.org/wiki/"
    if not url.startswith(prefix):
        return ""
    title = urllib.parse.unquote(url[len(prefix):]).replace("_", " ")
    return "" if title.startswith(("wd:", "Special:", "분류:", "Category:")) else title


def page_images(site: str, titles: list[str]) -> dict[str, str]:
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "formatversion": "2",
        "prop": "pageimages", "piprop": "thumbnail", "pithumbsize": "400",
        "redirects": "1", "titles": "|".join(titles),
    })
    request = urllib.request.Request(f"https://{site}.wikipedia.org/w/api.php?{query}",
                                     headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            time.sleep(0.2)
            with urllib.request.urlopen(request, timeout=45) as response:
                data = json.load(response)
            break
        except Exception as error:  # noqa: BLE001 - transient network, retried
            if attempt == 3:
                print(f"  ! {site} wikipedia failed: {error}")
                return {}
            time.sleep(2 * (attempt + 1))
    else:
        return {}
    out: dict[str, str] = {}
    for page in (data.get("query") or {}).get("pages") or []:
        if page.get("missing"):
            continue
        thumb = (page.get("thumbnail") or {}) or {}
        source = thumb.get("source") or ""
        # Only Commons-hosted files: enwiki also serves fair-use local uploads.
        if "/wikipedia/commons/" in source and int(thumb.get("width") or 0) >= MIN_WIDTH:
            out[page.get("title", "")] = source
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=2000, help="candidates to look up in this run")
    parser.add_argument("--apply", action="store_true", help="write the found photos to the database")
    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, name, wikipedia_url, sitelinks FROM people "
        "WHERE id LIKE 'wd-Q%' AND (photo_url IS NULL OR photo_url = '') AND wikipedia_url != '' "
        "ORDER BY sitelinks DESC LIMIT ?", (args.limit,)).fetchall()

    by_site: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for row in rows:
        for site in SITES:
            if title := article_title(row["wikipedia_url"], site):
                by_site[site].append((row["id"], title, row["name"]))
                break

    found: dict[str, str] = {}
    for site in SITES:
        entries = by_site.get(site, [])
        for start in range(0, len(entries), BATCH):
            batch = entries[start:start + BATCH]
            images = page_images(site, [title for _, title, _ in batch])
            batch_found = {}
            if images:
                for person_id, title, _ in batch:
                    if url := images.get(title):
                        batch_found[person_id] = url
            found.update(batch_found)
            if args.apply and batch_found:
                conn.executemany("UPDATE people SET photo_url = ? WHERE id = ?",
                                 [(url, person_id) for person_id, url in batch_found.items()])
                conn.commit()
            print(f"  {site}: {min(start + BATCH, len(entries))}/{len(entries)} looked up, "
                  f"{len(found)} portraits", flush=True)

    print(f"{len(rows):,} candidates with an article, {len(found):,} lead-image portraits found")
    if not args.apply and found:
        print("dry run: nothing written (pass --apply)")
    conn.close()


if __name__ == "__main__":
    main()
