#!/usr/bin/env python3
"""국회의원 명부·약력을 가져온다 — 열린국회정보(open.assembly.go.kr) 공개 자료를 뉴스보드가 정리한 `politicians` 브랜치에서.

뉴스보드 인물 페이지의 '경력 흐름'·'의정' 구간은 이 자료로 채워진다. 렛츠피플도 같은 공식 자료를 받아 프로필에 붙인다
(같은 자료를 두 곳에서 따로 수집하지 않는다 — RULE #75 단일 진실 소스). 원 출처는 열린국회정보 국회의원 정보통합 API 이고,
각 의원 자료의 `sources` 에 주소와 수집일이 남아 있다.

가져오는 것
  index.json(1건, 약 1MB)  3,296명 전원: 이름·출생연도·정당·선거구·대수·초선/재선·당적 변경 횟수·대표발의·가결·공동발의·표결 수
  people/<id>.json(의원별)  위원회·홈페이지(https)·약력 문장·임기 — 현직 의원 먼저, 하루 --limit 명, 30일마다 다시

저장: data/assembly/<버킷>.json  {"schema":1,"members":{"<국회 id>":{…}}}  (버킷은 프로필 조각과 같은 규칙, 변경된 조각만 다시 씀)
       data/assembly/state.json   {"checked":{"<국회 id>":"YYYY-MM-DD"}}
출생은 연도만 저장한다(렛츠피플의 공개 한계). 프로필과의 연결·중복 합치기는 빌드가 한다(build_public_site.apply_assembly).

  python3 scripts/collect_assembly_roster.py --limit 600
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "assembly"
RAW = "https://raw.githubusercontent.com/pyw31337/news/politicians/"
UA = "LetsPeopleAssembly/1.0 (https://pyw31337.github.io/people/)"
RECHECK_DAYS = 30
SOURCE_URL = "https://open.assembly.go.kr/portal/data/service/selectAPIServicePage.do/OOWY4R001216HX11439"
CAREER_LIMIT = 40


def bucket(key: str) -> str:
    return f"{sum(map(ord, key)) % 64:02x}"


def get_json(path: str, fetch=None):
    if fetch:
        return fetch(path)
    request = Request(RAW + path, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                return json.loads(response.read())
        except OSError:
            time.sleep(2 * (attempt + 1))
    return None


def summary(row: dict) -> dict:
    """index.json 한 줄 → 저장할 요약(생년월일은 연도만)."""
    out = {"id": row["id"], "name": row.get("name") or "", "current": bool(row.get("current")),
           "ages": [a for a in row.get("ages", []) if isinstance(a, int)]}
    if (row.get("birth") or "")[:4].isdigit():
        out["birth_year"] = (row["birth"])[:4]
    for key in ("party", "district", "reelect"):
        if row.get(key):
            out[key] = row[key]
    for key, name in (("switches", "switches"), ("lead", "lead"), ("passed", "passed"), ("co", "co"), ("votes", "votes")):
        if isinstance(row.get(key), int):
            out[name] = row[key]
    if row.get("hanja"):
        out["hanja"] = row["hanja"]
    return out


def detail(person: dict) -> dict:
    """의원별 파일 → 위원회·홈페이지·약력·임기."""
    out = {}
    if person.get("committees"):
        out["committees"] = person["committees"]
    home = person.get("homepage") or ""
    if home.startswith("https://") and urlsplit(home).hostname:
        out["homepage"] = home
    career = [" ".join(line.split()) for line in person.get("history", []) if isinstance(line, str) and line.strip()]
    if career:
        out["career"] = career[:CAREER_LIMIT]
    terms = [[t.get("age"), t.get("party") or "", t.get("district") or "", t.get("kind") or ""]
             for t in person.get("terms", []) if isinstance(t, dict) and isinstance(t.get("age"), int)]
    if terms:
        out["terms"] = terms
    return out


def due(members: list[dict], checked: dict, limit: int, today: date) -> list[str]:
    cutoff = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    stale = [m for m in members if checked.get(m["id"], "") < cutoff]
    # 현직 먼저 → 처음 보는 사람 → 최근 대수 순
    stale.sort(key=lambda m: (not m["current"], bool(checked.get(m["id"])), -(max(m["ages"]) if m["ages"] else 0), m["id"]))
    return [m["id"] for m in stale[:limit]]


def load_bucket(key: str) -> dict:
    path = OUT / f"{key}.json"
    return json.loads(path.read_text(encoding="utf-8"))["members"] if path.exists() else {}


def save(members: dict[str, dict], state: dict) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    by_bucket: dict[str, dict] = {}
    for pid in members:
        by_bucket.setdefault(bucket(pid), load_bucket(bucket(pid)))
    for pid, rec in members.items():
        by_bucket[bucket(pid)][pid] = rec
    written = 0
    for key, rows in by_bucket.items():
        text = json.dumps({"schema": 1, "members": rows}, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        path = OUT / f"{key}.json"
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
            written += 1
    state["checked"] = dict(sorted(state["checked"].items()))
    (OUT / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return written


def run(limit: int, fetch=None, today: date | None = None, pause: float = 0.2) -> dict:
    today = today or date.today()
    index = get_json("index.json", fetch)
    if not index or not isinstance(index.get("people"), list):
        return {"error": "국회 명부(index.json)를 받지 못했습니다"}
    rows = [summary(r) for r in index["people"] if r.get("id") and r.get("name")]
    state_path = OUT / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"schema": 1, "checked": {}}
    previous = {pid: rec for key in {bucket(r["id"]) for r in rows} for pid, rec in load_bucket(key).items()}
    merged, details = {}, 0
    for row in rows:
        old = previous.get(row["id"], {})
        merged[row["id"]] = {**{k: v for k, v in old.items() if k in ("committees", "homepage", "career", "terms", "detail_at")}, **row}
    for pid in due(rows, state["checked"], limit, today):
        person = get_json(f"people/{pid}.json", fetch)
        if person:
            merged[pid] = {**{k: v for k, v in merged[pid].items() if k not in ("committees", "homepage", "career", "terms")},
                           **detail(person), "detail_at": today.isoformat()}
            state["checked"][pid] = today.isoformat()
            details += 1
        if fetch is None:
            time.sleep(pause)
    files = save(merged, state)
    return {"members": len(rows), "current": sum(1 for r in rows if r["current"]), "details": details, "files": files,
            "updated": index.get("updated")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=600)
    args = ap.parse_args(argv)
    started = time.time()
    result = run(args.limit)
    if result.get("error"):
        print("국회 명부 수집 중단: " + result["error"])      # 수집 실패가 하루 수집 전체를 멈추지 않게
        return 0
    print(f"국회 명부: {result['members']:,}명(현직 {result['current']}) · 약력 {result['details']:,}명 새로 받음 · "
          f"바뀐 파일 {result['files']}개 · 자료 기준일 {result['updated']} ({time.time() - started:.0f}초)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
