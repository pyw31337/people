#!/usr/bin/env python3
"""Upload private-tier facts to the Let's People private API (never to git).

Sources (local copies only — not in the public repo since 2026-11-30; keep them in the external
vault and run this on the Mac mini; nothing here is printed except counts):
- data/elite_network.json      assembly_families → asset (per family member), curated_families → family,
                               crime_underworld → crime
- data/nec_criminal_records.json  선관위 후보자 전과기록(국회의원) → crime, key id:<국회 의원코드>
- data/crime_disclosures.json     scripts/collect_crime.py 의 신상공개 피의자·피고인(연도별), 확정 미확인 사건, 성범죄 유죄
                               → crime, key id:crime-disclosures-<연도> · id:crime-disclosures-index · id:crime-unverified ·
                               id:crime-sensitive (사건 기록 화면 crime.html 의 로그인 전용 칸)

Auth: GitHub Actions OIDC (audience ``lets-people-private``, main branch only) or the
``PEOPLE_INGEST_KEY`` environment variable for runs on the Mac mini.

Usage:
  python3 scripts/sync_private_store.py --dry-run          # count what would be uploaded
  PEOPLE_PRIVATE_API=https://… python3 scripts/sync_private_store.py
  python3 scripts/sync_private_store.py --status            # facts stored per kind on the API
"""
from __future__ import annotations

import argparse
import json
import time
import os
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
AUDIENCE = "lets-people-private"
CHUNK = 40  # keeps each request within the Workers free-plan CPU budget


def load(name: str):
    path = DATA / name
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def records() -> list[dict]:
    out: list[dict] = []
    elite = load("elite_network.json") or {}

    for name, info in (elite.get("assembly_families") or {}).items():
        if not isinstance(info, dict):
            continue
        items = []
        for rel, fam in (info.get("families") or {}).items():
            if not isinstance(fam, dict):
                continue
            items.append({
                "rel": fam.get("rel") or rel,
                "assets": [str(x) for x in (fam.get("assets_summary") or [])][:40],
                "refused": bool(fam.get("refused")),
                "refuse_reason": fam.get("refuse_reason") or "",
                "year": str(fam.get("gongbo_year") or ""),
            })
        if items:
            out.append({"key": "name:" + name.strip(), "kind": "asset",
                        "src": "공직자 재산공개 관보 · 국회의원 " + str(info.get("id") or ""), "items": items})

    for name, members in (elite.get("curated_families") or {}).items():
        if isinstance(members, list) and members:
            items = [{k: m.get(k) for k in ("name", "sub", "role", "birth", "summary", "id") if m.get(k)}
                     for m in members if isinstance(m, dict)]
            out.append({"key": "name:" + name.strip(), "kind": "family", "src": "큐레이션 가족 원장", "items": items})

    for row in elite.get("crime_underworld") or []:
        if isinstance(row, dict) and row.get("name"):
            item = {k: row.get(k) for k in ("category", "faction", "role", "summary", "birth", "death") if row.get(k)}
            out.append({"key": "name:" + str(row["name"]).strip(), "kind": "crime", "src": "사건·조직 원장 (검증 필요)", "items": [item]})

    # 선관위 후보자 전과기록(국회의원 선거 후보자 정보공개 자료). 공직선거법 제49조제12항·정보공개법 제9조에 따라 선관위는
    # 선거일 뒤에는 이 자료를 공개하지 않는다 — 선거 기간에 공개 자료에서 옮겨 둔 로컬 원장(볼트)만 쓴다. git에는 두지 않는다.
    # 형식: {"records":[{"assembly_id":"29V4537Y","name":"홍길동","birth":"1965","election":"제22대 국회의원선거",
    #                    "items":[{"crime":"죄명","sentence":"형량","date":"선고일"}], "count":2, "url":"원문 주소"}]}
    nec = load("nec_criminal_records.json") or {}
    for row in nec.get("records") or []:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        items = [{k: str(it.get(k)) for k in ("crime", "sentence", "date") if it.get(k)}
                 for it in (row.get("items") or []) if isinstance(it, dict)]
        if not items and row.get("count"):
            items = [{"crime": f"전과 {int(row['count'])}건(세부 내역 미기재)"}]
        if not items:
            continue
        for it in items:
            it.update({"birth": str(row.get("birth") or "")[:4], "url": row.get("url") or "", "category": "전과(선관위)"})
        src = "중앙선관위 후보자 정보공개 · " + str(row.get("election") or "")
        key = "id:" + row["assembly_id"] if row.get("assembly_id") else "name:" + str(row["name"]).strip()
        out.append({"key": key, "kind": "crime", "src": src.strip(" ·"), "items": items})

    # 신상공개 피의자·피고인(로그인 전용). 연도별 키로 나눠 일일 실행이 올해·작년만 바꿔도 다른 해는 그대로 둔다.
    crime = load("crime_disclosures.json") or {}
    # 색인에는 2010년부터 올해까지 모든 해를 싣는다. 이번 실행이 모으지 않은 해는 count가 null(화면이 키를 직접 읽는다) —
    # 일일 실행(올해·작년만)이 색인을 덮어써도 다른 해가 화면에서 사라지지 않게.
    collected = {str(y): rows for y, rows in (crime.get("years") or {}).items()}
    index = [{"year": str(y), "count": None} for y in range(2010, time.localtime().tm_year + 1) if str(y) not in collected]
    for year, rows in sorted(collected.items()):
        rows = [r for r in rows if isinstance(r, dict) and r.get("name")]
        index.append({"year": str(year), "count": len(rows)})
        out.append({"key": f"id:crime-disclosures-{year}", "kind": "crime", "src": "신상공개 보도 목록 · 로그인 전용",
                    "items": rows[:200]})
    if collected:
        out.append({"key": "id:crime-disclosures-index", "kind": "crime", "src": "신상공개 연도별 색인",
                    "items": [{"years": index, "updated": crime.get("updated", "")}]})
    for name, label in (("unverified", "위키백과 등재 · 확정 미확인"), ("sensitive", "위키데이터 성범죄 유죄")):
        rows = [r for r in (crime.get(name) or []) if isinstance(r, dict) and r.get("name")]
        if rows:
            out.append({"key": f"id:crime-{name}", "kind": "crime", "src": label, "items": rows[:200]})

    # 커버리지 1차 수집기 산출물. 체납·범죄·재산 행은 출처 URL이 없으면 거부한다.
    coverage = load("private_coverage.json") or {}
    for row in coverage.get("records") or []:
        if not isinstance(row, dict) or not row.get("key"):
            continue
        kind = row.get("kind")
        if kind not in ("asset", "crime", "tax", "family", "coverage"):
            continue
        items = [it for it in row.get("items") or [] if isinstance(it, dict)]
        if kind in ("tax", "crime", "asset"):
            items = [it for it in items if str(it.get("url") or "").startswith("https://")]
        if items:
            out.append({"key": str(row["key"]), "kind": kind,
                        "src": str(row.get("src") or "비공개 커버리지 수집"), "items": items})

    # One record per (key, kind): merge duplicates so a replace never drops half of them.
    merged: dict[tuple[str, str], dict] = {}
    for r in out:
        slot = merged.setdefault((r["key"], r["kind"]), {**r, "items": []})
        slot["items"].extend(r["items"])
    return list(merged.values())


