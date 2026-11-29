#!/usr/bin/env python3
"""Checkpointed, paged Wikidata collector for Let's People.

Each run walks forward through a set of domain queries (Korean people by field,
global notables) with a saved OFFSET per domain, so every run reaches people the
previous run did not. New QIDs and thin existing ``wd-Q…`` rows are enriched in
two stages (SPARQL for IDs, ``wbgetentities`` for claims) and upserted with the
same record shape as ``global_people_wikidata_collector.py``.

Budgets keep within Wikidata etiquette (RULE #76): one SPARQL request at a time
with a pause between pages, entity batches of 50, and a per-run QID cap.
All reported numbers are measured from the database (RULE #75).
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlencode

import global_people_wikidata_collector as wd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = DATA / "people_master.db"
STATE_PATH = DATA / "collector_state.json"
KST = timezone(timedelta(hours=9))

KOREA = "wdt:P27 wd:Q884"
DOMAINS = [
    # (key, category, where-clause). ?sitelinks must be bound for ordering.
    ("kr_politicians", "politics_policy", f"?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 wd:Q82955 ; wikibase:sitelinks ?sitelinks ."),
    ("kr_legal", "legal", f"VALUES ?occ {{ wd:Q40348 wd:Q16533 wd:Q1194204 wd:Q600751 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_business", "corporate", f"VALUES ?occ {{ wd:Q43845 wd:Q131524 wd:Q484876 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_actors", "culture", f"VALUES ?occ {{ wd:Q33999 wd:Q10800557 wd:Q2405480 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_music", "culture", f"VALUES ?occ {{ wd:Q177220 wd:Q639669 wd:Q36834 wd:Q488205 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_film_tv", "culture", f"VALUES ?occ {{ wd:Q2526255 wd:Q28389 wd:Q3282637 wd:Q947873 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_writers", "culture", f"VALUES ?occ {{ wd:Q36180 wd:Q6625963 wd:Q49757 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_sports", "sports", f"?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106/wdt:P279* wd:Q2066131 ; wikibase:sitelinks ?sitelinks . FILTER(?sitelinks >= 3)"),
    ("kr_science", "science", f"VALUES ?occ {{ wd:Q901 wd:Q1650915 wd:Q1622272 wd:Q170790 wd:Q169470 wd:Q593644 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_medical", "medical", f"VALUES ?occ {{ wd:Q39631 wd:Q186360 wd:Q27349 wd:Q105186 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_media", "public", f"VALUES ?occ {{ wd:Q1930187 wd:Q947873 wd:Q13590141 }} ?person wdt:P31 wd:Q5 ; {KOREA} ; wdt:P106 ?occ ; wikibase:sitelinks ?sitelinks ."),
    ("kr_any", "public", f"?person wdt:P31 wd:Q5 ; {KOREA} ; wikibase:sitelinks ?sitelinks . FILTER(?sitelinks >= 4)"),
    ("global_notables", "public", "?person wdt:P31 wd:Q5 ; wikibase:sitelinks ?sitelinks . FILTER(?sitelinks >= 60)"),
]
CATEGORY_MAP = {"politics_policy": "politics", "legal": "legal", "corporate": "business", "culture": "culture",
                "sports": "sports", "science": "science", "medical": "medical", "public": "public"}


def load_state() -> dict:
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def sparql_page(where: str, limit: int, offset: int) -> list[tuple[str, int]]:
    """One ordered page of (QID, sitelinks) for a domain clause."""
    query = (f"SELECT ?person ?sitelinks WHERE {{ {where} }} "
             f"ORDER BY DESC(?sitelinks) ?person LIMIT {limit} OFFSET {offset}")
    payload = wd._get_json(
        wd.SPARQL_ENDPOINT, data=urlencode({"query": query, "format": "json"}).encode("utf-8"),
        headers={"Accept": "application/sparql-results+json", "Content-Type": "application/x-www-form-urlencoded"},
        timeout=60)
    out = []
    for row in (payload.get("results") or {}).get("bindings") or []:
        qid = (row.get("person") or {}).get("value", "").rsplit("/", 1)[-1]
        if qid.startswith("Q") and qid[1:].isdigit():
            out.append((qid, int((row.get("sitelinks") or {}).get("value") or 0)))
    return out


def discover(state: dict, conn: sqlite3.Connection, budget: int, page: int, pause: float, fresh_days: int) -> tuple[dict, dict]:
    """Return {qid: (sitelinks, category)} of QIDs worth enriching, advancing per-domain cursors."""
    cutoff = (datetime.now(KST) - timedelta(days=fresh_days)).isoformat()
    fresh = {row[0][3:] for row in conn.execute(
        "SELECT id FROM people WHERE id LIKE 'wd-Q%' AND source = 'wikidata_sparql' AND updated_at >= ?", (cutoff,))}
    picked: dict[str, tuple[int, str]] = {}
    report: dict[str, dict] = {}
    domains = sorted(DOMAINS, key=lambda d: state.get(d[0], {}).get("last_run", ""))  # least recently visited first
    per_domain = max(page, budget // max(len(domains), 1))
    for key, category, where in domains:
        if len(picked) >= budget:
            break
        cursor = state.setdefault(key, {"offset": 0})
        seen = new = 0
        try:
            while new < per_domain and len(picked) < budget:
                pairs = sparql_page(where, page, cursor["offset"])
                time.sleep(pause)
                seen += len(pairs)
                for qid, sitelinks in pairs:
                    if len(picked) >= budget:
                        break
                    if qid not in fresh and qid not in picked:
                        picked[qid] = (sitelinks, category)
                        new += 1
                if len(pairs) < page:
                    cursor["offset"] = 0  # reached the end: next cycle starts over and refreshes
                    cursor["completed_cycles"] = cursor.get("completed_cycles", 0) + 1
                    break
                cursor["offset"] += page
            status = "ok"
        except Exception as exc:  # keep other domains going; the cursor stays where it failed
            status = f"error: {str(exc)[:120]}"
        cursor["last_run"] = datetime.now(KST).isoformat()
        report[key] = {"seen": seen, "queued": new, "offset": cursor["offset"], "status": status}
        print(f"  - {key}: seen {seen}, queued {new}, next offset {cursor['offset']} ({status})", flush=True)
    return picked, report


def thin_rows(conn: sqlite3.Connection, limit: int, exclude: set[str]) -> dict:
    """Existing wd-Q rows from lightweight importers that never got full claims."""
    rows = conn.execute(
        "SELECT id, category FROM people WHERE id LIKE 'wd-Q%' AND source != 'wikidata_sparql' "
        "AND source != 'wikidata_editorial' AND (educations_json IS NULL OR educations_json IN ('', '[]')) "
        "ORDER BY sitelinks DESC LIMIT ?", (limit,)).fetchall()
    return {pid[3:]: (0, category) for pid, category in rows if pid[3:] not in exclude}


def enrich(conn: sqlite3.Connection, qid_meta: dict, now_iso: str) -> int:
    if not qid_meta:
        return 0
    entities = wd._fetch_entities(list(qid_meta), props="labels|descriptions|claims|sitelinks")
    refs: set[str] = set()
    for ent in entities.values():
        claims = ent.get("claims") or {}
        for prop in ("P106", "P69", "P19", "P27", "P108", "P166", "P26", "P22", "P25"):
            refs.update(wd._claim_qids(claims, prop, limit=6))
    labels = wd._fetch_entities(sorted(refs), props="labels") if refs else {}

    def names(claims: dict, prop: str, limit: int) -> list[str]:
        out = [wd._label(labels.get(q) or {}) for q in wd._claim_qids(claims, prop, limit=limit)]
        return list(dict.fromkeys(x for x in out if x))

    written = 0
    for qid, ent in entities.items():
        name = wd._label(ent)
        if not name or "missing" in ent:
            continue
        claims = ent.get("claims") or {}
        sitelinks = ent.get("sitelinks") or {}
        default = CATEGORY_MAP.get(qid_meta.get(qid, (0, "public"))[1], "public")
        occs = names(claims, "P106", 6)
        cat, cat_kr = wd._classify_category(occs, default)
        if cat == default:
            cat_kr = {"politics": "정치·행정", "legal": "법조·사법", "business": "기업·경제", "culture": "문화·예술",
                      "sports": "스포츠", "science": "과학·연구", "medical": "의료·보건"}.get(cat, "사회·공공")
        family = {k: v for k, v in (("father", names(claims, "P22", 2)), ("mother", names(claims, "P25", 2)),
                                    ("spouse", names(claims, "P26", 4))) if v}
        ko, en = (sitelinks.get("kowiki") or {}).get("title"), (sitelinks.get("enwiki") or {}).get("title")
        quote_title = (sitelinks.get("enwikiquote") or {}).get("title")
        wiki = (f"https://ko.wikipedia.org/wiki/{quote(ko.replace(' ', '_'))}" if ko else
                f"https://en.wikipedia.org/wiki/{quote(en.replace(' ', '_'))}" if en else "")
        orgs = names(claims, "P108", 4)
        wd._upsert_person(conn, {
            "id": f"wd-{qid}", "name": name, "source": "wikidata_sparql", "category": cat, "category_kr": cat_kr,
            "description": wd._desc(ent), "photo_url": wd._claim_image(claims),
            "birth_date": wd._claim_time(claims, "P569"), "death_date": wd._claim_time(claims, "P570"),
            "country": ", ".join(names(claims, "P27", 3)), "primary_org": ", ".join(orgs[:2]),
            "primary_role": ", ".join(occs[:2]) or cat_kr, "sitelinks": max(len(sitelinks), qid_meta.get(qid, (0,))[0]),
            "wikipedia_url": wiki,
            "wikiquote_url": f"https://en.wikiquote.org/wiki/{quote(quote_title.replace(' ', '_'))}" if quote_title else "",
            "educations": names(claims, "P69", 6), "birth_places": names(claims, "P19", 4), "family": family,
            "awards": names(claims, "P166", 6), "occupations": occs, "updated_at": now_iso,
        })
        written += 1
    conn.commit()
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=int, default=int(os.environ.get("PEOPLE_QID_BUDGET", "4000")),
                        help="new QIDs to enrich per run")
    parser.add_argument("--thin", type=int, default=int(os.environ.get("PEOPLE_THIN_BUDGET", "1500")),
                        help="existing thin wd-Q rows to re-enrich per run")
    parser.add_argument("--page", type=int, default=500)
    parser.add_argument("--pause", type=float, default=1.5, help="seconds between SPARQL pages")
    parser.add_argument("--fresh-days", type=int, default=30, help="skip QIDs enriched within this many days")
    args = parser.parse_args()

    now_iso = datetime.now(KST).isoformat()
    conn = sqlite3.connect(DB_PATH)
    wd._init_db(conn)
    before = conn.execute("SELECT count(*) FROM people").fetchone()[0]
    rich_before = conn.execute("SELECT count(*) FROM people WHERE source = 'wikidata_sparql'").fetchone()[0]

    state = load_state()
    picked, report = discover(state, conn, args.budget, args.page, args.pause, args.fresh_days)
    thin = thin_rows(conn, args.thin, set(picked))
    queue = {**thin, **picked}
    print(f"Enriching {len(picked)} discovered + {len(thin)} thin profiles", flush=True)
    written = enrich(conn, queue, now_iso)

    after = conn.execute("SELECT count(*) FROM people").fetchone()[0]
    rich_after = conn.execute("SELECT count(*) FROM people WHERE source = 'wikidata_sparql'").fetchone()[0]
    clusters = wd.build_clusters_and_exports(conn, now_iso)
    conn.close()

    run = {"at": now_iso, "discovered": len(picked), "thin_requeued": len(thin), "written": written,
           "records_before": before, "records_after": after, "added": after - before,
           "rich_before": rich_before, "rich_after": rich_after, "domains": report}
    state["_last_run"] = run
    state["_history"] = (state.get("_history") or [])[-59:] + [{k: run[k] for k in ("at", "added", "written", "records_after")}]
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Done: wrote {written} profiles, +{after - before} new records (total {after:,}), "
          f"rich profiles {rich_before:,} → {rich_after:,}, alumni clusters {clusters.get('alumni_clusters_total')}")
    if report and all(r["status"] != "ok" for r in report.values()) and not written:
        raise SystemExit("No Wikidata domain completed")


if __name__ == "__main__":
    main()
