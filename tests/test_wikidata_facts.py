#!/usr/bin/env python3
"""scripts/collect_wikidata_facts.py — 위키데이터 응답을 흉내 내어 추출·미성년 보호·증분 규칙을 검사한다.

  python3 tests/test_wikidata_facts.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_wikidata_facts as F  # noqa: E402


def item(q):
    return {"snaktype": "value", "datavalue": {"value": {"id": q}}}


def text(v):
    return {"snaktype": "value", "datavalue": {"value": v}}


def when(y, precision=9):
    return {"snaktype": "value", "datavalue": {"value": {"time": f"+{y}-01-01T00:00:00Z", "precision": precision}}}


def stmt(snak, quals=None, rank="normal"):
    return {"mainsnak": snak, "qualifiers": quals or {}, "rank": rank}


PERSON = {"claims": {
    "P39": [
        stmt(item("Q10"), {"P580": [when(2025)]}),                                      # 대통령 2025~
        stmt(item("Q11"), {"P580": [when(2022)], "P582": [when(2024)], "P768": [item("Q50")]}),   # 국회의원 + 지역구
        stmt(item("Q12"), {"P580": [when(2018)], "P582": [when(2021)]}),
        stmt(item("Q13"), rank="deprecated"),                                           # 폐기 → 제외
        stmt({"snaktype": "somevalue"}),                                                # 값 없음 → 제외
    ],
    "P102": [stmt(item("Q20"), {"P580": [when(2008)]})],
    "P69": [stmt(item("Q30"), {"P580": [when(1982)], "P582": [when(1986)]}), stmt(item("Q31"))],
    "P22": [stmt(item("Q40"))], "P25": [stmt(item("Q41"))], "P26": [stmt(item("Q42"))],
    "P3373": [stmt(item("Q43")), stmt(item("Q44")), stmt(item("Q45"))],   # 성인 · 미성년 · 연령 미확인
    "P40": [stmt(item("Q46"))],                                            # 미성년 자녀
    "P856": [stmt(text("http://insecure.example")), stmt(text("https://www.example.kr/"))],
    "P463": [stmt(item("Q60"))],
    "P800": [stmt(item("Q70"), {"P577": [when(2020, 11)]})],
}}
LABELS = {f"Q{n}": {"ko": f"라벨{n}"} for n in (10, 11, 12, 20, 30, 31, 40, 41, 42, 43, 44, 45, 46, 50, 60, 70)}
LABELS["Q10"] = {"ko": "대한민국 대통령"}
LABELS["Q20"] = {"en": "Some Party"}               # 한국어 없으면 영어
BORN = {"Q43": 1970, "Q44": 2015, "Q46": 2016}     # Q45 는 출생연도 없음


def fake(query):
    ids = query["ids"].split("|")
    if query["props"] == "claims":
        if all(i in BORN or i == "Q45" for i in ids):          # 가족 출생연도 조회
            return {"entities": {i: {"claims": {"P569": [stmt(when(BORN[i], 9))]} if i in BORN else {}} for i in ids}}
        return {"entities": {i: PERSON if i == "Q1" else {"claims": {}} for i in ids}}
    return {"entities": {i: {"labels": {k: {"value": v} for k, v in LABELS.get(i, {}).items()}} for i in ids}}


fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


out = F.collect(["wd-Q1", "wd-Q2"], fetch=fake, today=date(2026, 12, 4))
rec = out["wd-Q1"]
check(out["wd-Q2"] == {}, "진술 없는 사람은 빈 기록")
check([r[:3] for r in rec["pos"]] == [["대한민국 대통령", 2025, None], ["라벨11", 2022, 2024], ["라벨12", 2018, 2021]],
      f"직위: 최근 시작 순, 폐기·값 없음 제외 ({rec['pos']})")
check(rec["pos"][1][3] == "라벨50", "직위의 지역구(P768)를 붙인다")
check(rec["party"] == [["Some Party", 2008, None]], "정당: 한국어 라벨이 없으면 영어")
check(rec["edu"][0] == ["라벨30", 1982, 1986] and rec["edu"][1][1] is None, "학력 기간(P580·P582), 기간 없는 학력은 뒤")
kinds = {(k, q) for k, q, _ in rec["rel"]}
check({("father", "Q40"), ("mother", "Q41"), ("spouse", "Q42"), ("sibling", "Q43")} <= kinds, "부·모·배우자·성인 형제는 ID 와 함께 싣는다")
check(not any(q in ("Q44", "Q45", "Q46") for _, q, _ in rec["rel"]), "미성년·연령 미확인 형제와 미성년 자녀는 뺀다")
check(rec["site"] == "https://www.example.kr/", "공식 사이트는 https 만")
check(rec["mem"] == [["라벨60"]] and rec["works"] == [["라벨70", 2020]], "소속 단체·대표작(연도)")

due = F.due({"wd-Q1": 5, "wd-Q2": 90, "wd-Q3": 40, "wd-Q4": 50},
            {"wd-Q4": "2026-11-30", "wd-Q3": "2026-10-01"}, 10, date(2026, 12, 4))
check(due == ["wd-Q2", "wd-Q1", "wd-Q3"], f"증분: 처음 보는 사람(지명도 순) → 오래된 순, 30일 안은 건너뜀 ({due})")
check(F.bucket("wd-Q1") == f"{sum(map(ord, 'wd-Q1')) % 64:02x}", "버킷 규칙은 프로필 조각과 같다")

print("\n실패", fails, "건")
sys.exit(1 if fails else 0)
