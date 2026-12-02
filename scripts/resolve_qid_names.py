"""Resolve names that were stored as bare Wikidata IDs (wd:Q…) into Korean labels.

Why: several legacy collectors (newsboard_people_bio, elite_network) wrote the
entity ID into the `name` field. `data/qid_labels.json` is the reproducible
output of this script (run by hand, committed); `build_public_site.py` applies it
and withholds any record whose ID still has no label.

The unit of work is the QID, not the ID that carries it. A QID whose ``wd-Q…``
row already has a name used to be dropped from the queue, which left every
legacy ``p-…`` copy of that person unnamed forever; the queue now keeps such a
QID only when a bare-ID row still needs it, and a twin's own name counts as the
label.

Network failures never fail the ingest run: a run that cannot reach Wikidata
keeps what it resolved, prints a warning and exits 0, so the day's collected
data is still committed.

Usage: python3 scripts/resolve_qid_names.py [--limit N]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "qid_labels.json"
API = "https://www.wikidata.org/w/api.php"
UA = "LetsPeopleBot/1.0 (https://github.com/pyw31337/people; data quality)"
BATCH = 50
WORKERS = 2
QID = re.compile(r"^(?:wd:)?(Q\d+)$")
UNREACHABLE = "wiki_unreachable"


def load_profiles():
    for path in sorted((DATA / "profiles").glob("*.json")):
        yield from json.loads(path.read_text(encoding="utf-8"))["profiles"].items()


def entities(ids):
    query = urllib.parse.urlencode({
        "action": "wbgetentities", "ids": "|".join(ids), "props": "labels|sitelinks",
        "languages": "ko|en", "sitefilter": "kowiki", "format": "json",
    })
    request = urllib.request.Request(API + "?" + query, headers={"User-Agent": UA})
    last = None
    for attempt in range(7):
        try:
            time.sleep(0.4)
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response).get("entities", {})
        except urllib.error.HTTPError as error:
            last = error
            if attempt == 6:
                break
            wait = 20 if error.code == 429 else 3
            time.sleep(wait * (attempt + 1) / 2)
            print("retry", error.code, file=sys.stderr)
        except Exception as error:  # noqa: BLE001 - retried with backoff
            last = error
            if attempt == 6:
                break
            time.sleep(3 * (attempt + 1))
            print("retry", error, file=sys.stderr)
    print(f"warning: Wikidata unreachable for {len(ids)} IDs ({last}); keeping the cache", file=sys.stderr)
    raise RuntimeError(UNREACHABLE)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    labels = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    profiles = dict(load_profiles())
    bare = {QID.match((row.get("name") or "").strip()).group(1)
            for row in profiles.values() if QID.match((row.get("name") or "").strip())}
    # A wd-Q row that already carries a name is the label for its QID, so a bare
    # copy of the same person is resolved from the twin instead of being skipped.
    twins = {pid[3:]: row.get("name", "") for pid, row in profiles.items()
             if pid.startswith("wd-Q") and not QID.match((row.get("name") or "").strip())}
    from_twins = {qid: twins[qid] for qid in bare if qid not in labels and twins.get(qid)}
    for qid, name in from_twins.items():
        labels[qid] = {"name": name, "en": "", "sitelinks": 0}
    todo = bare - set(labels)
    if from_twins:
        print(f"{len(from_twins):,} labels taken from the named wd-Q twin", flush=True)
    if args.limit:
        todo = set(sorted(todo)[: args.limit])
    print(f"{len(todo):,} IDs to resolve ({len(labels):,} already cached)")

    failures = unresolved = 0
    if todo:
        lock = threading.Lock()
        batches = [sorted(todo)[i:i + BATCH] for i in range(0, len(todo), BATCH)]
        progress = {"done": 0}

        def work(batch):
            nonlocal failures, unresolved
            try:
                entities_ = entities(batch)
            except RuntimeError:
                with lock:
                    failures += 1
                    unresolved += len(batch)
                return
            with lock:
                for qid in batch:
                    entity = entities_.get(qid) or {}
                    ko = (entity.get("labels", {}).get("ko") or {}).get("value")
                    en = (entity.get("labels", {}).get("en") or {}).get("value")
                    if ko or en:
                        labels[qid] = {"name": ko or en, "en": en or "", "sitelinks": len(entity.get("sitelinks", {}))}
                progress["done"] += len(batch)
                if progress["done"] % 1000 < BATCH:
                    OUT.write_text(json.dumps(labels, ensure_ascii=False, sort_keys=True), encoding="utf-8")
                    print(f"  cached {len(labels):,}", flush=True)

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(work, batches))
        OUT.write_text(json.dumps(labels, ensure_ascii=False, sort_keys=True), encoding="utf-8")

    print(f"wrote {len(labels):,} labels to {OUT.relative_to(ROOT)}")
    if failures:
        print(f"::warning::{failures} Wikidata batches failed; {unresolved:,} IDs stay queued for the next run",
              file=sys.stderr)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
