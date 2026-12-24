#!/usr/bin/env python3
"""정치인 중복 페이지 병합: 공식 자료의 생년월일·대수·정당이 맞을 때만 합치고, 동명이인은 그대로 둔다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import identity_events as I  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


TITLE = "제7회 지방선거 시·도의원 당선 · 서울특별시 마포구제4선거구 (더불어민주당)"
SEOJ = "제7회 지방선거 구·시·군의원 당선 · 전라남도 순천시가선거구 (더불어민주당)"
SONG = "제7회 지방선거 시·도지사 당선 · 울산광역시 울산광역시 (더불어민주당)"
TWO = "제7회 지방선거 구·시·군의원 당선 · 부산광역시 남구가선거구 (무소속)"
roster = {"김기덕": {TITLE: ["19541226"]}, "서정진": {SEOJ: ["19650302"]}, "송철호": {SONG: ["19490526"]},
          "박둘": {TWO: ["19600203", "19700405"]}}
DESC = "더불어민주당 서울특별시 마포구제4선거구 시·도의원"


def row(pid, name, desc, birth="", category="politics", **extra):
    return {"id": pid, "name": name, "description": desc, "birth_date": birth, "category": category, **extra}


def run(rows, births, keep=()):
    return I.local_office_duplicates({r["id"]: r for r in rows}, births, roster, keep)


politician = row("wd-Q1", "김기덕", "대한민국의 정치인", "1954")
director = row("wd-Q2", "김기덕", "대한민국의 영화 감독", "1954", "culture")
old = row("p-1", "김기덕", DESC, primary_role="서울특별시 마포구제4선거구 시·도의원", awards=["건국훈장"], wiki={"s": "각본가"},
          photo_url="https://x/y.jpg", educations=["다른 학교"])
exact = {"wd-Q1": {"19541226"}, "wd-Q2": {"19541226"}}
check(run([politician, director, old], exact) == {"p-1": "wd-Q1"}, "생년월일이 같은 정치인에게만 합친다(영화감독 제외)")
check(run([politician, old], {"wd-Q1": {"19541225"}}) == {}, "하루라도 다르면 합치지 않는다")
check(run([politician, old], {"wd-Q1": set()}) == {}, "정식 항목의 생년월일을 연도까지만 알면 합치지 않는다")
check(run([politician, old], exact, keep={"p-1"}) == {}, "손으로 관리하는 항목은 건드리지 않는다")
check(run([politician, row("p-1", "김기덕", "정치인")], exact) == {}, "'정치인'만 적힌 항목은 근거가 없어 합치지 않는다")
founder = row("elite-1", "서정진", "2002년 셀트리온 창업", primary_org="더불어민주당", primary_role="전라남도 순천시가선거구 구·시·군의원")
check(run([row("wd-Q3", "서정진", "대한민국의 정치인", "1965"), founder], {"wd-Q3": {"19650302"}}) == {},
      "직함 칸에만 남의 직함이 있는 항목(셀트리온 창업자)은 합치지 않는다")
check(I.drop_stray_office(founder) and "primary_role" not in founder and "primary_org" not in founder,
      "설명과 어긋나는 남의 의원 직함·정당은 지운다")
check(not I.drop_stray_office(dict(old)) and not I.drop_stray_office(row("p-3", "김갑", "대한민국의 정치인", primary_role="국회의원")),
      "설명과 맞는 직함은 그대로 둔다")
check(run([row("wd-Q4", "박둘", "대한민국의 정치인", "1960"), row("p-4", "박둘", "무소속 부산광역시 남구가선거구 구·시·군의원")],
          {"wd-Q4": {"19600203"}}) == {}, "같은 선거구에 동명이인 당선자가 둘이면 합치지 않는다")
check(run([row("wd-Q5", "송철호", "민선 7기 울산광역시장", "1949"), row("elite-5", "송철호", "더불어민주당 울산광역시 시·도지사")],
          {"wd-Q5": {"19490526"}}) == {"elite-5": "wd-Q5"}, "시·도지사도 합친다")

GOV = "제8회 지방선거 시·도지사 당선 · 충청북도 충청북도 (국민의힘)"
SEAT = "제22대 총선 국회의원 당선 · 경기도 고양시정 (더불어민주당)"
kims = {"김영환": {GOV: ["19550527"], SEAT: ["19710707"]}, "서정진": {SEOJ: ["19650901"]}}
governor = row("p-6", "김영환", "국민의힘 충청북도도지사", "1971-07-07")
check(I.winner_ok(governor, GOV, kims) and not I.winner_ok(governor, SEAT, kims),
      "옛 항목에 동명이인의 생일이 있어도 설명의 직책이 가리키는 사람의 당선만 싣는다")
check([r[1] for r in I.roster_events(governor, kims)] == [GOV], "명부에서 직접 붙이는 이력도 같은 기준이다")
check(I.winner_ok(row("p-7", "김영환", "더불어민주당 경기도 고양시정 국회의원"), SEAT, kims), "'정당 선거구 국회의원' 표기도 알아본다")
celltrion = row("elite-1", "서정진", "2002년 셀트리온 창업", "1965-09-01", "politics")
check(not I.winner_ok(celltrion, SEOJ, kims) and not I.roster_events(celltrion, kims), "셀트리온 창업자에게 순천시의원 당선 이력이 붙지 않는다")
check(I.local_office_duplicates({r["id"]: r for r in [row("wd-Q8", "김영환", "대한민국의 정치인", "1955"), governor | {"birth_date": ""}]},
                                {"wd-Q8": {"19550527"}}, kims) == {"p-6": "wd-Q8"}, "'충청북도도지사' 같은 표기도 알아본다")

I.fold_official(politician, old)
check("서울특별시 마포구제4선거구 시·도의원" in politician["occupations"], "직함은 넘긴다")
check(not {"awards", "wiki", "photo_url", "educations"} & set(politician), "이름만 보고 붙은 수상·위키·사진·학력은 넘기지 않는다")

check(I.wiki_birth("홍순헌", "홍순헌(洪淳憲, 1963년 3월 18일~)은 대한민국의 정치인이다.") == "19630318", "위키백과 첫 문장의 생년월일")
check(I.wiki_birth("김기덕", "김기덕은 다음 사람 등을 가리킨다. 김기덕(金基德, 1892년 3월 1일 ~ )") == "", "동음이의 문서는 쓰지 않는다")
check(I.full_births(row("wd-Q6", "홍순헌", "", "1963"), "1963-01-01", "홍순헌(洪淳憲, 1963년 3월 18일~)은") == {"19630318"}, "연도만 알면 위키백과로 보충")
check(I.full_births(row("wd-Q6", "홍순헌", "", "1964"), "1964-01-01", "홍순헌(洪淳憲, 1963년 3월 18일~)은") == set(), "연도가 어긋나면 쓰지 않는다")

members = [{"id": "A", "name": "박지원", "birth_year": "1942", "terms": [[14, "민주당"], [20, "국민의당"]]},
           {"id": "B", "name": "박지원", "birth_year": "1987", "terms": [[22, "더불어민주당"]]}]
seats = {r["id"]: r for r in [row("wd-Q7", "박지원", "대한민국의 정치인", "1942", assembly={"id": "A"}),
                              row("p-7", "박지원", "국민의당 제20대 국회의원"), row("p-8", "박지원", "더불어민주당 제22대 국회의원"),
                              row("p-9", "박지원", "정치인")]}
check(I.assembly_duplicates(seats, members) == {"p-7": "wd-Q7"}, "대수·정당이 한 의원으로 정해질 때만 합친다")

import import_bio_events as M  # noqa: E402

mayor = row("wd-Q9", "이강덕", "대한민국의 정치인", "1962")
WIN = "제8회 지방선거 구·시·군의 장 당선 · 경상북도 포항시 (국민의힘)"
rosters = {"이강덕": {WIN: ["19620210"]}}
win = ["2022", WIN, "election", "정치 활동", "", "중앙선거관리위원회 (제8회 지방선거 당선인 명부)", "", None]
other = ["2022", "제8회 지방선거 구·시·군의원 당선 · 어딘가 (무소속)", *win[2:]]
shards, _ = M.build({}, set(), {"wd-Q9": mayor}, rosters, {"wd-Q9": [win, other]})
kept = [r[1] for part in shards.values() for rows in part.values() for r in rows]
check(kept == [WIN], "상류에서 빠져도 본인 확인을 통과한 지난 이력은 남고, 통과하지 못한 줄은 버린다")

# 이름만 보고 옮겨 온 생년월일·정당
WIN9 = "제9회 지방선거 구·시·군의원 당선 · 경기도 수원시자선거구 (더불어민주당)"
members = [{"name": "이용호", "birth_year": "1933", "ages": [11, 12], "party": "민주정의당"},
           {"name": "이용호", "birth_year": "1960", "ages": [20, 21], "party": "무소속"},
           {"name": "임수경", "birth_year": "1968", "ages": [19], "party": "민주통합당"},
           {"name": "장준익", "birth_year": "1935", "ages": [14], "party": "민주당"}]
people = I.official_people({"윤일영": {WIN9: ["19830809"]}, "문인": {"제8회 지방선거 구·시·군의 장 당선 · 광주광역시 북구 (더불어민주당)": ["19581108"]}},
                           members, [("이용호", "1960-03-20"), ("임수경", "1968-11-06")])


def lent(pid, name, desc, birth, summary, category="culture", org="", facts=()):
    profile = row(pid, name, desc, birth, category) | {"primary_org": org}
    found = I.borrowed_birth(profile, summary, people, facts)
    return found and I.return_borrowed(profile, found)


lee = lent("wd-Q11", "이용호", "무소속 제21대 국회의원", "1960-03-20", "이용호(李龍鎬, 1933년 10월 19일~2015년 3월 13일)는 대한민국의 정치인이다. 제11·12대 국회의원이다.", "politics")
check(lee and lee["birth_date"] == "1933" and not lee["description"], "11·12대 의원 이용호에게서 21대 의원 이용호의 생일과 직함을 걷는다")
check(not lent("wd-Q12", "이용호", "대한민국의 정치인", "1960-03-20", "이용호(1960년 3월 20일~)는 정치인이다. 제20·21대 국회의원이다.", "politics"), "생일의 진짜 주인은 그대로 둔다")
judge = lent("wd-Q13", "윤일영", "대한민국의 법조인 (1933–2022)", "1983-08-09", "윤일영(尹一泳, 1933년 9월 1일~2022년 5월 15일)은 대법관을 역임한 법조인이다.", "legal", "더불어민주당")
check(judge and judge["birth_date"] == "1933" and not judge["primary_org"], "별세한 대법관에게서 시의원의 생일과 정당을 걷는다")
scholar = lent("wd-Q14", "윤일영", "연구원", "1983-08-09", "", "science", "서울대학교")
check(scholar and scholar["birth_date"] == "" and scholar["primary_org"] == "서울대학교", "위키백과가 없으면 생년을 비우고 본인 소속은 남긴다")
check(not lent("wd-Q15", "윤일영", "연구원", "1983-05-01", "", "science"), "해만 같고 정당이 옮겨 오지 않았으면 우연으로 본다")
check(not lent("wd-Q16", "윤일영", "변호사", "1983-08-09", "", "legal", "더불어민주당", [["경기도 수원시의원"]]), "위키데이터 직위가 있으면 본인이다")
check(not lent("wd-Q17", "임수경", "대한민국의 정치인", "1968-11-06", "임수경(林琇卿, 1967년 11월 6일 ~ )은 사회운동가이다.", "politics", "민주통합당"), "호적과 한 해 다른 본인은 그대로 둔다")
check(not lent("wd-Q18", "문인", "대한민국의 정치인", "1958-11-08", "문인(文寅, 1953년 8월 3일~)은 제17대 광주광역시 북구청장이다.", "politics"), "위키백과가 같은 단체장을 설명하면 본인이다")
check((lent("wd-Q19", "장준익", "대한민국의 정치인", "1954-07-10", "장준익(1935년 4월 21일~)은 제14대 국회의원을 지냈다.", "politics", "민주당") or {}).get("birth_date") == "1935", "국회 원장과 위키백과가 같은 해라고 하면 그 해로 바로잡는다")

# 직함까지 함께 옮겨 와 정치인으로 보이던 드라마 작가 이현(위키데이터 Q126684372)
people = I.official_people({"이현": {"제7회 지방선거 시·도의원 당선 · 부산광역시 부산진구제4선거구 (더불어민주당)": ["19860819"]}})
LENT = "더불어민주당 부산광역시 부산진구제4선거구 시·도의원"
drama = lent("wd-Q21", "이현", LENT, "1986-08-19", "이현은 대한민국의 텔레비전 드라마 작가이다.", "culture", "더불어민주당")
check(drama and not (drama["birth_date"] or drama["description"] or drama["primary_org"]), "드라마 작가 이현에게서 부산시의원의 생일·직함·정당을 걷는다")
check(not lent("wd-Q22", "이현", LENT, "1986-08-19", "이현(李玄, 1986년 8월 19일~)은 대한민국의 정치인이다.", "politics", "더불어민주당"), "시의원 이현 본인은 그대로 둔다")
check(not lent("wd-Q23", "이현", LENT, "1986-08-19", "", "politics", "더불어민주당"), "위키백과가 없으면 직함을 근거로 본인으로 본다")

# 한 글이 동명이인 여럿을 소개하면 본인 부분만 싣는다
PAIR = {"t": "이양재", "s": "이양재(李亮載, 1955년 6월 15일 ~ 생존)은 대한민국의 서지학자이다. 경기도 포천 출신이다. 이양재(李良在, 1959년 3월 15일 ~ )은 대한민국의 제8·9대 충청북도 괴산군의원이다.",
        "i": {"birth": "1959년 3월 15일"}, "x": {"career": ["감물면 주민자치위원"]}}
mine = I.own_article("이양재", "1959", PAIR)
check(mine["s"].startswith("이양재(李良在, 1959년") and "서지학자" not in mine["s"] and mine["x"] == PAIR["x"], "괴산군의원 이양재에게는 본인 소개와 본인 경력만 남는다")
other = I.own_article("이양재", "1955-06-15", PAIR)
check("서지학자" in other["s"] and "괴산군" not in other["s"] and not other.get("x"), "서지학자 이양재에게 군의원의 경력이 붙지 않는다")
check(I.own_article("이양재", "1971", PAIR) == {}, "생년이 맞는 소개가 없으면 싣지 않는다")
check(I.own_article("최봉", "1923", {"s": "최봉이라는 동명이인은 다음과 같다."}) == {}, "동명이인 목록은 인물 소개로 싣지 않는다")
for name, birth, text in (("이용호", "1960", "이용호(李龍鎬, 1933년 10월 19일~2015년 3월 13일)는 정치인이다."), ("김종건", "1969", "김종건(金鍾建, 1969년 5월 10일~)은 축구 선수이다. 동명이인의 축구 선수 1964년생 김종건이 있다."),
                          ("김반디", "", "김반디(본명: 박경수)는 드라마 작가이다. 동명이인인 작가로 인해 예명으로 활동한다.")):
    one = {"s": text, "x": {"career": ["경력"]}}
    check(I.own_article(name, birth, one) is one, f"한 사람을 다루는 글은 손대지 않는다: {name}")

# 국회 원장이 100년 뒤로 적은 1800년대생
cho = I.with_century({"name": "조소앙", "birth_year": "1987", "ages": [2], "party": "사회당"})
check(cho["birth_year"] == "1887" and cho["listed"] == "1987", "2대 의원 조소앙의 1987년을 1887년으로 바로잡는다")
check(I.with_century({"name": "가", "birth_year": "1997", "ages": [22]})["birth_year"] == "1997", "22대 의원의 1997년은 그대로 둔다")
check(I.with_century({"name": "홍순영", "birth_year": "1967", "ages": []}, True)["birth_year"] == "", "100년을 빼도 맞지 않으면 비운다")
check(I.with_century({"name": "손세일", "birth_year": "1935", "ages": []})["birth_year"] == "1935", "대수를 모르는 의원의 생년은 건드리지 않는다")
people = I.official_people({}, [I.with_century({"name": "김태희", "birth_year": "1999", "ages": [2], "party": "무소속"})])
writer = lent("wd-Q20", "김태희", "대한민국의 텔레비전 드라마 작가", "1999-00-00", "", "culture", "무소속")
check(writer and not writer["birth_date"] and not writer["primary_org"], "드라마 작가 김태희에게서 2대 의원의 생년과 소속을 걷는다")

# 100년 뒤로 적힌 생일 때문에 본인의 당선 줄이 빠지지 않는다
OPEN = "열린국회정보(국회 공개 API)"
rows = [["1952", "제2대 국회의원 당선 · 민주국민당 · 전남 순천 (지역구)", "election", "정치 활동", "", OPEN, "https://open.assembly.go.kr/", None],
        ["1996", "출생 (1996    )", "birth", "출생·성장", "1996     출생", OPEN, "https://open.assembly.go.kr/", None]]
seat = {"id": "wd-Q12587955", "name": "김양수", "birth_date": "1896", "assembly": {"id": "N3A93759", "ages": [2]}}
kept = I.own_events(seat, I.century_births(seat, rows), {})
check(len(kept) == 2 and kept[1][0] == "1896" and "1996" not in str(kept), "2대 의원 김양수의 당선 줄이 남고 생일은 1896년이 된다")
namesake = {"id": "wd-Q30", "name": "김양수", "birth_date": "1896"}
check(not I.own_events(namesake, I.century_births(namesake, rows), {}), "국회 원장이 연결되지 않은 동명이인에게는 붙지 않는다")

# 당선 연도: 원본은 22대를 2032년으로 적었다
check([I.general_election(n) for n in (1, 2, 5, 9, 12, 13, 16, 21, 22)] == [1948, 1950, 1960, 1973, 1985, 1988, 2000, 2020, 2024], "대수별 총선 연도가 맞다")
win = lambda year, term: [year, f"제{term}대 국회의원 당선 · 가당 · 서울 (지역구)", "election", "정치 활동", "", OPEN, "", None]
nec = ["2024-04-10", "제22대 총선 국회의원 당선 · 서울 (가당)", "election", "정치 활동", "", "중앙선거관리위원회", "", None]
fixed = I.election_years([win("1952", 2), win("2032", 22), nec])
check([row[0] for row in fixed] == ["1950", "2024-04-10"], "총선 연도로 바로잡고 선관위 줄과 겹치면 하나만 남긴다")

print("all politician duplicate checks passed" if not fails else f"{fails} failed")
sys.exit(bool(fails))
