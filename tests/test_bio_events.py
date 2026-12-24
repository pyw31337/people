#!/usr/bin/env python3
"""scripts/import_bio_events.py 의 동명이인 규칙을 검사한다.   python3 tests/test_bio_events.py"""
import gzip, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import import_bio_events as I  # noqa: E402

fails = 0
def check(c, m):
    global fails
    print(("  ok  " if c else "  FAIL ") + m); fails += not c

ev = lambda d, t: {"d": d, "typ": "career", "stage": "공직", "title": t, "desc": "x", "src": "출처", "url": "https://e.test"}
BIO = {
    "이재명": {"org": "대한민국 정부", "events": [ev("2022", "대통령"), ev("2022", "대통령"), ev("2018", "도지사")]},
    "김철수": {"org": "A사", "events": [ev("2000", "입사")]},
    "박무명": {"org": "B", "events": []},
    "홍길동": {"org": "C", "events": [ev("1990", "입사")]},   # 원장에 프로필이 없다
    "wd:Q1": {"org": "", "events": [{**ev("2001", "판사"), "url": "https://www.wikidata.org/wiki/Q1"}]},      # 위키데이터 ID 가 같은 프로필
    "wd:Q999": {"org": "", "events": [ev("2001", "판사")]},    # 원장에 그 ID 가 없다
}
pid = I.make_id("이재명", "대한민국 정부")
IDS = {pid, I.make_id("김철수", "A사"), I.make_id("박무명", "B"), "wd-Q1"}
shards, st = I.build(BIO, IDS - {"wd-Q1"}, {i: {"id": i, "name": "x"} for i in IDS}, {})
rows = {p: r for s in shards.values() for p, r in s.items()}
check(st["matched"] == 4 and st["unmatched"] == 2, "원장에 없는 항목은 붙이지 않고 센다")
check(len(rows[pid]) == 2, "같은 날짜·제목은 한 줄로 합친다")
check(I.make_id("이재명", "") not in rows and rows["wd-Q1"][0][1] == "판사" and "wd-Q999" not in rows, "같은 이름의 다른 프로필(소속·위키데이터)에는 붙지 않는다")
check(I.make_id("박무명", "B") not in rows, "이력이 없으면 빈 항목을 만들지 않는다")
check(rows[pid][-1][:3] == ["2022", "대통령", "career"] and rows[pid][-1][6] == "https://e.test", "화면이 읽는 행 모양을 지킨다")
with tempfile.TemporaryDirectory() as d:
    out = Path(d)
    check(I.write(shards, st, out) > 0, "처음에는 쓴다")
    check(I.write(shards, st, out) == 0, "같은 내용이면 다시 쓰지 않는다")
    g = json.loads(gzip.decompress((out / f"{I.shard_of(pid):02d}.json.gz").read_bytes()))
    check(pid in g, "조각 번호 규칙대로 저장")

# ── 2026-12-22 사고: 영화감독 김기덕에게 지방의원 김기덕의 당선 이력이 붙었다 ──
import identity_events as E  # noqa: E402
TITLE = "제7회 지방선거 시·도의원 당선 · 서울특별시 마포구제4선거구 (더불어민주당)"
ROSTER = E.roster_index([{"name": "제7회 지방선거", "rows": [["김기덕", "더불어민주당", "시·도의원", "서울특별시", "마포구제4선거구", "마포구", "19541226"]]}])
nec = lambda typ, d, t: [d, t, typ, "", "", "중앙선거관리위원회 (제7회 지방선거 당선인 명부)" if typ == "election" else "중앙선거관리위원회 선거정보", "https://info.nec.go.kr/", None]
ROWS = [nec("birth", "1954-12-26", "출생 (1954-12-26)"), nec("election", "2018", TITLE)]
who = lambda pid, birth, cat, name="김기덕": {"id": pid, "name": name, "birth_date": birth, "category": cat}
check(E.own_events(who("wd-Q212990", "1960-12-20", "showrunners_pds"), ROWS, ROSTER) == [], "영화감독 김기덕(1960)에게 당선 이력이 붙지 않는다")
check(E.own_events(who("wd-Q97199944", "1954-12-26", "politics_policy"), ROWS, ROSTER) == ROWS, "정치인 김기덕(1954)의 당선 이력은 그대로 남는다")
check(E.own_events(who("wd-Q5", "", "politics_policy"), ROWS, ROSTER) == [], "생년을 모르면 붙이지 않는다")
check(E.own_events(who("wd-Q5", "1954-03-01", "politics_policy"), ROWS, ROSTER)[1:] == [], "해가 같아도 날짜가 다르면 당선 이력을 붙이지 않는다")
check(E.own_events(who("wd-Q5", "1954", "culture"), ROWS, ROSTER)[1:] == [], "연도만 같은 비정치인에게는 당선 이력을 붙이지 않는다")
career = [["2018", "대통령", "office", "", "", "공적 관보 / 언론 보도 / 전자공시", "", None]]
check(E.own_events(who("wd-Q6514101", "1991-07-04", "sports", "이재명"), career, {}) == [], "축구선수 이재명에게 대통령 약력이 붙지 않는다")
check(E.own_events(who("wd-Q21001", "1953-01-24", "politics", "문재인"), career, {}) == career, "ID 로 못박은 본인의 약력은 남는다")
judge = [["2026", "주요 재판 및 판결 선고", "ruling", "", "", "대법원 공판 기록 / 언론 보도", "https://e.test", None]]
check(E.own_events(who("wd-Q5", "1970", "legal"), judge, {}) == [], "이름만으로 모은 판결 보도는 위키데이터 프로필에 붙지 않는다")
other = [["", "판사", "career", "", "", "Wikidata", "https://www.wikidata.org/wiki/Q9", None]]
check(E.own_events(who("wd-Q5", "1970", "legal"), other, {}) == [] and E.bundle_events(who("wd-Q5", "1970", "legal"), other, {}) == [], "다른 사람의 ID 가 출처인 줄은 붙지 않는다")
check(E.bundle_events(who("wd-Q212990", "1960", "culture"), ROWS[1:], ROSTER) == [], "뉴스보드 묶음에서도 걸러진다")
OWNERS = E.party_owners(ROSTER, [{"name": "조희철", "birth_year": "1928", "party": "평화민주당"}])
org = lambda pid, birth, cat, name, o, d="": {**who(pid, birth, cat, name), "primary_org": o, "description": d}
check(E.borrowed_org(org("wd-Q212990", "1960", "sports", "김기덕", "더불어민주당"), OWNERS), "감독 김기덕의 정당은 지운다")
check(not E.borrowed_org(org("wd-Q97199944", "1954", "politics", "김기덕", "더불어민주당"), OWNERS), "정치인 김기덕의 정당은 남는다")
check(E.borrowed_org(org("wd-Q5", "1970", "politics", "김기덕", "더불어민주당"), OWNERS), "정치인끼리라도 생년이 다르면 지운다")
check(not E.borrowed_org(org("wd-Q5", "1970", "politics", "다른이름", "더불어민주당"), OWNERS), "실제 주인이 따로 없는 정치인의 정당은 남는다")
check(E.borrowed_org(org("wd-Q5", "1970", "sports", "박성수", "전주지법", "대한민국의 양궁인"), OWNERS)
      and not E.borrowed_org(org("wd-Q5", "1948", "legal", "양승태", "대한민국 대법원", "대한민국의 제15대 대법원장"), OWNERS), "법원 소속은 법조인에게만 남는다")
