#!/usr/bin/env python3
"""데이터 검증 P0 회귀 가드: canonical 병합·코드명/헤더명 차단·미래 날짜."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import data_validation as dv  # noqa: E402

TODAY = date(2026, 12, 28)

# 코드명·헤더명은 출처와 무관하게 이름이 아니다.
for name in ("3C23171A", "NTX2814J", "pol:NTX2814J", "Q12345", "wd:Q12345"):
    assert dv.is_code_name(name), name
for name in ("구분", "이름", "직위", "임원성명", "한국의 수상자 목록"):
    assert dv.is_header_name(name), name
for name in ("김태수", "조성명", "아주", "John Smith"):
    assert not dv.is_blocked_name(name), name

# 미래 생년은 추정으로 고치지 않고 비운다.
assert dv.valid_date("2037-01-07", TODAY) == ""
assert dv.valid_date("2037", TODAY) == ""
assert dv.valid_date("1937-01-07", TODAY) == "1937-01-07"
assert dv.valid_date("2026-13-01", TODAY) == ""

rows = {
    "wd-Q1": {"name": "김태수", "birth_date": "1937-01-07", "description": "정치인"},
    "p-a": {"name": "김태수", "birth_date": "1937-01-07", "description": "정치인"},
    "elite-b": {"name": "김태수", "birth_date": "1937-01-07", "description": "정치인"},
    "p-code": {"name": "NTX2814J", "birth_date": "1937-01-07", "description": "정치인"},
    "p-code2": {"name": "pol:ZZZ9999A", "birth_date": "1900-01-01", "description": "없음"},
    "p-header": {"name": "직위", "description": "의원"},
    "p-future": {"name": "김태수", "birth_date": "2037-01-07", "description": "정치인"},
    # 동명이인: 서로 다른 wd-Q 둘은 합치지 않는다.
    "wd-Q2": {"name": "김영호", "birth_date": "1960-01-01", "description": "국회의원"},
    "wd-Q3": {"name": "김영호", "birth_date": "1960-01-01", "description": "국회의원"},
    "p-namesake": {"name": "김영호", "birth_date": "1960-01-01", "description": "국회의원"},
}
plan = dv.plan_cleanup(rows, today=TODAY)
assert plan["merges"] == {"p-a": "wd-Q1", "elite-b": "wd-Q1", "p-code": "wd-Q1"}, plan
assert sorted(plan["blocked"]) == ["p-code2", "p-header"], plan
assert plan["date_fixes"] == {"p-future": ["birth_date"]}, plan
assert plan["residual"] == 2, plan
print("data validation P0 guard ok")
