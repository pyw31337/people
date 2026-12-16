#!/usr/bin/env python3
"""뉴스보드 인물사전(people_bio)의 생애 이력(경력·학력·선거·공직)을 렛츠피플 원장으로 옮긴다.

동명이인이 섞이지 않게 하는 규칙(이름으로 사람을 잇지 않는다):
  1. 이관 대상은 '뉴스보드 인물사전'에서 만든 프로필(id `p-…`)뿐이다. 그 id 는 (이름, 소속) 해시라서
     인물사전 항목 하나와 프로필 하나가 정확히 1:1 로 이어진다(scripts/sync_real_people_data.py make_id).
  2. 인물사전 항목의 id 를 다시 계산해 그 프로필이 원장에 있고 source 가 newsboard_people_bio 일 때만 붙인다.
     없으면 붙이지 않고 `unmatched` 로 센다.
  3. 인물사전 항목의 키가 위키데이터 ID(`wd:Q…`)이면 같은 ID 의 원장 프로필(`wd-Q…`)에 붙인다(ID 일치 = 같은 사람).
     그 밖의 다른 프로필(위키데이터·기관 명단)에는 이름이 같다는 이유로 붙이지 않는다. 같은 사람으로 확인돼 원장이
     두 프로필을 합친 경우(build_public_site 의 aliases)에만 합친 프로필로 따라간다.
  4. 한 사람 안에서 같은 날짜·제목은 한 줄로 합친다.
입력: https://raw.githubusercontent.com/pyw31337/news/data/people_bio.json.gz (또는 --bio 경로)
출력: data/bio_events/NN.json.gz  — NN = sha1(id) % 64, {프로필 id: [[날짜, 제목, 유형, 단계, 설명, 출처, 링크, null], …]}
      data/bio_events/meta.json   — 건수(실측)
  python3 scripts/import_bio_events.py [--bio people_bio.json.gz]
"""
from __future__ import annotations

import argparse
import glob
import gzip
import hashlib
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "bio_events"
BIO_URL = "https://raw.githubusercontent.com/pyw31337/news/data/people_bio.json.gz"
SOURCE = "newsboard_people_bio"
SHARDS = 64
UA = "LetsPeopleBioEvents/1.0 (https://pyw31337.github.io/people/)"


def make_id(name, org=""):
    return "p-" + hashlib.sha1(f"{name.strip()}::{org.strip()}".encode("utf-8")).hexdigest()[:12]


def shard_of(pid):
    return int(hashlib.sha1(pid.encode()).hexdigest()[:6], 16) % SHARDS


def load_bio(path=None):
    if path:
        raw = Path(path).read_bytes()
    else:
        raw = None
        for attempt in range(3):
            try:
                with urlopen(Request(BIO_URL, headers={"User-Agent": UA}), timeout=120) as r:
                    raw = r.read()
                break
            except OSError:
                time.sleep(3 * (attempt + 1))
        if raw is None:
            return None
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw)


def bio_profile_ids(profiles_dir=DATA / "profiles"):
    """원장에서 (인물사전으로 만든 프로필 id 집합, 모든 프로필 id 집합)."""
    ids, every = set(), set()
    for f in sorted(glob.glob(str(profiles_dir / "*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        rows = d.get("profiles") or d.get("people") or d
        rows = rows.values() if isinstance(rows, dict) else rows
        rows = list(rows)
        ids.update(p["id"] for p in rows if p.get("source") == SOURCE)
        every.update(p["id"] for p in rows)
    return ids, every


def event_rows(info):
    seen, rows = set(), []
    for e in info.get("events") or []:
        title = str(e.get("title") or e.get("t") or "").strip()
        day = str(e.get("d") or "").strip()
        if not title or (day, title) in seen:
            continue
        seen.add((day, title))
        rows.append([day, title, e.get("typ") or "career", e.get("stage") or "", str(e.get("desc") or "")[:200],
                     e.get("src") or "", e.get("url") or "", None])
    return rows


def build(bio, ids, every=None):
    every = ids if every is None else every
    shards = {n: {} for n in range(SHARDS)}
    stat = {"bio": len(bio), "matched": 0, "unmatched": 0, "with_events": 0, "events": 0}
    for name, info in bio.items():
        key = str(name).strip()
        targets = []
        own = make_id(key, info.get("org", ""))
        if own in ids:
            targets.append(own)   # 규칙 1·2: 이 항목으로 만든 프로필
        if re.fullmatch(r"wd:Q\d+", key) and "wd-" + key[3:] in every:
            targets.append("wd-" + key[3:])   # 규칙 3: 위키데이터 ID 일치
        if not targets:
            stat["unmatched"] += 1   # 원장에 붙을 프로필이 없으면 붙이지 않는다
            continue
        stat["matched"] += 1
        rows = event_rows(info)
        if rows:
            for pid in targets:
                shards[shard_of(pid)][pid] = rows
                stat["events"] += len(rows)
            stat["with_events"] += 1
    return shards, stat


def write(shards, stat, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    changed = 0
    for n, data in shards.items():
        path = out / f"{n:02d}.json.gz"
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        if path.exists():
            try:
                if gzip.decompress(path.read_bytes()) == text:
                    continue
            except OSError:
                pass
        path.write_bytes(gzip.compress(text, 9, mtime=0))
        changed += 1
    meta = out / "meta.json"
    old = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    if changed or {k: old.get(k) for k in stat} != stat:
        meta.write_text(json.dumps({"schema": 1, **stat, "updated": date.today().isoformat()}, ensure_ascii=False) + "\n", encoding="utf-8")
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bio")
    args = ap.parse_args()
    bio = load_bio(args.bio)
    if not isinstance(bio, dict) or len(bio) < 1000:
        print("인물사전을 받지 못했습니다(지난 이관 결과 유지)")
        return 0
    shards, stat = build(bio, *bio_profile_ids())
    changed = write(shards, stat)
    print(f"인물사전 이력 이관: 항목 {stat['bio']:,} · 프로필 연결 {stat['matched']:,} · 연결 안 됨 {stat['unmatched']:,} · "
          f"이력 있는 프로필 {stat['with_events']:,} · 이력 {stat['events']:,}건 · 바뀐 조각 {changed}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
