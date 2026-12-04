#!/usr/bin/env python3
"""Resolve public work references through exact KOBIS IDs in Wikidata."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import re
import time

from collect_official_people import json_get
from collect_statement_evidence import DATA, get, snak_text

OUT = DATA / "evidence" / "catalog_external_ids.json"


def claims(entity, key, pattern):
    return {value for row in entity.get("claims", {}).get(key, [])
            if row.get("rank") != "deprecated"
            and re.fullmatch(pattern, value := snak_text(row.get("mainsnak", {})))}


def resolve(codes, entities):
    matches = defaultdict(list)
    for qid, row in entities.items():
        if not re.fullmatch(r"Q[1-9][0-9]*", qid) or row.get("id", qid) != qid:
            continue
        for code in codes & claims(row, "P8921", r"[0-9]{8}"):
            matches[code].append((qid, claims(row, "P345", r"tt[0-9]+")))
    return {code: {"wikidata": pair[0][0], **({"imdb": next(iter(pair[0][1]))} if len(pair[0][1]) == 1 else {})}
            for code, pair in matches.items() if len(pair) == 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()
    if not 1 <= args.limit <= 200:
        parser.error("--limit must be between 1 and 200")
    snapshot = json.loads((DATA / "evidence" / "people_catalog.json").read_text(encoding="utf-8"))
    state = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"checked": {}, "works": {}}
    now = datetime.now(timezone(timedelta(hours=9)))
    cutoff = (now - timedelta(days=90)).date().isoformat()
    priority = sorted(snapshot["films"], key=lambda code: (state["checked"].get(code, ""), code))
    pending = [code for code in priority if re.fullmatch(r"[0-9]{8}", code)
               and state["checked"].get(code, "") < cutoff][:args.limit]
    for start in range(0, len(pending), 30):
        codes = set(pending[start:start + 30])
        query = "haswbstatement:" + "|".join("P8921=" + code for code in sorted(codes))
        found = json_get("https://www.wikidata.org/w/api.php", {
            "action": "query", "list": "search", "srsearch": query, "srnamespace": 0,
            "srprop": "", "srlimit": 50, "format": "json", "maxlag": 5})
        if found.get("error") or found.get("continue"):
            raise SystemExit("Wikidata returned an incomplete result for KOBIS IDs")
        ids = [row["title"] for row in found["query"]["search"]]
        time.sleep(1)
        entities = get({"action": "wbgetentities", "ids": "|".join(ids), "props": "claims"})["entities"] if ids else {}
        verified = resolve(codes, entities)
        for code in codes:
            state["checked"][code] = now.date().isoformat()
            if code in verified:
                state["works"][code] = verified[code]
            else:
                state["works"].pop(code, None)
        temp = OUT.with_suffix(".tmp")
        temp.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        temp.replace(OUT)
        time.sleep(1)
    print(f"Works queried: {len(pending)}; verified external IDs: {len(state['works'])}")


if __name__ == "__main__":
    main()
