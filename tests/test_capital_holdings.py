#!/usr/bin/env python3
"""지분 수집 결과가 공개 번들에 제대로 합쳐지는지 검사한다.

  python3 tests/test_capital_holdings.py

실제 DART 호출 없이, 수집기가 만드는 모양의 자료를 넣어 capital_report 의
집계·프로필 연결 규칙(이름+회사가 함께 확인될 때만)·평가액 전달을 본다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


def person(pid, name, org=""):
    return {"id": pid, "name": name, "category": "business", "category_kr": "기업·경제",
            "primary_org": org, "primary_role": "", "description": "", "occupations": [],
            "photo_url": "", "category": "business"}


profiles = {
    "wd-Q1": person("wd-Q1", "이재용", "삼성전자"),
    "wd-Q2": person("wd-Q2", "김범수", "카카오"),
    "wd-Q3": person("wd-Q3", "김범수", "카카오"),   # 같은 이름 두 명 → 연결하지 않는다
}
snapshot = {"dart": {"00126380:2025:11011": {"rows": [
    {"name": "이재용", "company": "삼성전자", "role": "회장", "basis_date": "2025-12-31",
     "receipt": "20251231000001"},
]}}}
bridge = {"executives": {"00126380:이재용": {"id": "wd-Q1", "name": "이재용", "company": "삼성전자",
                                            "role": "회장", "from": "2025-12-31", "url": ""}},
          "people": {}}
holdings = {
    "price_date": "2026-12-04",
    "totals": {"listed": 2600},
    "companies": {
        "00126380": {"name": "삼성전자", "stock_code": "005930", "price": 190900,
                     "price_date": "2026-12-04", "holders": 2,
                     "top": [{"name": "이재용", "role": "회장", "shares": 100000000, "rate": 1.63,
                              "value": 19090000000000, "basis": "2026-11-30", "receipt": "20261130000001",
                              "kind": "elestock"},
                             {"name": "홍라희", "role": "", "shares": 5000000, "rate": 0.08,
                              "value": 954500000000, "basis": "2026-11-30", "receipt": "20261130000002",
                              "kind": "elestock"}]},
        "035720": {"name": "카카오", "stock_code": "035720", "price": 45000, "price_date": "2026-12-04",
                   "holders": 1,
                   "top": [{"name": "김범수", "role": "의장", "shares": 1000000, "rate": 0.24,
                            "value": 45000000000, "basis": "2026-10-31", "receipt": "20261031000003",
                            "kind": "majorstock"}]},
    },
}

report = B.capital_report(snapshot, bridge, profiles, {}, holdings=holdings)
totals = report["totals"]
check(totals["holding_companies"] == 2, "보유 보고가 있는 기업 수를 센다")
check(totals["holders"] == 3, "보고서 기준 보유자 수를 센다")
check(totals["value_krw"] == 19090000000000 + 954500000000 + 45000000000, "평가액 합계를 그대로 전한다")
check(totals["price_date"] == "2026-12-04", "종가 기준일을 표시한다")

names = {row["name"]: row for row in report["holdings"]["companies"]}
check(names["삼성전자"]["max_rate"] == 1.63, "기업별 최대 지분율")
check(names["삼성전자"]["top"][0]["shares"] == 100000000, "보유주식 수를 보존한다")
check(names["삼성전자"]["top"][1]["value"] == 954500000000, "평가액을 보존한다")

linked = {holder["name"]: holder for company in report["holdings"]["companies"]
          for holder in company["top"] if holder.get("id")}
check(linked.get("이재용", {}).get("id") == "wd-Q1", "IR 임원 대장으로 확인된 사람은 프로필에 연결")
check("김범수" not in linked, "같은 이름이 둘이면 회사만으로 잇지 않는다")
check(not any(holder.get("id") for company in report["holdings"]["companies"]
              for holder in company["top"] if holder["name"] == "홍라희"), "확인되지 않은 이름은 연결하지 않는다")

companies = {row["name"]: row for row in report["companies"]}
check(companies["삼성전자"]["corporation"]["holders"] == 2, "임원 공시 기업 행에도 보유 인원을 붙인다")
check(companies["삼성전자"]["corporation"]["top"][0]["rate"] == 1.63, "임원 공시 기업 행에 지분율을 붙인다")

check(report["schema"] == 2, "번들 스키마를 올린다")
print(("FAILED %d" % fails) if fails else "all capital holdings checks passed")
raise SystemExit(1 if fails else 0)
