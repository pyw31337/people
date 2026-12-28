#!/usr/bin/env python3
"""Collapse legacy Wikidata-ID duplicates and keep `people_master.db` small.

Legacy collectors wrote the entity ID into `name` (``wd:Q…``) instead of a
label, so the same person exists twice: the legacy ``p-…``/``elite…`` row and
the canonical ``wd-Q…`` row collected from Wikidata. `build_public_site.py`
already merges them at build time, but the duplicate rows stay in the database
and in the 64 profile shards, which is what made the file grow past 50 MB.

This script removes the duplicate from the source of truth:

* the useful fields the legacy row still carries (description, org, role, dates,
  school/place lists, family) are merged into the canonical ``wd-Q…`` row the
  same way the build's duplicate merge does;
* the legacy ID is written to ``data/profile-redirects.json`` so an old
  ``person.html?id=p-…`` link still resolves through the alias map;
* rows whose name is a QID but that have no twin take the Korean label that
  `qid_labels.json` already holds, so no published record depends on a rename
  step any more;
* the file is VACUUM'd and the shards/catalog are re-exported so the commit
  carries the smaller data.

Usage:
    python3 scripts/compact_people_db.py                 # clean, vacuum when worthwhile, export
    python3 scripts/compact_people_db.py --dry-run       # report only
    python3 scripts/compact_people_db.py --vacuum always --no-export
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from textclip import clip; import data_validation as dv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = DATA / "people_master.db"
LABELS_PATH = DATA / "qid_labels.json"
REDIRECTS_PATH = DATA / "profile-redirects.json"
KST = timezone(timedelta(hours=9))

QID = re.compile(r"^(?:wd:)?(Q\d+)$")
DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
PLACE_NOISE = re.compile(r"(병원|의료원|요양원|Hospital|Medical\s*Center|Clinic|대학교|고등학교|중학교|초등학교|"
                         r"University|College|School|출생|태어|본관)", re.I)
NOISE_VALUES = {"", "None", "none", "미상", "없음", "null"}
WORD_FIELDS = ("educations_json", "birth_places_json", "awards_json", "occupations_json")


def clean(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def load_json(value, default):
    if isinstance(value, type(default)):
        return value
    try:
        out = json.loads(value or "")
        return out if isinstance(out, type(default)) else default
    except (TypeError, ValueError):
        return default


def valid_date(value) -> str:
    text = clean(value)
    return dv.valid_date(text)


def valid_place(value) -> str:
    text = clean(value)
    if not text or len(text) > 48 or DATE.match(text) or re.search(r"\d{4}[-.년]", text):
        return ""
    return "" if PLACE_NOISE.search(text) else text


def usable_description(value) -> str:
    """A legacy description we can publish: no date/serial artefact, no 'None' tails."""
    text = clean(clean(value).split(" | ", 1)[0]).strip(" ·|-")
    if len(text) < 4 or DATE.match(text) or "None" in text or text.startswith(("19", "20")):
        return ""
    return clip(text, 180)


def merge_lists(base, extra, field) -> list:
    out = [clean(item) for item in (base or []) if isinstance(item, str)]
    out = [item for item in out if item and item.lower() not in NOISE_VALUES]
    for item in extra or []:
        item = clean(item)
        if not item or item.lower() in NOISE_VALUES:
            continue
        if field == "birth_places_json":
            item = valid_place(item)
            if not item:
                continue
        if item not in out:
            out.append(item)
    limit = 8
    return out[:limit]


def merge_twin(base: dict, extra: dict) -> tuple[dict, bool]:
    """Fill gaps in the canonical wd-Q row from the legacy duplicate (build merge rules).

    Returns the row and whether anything actually changed, so an update that only
    re-serialises JSON is not written back.
    """
    merged = dict(base)
    changed = False

    def put(key, value):
        nonlocal changed
        if value is not None and merged.get(key) != value:
            merged[key] = value
            changed = True

    for key in ("photo_url", "country", "primary_org", "primary_role", "wikiquote_url"):
        if not clean(merged.get(key)) and clean(extra.get(key)):
            put(key, clean(extra[key]))
    if not clean(merged.get("description")):
        put("description", usable_description(extra.get("description")) or None)
    for key in ("birth_date", "death_date"):
        if not clean(merged.get(key)):
            put(key, valid_date(extra.get(key)) or None)
    wiki = clean(merged.get("wikipedia_url"))
    legacy_wiki = clean(extra.get("wikipedia_url"))
    if ("/wiki/wd:" in wiki or not wiki) and "/wiki/wd:" not in legacy_wiki and "wikipedia.org" in legacy_wiki:
        put("wikipedia_url", legacy_wiki)
    try:
        sitelinks = max(int(merged.get("sitelinks") or 0), int(extra.get("sitelinks") or 0))
        put("sitelinks", sitelinks)
    except (TypeError, ValueError):
        pass
    for field in ("educations_json", "birth_places_json", "awards_json"):
        base_list = load_json(merged.get(field), [])
        out = merge_lists(base_list, load_json(extra.get(field), []), field)
        if out != base_list:
            put(field, json.dumps(out, ensure_ascii=False))
    base_occ = load_json(merged.get("occupations_json"), [])
    if not base_occ:
        # Free-text occupations from a legacy row can belong to a namesake; take them
        # only when the canonical row has none, as the build's duplicate merge does.
        out = merge_lists([], load_json(extra.get("occupations_json"), []), "occupations_json")[:6]
        if out:
            put("occupations_json", json.dumps(out, ensure_ascii=False))
    family = load_json(merged.get("family_json"), {})
    new_family = {key: list(names) for key, names in family.items()}
    for relation, names in load_json(extra.get("family_json"), {}).items():
        if isinstance(names, list):
            new_family[relation] = merge_lists(new_family.get(relation, []), names, "family")
    if new_family != family:
        put("family_json", json.dumps(new_family, ensure_ascii=False))
    return merged, changed


def update_row(conn: sqlite3.Connection, row: dict) -> None:
    columns = [column for column in row if column != "id"]
    values = [json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
              for value in (row[column] for column in columns)]
    conn.execute(
        f"UPDATE people SET {', '.join(f'{column} = ?' for column in columns)} WHERE id = ?",
        values + [row["id"]],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="report what would change without writing")
    parser.add_argument("--vacuum", choices=("auto", "always", "never"), default="auto",
                        help="auto (default) vacuums only when deleted pages exceed --min-gain-mb")
    parser.add_argument("--min-gain-mb", type=float, default=5.0,
                        help="free-page threshold that makes an automatic VACUUM worthwhile")
    parser.add_argument("--no-export", dest="export", action="store_false",
                        help="skip rebuilding the shards/clusters after the clean-up")
    args = parser.parse_args()

    before = DB_PATH.stat().st_size
    labels = json.loads(LABELS_PATH.read_text(encoding="utf-8")) if LABELS_PATH.exists() else {}
    redirects = json.loads(REDIRECTS_PATH.read_text(encoding="utf-8")) if REDIRECTS_PATH.exists() else {}

    conn = sqlite3.connect(f"file:{DB_PATH}?mode={'ro' if args.dry_run else 'rw'}", uri=True)
    conn.row_factory = sqlite3.Row
    # The table is ~45 MB of random-page updates; the default 2 MB cache turns every
    # statement into disk traffic on a slow volume.
    if not args.dry_run:
        conn.execute("PRAGMA cache_size=-131072")
    rows = {row["id"]: dict(row) for row in conn.execute("SELECT * FROM people")}
    total_before = len(rows); _policy = json.loads((ROOT / "policy/tiers.json").read_text(encoding="utf-8")); _editorial = json.loads((DATA / "editorial_people.json").read_text(encoding="utf-8")); _protected = {pid for pid, row in rows.items() if row.get("source") in _policy["private_sources"] or row.get("category") in _policy["private_categories"] or pid.startswith(tuple(_policy["private_id_prefixes"]))}; redirects.update(dv.cleanup_db_rows(conn, rows, merge_twin, update_row, args.dry_run, keep=set(_editorial), protected=_protected))

    page = conn.execute("PRAGMA page_size").fetchone()[0]
    free_before = conn.execute("PRAGMA freelist_count").fetchone()[0] * page
    duplicates: dict[str, str] = {}
    updates: dict[str, int] = {}
    renamed = 0
    label_additions = {}
    for person_id, row in rows.items():
        qid = QID.match(clean(row.get("name")))
        if not qid:
            continue
        qid = qid.group(1)
        twin_id = f"wd-{qid}"
        twin = rows.get(twin_id)
        if twin is not None and twin_id != person_id:
            duplicates[person_id] = twin_id
            merged, changed = merge_twin(twin, row)
            if changed:
                updates["rows"] = updates.get("rows", 0) + 1
            if not args.dry_run:
                if changed:
                    update_row(conn, merged)
                conn.execute("DELETE FROM people WHERE id = ?", (person_id,))
            rows[twin_id] = merged
            redirects[person_id] = twin_id
            if qid not in labels and clean(twin.get("name")):
                label_additions[qid] = {"name": clean(twin["name"]), "en": "",
                                        "sitelinks": int(twin.get("sitelinks") or 0)}
            if len(duplicates) % 2000 == 0:
                print(f"  merged {len(duplicates):,}…", flush=True)
            continue
        label = (labels.get(qid) or {}).get("name")
        if label and clean(label) != clean(row.get("name")):
            renamed += 1
            if not args.dry_run:
                conn.execute("UPDATE people SET name = ? WHERE id = ?", (clean(label), person_id))
    conn.commit()
    print("  commit done", flush=True)

    removed = len(duplicates)
    print(f"legacy QID duplicates merged: {removed:,} "
          f"({sum(1 for pid in duplicates if pid.startswith('p-')):,} p-rows, "
          f"{sum(1 for pid in duplicates if not pid.startswith('p-')):,} other rows)")
    print(f"QID rows renamed from qid_labels.json: {renamed:,}; labels filled from twins: {len(label_additions):,}")
    print(f"canonical rows that gained a field: {updates.get('rows', 0):,}")
    if args.dry_run:
        conn.close()
        print(f"dry run: {total_before:,} rows stay, file {before / 1048576:.2f} MB")
        return

    free_after = conn.execute("PRAGMA freelist_count").fetchone()[0] * page
    should_vacuum = (args.vacuum == "always"
                     or (args.vacuum == "auto" and (removed or renamed) and free_after >= 0)
                     or (args.vacuum == "auto" and free_after >= args.min_gain_mb * 1048576))
    if should_vacuum:
        conn.execute("PRAGMA optimize")
        conn.execute("VACUUM")
        conn.commit()
        print(f"vacuumed ({free_after / 1048576:.1f} MB of free pages reclaimed)")
    else:
        print(f"vacuum skipped ({free_after / 1048576:.1f} MB free pages, threshold {args.min_gain_mb:.1f} MB)")
    after = DB_PATH.stat().st_size
    total_after = conn.execute("SELECT count(*) FROM people").fetchone()[0]
    conn.close()
    print(f"rows {total_before:,} → {total_after:,}; filesize {before / 1048576:.2f} MB → {after / 1048576:.2f} MB "
          f"({(before - after) / 1048576:+.2f} MB)")

    if redirects:
        REDIRECTS_PATH.write_text(json.dumps(dict(sorted(redirects.items())), ensure_ascii=False) + "\n",
                                  encoding="utf-8")
        print(f"wrote {len(redirects):,} redirects to {REDIRECTS_PATH.relative_to(ROOT)}")
    if label_additions:
        labels.update(label_additions)
        LABELS_PATH.write_text(json.dumps(labels, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        print(f"qid_labels.json now holds {len(labels):,} labels")

    if args.export:
        sys.path.insert(0, str(ROOT / "scripts"))
        import global_people_wikidata_collector as wd
        conn = sqlite3.connect(DB_PATH)
        clusters = wd.build_clusters_and_exports(conn, datetime.now(KST).isoformat())
        conn.close()
        print(f"re-exported 64 profile shards, clusters and catalog (total {clusters.get('total_people'):,})")


if __name__ == "__main__":
    main()
