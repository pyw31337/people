#!/usr/bin/env python3
"""뉴스보드 인물 페이지가 있는 인물과 그 보도 요약(건수·최근 기사 날짜)을 가져온다.

뉴스보드 인물 페이지(`/news/person/?id=wd:Q…`)는 1계층 약 5,500명에게만 있다. 렛츠피플은
  1) 그 페이지가 실제로 있는 인물에게만 '뉴스보드에서 보기' 링크를 걸고(없는 페이지로 보내지 않기),
  2) 보도 건수와 최근 기사 날짜 한 줄만 보여 준다(기사 본문·제목은 복사하지 않는다 — 뉴스보드가 원본, 링크로 연결).

입력: https://pyw31337.github.io/news/data/p/x/NNN.json (256조각, 인물 id → 묶음). 필요한 값은 id 와 `ar`(보도 요약: c 건수, last 최근 기사 목록)뿐이다.
출력: data/newsboard/index.json  {"schema":1,"updated":"YYYY-MM-DD","people":{"wd-Q…":{"n":건수,"last":"YYYY-MM-DD","press":언론사 수}}}
      위키데이터 ID(wd:)가 있는 인물만 — 렛츠피플 프로필과 같은 ID 로 이어진다.

  python3 scripts/collect_newsboard_index.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "newsboard" / "index.json"
BASE = "https://pyw31337.github.io/news/data/p/x/"
SHARDS = 256
UA = "LetsPeopleNewsboardIndex/1.0 (https://pyw31337.github.io/people/)"


def fetch_shard(number: int, fetch=None):
    name = f"{number:03d}.json"
    if fetch:
        return fetch(name)
    request = Request(BASE + name, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                return json.loads(response.read())
        except OSError:
            time.sleep(2 * (attempt + 1))
    return None


def summarize(record: dict) -> dict:
    """한 인물 묶음 → {"n": 보도 건수, "last": 최근 기사 날짜, "press": 언론사 수}. 보도가 없으면 건수 0."""
    articles = record.get("ar") or {}
    out = {"n": int(articles.get("c") or 0)}
    dates = [row[0] for row in articles.get("last", []) if row and isinstance(row[0], str) and len(row[0]) >= 10]
    if dates:
        out["last"] = max(d[:10] for d in dates)
    if articles.get("pc"):
        out["press"] = int(articles["pc"])
    return out


def collect(fetch=None, pause: float = 0.2):
    people, missing = {}, 0
    for number in range(SHARDS):
        shard = fetch_shard(number, fetch)
        if shard is None:
            missing += 1
            continue
        for pid, record in shard.items():
            if pid.startswith("wd:Q"):
                people["wd-" + pid[3:]] = summarize(record)
        if fetch is None:
            time.sleep(pause)
    return people, missing


def main() -> int:
    started = time.time()
    people, missing = collect()
    if missing > SHARDS // 4 or not people:
        print(f"뉴스보드 색인 수집 중단: 조각 {missing}/{SHARDS}개를 받지 못했습니다")   # 일부만 받은 결과로 덮어쓰지 않는다
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"schema": 1, "updated": date.today().isoformat(), "people": dict(sorted(people.items()))},
                      ensure_ascii=False, separators=(",", ":")) + "\n"
    if not OUT.exists() or json.loads(OUT.read_text(encoding="utf-8")).get("people") != people:
        OUT.write_text(text, encoding="utf-8")
    covered = sum(1 for v in people.values() if v["n"])
    print(f"뉴스보드 색인: 위키데이터 ID 인물 {len(people):,}명(보도 있는 {covered:,}명) · 못 받은 조각 {missing}개 ({time.time() - started:.0f}초)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
