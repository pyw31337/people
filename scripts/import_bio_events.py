#!/usr/bin/env python3
"""뉴스보드 인물사전(people_bio)의 생애 이력(경력·학력·선거·공직)을 렛츠피플 원장으로 옮긴다.

동명이인이 섞이지 않게 하는 규칙(이름으로 사람을 잇지 않는다):
  1. 이관 대상은 '뉴스보드 인물사전'에서 만든 프로필(id `p-…`)뿐이다. 그 id 는 (이름, 소속) 해시라서
     인물사전 항목 하나와 프로필 하나가 정확히 1:1 로 이어진다(scripts/sync_real_people_data.py make_id).
  2. 인물사전 항목의 id 를 다시 계산해 그 프로필이 원장에 있고 source 가 newsboard_people_bio 일 때만 붙인다.
     없으면 붙이지 않고 `unmatched` 로 센다.
  3. 인물사전 항목의 키가 위키데이터 ID(`wd:Q…`)이면 같은 ID 의 원장 프로필(`wd-Q…`)에 붙인다(ID 일치 = 같은 사람).
     이름 항목의 이력은 이름이 같고 생년까지 맞는 위키데이터 프로필에만 붙인다. 이름만 같으면 붙이지 않는다. 같은 사람으로 확인돼 원장이
     두 프로필을 합친 경우(build_public_site 의 aliases)에만 합친 프로필로 따라간다.
     단, ID 가 같다는 것은 '그릇'이 같다는 뜻일 뿐이다. 그 안의 이력은 다른 동명이인 것일 수 있으므로
     (영화감독 김기덕에게 붙은 지방의원 김기덕의 당선 이력, 2026-12-22) 줄마다 scripts/identity_events.py 로 다시 확인한다.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import identity_events as identity  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "bio_events"
BIO_URL = "https://raw.githubusercontent.com/pyw31337/news/data/people_bio.json.gz"
WINNERS_URL = "https://raw.githubusercontent.com/pyw31337/news/data/gov/winners_%s.json"
ELECTIONS = ("20180613", "20200415", "20220601", "20240410", "20260603")   # 뉴스보드 scripts/kr_gov.py EL 과 같다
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


def refresh_roster(path=identity.WINNERS, fetch=None):
    """선관위 당선인 명부(이름·선거·생년월일) 색인. 하나라도 못 받으면 지난 색인을 그대로 쓴다(RULE #79)."""
    def download(sg):
        with urlopen(Request(WINNERS_URL % sg, headers={"User-Agent": UA}), timeout=60) as r:
            return json.loads(r.read())
    try:
        winners = identity.roster_index([(fetch or download)(sg) for sg in ELECTIONS])
    except (OSError, ValueError, KeyError) as exc:
        print(f"당선인 명부를 받지 못해 지난 색인을 씁니다({type(exc).__name__})")
        return identity.load_roster(path)
    text = json.dumps({"schema": 1, "winners": winners}, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if not path.exists() or gzip.decompress(path.read_bytes()) != text:
        path.write_bytes(gzip.compress(text, 9, mtime=0))
    return winners


def bio_profile_ids(profiles_dir=DATA / "profiles"):
    """원장에서 (인물사전으로 만든 프로필 id 집합, {모든 프로필 id: 프로필})."""
    ids, every = set(), {}
    for f in sorted(glob.glob(str(profiles_dir / "*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        rows = d.get("profiles") or d.get("people") or d
        rows = rows.values() if isinstance(rows, dict) else rows
        rows = list(rows)
        ids.update(p["id"] for p in rows if p.get("source") == SOURCE)
        every.update({p["id"]: p for p in rows})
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


def previous(out=OUT):
    """지난번에 이관해 둔 이력 {프로필 id: 줄 목록}."""
    rows = {}
    for path in sorted(out.glob("[0-9]*.json.gz")):
        rows.update(json.loads(gzip.decompress(path.read_bytes())))
    return rows


def build(bio, ids, every, roster, before=None):
    """every = {프로필 id: 프로필}. 확인되지 않은 줄은 싣지 않고 withheld 로 센다.

    before = 지난 이관 결과. 뉴스보드 항목의 소속 표기가 바뀌면 옛 항목 id 가 이어지지 않고, 위키데이터 항목에서는 이름만으로
    모은 줄이 상류에서 지워진다. 이번에 이어지지 않은 옛 항목과 위키데이터 항목은 지난 줄 가운데 본인 확인을 다시 통과한 것만 남긴다."""
    shards = {n: {} for n in range(SHARDS)}
    stat = {"bio": len(bio), "matched": 0, "unmatched": 0, "with_events": 0, "events": 0, "withheld": 0}
    namesakes = {}
    for pid, profile in every.items():
        if pid.startswith("wd-"):
            namesakes.setdefault(identity.base_name(profile.get("name")), []).append(pid)
    merged, linked = {}, set()
    for name, info in bio.items():
        key = str(name).strip()
        targets = []
        own = make_id(key, info.get("org", ""))
        if own in ids:
            targets.append(own)   # 규칙 1·2: 이 항목으로 만든 프로필
        if re.fullmatch(r"wd:Q\d+", key) and "wd-" + key[3:] in every:
            targets.append("wd-" + key[3:])   # 규칙 3: 위키데이터 ID 일치
        by_name = [pid for pid in namesakes.get(key, []) if pid not in targets]   # 아래 own_events 가 생년으로 확인한다
        if not targets and not by_name:
            stat["unmatched"] += 1   # 원장에 붙을 프로필이 없으면 붙이지 않는다
            continue
        stat["matched"] += 1
        linked.update(targets)
        rows = event_rows(info)
        for pid in targets + by_name:
            own = identity.own_events(every[pid], rows, roster)
            if pid in targets:
                stat["withheld"] += len(rows) - len(own)
            for row in own:
                merged.setdefault(pid, {}).setdefault((row[0], row[1]), row)
    for pid, rows in (before or {}).items():
        if pid in every and (pid.startswith("wd-") or pid not in linked):
            for row in identity.own_events(every[pid], rows, roster):
                merged.setdefault(pid, {}).setdefault((row[0], row[1]), row)
    for pid, profile in every.items():
        for row in identity.roster_events(profile, roster):
            merged.setdefault(pid, {}).setdefault((row[0], row[1]), row)
    for pid, found in merged.items():
        shards[shard_of(pid)][pid] = sorted(found.values(), key=lambda r: (str(r[0]) or "9999"))
        stat["events"] += len(found)
    stat["with_events"] = len(merged)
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
    roster = refresh_roster()
    if not roster:
        print("당선인 명부가 없어 동명이인을 가릴 수 없습니다(지난 이관 결과 유지)")
        return 0
    shards, stat = build(bio, *bio_profile_ids(), roster, previous())
    changed = write(shards, stat)
    print(f"인물사전 이력 이관: 항목 {stat['bio']:,} · 프로필 연결 {stat['matched']:,} · 연결 안 됨 {stat['unmatched']:,} · "
          f"이력 있는 프로필 {stat['with_events']:,} · 이력 {stat['events']:,}건 · 본인 확인이 안 돼 싣지 않은 줄 {stat['withheld']:,}건 · 바뀐 조각 {changed}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
