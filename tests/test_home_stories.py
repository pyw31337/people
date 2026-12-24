#!/usr/bin/env python3
"""home_stories — 메인 접점 이야기가 원장에 있는 관계만 싣는지 확인한다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import home_stories as H  # noqa: E402
import legal_careers as L  # noqa: E402


def check(condition, message):
    print(("  ok  " if condition else "  FAIL ") + message)
    if not condition:
        raise SystemExit(1)


def person(pid, name, category="culture", role="배우", photo=True, **more):
    url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{pid}.jpg?width=320" if photo else ""
    return {"id": pid, "name": name, "category": category, "primary_role": role, "description": "대한민국의 " + role,
            "birth_date": "1970", "photo_url": url, **more}


def desk(people, why, groups=None, works=()):
    profiles = {p["id"]: p for p in people}
    wall = {"measured_at": "2026-12-24", "people": [{"id": k, "articles_28d": 9 - i, "why": v} for i, (k, v) in enumerate(why.items())]}
    return H.Desk(profiles, groups or {}, list(works), {}, wall)


a, b, c = person("wd-Q1", "가나다"), person("wd-Q2", "라마바"), person("wd-Q3", "사아자")
both = "가나다·라마바, 올해의 시상식 진행"
check(desk([a, b], {"wd-Q1": both, "wd-Q2": both}).news()[0]["type"] == "같은 기사", "같은 제목에 이름이 함께 있으면 잇는다")
check(not desk([a, {**b, "category": "sports"}], {"wd-Q1": both, "wd-Q2": both}).news(), "접점 없이 분야가 다르면 동명이인일 수 있어 잇지 않는다")
bad = "가나다·라마바 구속영장 기각"
check(not desk([a, b], {"wd-Q1": bad, "wd-Q2": bad}).news(), "수사·불행 기사는 근거로 쓰지 않는다")
check(not desk([a, b], {"wd-Q1": "가나다 새 소식", "wd-Q2": "다른 사람 이야기"}).news(), "제목에 이름이 없으면 잇지 않는다")

team = {"team": [{"group": "대한민국 축구 국가대표팀", "count": 435, "members": [{"id": "wd-Q1"}, {"id": "wd-Q2"}]}]}
story = desk([a, b], {"wd-Q1": both, "wd-Q2": both}, team).news()[0]
check(story["link"]["label"].endswith("435명"), "묶음의 사람 수는 원장 값 그대로")

works = [{"id": f"w{i}", "title": f"작품{i}", "year": 2000 + i, "credits": [{"id": x} for x in ids]}
         for i, ids in enumerate((["wd-Q1", "wd-Q2", "wd-Q3"], ["wd-Q1", "wd-Q2", "wd-Q3"], ["wd-Q1", "wd-Q2"], ["wd-Q1", "wd-Q3"]))]
film = desk([a, b, c], {"wd-Q1": "가나다 신작 공개"}, works=works).film()
check(film["title"][1] == "2편을 함께한 세 사람" and film["total"] == 4, "함께한 편수는 세 사람이 모두 참여한 작품만 센다")
check(all(row["with"].count(True) >= 2 for row in film["rows"]), "표에는 둘 이상이 함께한 작품만 있다")

check(desk([person("wd-Q9", "차카타", "science", "경제학자", positions=[{"role": "도지사", "start": 2026}])], {}).role("wd-Q9") == "경제학자",
      "어디인지 빠진 직위는 쓰지 않는다")
check(H.tidy("대한민국의 외교부 장관") == "외교부 장관" and H.tidy("유엔 사무총장") == "유엔 사무총장", "직위 이름 다듬기")

# 후보 여러 개: 후보끼리 사람이 겹치지 않는다
crowd = [person(f"wd-Q{i}", n, relatives=[{"kind": "father", "id": f"wd-Q{i + 50}"}]) for i, n in enumerate(("가가가", "나나나", "다다다"), 10)]
dads = [person(f"wd-Q{i + 50}", n) for i, n in enumerate(("라라라", "마마마", "바바바"), 10)]
d = desk(crowd + dads, {p["id"]: "" for p in crowd})
pairs = d.pool(d.kinpair, 10)
seen = [p["id"] for s in pairs for p in s["people"]]
check(len(pairs) == 3 and len(seen) == len(set(seen)), "가족 후보 셋을 만들고 같은 사람을 두 번 쓰지 않는다")
wed = person("wd-Q80", "사사사", relatives=[{"kind": "spouse", "id": "wd-Q81"}])
check(desk([wed, person("wd-Q81", "아아아")], {}).others("wd-Q80", []) == [], "지금도 배우자인지 알 수 없어 배우자는 싣지 않는다")
jobs = [{"role": "대한민국의 외교부 장관", "start": 2022}, {"role": "대한민국 국회의원", "start": 2002, "end": 2004}, {"role": "대한민국 국회의원", "start": 2004, "end": 2008},
        {"role": "대한민국 국회의원", "start": 2012, "end": 2016}]
check(desk([person("wd-Q90", "자자자", "politics", positions=jobs)], {}).terms("wd-Q90") == [("외교부 장관", "2022"), ("국회의원", "2012–2016, 2002–2008")],
      "이어진 임기만 합치고, 끝난 해를 모르는 옛 장관은 재임 중으로 적지 않는다")

old = {"origins": [{"key": "prosecutor", "label": "검사", "evidence": "출소 후 신체검사를 받지 않은 상태에서 징집됐다", "year": ""}],
       "firms": [{"name": "가", "role": "변호사"}], "public_office": [], "corporate": [], "paths": ["검사→로펌"]}
check(L.recheck(old)["paths"] == [], "신체검사는 검사 경력이 아니다")
real = {**old, "origins": [{"key": "prosecutor", "label": "검사", "evidence": "서울지검 부장검사", "year": "1999"}]}
check(L.recheck(real) is real, "실제 검사 경력은 그대로 둔다")
