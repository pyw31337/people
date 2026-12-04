#!/usr/bin/env python3
"""scripts/collect_newsboard_index.py 와 build_public_site.apply_newsboard 를 검사한다.

  python3 tests/test_newsboard_index.py
"""
import sys
import tempfile
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402
import collect_newsboard_index as N  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


SHARDS = {"000.json": {"wd:Q1": {"ar": {"c": 142, "pc": 70, "last": [["2026-12-03", "t", "u", "p", ""], ["2026-12-01", "t2", "u2", "p", ""]]}},
                       "wd:Q2": {"ar": None}, "pol:X": {"ar": {"c": 5}}, "nw:Q9": {"ar": {"c": 1}}},
          "001.json": {"wd:Q3": {"ar": {"c": 3, "last": [["2026-11-30", "t", "u", "p", ""]]}}}}
people, missing = N.collect(fetch=lambda name: SHARDS.get(name), pause=0)
check(people["wd-Q1"] == {"n": 142, "last": "2026-12-03", "press": 70}, "건수·최근 날짜·언론사 수")
check(people["wd-Q2"] == {"n": 0}, "보도가 없어도 페이지가 있으면 건수 0 으로 남긴다")
check(set(people) == {"wd-Q1", "wd-Q2", "wd-Q3"}, "위키데이터 ID 인물만(pol:·nw: 제외)")
check(missing == 254, "받지 못한 조각 수를 센다")

with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    (tmp / "newsboard").mkdir()
    (tmp / "newsboard" / "index.json").write_text(json.dumps({"people": people}), encoding="utf-8")
    old, B.DATA = B.DATA, tmp
    try:
        profiles = {"wd-Q1": {"id": "wd-Q1", "name": "a"}, "wd-Q2": {"id": "wd-Q2", "name": "b"}, "wd-Q9": {"id": "wd-Q9", "name": "c"}}
        linked = B.apply_newsboard(profiles)
    finally:
        B.DATA = old
    check(linked == 2 and profiles["wd-Q1"]["newsboard"]["n"] == 142 and "newsboard" not in profiles["wd-Q9"], "프로필과 같은 ID 에만 붙인다")

print("\n실패", fails, "건")
sys.exit(1 if fails else 0)
