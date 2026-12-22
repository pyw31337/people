import sys, tempfile, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_person_comments as c

assert c.tone("정말 응원합니다 화이팅") == 1
assert c.tone("당장 사퇴하고 처벌받아야") == -1
assert c.tone("응원하지 않습니다") == -1
assert c.tone("오늘 날씨") == 0
issue = {"id": "i1", "title": "t", "entities": ["홍길동", "홍길동"], "opinion": {"total": 100, "articles": 2, "gender": {"male": 60, "female": 40}, "ages": {"20": 30},
         "words": [["a", 1.0]], "like": 5, "dislike": 1, "links": ["https://n.news.naver.com/article/1/2"],
         "top": [{"text": "응원합니다", "like": 9, "dislike": 0}, {"text": "사퇴하라", "like": 7, "dislike": 1}, {"text": "글쎄", "like": 1, "dislike": 0}]}}
e = c.entry_for(issue)
assert e["tone"] == {"pos": 1, "neg": 1, "neu": 1} and e["best"][0]["like"] == 9
d1 = c.merge(None, "홍길동", "wd-Q1", "2026-12-22", [e])
d2 = c.merge(d1, "홍길동", "wd-Q1", "2026-12-22", [e])
assert d2 == d1 and len(d2["days"]["2026-12-22"]) == 1
assert c.entry_for({"id": "x", "opinion": {"total": 0}}) is None
print("person comments ok")

# 장기 보관: 180일보다 오래된 날짜는 달별 요약으로 접히고 지워지지 않는다
e1 = dict(e, issue="old1", title="옛 사건", total=500)
doc = c.merge(None, "홍길동", "wd-Q1", "2025-01-10", [e1])
doc = c.merge(doc, "홍길동", "wd-Q1", "2026-12-22", [e])
assert "2025-01-10" not in doc["days"] and doc["months"]["2025-01"]["total"] == 500 and doc["months"]["2025-01"]["events"][0]["title"] == "옛 사건"
doc2 = c.merge(doc, "홍길동", "wd-Q1", "2026-12-23", [e])
assert doc2["months"]["2025-01"]["total"] == 500
assert "uid" in e["best"][0] and "nick" in e["best"][0]
print("longterm ok")
