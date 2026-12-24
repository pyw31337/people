import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from public_catalog import dedupe_work_rows, work_catalog_rows, work_priority  # noqa: E402

# 연도 있는 크레딧과 연도 없는 중복 크레딧(KOBIS 코드가 다른 행) → 연도 있는 행만 남긴다.
rows = [
    [2000, "플란다스의 개", "감독 · 영화진흥위원회 KOBIS", "https://x/work/kobis-20000024/"],
    [2006, "괴물", "감독 · 영화진흥위원회 KOBIS", "https://x/work/the-host-2006/"],
    [None, "플란다스의 개", "감독 · 영화진흥위원회 KOBIS", "https://x/work/kobis-20001591/"],
    [None, "유령", "시나리오(각본) · 영화진흥위원회 KOBIS", "https://x/work/kobis-19990069/"],
]
got = dedupe_work_rows(rows)
assert [row[1] for row in got] == ["플란다스의 개", "괴물", "유령"], got
assert got[0][0] == 2000 and got[0][3].endswith("kobis-20000024/"), got
assert any(row[2].startswith("시나리오") for row in got), "연도 없는 단독 크레딧은 유지한다"

# 같은 제목의 다른 연도(리메이크)는 둘 다 남고, 같은 제목·같은 연도의 중복만 하나로 줄인다.
same = [[2000, "유령", "감독", "u1"], [2000, "유령", "각본", "u2"], [2015, "유령", "감독", "u3"]]
assert [row[0] for row in dedupe_work_rows(same)] == [2000, 2015]

# 카탈로그: 기존 키를 유지하면서 priority·credits_count·people_count를 얹고 우선순위 순으로 정렬한다.
works = [
    {"id": "kobis-20263407", "title": "당신의 과녁", "year": 2027, "type": "장편",
     "detail_url": "work/kobis-20263407/", "source_url": "https://k/y", "credits": [{}, {}], "credited_names": [{}, {}, {}]},
    {"id": "kobis-19990069", "title": "유령", "title_en": "Phantom The Submarine", "year": 1999, "type": "장편",
     "detail_url": "work/kobis-19990069/", "source_url": "https://k/y", "credits": [{}] * 5, "credited_names": [{}] * 36},
    {"id": "the-host-2006", "title": "괴물", "year": 2006, "type": "영화",
     "detail_url": "work/the-host-2006/", "source_url": "https://k/y", "credits": [{}] * 13, "credited_names": [{}] * 373},
]
catalog = work_catalog_rows(works)
assert [row["id"] for row in catalog] == ["the-host-2006", "kobis-19990069", "kobis-20263407"], catalog
assert set(catalog[0]) >= {"id", "title", "year", "type", "detail_url", "credits_count", "people_count", "priority"}
assert catalog[0]["credits_count"] == 13 and catalog[0]["people_count"] == 386 and catalog[0]["priority"] == work_priority(works[2])
assert catalog[1]["title_en"] == "Phantom The Submarine"
assert work_priority(works[0]) < work_priority(works[1]) < work_priority(works[2])

print("work catalog ok")
