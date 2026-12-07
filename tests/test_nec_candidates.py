#!/usr/bin/env python3
"""scripts/collect_nec_candidates.py — JSON·XML 응답 해석, 이름+출생연도 유일 매칭, 쪽수 끝까지 읽기를 가짜 응답으로 검사한다."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_nec_candidates as N  # noqa: E402

JSON = json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"totalCount": 3, "items": {"item": [
    {"name": "홍길동", "birthday": "19700101", "jdName": "가당", "edu": "서울대 법학과", "career1": "변호사", "giho": "1", "sgTypecode": "2", "sgId": "20240410"},
    {"name": "동명인", "birthday": "19700101", "jdName": "나당"}]}}}})
XML = """<response><header><resultCode>00</resultCode></header><body><totalCount>1</totalCount><items>
<item><name>홍길동</name><birthday>19700101</birthday><career1>  전 의원 </career1></item></items></body></response>"""
total, items, code = N.parse(JSON)
assert total == 3 and len(items) == 2 and code == "00", (total, items, code)
total, items, code = N.parse(XML)
assert total == 1 and items[0]["career1"] == "전 의원" and code == "00"
index = {("홍길동", "1970"): ["wd-Q1"], ("동명인", "1970"): ["wd-Q2", "wd-Q3"]}
assert N.match({"name": "홍길동", "birthday": "19700101"}, index) == "wd-Q1"
assert N.match({"name": "동명인", "birthday": "19700101"}, index) == ""        # 프로필 둘 이상 → 연결하지 않음
assert N.match({"name": "홍길동", "birthday": "19800101"}, index) == ""        # 출생연도 다름
assert N.match({"name": "없음", "birthday": ""}, index) == ""
assert N.record({"name": "x", "sgId": "20240410", "career1": " 변호사 \n ", "edu": ""}) == {"sg": "20240410", "c1": "변호사"}

calls = []
def fake(query):
    calls.append(query["pageNo"])
    return JSON if query["pageNo"] < 2 else XML
os.environ["DATA_GO_KR_KEY"] = "k"
N.ROWS = 2
found, complete, used = N.fetch_election("20240410", 2, 5, index, fake)
assert complete and used == 2 and calls == [1, 2] and len(found["wd-Q1"]) == 2, (found, used, calls)   # 서로 다른 기록 2건
found, complete, used = N.fetch_election("20240410", 2, 1, index, fake)
assert not complete and used == 1                                                                       # 쪽수 한도에서 멈춤
try:
    N.fetch_election("x", 2, 1, index, lambda q: json.dumps({"response": {"header": {"resultCode": "30"}, "body": {}}}))
    raise SystemExit("오류 코드가 통과됨")
except RuntimeError:
    pass
os.environ.pop("DATA_GO_KR_KEY")
assert N.main([]) == 0
print("OK nec candidates")
