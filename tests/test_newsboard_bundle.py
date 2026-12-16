#!/usr/bin/env python3
"""scripts/collect_newsboard_bundle.py 를 검사한다.   python3 tests/test_newsboard_bundle.py"""
import gzip, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_newsboard_bundle as B  # noqa: E402

fails = 0
def check(c, m):
    global fails
    print(("  ok  " if c else "  FAIL ") + m); fails += not c

SH = {"000.json": {"wd:Q1": {"car": {"pos": [["총리", 2020, None, ""]]}}, "pol:X": {"n": "a"}, "nw:Q9": {}}, "001.json": {"wd:Q2": {"h": [1]}}}
with tempfile.TemporaryDirectory() as d:
    out = Path(d)
    r = B.collect(out, fetch=lambda n: SH.get(n), pause=0)
    check(r["got"] == 2 and r["missing"] == B.SHARDS - 2, "받은 조각·못 받은 조각을 센다")
    check(r["people"] == 2, "위키데이터 ID 인물만(pol:·nw: 제외)")
    g = json.loads(gzip.decompress((out / "x" / "000.json.gz").read_bytes()))
    check(list(g) == ["wd:Q1"] and g["wd:Q1"]["car"]["pos"][0][0] == "총리", "경력 묶음이 그대로 보관된다")
    r2 = B.collect(out, fetch=lambda n: SH.get(n), pause=0)
    check(r2["changed"] == 0, "같은 내용이면 다시 쓰지 않는다")
    before = (out / "x" / "001.json.gz").read_bytes()
    B.collect(out, fetch=lambda n: SH.get(n) if n == "000.json" else None, pause=0)
    check((out / "x" / "001.json.gz").read_bytes() == before, "못 받은 조각은 지난 사본을 지우지 않는다")
sys.exit(1 if fails else 0)
