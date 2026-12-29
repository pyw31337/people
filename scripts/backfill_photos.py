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
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "people_master.db"
STATE = ROOT / "data" / "photo_backfill_state.json"
RECHECK_DAYS = 90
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


def load_checked() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8")).get("checked") or {}
    except (OSError, ValueError):
        return {}


def save_checked(checked: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"checked": checked}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=2000, help="candidates to look up in this run")
    parser.add_argument("--apply", action="store_true", help="write the found photos to the database")
    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    candidates = conn.execute(
        "SELECT id, name, wikipedia_url, sitelinks FROM people "
        "WHERE id LIKE 'wd-Q%' AND (photo_url IS NULL OR photo_url = '') AND wikipedia_url != '' "
        "ORDER BY sitelinks DESC").fetchall()
    # 2026-12-29: LIMIT 만 걸면 매 회차 같은 상위 800명만 다시 조회해 나머지 후보가 영원히 차례를 못 받았다.
    # 확인한 사람은 data/photo_backfill_state.json 에 적어 RECHECK_DAYS 동안 건너뛰고 다음 후보로 넘어간다.
    checked = load_checked()
    fresh = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()
    due = [row for row in candidates if (checked.get(row["id"]) or "") < fresh]
    rows = due[: args.limit]
    print(f"{len(candidates):,} candidates without a photo · {len(due):,} due · {len(rows):,} this run "
          f"({len(candidates) - len(due):,} checked in the last {RECHECK_DAYS} days)", flush=True)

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
    if args.apply:
        today = date.today().isoformat()
        for row in rows:
            checked[row["id"]] = today
        save_checked(checked)
        print(f"recorded {len(rows):,} checked ids in {STATE.name}")
    if not args.apply and found:
        print("dry run: nothing written (pass --apply)")
    conn.close()


if __name__ == "__main__":
    main()
