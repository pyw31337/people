#!/usr/bin/env python3
"""Collect publication information only when Wikidata and OpenAlex share an author ID."""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from collect_statement_evidence import DATA, get, snak_text, targets

OUT = DATA / "researcher_identifiers.json"
AUTHOR = re.compile(r"A[1-9][0-9]*")
ORCID = re.compile(r"[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X]")
RESEARCH = re.compile(r"scientist|physicist|chemist|biologist|professor|researcher|mathematician|economist|physician|학자|교수|연구자|의학자|노벨", re.I)


def ids_from(entity, field, pattern):
    return {value for row in entity.get("claims", {}).get(field, []) if row.get("rank") != "deprecated"
            and pattern.fullmatch(value := snak_text(row["mainsnak"]))}


def request(path, params):
    if key := os.environ.get("OPENALEX_API_KEY"):
        params = {**params, "api_key": key}
    req = Request("https://api.openalex.org/" + path + "?" + urlencode(params),
                  headers={"User-Agent": "LetsPeopleResearch/2.0 (https://pyw31337.github.io/people/)"})
    time.sleep(0.3)
    with urlopen(req, timeout=20) as response:
        return json.load(response)


def research(entity):
    authors = ids_from(entity, "P10283", AUTHOR)
    orcids = ids_from(entity, "P496", ORCID)
    if len(authors) > 1 or len(orcids) > 1 or not (authors or orcids):
        return None
    author_id = next(iter(authors), "")
    orcid = next(iter(orcids), "")
    key = author_id or "https://orcid.org/" + orcid
    record = request("authors/" + key, {"select": "id,orcid,display_name,works_count"})
    returned = (record.get("id") or "").removeprefix("https://openalex.org/")
    orcid_url = "https://orcid.org/" + orcid if orcid else ""
    if not AUTHOR.fullmatch(returned) or (author_id and returned != author_id) or (orcid and record.get("orcid") != orcid_url):
        return None
    works = request("works", {"filter": f"author.id:{returned},has_doi:true",
                             "sort": "publication_date:desc", "per_page": 5,
                             "select": "doi,title,publication_date,authorships"})
    publications = []
    for work in works.get("results") or []:
        if not any((row.get("author") or {}).get("id") == record["id"] for row in work.get("authorships") or []):
            continue
        if (work.get("doi") or "").startswith("https://doi.org/10.") and work.get("title") and work.get("publication_date"):
            publications.append({"title": work["title"], "url": work["doi"], "date": work["publication_date"]})
    return {"openalex_id": record["id"], "orcid": orcid_url, "display_name": record["display_name"],
            "works_count": record.get("works_count"), "publications": publications,
            "verify_method": "wikidata_orcid" if orcid else "wikidata_openalex"}


def save(store, today):
    payload = {"schema": "letspeople.openalex_identifiers.v2", "generated_at": today, **store}
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temp.replace(OUT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--ids", help="Select comma-separated canonical people IDs")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    now = datetime.now(timezone(timedelta(hours=9)))
    today = now.date().isoformat()
    cutoff = (now - timedelta(days=60)).date().isoformat()
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    items = {entry["id"]: entry for entry in old.get("items", [])
             if (entry.get("openalex") or {}).get("verify_method") in {"wikidata_orcid", "wikidata_openalex"}} if old.get("schema", "").endswith(".v2") else {}
    checked = old.get("checked", {})
    people = targets()
    pool = [pid for pid, row in people.items() if
            (row.get("category") in {"science", "science_nobel", "academic", "medical", "medical_professionals"}
             or RESEARCH.search((row.get("description") or "") + " " + (row.get("primary_role") or "")))
            and checked.get(pid, "") < cutoff]
    pids = sorted(pool, key=lambda pid: (-int(pid in items), checked.get(pid, ""), -int(people[pid].get("sitelinks") or 0), pid))[:args.limit]
    if args.ids:
        pids = list(dict.fromkeys(args.ids.split(",")))
        if any(pid not in people for pid in pids):
            parser.error("An identifier is absent from the public catalogue")
    success = errors = 0
    for i in range(0, len(pids), 40):
        ids = pids[i:i + 40]
        entities = get({"action": "wbgetentities", "ids": "|".join(pid[3:] for pid in ids), "props": "claims"})["entities"]
        for pid in ids:
            entity = entities.get(pid[3:], {})
            if "claims" not in entity:
                continue
            try:
                record = research(entity)
            except (OSError, ValueError) as error:
                errors += 1
                print(f"OpenAlex {pid}: {getattr(error, 'code', type(error).__name__)}", flush=True)
                if isinstance(error, HTTPError) and error.code in {401, 403, 429}:
                    break
                continue
            if record:
                items[pid] = {"id": pid, "name_ko": people[pid]["name"], "openalex": record, "observed_at": today}
                success += 1
            else:
                items.pop(pid, None)
            checked[pid] = today
        save({"checked": checked, "items": sorted(items.values(), key=lambda item: item["id"])}, today)
        if errors:
            break
    print(f"연구자 후보 {len(pool):,}명 · 이번 식별자 일치 {success:,}명 · 누적 확인 {len(items):,}명 · 오류 {errors:,}건")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
