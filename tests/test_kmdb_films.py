import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_kmdb_films as K
import ledger_store as L


def fake(params):
    if "actor" in params:
        return [{"title": " !HS기생충!HE ", "prodYear": "2019", "actors": {"actor": [{"actorNm": "송강호"}]}},
                {"title": "다른 영화", "prodYear": "2001", "actors": {"actor": [{"actorNm": "송강호"}]}}]
    return [{"title": "살인의 추억", "prodYear": "2003", "directors": {"director": [{"directorNm": "송강호"}]}}]


known = {L.norm("기생충")}
rows = K.films_for("송강호", known, "k", fake)
assert [r[0] for r in rows][:1] == ["기생충"] and len(rows) == 3, rows
assert rows[0][2] in ("출연", "감독")
# 알려진 작품과 겹치지 않으면 동명이인으로 보고 버린다
assert K.films_for("송강호", {L.norm("없는영화")}, "k", fake) == []
print("OK kmdb")