def token() -> str:
    key = os.environ.get("PEOPLE_INGEST_KEY")
    if key:
        return key
    url, bearer = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not bearer:
        sys.exit("No credentials: set PEOPLE_INGEST_KEY, or run in GitHub Actions with id-token: write")
    sep = "&" if "?" in url else "?"
    req = Request(url + sep + urlencode({"audience": AUDIENCE}), headers={"Authorization": "Bearer " + bearer})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())["value"]


def call(api: str, path: str, bearer: str, body: dict | None = None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = Request(api + path, data=data, method="POST" if data else "GET",
                  headers={"Authorization": "Bearer " + bearer, "Content-Type": "application/json",
                           "User-Agent": "LetsPeoplePrivateSync/1.0"})
    with urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()

    rows = records()
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["kind"]] = counts.get(r["kind"], 0) + len(r["items"])
    print(f"Private-tier records: {len(rows)} keys · facts by kind {counts}")
    if args.dry_run:
        return
    api = os.environ.get("PEOPLE_PRIVATE_API", "").rstrip("/")
    if not api.startswith("https://"):
        sys.exit("Set PEOPLE_PRIVATE_API to the deployed worker URL (https://…)")
    bearer = token()
    if args.status:
        print(json.dumps(call(api, "/ingest/status", bearer), ensure_ascii=False, indent=2))
        return
    total = 0
    for i in range(0, len(rows), CHUNK):
        res = call(api, "/ingest", bearer, {"records": rows[i:i + CHUNK], "note": f"sync {i // CHUNK + 1}"})
        total += res.get("facts", 0)
    print(f"Uploaded {total} facts for {len(rows)} keys")
    status = call(api, "/ingest/status", bearer)
    print("Stored:", {k["kind"]: k["facts"] for k in status.get("kinds", [])})


if __name__ == "__main__":
    main()
