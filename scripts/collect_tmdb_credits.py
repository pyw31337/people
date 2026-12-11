#!/usr/bin/env python3
"""TMDB(The Movie Database)에서 영화·방송 인물의 출생 정보와 출연·연출 목록을 모은다.

정확도: 이름으로 찾지 않는다. 위키데이터 ID(wd-Q…)로 TMDB `find`(external_source=wikidata_id)를 불러
TMDB 인물 ID 가 하나로 확정될 때만 쓴다(동명이인 오염 방지).
저작권: 전기 본문(biography)은 이용자 작성 글이라 복사하지 않는다. 구조화된 사실(생일·출생지·작품 제목/연도/역할)만 보관하고
출처 표기(이 제품은 TMDB API 를 사용하지만 TMDB 의 보증을 받지 않습니다)를 화면에 둔다.

키: 환경변수 TMDB_API_KEY(v3 키) 또는 TMDB_READ_TOKEN(v4 읽기 토큰). 둘 다 없으면 아무것도 하지 않고 정상 종료한다.
저장: data/tmdb/<버킷>.json {"schema":1,"people":{"wd-Q…":{"id":TMDB ID,"b":생일,"p":출생지,"c":[[제목,연도,역할,"movie|tv"]…]}}}
       data/tmdb/state.json {"checked":{"wd-Q…":"YYYY-MM-DD"}}
증분(RULE #76·#79): 한 번에 --limit 명(기본 500), 지명도 순, 90일 안에 확인한 사람은 건너뜀, 요청 사이 0.3초.
네트워크·키 오류는 예외로 죽지 않고 그날 수집만 멈춘다.

  TMDB_API_KEY=… python3 scripts/collect_tmdb_credits.py --limit 500
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "tmdb"
API = "https://api.themoviedb.org/3"
UA = "LetsPeopleTMDB/1.0 (https://pyw31337.github.io/people/)"
RECHECK_DAYS = 90
CATEGORIES = {"문화·예술", "연출·PD·감독"}
MAX_CREDITS = 30
CREW_JOBS = {"Director": "감독", "Writer": "각본", "Screenplay": "각본", "Producer": "제작", "Creator": "원작·창작"}


def get(path: str, params: dict | None = None, fetch=None) -> dict:
    token = os.environ.get("TMDB_READ_TOKEN", "")
    key = os.environ.get("TMDB_API_KEY", "")
    if not token and key.startswith("eyJ"):        # v4 읽기 토큰(JWT)을 API 키 칸에 넣은 경우도 받아 준다
        token, key = key, ""
    query = dict(params or {})
    if not token:
        query["api_key"] = key
    if fetch:
        return fetch(path, query)
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(f"{API}{path}?{urlencode(query)}", headers=headers)
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except HTTPError as exc:
            if exc.code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            detail = exc.read(300).decode("utf-8", "replace") if hasattr(exc, "read") else ""
            raise RuntimeError(f"TMDB HTTP {exc.code} {path}: {detail}") from exc
        except OSError:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("TMDB 요청 실패")


def bucket(pid: str) -> str:
    return f"{sum(map(ord, pid)) % 64:02x}"


def candidates() -> dict[str, int]:
    found = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for pid, p in json.loads(path.read_text(encoding="utf-8"))["profiles"].items():
            if pid.startswith("wd-Q") and p.get("category_kr") in CATEGORIES and (p.get("sitelinks") or 0) >= 3:
                found[pid] = int(p.get("sitelinks") or 0)
    return found


def due(found: dict, checked: dict, limit: int, today: date) -> list[str]:
    cutoff = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    stale = [p for p in found if checked.get(p, "") < cutoff]
    stale.sort(key=lambda p: (bool(checked.get(p)), checked.get(p, ""), -found[p], p))
    return stale[:limit]


def year(value: str) -> int | None:
    return int(value[:4]) if value and value[:4].isdigit() else None


def credits(data: dict) -> list[list]:
    rows, seen = [], set()
    for kind in ("movie", "tv"):
        for entry in (data.get("combined_credits") or {}).get("cast", []):
            if entry.get("media_type") == kind and entry.get("order", 99) < 10:
                rows.append((entry, kind, "출연"))
        for entry in (data.get("combined_credits") or {}).get("crew", []):
            if entry.get("media_type") == kind and entry.get("job") in CREW_JOBS:
                rows.append((entry, kind, CREW_JOBS[entry["job"]]))
    rows.sort(key=lambda r: -(r[0].get("vote_count") or 0))           # 많이 알려진 작품부터
    out = []
    for entry, kind, role in rows:
        title = entry.get("title") or entry.get("name") or ""
        key = (title, role)
        if title and key not in seen:
            seen.add(key)
            out.append([title, year(entry.get("release_date") or entry.get("first_air_date") or ""), role, kind])
    return out[:MAX_CREDITS]


def collect_one(pid: str, fetch=None) -> dict:
    found = get(f"/find/{pid.removeprefix('wd-')}", {"external_source": "wikidata_id", "language": "ko-KR"}, fetch)
    people = found.get("person_results") or []
    if len(people) != 1:                                    # 없거나 둘 이상이면 확정하지 않는다
        return {}
    detail = get(f"/person/{people[0]['id']}", {"language": "ko-KR", "append_to_response": "combined_credits"}, fetch)
    rec = {"id": people[0]["id"]}
    if detail.get("birthday"):
        rec["b"] = detail["birthday"]
    if detail.get("place_of_birth"):
        rec["p"] = detail["place_of_birth"][:80]
    if c := credits(detail):
        rec["c"] = c
    return rec if len(rec) > 1 else {}


def load_state() -> dict:
    path = OUT / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1, "checked": {}}


def save(found: dict, state: dict) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    touched: dict[str, dict] = {}
    for pid in found:
        path = OUT / f"{bucket(pid)}.json"
        touched.setdefault(bucket(pid), json.loads(path.read_text(encoding="utf-8"))["people"] if path.exists() else {})
    for pid, rec in found.items():
        if rec:
            touched[bucket(pid)][pid] = rec
        else:
            touched[bucket(pid)].pop(pid, None)
    for key, people in touched.items():
        (OUT / f"{key}.json").write_text(json.dumps({"schema": 1, "people": dict(sorted(people.items()))},
                                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    state["checked"] = dict(sorted(state["checked"].items()))
    (OUT / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(touched)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=500)
    args = ap.parse_args(argv)
    if not (os.environ.get("TMDB_API_KEY") or os.environ.get("TMDB_READ_TOKEN")):
        print("TMDB 수집: 키(TMDB_API_KEY·TMDB_READ_TOKEN)가 없어 건너뜁니다")
        return 0
    today = date.today()
    state = load_state()
    found_all = candidates()
    pids = due(found_all, state["checked"], args.limit, today)
    result, done = {}, 0
    for pid in pids:
        try:
            result[pid] = collect_one(pid)
        except (RuntimeError, HTTPError, ValueError) as exc:
            print(f"TMDB 수집 중단({type(exc).__name__}: {exc}): 확인한 {done}명까지 저장합니다")
            break
        state["checked"][pid] = today.isoformat()
        done += 1
        time.sleep(0.3)
    save(result, state)
    have = sum(1 for r in result.values() if r)
    print(f"TMDB 수집: {done:,}명 확인 · 확정된 사람 {have:,}명 · 대상 {len(found_all):,}명 중 누적 확인 {len(state['checked']):,}명")
    return 0


if __name__ == "__main__":
    sys.exit(main())
