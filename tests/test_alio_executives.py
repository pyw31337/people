import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_alio_executives as A
import ledger_store as L

JSON = '{"response":{"body":{"items":{"item":[{"instNm":"한국도로공사","exctvNm":"홍길동","jikwi":"사장"},{"instNm":"한국전력공사","exctvNm":"김동명","jikwi":"이사"}]}}}}'
XML = "<r><items><item><기관명>한국도로공사</기관명><성명>홍길동</성명><직위>사장</직위></item></items></r>"
for body in (JSON, XML):
    rows = A.rows_of(body)
    assert A.pick(rows[0], A.NAME_KEYS) == "홍길동", rows

by_name = {"홍길동": [("p-1", L.norm("한국도로공사 사장 출신")), ("p-2", L.norm("민간 기업 대표"))],
           "김동명": [("p-3", L.norm("한국전력공사 이사")), ("p-4", L.norm("한국전력공사 감사"))]}
out = A.link(A.rows_of(JSON), by_name)
assert list(out) == ["p-1"] and out["p-1"][0]["p"] == "사장", out      # 김동명은 후보가 둘이라 연결하지 않는다
print("OK alio")
