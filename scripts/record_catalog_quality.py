#!/usr/bin/env python3
"""Persist measured daily counts from a validated public build."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from collect_statement_evidence import DATA

root = Path(sys.argv[1])
meta = json.loads((root / "data/site.json").read_text(encoding="utf-8"))
depth = [len(json.loads(path.read_text(encoding="utf-8"))["records"])
         for path in (root / "data/history").glob("*.json")]
counts = {"profiles": meta["counts"]["profiles"], "works": meta["counts"]["works"],
          "timeline_people": len(depth), "timeline_records": sum(depth),
          "median_records": median(depth) if depth else 0,
          "people_with_ten_records": sum(count >= 10 for count in depth),
          "cross_checked": meta["history"].get("cross_checked", 0),
          **meta["catalog_collection"]}
out = DATA / "observability" / "catalog-quality.json"
history = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
now = datetime.now(timezone(timedelta(hours=9)))
today = now.date().isoformat()
previous = max((day for day in history if day < today), default="")
entry = {"measured_at": now.isoformat(), "input_commit": meta["commit"], "counts": counts, "previous_date": previous or None}
if previous:
    entry["change"] = {key: value - history[previous]["counts"][key] for key, value in counts.items()
                       if key in history[previous]["counts"]}
history[today] = entry
temp = out.with_suffix(".tmp")
temp.write_text(json.dumps(dict(sorted(history.items())[-90:]), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
temp.replace(out)
print(json.dumps(entry, ensure_ascii=False))
