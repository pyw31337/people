#!/usr/bin/env python3
"""menu_pages — 메뉴 화면 첫머리가 확인된 관계만 싣는지 본다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import home_stories as H  # noqa: E402
import menu_pages as M  # noqa: E402


def check(ok, text):
    print(("  ok  " if ok else "  FAIL ") + text)
    if not ok:
        raise SystemExit(1)


def who(pid, name, category="business", **more):
    return {"id": pid, "name": name, "category": category, "birth_date": "1970", "description": "대한민국의 기업인", "primary_role": "기업인",
            "photo_url": f"https://commons.wikimedia.org/wiki/Special:FilePath/{pid}.jpg?width=320", **more}


def desk(people, groups=None):
    profiles = {p["id"]: p for p in people}
    return H.Desk(profiles, groups or {}, [], {pid: i for i, pid in enumerate(profiles)}, {"measured_at": "2026-12-24", "people": []})


def held(name, company, value, **more):
    return {"name": company, "top": [{"name": name, "value": value, "rate": 10.0, "basis": "2026-12-01", **more}]}


boss, other = who("wd-Q1", "이재용", wiki={"s": "삼성전자 회장이다"}), who("wd-Q2", "이재용", "sports", description="대한민국의 축구 선수")
sister = who("wd-Q3", "이부진", wiki={"s": "삼성 창업주의 손녀"}, relatives=[{"kind": "sibling", "id": "wd-Q1"}])
data = {"holdings": {"companies": [held("이재용", "삼성전자", 900), held("이부진", "삼성물산", 100), held("이재용", "가나화학", 50)]}}
out = M.capital(desk([boss, other, sister]), data)
check([(o["id"], o["value"]) for o in out["owners"]] == [("wd-Q1", 900), ("wd-Q3", 100)], "이름만 같은 사람의 주식이나 관련 없는 회사의 주식은 잇지 않는다")
check([p["id"] for p in out["families"][0]["people"]] == ["wd-Q1", "wd-Q3"] or [p["id"] for p in out["families"][0]["people"]] == ["wd-Q3", "wd-Q1"], "원장에 적힌 가족만 한집안으로 묶는다") if out["families"] else check(False, "가족이 비었다")

seats = [who(f"wd-Q{i}", n, "politics", assembly={"current": True, "party": party}) for i, (n, party) in enumerate((("가가가", "가당"), ("나나나", "나당"), ("다다다", "가당")), 10)]
groups = {"dept": [{"group": "한국대학교 법학과", "count": 9, "members": [{"id": p["id"]} for p in seats]}], "org": [{"group": "한국대학교", "count": 9, "members": [{"id": p["id"]} for p in seats]}]}
ties = M.politics(desk(seats, groups), {"members": []}, {})["ties"]
check(len(ties) == 1 and ties[0]["count"] == 3 and ties[0]["parties"] == 2, "지금 의원만 세고, 두 당 이상이 겹친 곳만 싣는다")
