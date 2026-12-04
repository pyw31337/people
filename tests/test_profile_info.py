#!/usr/bin/env python3
"""build_public_site 의 정보 등급·위키데이터 사실 병합 규칙을 검사한다.

  python3 tests/test_profile_info.py
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


# 정보 등급: 이름만 있고 식별 근거 없음 = thin, 식별되면 최소 basic, 신호 6개 이상 = full
thin = {"id": "p-abc", "name": "홍길동", "description": "정치인"}
named = {"id": "wd-Q1", "name": "김", "description": "배우"}
rich = {"id": "wd-Q2", "name": "이", "photo_url": "x", "birth_date": "1963", "educations": ["a"], "birth_places": ["b"],
        "awards": ["c"], "positions": [{"role": "r"}]}
check(B.info_level(thin) == "thin", "이름·한 줄 소개만 있고 위키 문서도 없으면 thin")
check(B.info_level(named) == "basic", "위키데이터 ID 가 있으면 최소 basic")
check(B.info_level({**thin, "wikipedia_url": "https://ko.wikipedia.org/wiki/x"}) == "basic", "위키백과 문서가 있으면 basic")
check(B.info_level(rich) == "full", "확인된 항목 6개 이상이면 full")
check(B.sitelink_band({"sitelinks": 45}) == "40+" and B.sitelink_band({}) == "0" and B.sitelink_band({"sitelinks": 12}) == "10-39",
      "지명도 구간")

# 검색 순위: 같은 조건이면 thin 이 뒤로
row = lambda p: B.search_row({"category": "public", "name": "n", **p}, set())[7]
check(row({"id": "p-1", "occupations": ["x"], "info_level": "thin"}) < row({"id": "wd-Q9", "occupations": ["x"], "info_level": "basic"}),
      "thin 프로필은 같은 조건의 식별된 프로필보다 뒤")

# 위키데이터 사실 병합: 가족 ID 는 프로필이 있을 때만 링크, 별칭은 대표 프로필로, 자기 자신은 제외
with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    (tmp / "facts").mkdir()
    rec = {"pos": [["대통령", 2025, None], ["도지사", 2018, 2021, "경기"]], "party": [["가당", None, None]],
           "emp": [["청와대", 2025, None]], "edu": [["가대학", 1982, 1986], ["나학교", None, None]],
           "rel": [["spouse", "Q20", "배우자"], ["father", "Q21", "부"], ["mother", "Q22", "모"], ["sibling", "Q1", "자기"]],
           "site": "https://example.kr/", "mem": [["단체"]], "works": [["대표작", 2020]], "team": []}
    (tmp / "facts" / "00.json").write_text(json.dumps({"schema": 1, "people": {"wd-Q1": rec, "wd-Q999": rec}}), encoding="utf-8")
    old = B.DATA
    B.DATA = tmp
    try:
        profiles = {"wd-Q1": {"id": "wd-Q1", "name": "본인"}, "wd-Q20": {"id": "wd-Q20", "name": "배우자"},
                    "wd-Q23": {"id": "wd-Q23", "name": "모의 대표 프로필"}}
        aliases = {"wd-Q22": "wd-Q23"}          # 모는 다른 프로필로 합쳐졌다
        merged = B.apply_wikidata_facts(profiles, aliases)
    finally:
        B.DATA = old
    p = profiles["wd-Q1"]
    check(merged == 1, "프로필이 없는 사람(wd-Q999)의 사실은 무시")
    check(p["positions"][0] == {"role": "대통령", "start": 2025} and p["positions"][1]["detail"] == "경기", "직위·기간·지역구")
    check(p["party"] == [{"name": "가당"}] and p["affiliations"] == [{"org": "청와대", "start": 2025}], "정당·소속 이력")
    check(p["edu_periods"] == {"가대학": [1982, 1986]}, "학력 기간(기간 있는 것만)")
    ids = {r["name"]: r.get("id") for r in p["relatives"]}
    check(ids == {"배우자": "wd-Q20", "부": None, "모": "wd-Q23", "자기": None},
          f"가족 링크: 프로필 있으면 연결, 없으면 이름만, 합쳐진 별칭은 대표로, 자기 자신은 연결 안 함 ({ids})")
    check(p["website"] == "https://example.kr/" and p["member_of"] == ["단체"] and p["notable_works"] == [{"title": "대표작", "year": 2020}],
          "공식 사이트·소속 단체·대표작")

report = B.coverage_report({"wd-Q1": {**rich, "info_level": "full", "sitelinks": 50},
                            "p-1": {**thin, "info_level": "thin"}})
check(report["40+"]["profiles"] == 1 and report["40+"]["positions"] == 1.0 and report["0"]["thin"] == 1, "구간별 채움률 보고")

print("\n실패", fails, "건")
sys.exit(1 if fails else 0)
