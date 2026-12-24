#!/usr/bin/env python3
"""정보상자 예약값 ‘값찾기’가 수집·조직 후보·빌드 어디로도 값이 되어 들어오지 않는지 검사한다(2026-12-24, 410건 공개)."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402
import collect_wikipedia_facts as W  # noqa: E402
import collect_wikipedia_orgs as O  # noqa: E402
from wiki_values import is_reserved, known_info  # noqa: E402

# 칸 전체가 예약값일 때만 버린다(주석이 잘려 남은 꼬리 포함).
for value in ("값찾기", " 값찾기 ", "값찾기 -->", "값찾기 <!-- 데이터 미탑재 정보 생략"):
    assert is_reserved(value), value
for value in ("", None, "쌀 제값찾기 운동", "값찾기 운동본부", "제값찾기", "미상", "없음"):
    assert not is_reserved(value), value

# 수집기: 실제 문서(알프레드 드 비니·크누트 함순)의 표기
WT = """{{작가 정보
|이름 = <!--위키데이터 값 불러오기-->값찾기
|출생일 = 값찾기
|출생지 = 바가, [[구드브란스달렌]]
|직업 =값찾기
|학력 = 값찾기
|수상 = 값찾기 <!-- 데이터 미탑재 정보 생략 | 배우자 = 값찾기 -->
|웹사이트 = [https://example.com 공식]
}}"""
assert W.parse_infobox(WT) == {"birthplace": "바가, 구드브란스달렌", "site": "공식"}, W.parse_infobox(WT)
values, lists = O.raw_fields("{{회사 정보\n| 창립자 = 값찾기\n| 본사 = [[서울]]\n| 모기업 = 값찾기\n}}")
assert values == {"본사": "서울"} and lists == {"본사": ["서울"]}, (values, lists)

OLD = {"i": {"birth": "값찾기", "birthplace": "값찾기", "edu": "값찾기", "occ": "값찾기", "award": "값찾기",
             "spouse": "값찾기 -->", "org": "값찾기"}, "s": "프랑스의 시인이다."}
MIXED = {"i": {"edu": "서울대학교", "award": "값찾기"}, "s": "작가이다."}
assert known_info(MIXED["i"]) == {"edu": "서울대학교"} and known_info(None) == {}

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp) / "wikipedia"
    folder.mkdir()
    key = W.bucket("p-a")
    (folder / f"{key}.json").write_text(json.dumps({"schema": 1, "people": {"p-a": OLD, "p-b": MIXED}}), encoding="utf-8")

    # 빌드: 이미 저장된 옛 기록에서도 예약값은 프로필에 붙지 않고, 다른 값은 그대로 붙는다.
    data, B.DATA = B.DATA, Path(tmp)
    try:
        profiles = {"p-a": {"id": "p-a", "name": "가"}, "p-b": {"id": "p-b", "name": "나"}}
        B.apply_wikipedia_facts(profiles)
    finally:
        B.DATA = data
    assert profiles["p-a"] == {"id": "p-a", "name": "가"}, profiles["p-a"]
    assert profiles["p-b"] == {"id": "p-b", "name": "나", "educations": ["서울대학교"]}, profiles["p-b"]

    # 수집기가 파일을 다시 쓰면 같은 파일의 옛 기록도 정리된다.
    out, W.OUT = W.OUT, folder
    try:
        W.save({"p-a": {"s": "새 요약"}}, {"schema": 1, "checked": {}})
    finally:
        W.OUT = out
    people = json.loads((folder / f"{key}.json").read_text(encoding="utf-8"))["people"]
    assert people == {"p-a": {"s": "새 요약"}, "p-b": {"i": {"edu": "서울대학교"}, "s": "작가이다."}}, people
print("OK wiki values")
