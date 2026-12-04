#!/usr/bin/env python3
"""국회 명부 수집(collect_assembly_roster)과 프로필 연결·중복 합치기(build_public_site.apply_assembly)를 검사한다.

  python3 tests/test_assembly.py
"""
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402
import collect_assembly_roster as C  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


INDEX = {"updated": "2026-12-04", "people": [
    {"id": "A1", "name": "강경숙", "birth": "1967-05-02", "party": "조국혁신당", "district": "비례대표", "current": True, "ages": [22], "reelect": "초선", "switches": 0, "lead": 101, "passed": 15, "co": 968, "votes": 1967},
    {"id": "A2", "name": "김영진", "birth": "1960-01-01", "party": "가", "current": False, "ages": [17]},
    {"id": "A3", "name": "김영진", "birth": "1971-03-03", "party": "나", "current": True, "ages": [21]},          # 동명이인(이름이 명부에서 2명)
    {"id": "A4", "name": "박중복", "birth": "1950-05-05", "current": False, "ages": [14]},                         # 위키데이터 동명이인 2건
    {"id": "A5", "name": "유일해", "birth": "1949-09-09", "current": False, "ages": [13]},                         # 생년 없는 elite 만
]}
PEOPLE = {"A1": {"committees": "교육위원회", "homepage": "http://insecure.example", "history": ["● 학력", "서울대", "● 경력", "22대 국회의원"],
                 "terms": [{"age": 22, "party": "조국혁신당", "district": "비례대표", "kind": "비례대표"}]}}


def fake(path):
    if path == "index.json":
        return INDEX
    return PEOPLE.get(path.split("/")[-1][:-5])


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    C.OUT = tmp / "assembly"
    out = C.run(10, fetch=fake, today=date(2026, 12, 4), pause=0)
    check(out["members"] == 5 and out["current"] == 2 and out["details"] == 1, f"명부 5명·현직 2명·약력 1명 ({out})")
    members = {}
    for path in C.OUT.glob("[0-9a-f][0-9a-f].json"):
        members.update(json.loads(path.read_text())["members"])
    a1 = members["A1"]
    check(a1["birth_year"] == "1967" and "birth" not in a1, "출생은 연도만 저장")
    check("homepage" not in a1 and a1["committees"] == "교육위원회" and a1["career"][0] == "● 학력", "http 홈페이지는 버리고 위원회·약력은 저장")
    again = C.run(10, fetch=fake, today=date(2026, 12, 5), pause=0)
    check(again["details"] == 0 and again["files"] == 0, "30일 안에는 다시 받지 않고 바뀐 파일도 없음(멱등)")
    check(C.due([{"id": "x", "current": False, "ages": [10]}, {"id": "y", "current": True, "ages": [1]}], {}, 5, date(2026, 12, 4)) == ["y", "x"],
          "현직 먼저")

    # 빌드 연결
    old = B.DATA
    B.DATA = tmp
    try:
        profiles = {
            "wd-Q1": {"id": "wd-Q1", "name": "강경숙", "birth_date": "1967", "description": "정치인"},
            "p-1": {"id": "p-1", "name": "강경숙", "birth_date": "1967", "description": "조국혁신당 제22대 국회의원", "primary_org": "조국혁신당"},
            "elite-1": {"id": "elite-1", "name": "강경숙", "description": "국회의원"},
            "p-2": {"id": "p-2", "name": "강경숙", "birth_date": "1990", "description": "제22대 국회의원 아님 동명이인 가수"},
            "wd-Q2": {"id": "wd-Q2", "name": "박중복", "birth_date": "1950"}, "wd-Q3": {"id": "wd-Q3", "name": "박중복", "birth_date": "1950"},
            "p-3": {"id": "p-3", "name": "김영진", "birth_date": "1960", "description": "국회의원"},
            "elite-2": {"id": "elite-2", "name": "김영진", "description": "국회의원"},
            "elite-3": {"id": "elite-3", "name": "유일해", "description": "(전)국회의원"},
            "p-4": {"id": "p-4", "name": "유일해", "birth_date": "1949", "description": "무소속 제13대 국회의원"},
        }
        aliases = {}
        attached, absorbed = B.apply_assembly(profiles, aliases, set())
    finally:
        B.DATA = old
    check(profiles["wd-Q1"]["assembly"]["id"] == "A1" and profiles["wd-Q1"]["assembly"]["lead"] == 101, "이름+출생연도가 위키데이터 1건과 맞으면 그 프로필에 붙인다")
    check(aliases.get("p-1") == "wd-Q1" and aliases.get("elite-1") == "wd-Q1", "같은 사람의 p-·elite- 중복은 합친다(이름이 명부에서 유일하거나 생년이 같을 때)")
    check("p-2" in profiles and "p-2" not in aliases, "생년이 다른 동명이인(p-2)은 건드리지 않는다")
    check(profiles["wd-Q1"].get("primary_org") == "조국혁신당", "합친 쪽의 빈 항목만 채운다")
    check("assembly" not in profiles["wd-Q2"] and "assembly" not in profiles["wd-Q3"], "위키데이터에 같은 이름·생년이 2건이면 연결하지 않는다")
    check(profiles["p-3"].get("assembly", {}).get("id") == "A2", "위키데이터가 없으면 같은 이름·생년의 p- 1건에 붙인다")
    check("elite-2" in profiles, "이름이 명부에 2명이면 생년 없는 elite 는 합치지 않는다")
    check(profiles["p-4"].get("assembly", {}).get("id") == "A5" and aliases.get("elite-3") == "p-4", "이름이 명부에서 유일하면 생년 없는 elite 도 합친다")
    check((attached, absorbed) == (3, 3), f"연결 3명·합친 중복 3건 ({attached}, {absorbed})")

print("\n실패", fails, "건")
sys.exit(1 if fails else 0)
