#!/usr/bin/env python3
"""scripts/collect_statement_evidence.py — 위키데이터 응답을 흉내 내어 근거 추출 규칙을 검사한다.

  python3 tests/test_statement_evidence.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_statement_evidence as C  # noqa: E402


def item(q):
    return {"datavalue": {"value": {"id": q}}}


def url(u):
    return {"datavalue": {"value": u}}


def when(t, precision=11):
    return {"datavalue": {"value": {"time": t, "precision": precision}}}


ENTITY = {"claims": {
    "P69": [  # 학력: 원문 있는 출처 1개 + 위키백과에서 가져온 출처(근거 아님) + http 원문(제외)
        {"mainsnak": item("Q1"), "references": [
            {"snaks": {"P854": [url("https://www.snu.ac.kr/alumni/1")], "P248": [item("Q900")], "P813": [when("+2025-03-01T00:00:00Z")]}},
            {"snaks": {"P143": [item("Q17985")]}},
            {"snaks": {"P854": [url("http://example.com/old")]}},
        ]},
        {"mainsnak": item("Q2"), "rank": "deprecated", "references": [{"snaks": {"P854": [url("https://a.example/x")]}}]},
    ],
    "P108": [  # 소속: 기간 qualifier
        {"mainsnak": item("Q3"), "qualifiers": {"P580": [when("+2016-01-01T00:00:00Z", 9)], "P582": [when("+2020-05-30T00:00:00Z", 9)]},
         "references": [{"snaks": {"P854": [url("https://www.assembly.go.kr/members/22")]}}]},
    ],
    "P166": [  # 수상: 값의 한국어 라벨이 없으면 뺀다
        {"mainsnak": item("Q4"), "references": [{"snaks": {"P854": [url("https://news.example.com/a")]}}]},
    ],
}}
LABELS = {"Q1": {"ko": "서울대학교"}, "Q3": {"ko": "대한민국 국회"}, "Q4": {"en": "Some Award"},
          "Q900": {"ko": "서울대학교 동문회"}}


def fake(query):
    ids = query["ids"].split("|")
    if query["props"] == "claims":
        return {"entities": {i: ENTITY if i == "Q100" else {"claims": {}} for i in ids}}
    return {"entities": {i: {"labels": {k: {"value": v} for k, v in LABELS.get(i, {}).items()}} for i in ids}}


fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


out = C.collect(["wd-Q100", "wd-Q101"], fetch=fake, today="2026-12-03")
rows = out["wd-Q100"]
check(out["wd-Q101"] == [], "출처 없는 사람은 빈 목록")
edu = [r for r in rows if r["field"] == "educations"]
check(len(edu) == 1 and edu[0]["value"] == "서울대학교" and edu[0]["url"] == "https://www.snu.ac.kr/alumni/1",
      "학력: https 원문 출처만 근거(위키백과 가져옴·http·폐기 진술 제외)")
check(edu[0]["publisher"] == "서울대학교 동문회" and edu[0]["checked_at"] == "2025-03-01" and edu[0]["kind"] == "institution",
      "발행처 = 출처 문서 라벨, 확인일 = P813, .ac.kr 은 기관 기록")
org = [r for r in rows if r["field"] == "primary_org"]
check(org and org[0]["period"] == "2016–2020" and org[0]["start_year"] == 2016 and org[0]["end_year"] == 2020,
      "소속 기간(P580·P582)을 붙인다")
check(org[0]["kind"] == "institution" and org[0]["publisher"] == "assembly.go.kr", "발행처가 없으면 주소 호스트, 국회는 기관 기록")
check(not any(r["field"] == "awards" for r in rows), "값의 한국어 라벨이 없으면 뺀다(화면 항목과 맞출 수 없음)")
check(all(r["url"].startswith("https://") for r in rows),
      "모든 근거가 https 원문")

check(C.is_target({"occupations": ["영화 감독"]}) and C.is_target({"description": "대한민국의 국회의원"})
      and not C.is_target({"occupations": ["수학자"], "description": "대한민국의 수학자"}), "대상: 정치인·영화인만")
due = C.due(["wd-Q1", "wd-Q2", "wd-Q3"], {"wd-Q2": "2026-11-30", "wd-Q3": "2026-10-01"}, 10, date(2026, 12, 3))
check(due == ["wd-Q1", "wd-Q3"], f"증분: 처음 보는 사람 → 30일 지난 사람 순, 최근 확인은 건너뜀 ({due})")

check(C.kind_of("https://www.oscars.org/x") == C.kind_of("https://oscars.org/x") == "institution"
      and C.kind_of("https://www.imdb.com/name/nm1") == "secondary", "공식 시상 기관은 기관 기록(www 무관), IMDb 는 2차 자료")

print("\n실패", fails, "건")
sys.exit(1 if fails else 0)
