#!/usr/bin/env python3
"""KMDb(한국영화데이터베이스) 인물 검색으로 한국 영화 출연·연출 작품을 모은다.

정확도: KMDb 는 이름 검색만 되어 동명이인이 섞인다. 그래서 프로필에 이미 확인된 작품(notable_works)의 제목이
검색 결과 영화와 한 편이라도 겹칠 때만 그 사람으로 확정하고, 확정된 사람의 다른 작품을 덧붙인다.
키: KMDB_API_KEY (없으면 정상 종료). 저장: data/kmdb/<버킷>.json {"pid":{"f":[[제목,연도,역할]…]}}

  KMDB_API_KEY=… python3 scripts/collect_kmdb_films.py --limit 400
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_store as L  # noqa: E402

OUT = L.DATA / "kmdb"
API = os.environ.get("KMDB_URL", "https://api.koreafilm.or.kr/openapi-data2/wisenut/search_api/search_json2.jsp")
CATEGORIES = {"문화·예술", "연출·PD·감독"}
RECHECK_DAYS = 120
MAX_FILMS = 30


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"!H[SE]", "", text or "")).strip()


def search(name: str, kind: str, key: str, fetch=None) -> list[dict]:
    params = {"collection": "kmdb_new2", "detail": "N", "listCount": "100", "ServiceKey": key, kind: name}
    if fetch:
        return fetch(params)
    req = Request(API + "?" + urlencode(params), headers={"User-Agent": "LetsPeopleKMDb/1.0"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            return [row for block in data.get("Data", []) for row in block.get("Result", []) or []]
        except HTTPError as exc:
            if exc.code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"KMDb HTTP {exc.code}") from exc
        except (OSError, ValueError):
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("KMDb 요청 실패")


def names_of(row: dict, group: str, field: str) -> set[str]:
    return {clean(x.get(field, "")) for x in ((row.get(group) or {}).get(group[:-1]) or [])}


def films_for(name: str, known_titles: set[str], key: str, fetch=None) -> list[list]:
    """name 의 영화 목록. 프로필의 알려진 작품과 겹치지 않으면 빈 목록(동명이인 방어)."""
    rows, seen = [], set()
    for kind, group, field, role in (("actor", "actors", "actorNm", "출연"), ("director", "directors", "directorNm", "감독")):
        for row in search(name, kind, key, fetch):
            title = clean(row.get("title", ""))
            if title and name in names_of(row, group, field) and (title, role) not in seen:
                seen.add((title, role))
                year = row.get("prodYear") or ""
                rows.append([title, int(year) if str(year).isdigit() else None, role])
    if not any(L.norm(r[0]) in known_titles for r in rows if L.norm(r[0])):
        return []
    rows.sort(key=lambda r: -(r[1] or 0))
    return rows[:MAX_FILMS]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=400)
    args = ap.parse_args(argv)
    key = os.environ.get("KMDB_API_KEY", "").strip()
    if not key:
        print("KMDb 수집: KMDB_API_KEY가 없어 건너뜁니다")
        return 0
    state, today = L.load_state(OUT), date.today()
    cands, known = {}, {}
    for pid, p in L.profiles(CATEGORIES, 1):
        titles = {L.norm(w.get("title", "")) for w in p.get("notable_works") or []} - {""}
        if titles:                                  # 겹침으로 확정하려면 알려진 작품이 있어야 한다
            cands[pid], known[pid] = int(p.get("sitelinks") or 0), (p["name"], titles)
    result, done = {}, 0
    for pid in L.due(cands, state["checked"], args.limit, RECHECK_DAYS, today):
        name, titles = known[pid]
        try:
            films = films_for(name, titles, key)
        except (RuntimeError, ValueError) as exc:
            print(f"KMDb 수집 중단({exc}): 확인한 {done}명까지 저장합니다")
            break
        result[pid] = {"f": films} if films else {}
        state["checked"][pid] = today.isoformat()
        done += 1
        if done % 50 == 0:
            L.save(OUT, result, state)
        time.sleep(0.3)
    L.save(OUT, result, state)
    print(f"KMDb 수집: {done:,}명 확인 · 확정 {sum(1 for r in result.values() if r):,}명 · 대상 {len(cands):,}명")
    return 0


if __name__ == "__main__":
    sys.exit(main())
