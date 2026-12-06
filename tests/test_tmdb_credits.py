#!/usr/bin/env python3
"""scripts/collect_tmdb_credits.py — 가짜 응답으로 매칭 확정 규칙·출연/연출 목록·증분 규칙을 검사한다."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_tmdb_credits as T  # noqa: E402

DETAIL = {"birthday": "1967-01-17", "place_of_birth": "Gimhae, South Korea", "combined_credits": {
    "cast": [{"media_type": "movie", "title": "기생충", "release_date": "2019-05-30", "order": 0, "vote_count": 900},
             {"media_type": "movie", "title": "단역", "release_date": "2001-01-01", "order": 40, "vote_count": 5}],
    "crew": [{"media_type": "movie", "title": "연출작", "release_date": "2010-01-01", "job": "Director", "vote_count": 50},
             {"media_type": "movie", "title": "음악작", "release_date": "2010-01-01", "job": "Composer", "vote_count": 99}]}}


def fake(path, query):
    if path.startswith("/find/"):
        return {"person_results": [{"id": 7}] if path.endswith("Q1") else [{"id": 1}, {"id": 2}] if path.endswith("Q2") else []}
    assert path == "/person/7" and query["append_to_response"] == "combined_credits"
    return DETAIL


import os
os.environ["TMDB_API_KEY"] = "x"
orig = T.get
T.get = lambda path, params=None, fetch=None: fake(path, {**(params or {})})
rec = T.collect_one("wd-Q1")
assert rec["id"] == 7 and rec["b"] == "1967-01-17" and rec["p"].startswith("Gimhae"), rec
assert rec["c"] == [["기생충", 2019, "출연", "movie"], ["연출작", 2010, "감독", "movie"]], rec["c"]   # 단역·음악 제외, 인기순
assert T.collect_one("wd-Q2") == {} and T.collect_one("wd-Q3") == {}                               # 둘 이상·없음은 확정하지 않음
found = {"wd-A": 10, "wd-B": 99, "wd-C": 50}
assert T.due(found, {"wd-B": "2026-12-01"}, 5, date(2026, 12, 6)) == ["wd-C", "wd-A"]
os.environ.pop("TMDB_API_KEY"); os.environ.pop("TMDB_READ_TOKEN", None)
assert T.main([]) == 0
print("OK tmdb credits")
