#!/usr/bin/env python3
"""scripts/profile_linkage.py — 생년·소속·직책 점수로만 잇고, 동명이인·근거 부족은 연결하지 않고 검토로 남기는지 검사한다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import profile_linkage as L  # noqa: E402
import collect_linkage_sources as C  # noqa: E402

profiles = {
    "wd-Q1": {"name": "홍길동", "birth_date": "1965-03-01", "category": "business", "description": "대한민국의 기업인", "primary_org": "가나전자"},
    "wd-Q2": {"name": "홍길동", "birth_date": "1980-01-01", "category": "culture", "description": "배우"},
    "wd-Q3": {"name": "김철수", "birth_date": "1970-05-05", "category": "politics", "description": "제21대 국회의원"},
    "wd-Q4": {"name": "김철수", "birth_date": "1970-09-09", "category": "politics", "description": "정치인"},
    "p-1": {"name": "이영희", "category": "business", "description": "경영인"},
    "wd-Q5": {"name": "박민수", "birth_date": "1960-01-01", "category": "public", "description": "관료", "positions": ["기획재정부 장관"]},
}
index = L.Index(profiles)

# 생년 + 소속이 맞는 한 사람만 연결, 생년 다른 동명이인은 점수 -100
dart = L.dart_record({"name": "홍길동", "birth_year": "1965", "company": "(주)가나전자"})
res = L.resolve(index, dart)
assert res.get("id") == "wd-Q1" and "생년" in res["basis"] and L.dart_accept(res), res
assert L.score(index, "wd-Q2", dart)[0] == -100

# 같은 생년의 동명이인 둘 + 차이 나는 근거 없음 → 보류(ambiguous)
res = L.resolve(index, {"name": "김철수", "birth_year": "1970", "words": L.POLITICS_WORDS, "kind": "politics"})
assert "id" not in res and res["review"] == "ambiguous", res
# 대수가 확인되면 한쪽으로 기운다
res = L.resolve(index, {"name": "김철수", "birth_year": "1970", "words": L.POLITICS_WORDS, "terms": ["21"], "kind": "politics"})
assert res.get("id") == "wd-Q3", res

# 생년이 없는 프로필: 직업만으로는 기준 미달 → low_confidence, DART 수용 기준도 불통과
res = L.resolve(index, L.dart_record({"name": "이영희", "birth_year": "1975", "company": "다라"}))
assert "id" not in res and res["review"] == "low_confidence", res
assert not L.all_mismatch(res)
assert not L.dart_accept({"id": "x", "basis": ["직업", "분야"]})

# 모든 후보 생년 불일치 → 새 프로필 후보(all_mismatch), 이름 없음 → no_profile
res = L.resolve(index, L.dart_record({"name": "홍길동", "birth_year": "1990", "company": "x"}))
assert L.all_mismatch(res), res
assert L.all_mismatch(L.resolve(index, {"name": "없는사람"}))

# 인사청문: 직책 일치가 근거
res = L.resolve(index, L.hearing_record({"APPOINT_NAME": "박민수", "APPOINT_GRADE": "기획재정부 장관"}), min_score=35)
assert res.get("id") == "wd-Q5" and any(b.startswith("직책:") for b in res["basis"]), res

assert L.tally({"a": {"id": "x"}, "b": {"review": "ambiguous"}}) == {"linked": 1, "ambiguous": 1, "total": 2}
assert C.birth_year("1965년 03월") == "1965" and C.birth_year("") == ""
print("profile_linkage ok")
