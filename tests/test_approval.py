#!/usr/bin/env python3
"""대통령 지지율 수집기: 위키백과 표 표본으로 파서를 검사한다."""
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import collect_approval as ca  # noqa: E402

assert ca.period("2025년 6월 2주") == (date(2025, 6, 11), "week")
assert ca.period("2025년 2월 5주")[0] == date(2025, 2, 28), "달 끝을 넘는 주는 말일로"
assert ca.period("1988년 3월 ~ 5월") == (date(1988, 4, 15), "quarter")
assert ca.period("1993년 12월 ~ 1994년 2월")[0] == date(1994, 1, 15)
assert ca.period("조사 기간") is None
assert ca.pct("58.6%") == 58.6 and ca.pct("64%") == 64.0 and ca.pct("미조사") is None and ca.pct("") is None and ca.pct("140%") is None
assert ca.org_name("url=http://www.realmeter.net/category/politics/|제목=리얼미터") == "리얼미터"
assert ca.org_name("한국갤럽") == "한국갤럽"

text = (ROOT / "tests" / "fixtures" / "approval_wikitext.txt").read_text(encoding="utf-8")
presidents = ca.parse(text)
names = [p["name"] for p in presidents]
assert names == ["이재명", "노태우", "김영삼", "김대중", "노무현", "이명박", "박근혜", "문재인", "윤석열"], names
by = {p["name"]: p for p in presidents}
moon = by["문재인"]["series"]
assert moon["리얼미터"][0]["d"] == "2017-05-18" and moon["리얼미터"][0]["v"] == 81.6
assert moon["한국갤럽"][0]["v"] == 84.0 or moon["한국갤럽"][0]["v"] > 50
assert by["노태우"]["series"]["한국갤럽"][0]["v"] == 29.0 and by["노태우"]["series"]["한국갤럽"][0]["p"] == "quarter"
assert set(by["윤석열"]["policy"]) >= {"경제", "부동산", "공직자 인사"}
assert by["이재명"]["election_share"] == 49.4
for p in presidents:
    for rows in p["series"].values():
        assert rows == sorted(rows, key=lambda r: r["d"])
        assert all(0 <= r["v"] <= 100 and r["t"] >= -1 for r in rows), p["name"]
assert ca.count(presidents) > 1000
print("approval parser ok:", ca.count(presidents), "observations")
