import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_company_logos as C


def fake(url, params):
    if url == C.WIKI:
        return {"query": {"pages": [{"title": t, "missing": True} for t in params["titles"].split("|")]}}
    if params["action"] == "wbsearchentities":
        return {"search": [{"id": "Q8" if params["search"] == "다른회사" else "Q9", "label": params["search"]}]}
    return {"entities": {"Q9": {"claims": {"P8972": [{"mainsnak": {"datavalue": {"value": "S.svg"}}}],
                                           "P249": [{"mainsnak": {"datavalue": {"value": "005"}}}]}},
                         "Q8": {"claims": {"P154": [{"mainsnak": {"datavalue": {"value": "X.svg"}}}]}}}}


C.api = fake
out = C.lookup(["가나다"])
assert out["가나다"] == {"f": "S.svg", "q": "Q9"}, out      # 검색 대체 경로 + 소형 로고 속성
# 상장·기업 속성이 없는 항목은 로고가 있어도 채택하지 않는다
assert C.lookup(["다른회사"])["다른회사"] == {}
print("OK")
