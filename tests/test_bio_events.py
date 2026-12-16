#!/usr/bin/env python3
"""scripts/import_bio_events.py 의 동명이인 규칙을 검사한다.   python3 tests/test_bio_events.py"""
import gzip, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import import_bio_events as I  # noqa: E402

fails = 0
def check(c, m):
    global fails
    print(("  ok  " if c else "  FAIL ") + m); fails += not c

ev = lambda d, t: {"d": d, "typ": "career", "stage": "공직", "title": t, "desc": "x", "src": "출처", "url": "https://e.test"}
BIO = {
    "이재명": {"org": "대한민국 정부", "events": [ev("2022", "대통령"), ev("2022", "대통령"), ev("2018", "도지사")]},
    "김철수": {"org": "A사", "events": [ev("2000", "입사")]},
    "박무명": {"org": "B", "events": []},
    "홍길동": {"org": "C", "events": [ev("1990", "입사")]},   # 원장에 프로필이 없다
    "wd:Q1": {"org": "", "events": [ev("2001", "판사")]},      # 위키데이터 ID 가 같은 프로필
    "wd:Q999": {"org": "", "events": [ev("2001", "판사")]},    # 원장에 그 ID 가 없다
}
pid = I.make_id("이재명", "대한민국 정부")
IDS = {pid, I.make_id("김철수", "A사"), I.make_id("박무명", "B"), "wd-Q1"}
shards, st = I.build(BIO, IDS - {"wd-Q1"}, IDS)
rows = {p: r for s in shards.values() for p, r in s.items()}
check(st["matched"] == 4 and st["unmatched"] == 2, "원장에 없는 항목은 붙이지 않고 센다")
check(len(rows[pid]) == 2, "같은 날짜·제목은 한 줄로 합친다")
check(I.make_id("이재명", "") not in rows and rows["wd-Q1"][0][1] == "판사" and "wd-Q999" not in rows, "같은 이름의 다른 프로필(소속·위키데이터)에는 붙지 않는다")
check(I.make_id("박무명", "B") not in rows, "이력이 없으면 빈 항목을 만들지 않는다")
check(rows[pid][0][:3] == ["2022", "대통령", "career"] and rows[pid][0][6] == "https://e.test", "화면이 읽는 행 모양을 지킨다")
with tempfile.TemporaryDirectory() as d:
    out = Path(d)
    check(I.write(shards, st, out) > 0, "처음에는 쓴다")
    check(I.write(shards, st, out) == 0, "같은 내용이면 다시 쓰지 않는다")
    g = json.loads(gzip.decompress((out / f"{I.shard_of(pid):02d}.json.gz").read_bytes()))
    check(pid in g, "조각 번호 규칙대로 저장")
sys.exit(1 if fails else 0)
