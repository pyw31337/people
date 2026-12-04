#!/usr/bin/env python3
"""scripts/collect_statement_evidence.py — 위키데이터 응답을 흉내 내어 근거 추출 규칙을 검사한다.

  python3 tests/test_statement_evidence.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_statement_evidence as C  # noqa: E402
from collect_newsboard_history import history_rows
from collect_official_people import reviewed_veteran
from person_history import timeline
from public_catalog import verified_dart_rows
from enrich_catalog_ids import resolve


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

people = {"wd-Q1": {"category": "politics"}, "wd-Q2": {"category": "medical"}, "wd-Q3": {"category": "politics"}}
check(C.select_profiles(people, {}, 2, date(2026, 12, 3)) == ["wd-Q2", "wd-Q1"], "분야별로 번갈아 배정")
check(C.snak_time(when("+2025-06-00T00:00:00Z", 10)) == "2025-06", "월까지만 정밀한 원본은 날짜를 만들지 않음")

archive = {"o": ["신문"], "it": [
    ["2025-06-04", '이재명 대통령, "내용을 발표했다"라고 밝혔다', 0, "발언", "내용을 발표했다", "https://newspaper.example/1"],
    ["2025-06-04", '다른 인물, "이재명 대통령과 만났다"', 0, "발언", "이재명 대통령과 만났다", "https://newspaper.example/2"],
    ["2025-06-04", '다른 인물, 이재명 언급 후 공연 발표', 0, "활동", "", "https://newspaper.example/3"],
    ["2025-06-04", '이재명, "인공지능 지원" 법안 발의', 0, "발언", "인공지능 지원", "https://newspaper.example/5"],
    ["2025-06-04", '이재명, 가정사 논란 관련 발표', 0, "활동", "", "https://newspaper.example/4"],
]}
news = history_rows(archive, "이재명")
check([row["kind"] for row in news] == ["quote", "report"], "발언을 나타내는 동사를 확인하고 제목 속 법안 문구는 보도만 발행")
namesake_archive = {"o": archive["o"], "it": [
    *archive["it"],
    ["2024-06-04", '이재명 대통령, 취임 연설', 0, "활동", "", "https://newspaper.example/6"],
    ["2025-06-04", '이재명 대통령실, 발표', 0, "활동", "", "https://newspaper.example/7"],
    ["2025-06-04", '이재명 대통령 지역구에 다른 후보 당선', 0, "활동", "", "https://newspaper.example/9"],
    ["2025-06-04", '이재명 대통령, 취임 연설', 0, "활동", "", "https://news.google.com/rss/articles/1"],
    ["2025-06-04", '이재명 대통령, 다른 이재명과 회담', 0, "활동", "", "https://newspaper.example/8"],
]}
verified_news = history_rows(namesake_archive, "이재명", [["대통령", "2025-06-04", None]])
check([row["sources"][0]["url"] for row in verified_news] == ["https://newspaper.example/1", "https://newspaper.example/8"]
      and history_rows(namesake_archive, "이재명", []) == [],
      "동명이인 기사는 이름·직함 경계·재임 기간이 일치할 때만 공개")
common = dict(field="positions", value="직책", value_qid="Q9", start_date="2024", publisher="기관")
profile = {"field_evidence": [{**common, "url": "https://www.example.org/a"},
                             {**common, "url": "https://example.org/b"},
                             {**common, "url": "https://example.edu/c"},
                             {**common, "start_date": "2020", "url": "https://www.example.org/a"}]}
history, summary = timeline(profile, news, [], None, lambda url: url)
check(len(history) == 4 and summary["multiple_domains"] == 1 and summary["source_count"] == 5,
      "같은 직책·기간의 자료 합치기, 동일 도메인 중복 계산 제외, 다른 임기는 유지")
due = C.due(["wd-Q1", "wd-Q2", "wd-Q3"], {"wd-Q2": "2026-11-30", "wd-Q3": "2026-10-01"}, 10, date(2026, 12, 3))
check(due == ["wd-Q1", "wd-Q3"], f"증분: 처음 보는 사람 → 30일 지난 사람 순, 최근 확인은 건너뜀 ({due})")

check(C.kind_of("https://www.oscars.org/x") == C.kind_of("https://oscars.org/x") == "institution"
      and C.kind_of("https://www.imdb.com/name/nm1") == "secondary", "공식 시상 기관은 기관 기록(www 무관), IMDb 는 2차 자료")

curated = {"kind": "works", "date": "1903", "title": "노벨 물리학상 공동 수상",
           "sources": [{"url": "https://www.nobelprize.org/example", "publisher": "공식 수상자 약력"}]}
official = {**curated, "title": "노벨 물리학상 수상",
            "sources": [{"url": "https://api.nobelprize.org/example", "publisher": "Nobel Prize Outreach"}]}
items, _ = timeline({}, [], [curated, official], None, lambda url: url)
check(len(items) == 1 and len(items[0]["sources"]) == 2 and not items[0]["cross_checked"],
      "같은 노벨상은 한 기록에 연결하고 같은 발행자의 두 자료를 검증 완료로 표시하지 않음")

veterans = {"2019-08:김구": {"record": "5814", "qid": "Q215737", "name_ko": "김구"}}
correct = "http://edu.mpva.go.kr/notice/human/independentDetail.do?bsrlNo=5814"
wrong = correct.replace("5814", "9999")
check(reviewed_veteran(veterans, "2019-08", "김구", "독립운동가", correct)[1][0] == "Q215737"
      and reviewed_veteran(veterans, "2019-08", "김구", "독립운동가", wrong) is None,
      "보훈 명단은 날짜·이름·기관의 원문 번호가 일치하는 경우에만 병합")

def identifier(value):
    return {"mainsnak": {"datavalue": {"value": value}}}

film_a = {"claims": {"P8921": [identifier("20158485")], "P345": [identifier("tt3967856")]}}
film_b = {"claims": {"P8921": [identifier("20158485")], "P345": [identifier("tt0000001")]}}
check(resolve({"20158485"}, {"Q1": film_a}) == {"20158485": {"wikidata": "Q1", "imdb": "tt3967856"}}
      and resolve({"20158485"}, {"Q1": film_a, "Q2": film_b}) == {},
      "같은 KOBIS 코드에 복수 작품이 연결되면 보류")

exec_a = {"name": "이재용", "company": "삼성전자", "role": "회장", "basis_date": "2025-12-31"}
mapping = {"executives": {"00126380:이재용": {"company": "삼성전자", "role": "회장", "from": "2025-12-31"}}}
reports = {"dart": {"00126380:2025:11011": {"rows": [exec_a, {**exec_a, "role": "이사"},
                    {**exec_a, "basis_date": "2024-12-31"}]},
                    "00164973:2025:11011": {"rows": [{**exec_a, "company": "현대해상"}]}}}
check([record for _, record in verified_dart_rows(reports, mapping)] == [exec_a],
      "공시 인물은 기업 코드·직책·확인된 기준일이 모두 맞아야 연결")

print("\n실패", fails, "건")
sys.exit(1 if fails else 0)