check(E.borrowed_org(org("wd-Q54350", "1979", "culture", "김범수", "카카오", "대한민국의 가수"), OWNERS)
      and not E.borrowed_org(org("wd-Q12587446", "1966", "business", "김범수", "카카오"), OWNERS), "카카오 소속은 창업자 김범수에게만 남는다")
both = {"wd-Q212990": who("wd-Q212990", "1960-12-20", "showrunners_pds"), "wd-Q97199944": who("wd-Q97199944", "1954-12-26", "politics_policy")}
built, _ = I.build({"김기덕": {"org": "더불어민주당", "events": []}, "wd:Q212990": {"events": [{"d": r[0], "title": r[1], "typ": r[2], "src": r[5], "url": r[6]} for r in ROWS]}}, set(), both, ROSTER)
got = {p: [r[1] for r in rows] for s in built.values() for p, rows in s.items()}
check(got == {"wd-Q97199944": [TITLE]}, "원본이 오염돼도 당선 이력은 명부 생년월일이 맞는 정치인에게만 간다")

import build_public_site as B  # noqa: E402
people = {p["id"]: p for p in (
    {**who("p-1", "", "politics"), "description": "국민의힘 제22대 국회의원"},
    {**who("elite-1", "", "politics", "김기덕 (야구 선수)"), "description": "국민의힘 제22대 국회의원"},
    {**who("elite-2", "", "politics", "박아무 (배우)"), "description": "국민의힘 제22대 국회의원"},
    {**who("elite-3", "", "politics", "박아무 (정치인)"), "description": "국민의힘 제22대 국회의원"})}
check(B.redirect_phantoms(people, {}) == {"elite-1": "p-1", "elite-2": ""}, "분신 페이지는 주인에게 보내거나 싣지 않는다")
actor = {"wd-Q7": {**who("wd-Q7", "1990", "politics", "없는이름"), "description": "국민의힘 제22대 국회의원", "occupations": ["배우", "국민의힘 제22대 국회의원"]}}
check(B.drop_borrowed_titles(actor) == 1 and "description" not in actor["wd-Q7"] and actor["wd-Q7"]["occupations"] == ["배우"], "빌려온 의원 직함은 지운다")

# 후보 등록 자료: 이름과 출생연도가 같아도 학교·지역·정당·경력이 하나도 맞지 않으면 다른 사람이다
jincheon = [{"sg": "20220601", "t": "6", "w": "진천군가선거구", "j": "국민의힘", "job": "진천군의회의원", "edu": "충북대학교 농공학과 졸업", "c1": "(전)알파환경 대표", "c2": "(현)제8대진천군의회의원"}]
president = {"educations": ["중앙대학교 법과대학"], "party": [{"name": "더불어민주당"}], "positions": [{"role": "대한민국 대통령", "start": 2025}], "description": "대한민국의 제21대 대통령"}
check(not E.candidate_ok(president, jincheon), "진천군의원 후보의 등록 자료를 대통령 이재명에게 붙이지 않는다")
check(E.candidate_ok({"educations": ["충북대학교"], "description": "대한민국의 정치인"}, jincheon), "학교가 맞으면 본인의 출마 이력이다")
check(E.candidate_ok({"party": [{"name": "민주노동당"}]}, [{"w": "중구나선거구", "j": "정의당"}]), "이름만 바뀐 정당은 같은 정당으로 본다")

# 저장소에 실린 자료 자체를 검사한다(빌드가 읽는 원본).
stored = {}
for f in (I.OUT).glob("*.json.gz"):
    stored.update(json.loads(gzip.decompress(f.read_bytes())))
check("wd-Q212990" not in stored, "저장된 이력에 감독 김기덕의 당선 기록이 없다")
check(sum("당선" in r[1] for r in stored.get("wd-Q97199944", [])) == 3, "정치인 김기덕의 당선 3건은 저장돼 있다")
sys.exit(1 if fails else 0)
