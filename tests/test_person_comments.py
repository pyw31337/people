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
assert e["tone"] == {"pos": 1, "neg": 1, "neu": 1} and e["best"][0]["like"] == 9 and "nick" not in json.dumps(e)
d1 = c.merge(None, "홍길동", "wd-Q1", "2026-12-22", [e])
d2 = c.merge(d1, "홍길동", "wd-Q1", "2026-12-22", [e])
assert d2 == d1 and len(d2["days"]["2026-12-22"]) == 1
assert c.entry_for({"id": "x", "opinion": {"total": 0}}) is None
print("person comments ok")
