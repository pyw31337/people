#!/usr/bin/env python3
"""Collect a public Korean-politicians feed and publish run-level evidence."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
now = datetime.now(timezone.utc)
params = urlencode({"action": "query", "format": "json", "generator": "categorymembers", "gcmtitle": "Category:South Korean politicians", "gcmlimit": "50", "prop": "pageprops|info"})
source_url = f"https://en.wikipedia.org/w/api.php?{params}"
request = Request(source_url, headers={"Accept": "application/json", "User-Agent": "LetsPeople observability"})
with urlopen(request, timeout=30) as response:
    source = json.loads(response.read().decode("utf-8"))
pages = (source.get("query") or {}).get("pages") or {}
records = [{"pageid": page.get("pageid"), "title": page.get("title"), "touched": page.get("touched")} for page in pages.values() if page.get("pageid") and page.get("title")]
if not records or len({record["pageid"] for record in records}) != len(records):
    raise RuntimeError("Wikipedia response has no unique person pages")
raw = {"source": "Wikipedia category feed", "source_url": source_url, "observed_at": now.isoformat(), "category": "South Korean politicians", "records": records}
raw_bytes = json.dumps(raw, ensure_ascii=False, sort_keys=True).encode("utf-8")
raw_path = ROOT / "data" / "raw" / "wikipedia_south_korean_politicians.json"
raw_path.parent.mkdir(parents=True, exist_ok=True)
raw_path.write_bytes(raw_bytes + b"\n")
out = ROOT / "data" / "observability" / "latest.json"
med_path = ROOT / "data" / "medical_professionals_db.json"
cluster_path = ROOT / "data" / "people_clusters.json"
med_count = 0
if med_path.exists():
    try:
        med_count = int(json.loads(med_path.read_text(encoding="utf-8")).get("total_medical_indexed") or 0)
    except (OSError, json.JSONDecodeError, ValueError):
        med_count = 0
cluster_data = {}
if cluster_path.exists():
    try:
        cluster_data = json.loads(cluster_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        cluster_data = {}
with sqlite3.connect(f"file:{ROOT / 'data' / 'people_master.db'}?mode=ro", uri=True) as db:
    total_records = db.execute("SELECT COUNT(*) FROM people").fetchone()[0]
collection = json.loads((ROOT / "data" / "collection_health_pulse.json").read_text(encoding="utf-8"))
previous = {}
if out.exists():
    try:
        previous = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
prev_records = (previous.get("counts") or {}).get("records")
increment = total_records - prev_records if isinstance(prev_records, int) else None
query_status = str(collection.get("status") or "UNMEASURED").upper()
collect_status = {"COLLECTED": "success", "PARTIAL": "degraded"}.get(query_status, "unknown")
payload = {
    "schema": "lets_observability_v1",
    "run_id": f"people-{now.strftime('%Y%m%dT%H%M%SZ')}",
    "observed_at": now.isoformat(),
    "service_id": "people",
    "source": "wikidata_wikipedia_elite_pipeline",
    "stages": {
        "collect": {
            "last_success_at": (collection.get("last_checked_kst") if collect_status == "success"
                                else (previous.get("stages", {}).get("collect") or {}).get("last_success_at")
                                or (previous.get("observed_at") if previous.get("stages", {}).get("collect", {}).get("status") == "success" else None)),
            "status": collect_status, "ok": len(records), "artifact": True,
            "query_status": query_status,
        },
        "analyze": {
            "status": "observed" if cluster_data else "not_started",
            "ok": int(cluster_data.get("alumni_clusters_total") or 0) + int(cluster_data.get("regional_clusters_total") or 0),
        },
        "quality": {"status": "success", "checked": "unique source page IDs", "checked_count": len(records)},
        "publish": {"status": "pending_pages_deployment"},
    },
    "counts": {
        "records": total_records,
        "politicians": len(records),
        "medical_professionals": med_count,
        "with_photo": int(cluster_data.get("with_photo_count") or 0),
        "alumni_clusters": int(cluster_data.get("alumni_clusters_total") or 0),
        "regional_clusters": int(cluster_data.get("regional_clusters_total") or 0),
        "records_before": prev_records,
        "increment": increment,
        "initial_queries_added": collection.get("daily_added_count"),
    },
    "artifacts": {"raw": hashlib.sha256(raw_bytes + b"\n").hexdigest()},
    "note": "Wikidata global notables, Wikipedia Korean medical/political figures, and elite network clusters.",
}
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Wikipedia people pages observed: {len(records)}")
