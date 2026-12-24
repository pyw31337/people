#!/usr/bin/env python3
"""히어로 인물 벽 — 이름만 같은 다른 사람의 기사를 붙이지 않는다(2026-12-24 최수연 사고)."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_trending_people as T  # noqa: E402


def check(condition, message):
    print(("  ok  " if condition else "  FAIL ") + message)
    if not condition:
        raise SystemExit(1)


def person(pid, name, category, description, birth):
    return {"id": pid, "name": name, "category": category, "description": description, "birth_date": birth, "occupations": [],
            "wikipedia_url": "https://ko.wikipedia.org/wiki/" + name, "photo_url": "https://example.org/a.jpg"}


fencer = person("wd-Q1", "최수연", "sports", "대한민국의 펜싱 선수", "1990")
actor = person("wd-Q2", "하정우", "culture", "대한민국의 배우", "1978")
trump = person("wd-Q3", "도널드 트럼프", "politics", "미국의 대통령", "1946")
people = [fencer, actor, trump, {**actor, "id": "elite-1", "category": "culture"}]
holdings = Path(tempfile.mkdtemp()) / "h.json"
holdings.write_text(json.dumps({"companies": {"1": {"top": [{"name": "최수연", "role": "대표이사"}, {"name": "모르는이"}]}}}), encoding="utf-8")
shared = T.shared_names(people, holdings)
check(shared == {"최수연"}, "공시 임원과 이름이 같으면 나눠 쓰는 이름, 같은 사람의 중복 항목은 아니다")
check("하정우" in T.shared_names([*people, person("wd-Q9", "하정우", "business", "기업인", "1960")], holdings), "생년이 다르면 다른 사람이다")


def cluster(title, *sources):
    return {"id": title, "title": title, "mentions": 3, "url": "https://example.org/c",
            "sources": [{"title": t, "url": "https://example.org/s"} for t in sources]}


lookup = T.Lookup(people)


def day(*clusters):
    per_day = {"2026-12-08": T.count_day({"issues": list(clusters)}, lookup)}
    T.drop_namesakes(per_day, lookup, shared, log=lambda *_: None)
    return per_day["2026-12-08"]


check("wd-Q1" not in day(cluster("한성숙 총리, 영향력 있는 여성 100인에 선정…최수연도 포함")), "네이버 대표 기사를 펜싱 선수에게 붙이지 않는다")
check("wd-Q1" in day(cluster("펜싱 최수연, 사브르 단체전 메달")), "본인 분야 기사는 붙인다")
mixed = day(cluster("펜싱 최수연, 사브르 단체전 메달"), cluster("최수연 선수, 대통령 표창"), cluster("최수연, 장관 면담"))
check(mixed["wd-Q1"]["clusters"] == 3, "본인 기사가 더 많으면 다른 분야가 섞여도 둔다")
row = day(cluster("비공개 결혼식 사진 공개", "하정우, 비공개 결혼식 올려"))["wd-Q2"]["rows"][0]
check(row["named"]["title"].startswith("하정우"), "대표 제목에 이름이 없으면 이름이 적힌 기사를 근거로 쓴다")
check(T.headline_naming(cluster("연말 콘서트 소식", "공연 매출 1위"), actor) is None, "어느 제목에도 이름이 없으면 근거가 없다")
check(T.names_person("시진핑 만난 뒤 트럼프 단독 회담", trump) and not T.names_person("트럼프월드 분양", trump), "외국인은 성만 적힌 제목도 인정하되 낱말일 때만")

wall = json.loads((T.WALL_OUTPUT).read_text(encoding="utf-8"))["people"]
check(all(T.names_person(p["why"], p) for p in wall), f"지금 히어로 {len(wall)}명 모두 제목에 본인 이름이 있다")
