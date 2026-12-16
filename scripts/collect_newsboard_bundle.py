#!/usr/bin/env python3
"""뉴스보드가 공개한 인물 묶음(경력·이력·관계·보도 요약)을 렛츠피플 자체 사본으로 보관한다.

왜: 인물 페이지가 뉴스보드 서버가 느리거나 멈추면 경력·이력이 통째로 사라졌다. 사본이 있으면 마지막으로 받은
    묶음으로 계속 보여 준다(RULE #79: 외부를 읽는 작업은 마지막 성공 스냅샷을 유지).
입력: https://pyw31337.github.io/news/data/p/x/NNN.json (256조각, 인물 id → 묶음)
출력: data/nbp/x/NNN.json.gz  — 위키데이터 ID(wd:Q…) 인물만. 같은 조각 번호 규칙(sha1(id) 앞 6자리 % 256)을 그대로 쓴다.
      data/nbp/meta.json      — 받은 날짜·조각 수·인물 수(실측)
이름이 같은 사람을 이름으로 잇지 않는다: id 로만 잇는다(동명이인 오연결 방지).
  python3 scripts/collect_newsboard_bundle.py
"""
from __future__ import annotations

import gzip
import json
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "nbp"
BASE = "https://pyw31337.github.io/news/data/p/x/"
SHARDS = 256
UA = "LetsPeopleNewsboardBundle/1.0 (https://pyw31337.github.io/people/)"


def fetch_shard(number, fetch=None):
    name = f"{number:03d}.json"
    if fetch:
        return fetch(name)
    request = Request(BASE + name, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                return json.loads(response.read())
        except (OSError, ValueError):
            time.sleep(2 * (attempt + 1))
    return None


def keep(shard):
    """위키데이터 ID 인물만."""
    return {pid: rec for pid, rec in shard.items() if pid.startswith("wd:Q") and isinstance(rec, dict)}


def write_shard(directory, number, people):
    path = directory / f"{number:03d}.json.gz"
    text = json.dumps(people, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if path.exists():
        try:
            if gzip.decompress(path.read_bytes()) == text:
                return False   # 같으면 다시 쓰지 않는다(git 변경 최소화)
        except OSError:
            pass
    path.write_bytes(gzip.compress(text, 9, mtime=0))
    return True


def collect(out=OUT, fetch=None, pause=0.2):
    directory = out / "x"
    directory.mkdir(parents=True, exist_ok=True)
    got = missing = changed = people = 0
    for number in range(SHARDS):
        shard = fetch_shard(number, fetch)
        if not isinstance(shard, dict):
            missing += 1   # 못 받은 조각은 지난 사본을 그대로 둔다
            continue
        kept = keep(shard)
        got += 1
        people += len(kept)
        changed += write_shard(directory, number, kept)
        if fetch is None:
            time.sleep(pause)
    return {"got": got, "missing": missing, "changed": changed, "people": people}


def main():
    started = time.time()
    r = collect()
    if r["got"] < SHARDS * 3 // 4:
        print(f"뉴스보드 묶음 보관 중단: 조각 {r['missing']}/{SHARDS}개를 받지 못했습니다(지난 사본 유지)")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    meta = OUT / "meta.json"
    old = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    new = {"schema": 1, "shards": r["got"] + 0, "people": r["people"], "missing": r["missing"]}
    if r["changed"] or {k: old.get(k) for k in new} != new:
        meta.write_text(json.dumps({**new, "updated": date.today().isoformat()}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"뉴스보드 묶음 사본: 조각 {r['got']}/{SHARDS} · 인물 {r['people']:,}명 · 바뀐 조각 {r['changed']}개 ({time.time() - started:.0f}초)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
