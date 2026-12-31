#!/usr/bin/env python3
"""이름만 같은 사람의 이력·정당이 다른 사람 프로필에 붙는 것을 막는 공통 검사.

2026-12-22 사고: 영화감독 김기덕(wd-Q212990, 1960년생)에게 정치인 김기덕(wd-Q97199944, 1954-12-26생)의
지방선거 당선 이력이 표시됐다. 뉴스보드 인물사전(people_bio)이 위키데이터 ID 항목에 이름만 보고 전기를 복사해 두었고,
렛츠피플은 'ID 가 같으면 같은 사람'이라 믿고 그대로 가져왔다. ID 는 그릇의 주인일 뿐, 내용의 주인을 증명하지 않는다.

그래서 이력 한 줄마다 그 줄이 이 사람의 것이라는 근거를 따로 확인한다. 근거가 없으면 싣지 않는다.
  1. 출처 링크가 바로 이 사람의 위키데이터 ID 이면 싣는다. 다른 ID 이면 싣지 않는다.
  2. 선관위 당선 이력은 당선인 명부의 (이름·선거·선거구·정당) 행에 적힌 생년월일이 프로필과 맞아야 싣는다.
     생년월일이 완전히 같거나, 연도까지만 알 때는 정치 분야 프로필이어야 한다.
  3. 그 밖의 이력은 묶음 안의 '출생' 줄이 프로필 생년과 맞을 때만 싣는다.
     손으로 정리한 유명인 약력은 CURATED 에 적은 ID 에만 싣는다.
  4. 이름만으로 모은 줄(판결 보도·기자 목록·기사 언급)은 위키데이터 프로필에 싣지 않는다.
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

WINNERS = Path(__file__).resolve().parents[1] / "data" / "nec" / "local_winners.json.gz"
OWN_ID = re.compile(r"wikidata\.org/wiki/(Q\d+)$")
YEAR = re.compile(r"(?<!\d)(1[5-9]\d{2}|20\d{2})(?!\d)")
ELECTION_YEARS = {"제7회 지방선거": "2018", "제8회 지방선거": "2022", "제9회 지방선거": "2026"}
ROSTER = "당선인 명부"
NAME_JOINED = ("공판 기록", "기자홈", "공식 기자 프로필", "언론 보도 아카이브", "오늘의 이슈")
# 손으로 정리한 유명인 약력(출처가 '공적 …'으로 시작)의 진짜 주인. 생년이 없어 이름으로 복사되면 가려낼 수 없으므로 ID 로 못박는다.
CURATED_SOURCE = "공적 "
CURATED = {"wd-Q317521": "일론 머스크", "wd-Q21001": "문재인", "wd-Q16090635": "윤석열", "wd-Q305177": "젠슨 황",
           "wd-Q624109": "이재용(삼성전자)", "wd-Q12616590": "조국", "wd-Q5116286": "정의선", "wd-Q97199071": "한동훈",
           "wd-Q84040": "최태원", "wd-Q12587446": "김범수(카카오)", "wd-Q12613095": "이해진", "wd-Q12585346": "구광모"}
POLITICAL = {"politics", "political", "politics_policy", "politicians", "정치·행정", "정계·관료", "고위 공직자·관료"}
POLITICAL_TEXT = re.compile(r"정치인|국회의원|시의원|도의원|구의원|군의원|기초의원|광역의원|시장|군수|구청장|도지사|politician", re.I)


def base_name(name) -> str:
    """'김기덕 (1954년)' → '김기덕'"""
    return re.sub(r"\s*\([^()]*\)\s*$", "", str(name or "")).strip()


def day(value) -> str:
    """생년월일을 숫자 8자리로. 연도만 알면 4자리, 모르면 빈 값(‘-01-01’은 연도만 아는 값의 자리표시)."""
    digits = re.sub(r"\D", "", str(value or "")[:10])
    if len(digits) == 8 and not digits.endswith(("0101", "0000")):
        return digits
    return digits[:4] if len(digits) >= 4 else ""


def roster_index(elections) -> dict:
    """선관위 당선인 파일들 → {이름: {이력 제목: [생년월일…]}}"""
    out: dict = {}
    for election in elections:
        for row in election.get("rows") or []:
            if len(row) < 7 or not row[0]:
                continue
            title = f"{election['name']} {row[2]} 당선 · {row[3]} {row[4]} ({row[1]})"
            births = out.setdefault(row[0], {}).setdefault(title, [])
            if row[6] and row[6] not in births:
                births.append(row[6])
    return out


def load_roster(path=WINNERS) -> dict:
    return json.loads(gzip.decompress(Path(path).read_bytes()))["winners"] if Path(path).exists() else {}


def political(profile) -> bool:
    if {profile.get("category"), profile.get("category_kr")} & POLITICAL:
        return True
    return bool(POLITICAL_TEXT.search(profile.get("description") or ""))


def same_birth(profile, birth) -> bool:
    """명부 생년월일이 이 프로필의 것인가. 둘 다 날짜까지 알면 날짜가 같아야 한다."""
    mine, other = day(profile.get("birth_date")), day(birth)
    if not mine or not other or not (political(profile) or not str(profile.get("id", "")).startswith("wd-")):
        return False
    return mine == other if len(mine) == len(other) == 8 else mine[:4] == other[:4]


def winner_ok(profile, title, roster) -> bool:
    births = roster.get(base_name(profile.get("name")), {}).get(title) or []
    if not str(profile.get("id", "")).startswith("wd-"):
        # 옛 항목의 생년월일은 이름만 보고 채운 값이라 근거가 아니다(셀트리온 서정진에 순천시의원의 생일,
        # 충북지사 김영환에 고양시 국회의원의 생일). 설명에 적힌 직책이 명부에서 가리키는 사람의 이력만 싣는다.
        dates = described_births(profile, roster)
        return len(dates) == 1 and bool(dates & set(births))
    return any(same_birth(profile, birth) for birth in births)


ASSEMBLY_WIN = re.compile(r"제(\d+)대 국회의원 당선")


PARTY_LINE = {"더불어민주당": "민주", "민주당": "민주", "통합민주당": "민주", "민주통합당": "민주", "새정치민주연합": "민주", "대통합민주신당": "민주", "열린우리당": "민주", "새천년민주당": "민주",
              "한나라당": "국힘", "새누리당": "국힘", "자유한국당": "국힘", "미래통합당": "국힘", "국민의힘": "국힘",
              "민주노동당": "진보", "통합진보당": "진보", "진보신당": "진보", "정의당": "진보", "노동당": "진보", "민중당": "진보", "진보당": "진보"}


def candidate_ok(profile, rows) -> bool:
    """후보 등록 자료가 이 사람 것인가. 이름과 출생연도만으로 이은 자료라 학교·지역·정당·경력 가운데 하나는 맞아야 한다.

    2026-12-24: 진천군의원 후보 이재명의 등록 자료가 대통령 이재명의 출마 이력으로 공개됐다(둘 다 1963년생으로 적혀 있었다).
    대조할 기록이 아무것도 없는 프로필은 이름·출생연도·정치 분야가 모두 하나로 정해진 수집 규칙을 그대로 따른다.
    """
    squash = lambda text: re.sub(r"\s", "", str(text or ""))
    wiki = profile.get("wiki") or {}
    schools = "".join(map(squash, profile.get("educations") or []))
    parties = [row.get("name") if isinstance(row, dict) else row for row in profile.get("party") or []]
    parties = {re.sub(r"\s*\(.*", "", str(name or "")) for name in parties}
    places = [row for row in profile.get("positions") or [] if isinstance(row, dict)]
    known = squash(" ".join(map(str, [*(f"{r.get('role') or ''} {r.get('detail') or ''}" for r in places), profile.get("primary_org") or "",
                                      profile.get("description") or "", wiki.get("s") or "", json.dumps(wiki.get("x") or {}, ensure_ascii=False)])))
    lines = {PARTY_LINE.get(name, name) for name in parties - {""}}
    for row in rows:
        school = re.match(r"[가-힣A-Za-z]+?(?:대학교|고등학교|대학)", squash(row.get("edu")))
        place = re.match(r"[가-힣]{2,}?(?:특별자치도|특별시|광역시|시|군|구|도)", row.get("w") or "")
        words = [w for key in ("c1", "c2") for w in re.findall(r"[가-힣]{4,}", re.sub(r"\(.*?\)", " ", row.get(key) or "")) if w not in ("국회의원", "더불어민주당", "자유한국당")]
        if (school and school.group(0) in schools + known) or (place and place.group(0) in known) \
                or PARTY_LINE.get(row.get("j"), row.get("j")) in lines - {"무소속"} or any(w in known for w in words):
            return True
    return not (schools or lines or places or wiki.get("s"))


def general_election(term: int) -> int:
    """제N대 국회의원 총선거가 치러진 해."""
    return FIRST_TERM_YEAR.get(term) or 1988 + 4 * (term - 13)


def election_years(rows) -> list:
    """국회 자료에서 옮긴 '제N대 국회의원 당선' 줄은 연도가 1944+4N 으로 계산돼 모두 틀렸다(22대가 2032년). 그 대수의 총선 연도로 바로잡는다.
    같은 대수의 총선 당선이 선관위 자료(선거일까지 있음)로도 있으면 그 줄만 남긴다."""
    dated = {m[1] for row in rows if (m := re.match(r"제(\d+)대 총선 국회의원 당선", str(row[1])))}
    out = []
    for row in rows:
        match = ASSEMBLY_WIN.match(str(row[1])) if str(row[5]).startswith("열린국회정보") else None
        if match and match[1] in dated:
            continue
        if match:   # 재·보궐 여부는 이 자료에 없어 총선 연도임을 설명에 밝힌다
            year = str(general_election(int(match[1])))
            row = [year, row[1], row[2], row[3], f"제{match[1]}대 총선 {year}년 · 재·보궐선거나 승계로 들어온 의원은 실제 임기 시작이 더 늦습니다", *row[5:]]
        out.append(row)
    return out


def century_births(profile, rows) -> list:
    """국회 원장이 연결된 의원의 이력에서, 국회 자료가 100년 뒤로 적은 생일 줄을 바로잡는다(김양수 1896 → 1996). 다른 줄은 그대로 둔다."""
    year = str(profile.get("birth_date") or "")[:4]
    if not profile.get("assembly") or not year.isdigit():
        return rows
    wrong = str(int(year) + 100)
    return [[*(str(cell).replace(wrong, year) if i in (0, 1, 4) else cell for i, cell in enumerate(row))]
            if row[2] == "birth" and str(row[0])[:4] == wrong and str(row[5]).startswith("열린국회정보") else row for row in rows]


def own_events(profile, rows, roster) -> list:
    """rows = [[날짜, 제목, 유형, 단계, 설명, 출처, 링크, …], …] 중 이 프로필의 것으로 확인된 줄만."""
    pid = str(profile.get("id") or "")
    canonical = pid.startswith("wd-")
    mine = day(profile.get("birth_date"))[:4]
    births = [str(row[0] or "") or " ".join(YEAR.findall(str(row[1]))) for row in rows if row[2] == "birth"]
    anchored = bool(mine) and any(mine == day(b)[:4] for b in births)
    only_names = all(any(word in str(row[5]) for word in NAME_JOINED) for row in rows)
    kept = []
    for row in rows:
        source = str(row[5] or "")
        linked = OWN_ID.search(str(row[6] or ""))
        if ROSTER in source:
            ok = winner_ok(profile, row[1], roster)
        elif any(word in source for word in NAME_JOINED):
            ok = not canonical and only_names
        elif canonical and source.startswith(CURATED_SOURCE):
            ok = pid in CURATED
        elif linked and canonical:
            ok = linked.group(1) == pid[3:]
        elif row[2] == "birth":
            ok = bool(mine) and day(row[0])[:4] == mine
        else:
            ok = anchored if canonical or births else True
        if ok:
            kept.append(row)
    return kept


def roster_events(profile, roster) -> list:
    """명부에서 이름과 생년월일(날짜까지)이 모두 같은 정치 분야 프로필의 당선 이력. 뉴스보드 복사본에 기대지 않는다."""
    canonical = str(profile.get("id", "")).startswith("wd-")
    if canonical and len(day(profile.get("birth_date"))) != 8:
        return []
    rows = []
    for title, births in (roster.get(base_name(profile.get("name"))) or {}).items():
        name = next((n for n in ELECTION_YEARS if title.startswith(n)), "")
        if name and (any(len(day(b)) == 8 and same_birth(profile, b) for b in births) if canonical else winner_ok(profile, title, roster)):
            rows.append([ELECTION_YEARS[name], title, "election", "정치 활동", "", f"중앙선거관리위원회 ({name} {ROSTER})", "https://info.nec.go.kr/", None])
    return rows


def bundle_events(profile, rows, roster) -> list:
    """뉴스보드 인물 묶음(data/nbp)의 이력. 뉴스보드가 ID 로 확인한 줄(국회 원장·검수 약력)은 두고, 이름으로 샌 줄만 뺀다."""
    pid, kept = str(profile.get("id") or ""), []
    for row in rows:
        source, linked = str(row[5] or ""), OWN_ID.search(str(row[6] or ""))
        if ROSTER in source:
            ok = winner_ok(profile, row[1], roster)
        elif any(word in source for word in NAME_JOINED) or source.startswith("열린국회정보"):
            ok = False
        elif source.startswith(CURATED_SOURCE):
            ok = pid in CURATED
        else:
            ok = not linked or linked.group(1) == pid[3:]
        if ok:
            kept.append(row)
    return kept


COURT = re.compile(r"(?:대법원|헌법재판소|고등법원|지방법원|고법|지법|지원)$")
COURT_JOB = re.compile(r"판사|법관|재판관|대법|헌법재판|법조|법률|사법|변호사|judge|jurist|lawyer", re.I)
PRESS = re.compile(r"(?:경제|일보|신문|뉴스|투데이|타임스)$")
PRESS_JOB = re.compile(r"기자|언론|방송인|앵커|아나운서|논설|발행인|신문|경영|기업|사업가|journalist|reporter|publisher", re.I)
COMPANY_OWNER = {"카카오": "wd-Q12587446", "삼성전자": "wd-Q624109", "대한민국 정부": "wd-Q12612463"}


def party_owners(roster, members=()) -> dict:
    """{정당: {이름: {생년…}}} — 선관위 명부와 국회 원장에 실제로 적힌 소속."""
    out: dict = {}
    for name, titles in roster.items():
        for title, births in titles.items():
            party = title.rsplit("(", 1)[-1].rstrip(")")
            out.setdefault(party, {}).setdefault(name, set()).update(b[:4] for b in births)
    for member in members:
        terms = [term[1] for term in member.get("terms") or [] if len(term) > 1]
        for party in re.split(r"[/,·]", "/".join(str(p) for p in [member.get("party"), *terms] if p)):
            if party.strip():
                out.setdefault(party.strip(), {}).setdefault(member["name"], set()).add(str(member.get("birth_year") or ""))
    return out


def borrowed_org(profile, owners) -> bool:
    """이 프로필의 소속(primary_org)이 동명이인에게서 온 값인가. 인물사전은 이름만 보고 정당·법원·언론사를 적었다."""
    org, pid = profile.get("primary_org") or "", str(profile.get("id") or "")
    if not org or any(row.get("org") == org for row in profile.get("affiliations") or []):
        return False
    jobs = " ".join([profile.get("description") or "", *(profile.get("occupations") or [])])
    if org in COMPANY_OWNER:
        return pid != COMPANY_OWNER[org] and base_name(profile.get("name")) in ("김범수", "이재용", "이재명")
    if org in owners:
        if (any(row.get("name") == org for row in profile.get("party") or [])
                or org in str((profile.get("assembly") or {}).get("party") or "")
                or any(row.get("j") == org for row in profile.get("elections") or [])):
            return False
        years = owners[org].get(base_name(profile.get("name")), set())
        mine = day(profile.get("birth_date"))[:4]
        if mine and mine in years:
            return False
        return bool(years) or not political(profile)   # 정치인은 실제 주인이 따로 있을 때만 지운다
    if COURT.search(org):
        return not COURT_JOB.search(jobs)
    return bool(PRESS.search(org)) and not PRESS_JOB.search(jobs)


# ── 이름만 보고 옮겨 온 생년월일·정당 되돌리기 ─────────────────────────────────
#
# 원장의 위키데이터 항목 중 생년월일이 비어 있던 사람에게 이름이 같은 국회의원·지방의원의 생년월일과 정당이 채워져 있었다
# (2022년에 별세한 대법관 윤일영에게 수원시의원의 생일과 정당, 11·12대 의원 이용호에게 20·21대 의원 이용호의 생일).
# 생일까지 함께 옮겨 와서 '생년이 맞는다'는 검사를 통과했다. 그래서 생일 자체가 남의 것인지를 먼저 가린다.
OFFICIAL_BIRTH = ("열린국회정보", "중앙선거관리위원회 선거정보")
PUBLIC_LIFE = re.compile(r"정치|의원|대통령|총리|장관|시장|군수|구청장|도지사|교육감|위원장|politic|minister|president|governor|mayor", re.I)
WIKI_YEAR = re.compile(r"(?<!\d)(1\d{3}|20[0-2]\d)년")
TERMS = re.compile(r"제?\s*((?:\d+\s*[·,.~\-]\s*)*\d+)\s*대\s*(?:대한민국\s*)?국회의원")


FIRST_TERM_YEAR = {1: 1948, 2: 1950, 3: 1954, 4: 1958, 5: 1960, 6: 1963, 7: 1967, 8: 1971, 9: 1973, 10: 1978, 11: 1981, 12: 1985}


def with_century(member, founding=False) -> dict:
    """국회 원장은 1800년대생 의원의 출생연도를 100년 뒤로 적었다(조소앙 1887년생이 1987년생). 당선 때 만 25세가 안 되는 값은
    100년을 빼서 맞으면 바로잡고(listed = 원장에 적힌 연도), 그래도 맞지 않으면 비운다.
    founding = 공식 자료에 '제헌'으로 적힌 의원(원장에는 대수가 비어 있다). 대수를 모르면 손대지 않는다."""
    year = str(member.get("birth_year") or "")
    first = FIRST_TERM_YEAR.get(min((int(age) for age in member.get("ages") or []), default=1 if founding else 0))
    if not first or not year.isdigit() or first - int(year) >= 25:
        return member
    fixed = int(year) - 100
    return {**member, "birth_year": str(fixed) if 25 <= first - fixed <= 80 else "", "listed": year}


def load_members(data) -> list:
    """국회 원장의 의원 전부(출생연도의 세기 오기를 바로잡은 값)."""
    official = data / "official" / "assembly.json"
    rows = json.loads(official.read_text(encoding="utf-8"))["sets"].get("members_all") or [] if official.exists() else []
    founding = {row["NAAS_CD"] for row in (rows.get("rows") or [] if isinstance(rows, dict) else rows) if row.get("GTELT_ERACO") == "제헌"}
    out = []
    for path in sorted((data / "assembly").glob("[0-9a-f][0-9a-f].json")):
        found = json.loads(path.read_text(encoding="utf-8")).get("members") or {}
        out += [with_century(member, member.get("id") in founding) for member in (found.values() if isinstance(found, dict) else found)]
    return out


def official_people(roster, members=(), dated=()) -> dict:
    """{이름: [{days, year, parties, terms, areas}]} — 명부와 국회 원장에 실제로 있는 사람들.
    dated = (이름, 생년월일) — 뉴스보드가 국회·선관위 원문에서 옮긴 날짜. 국회 원장에는 연도만 있어 날짜를 여기서 채운다."""
    days: dict = {}
    for name, value in dated:
        if len(day(value)) == 8:
            days.setdefault(name, set()).add(day(value))
    out: dict = {}
    for name, titles in roster.items():
        for title, births in titles.items():
            area = title.split(" · ", 1)[-1].rsplit(" (", 1)[0]
            for birth in births:
                rows = out.setdefault(name, [])
                row = next((r for r in rows if birth in r["days"]), None)
                if not row:
                    row = {"days": {birth}, "year": birth[:4], "parties": set(), "terms": set(), "areas": set()}
                    rows.append(row)
                row["parties"].add(title.rsplit("(", 1)[-1].rstrip(")"))
                row["areas"].update(part for part in re.findall(r"[가-힣]{1,4}(?:시|군|구)", re.sub(r"[가-힣]?선거구|제\d+선거구", "", area)) if not part.endswith(("특별시", "광역시", "자치시")))
                if match := SEAT_TITLE.match(title):
                    row["terms"].add(int(match[1]))
    for member in members:
        year = str(member.get("birth_year") or "")
        rows = out.setdefault(member["name"], [])
        terms = {int(age) for age in member.get("ages") or []}
        row = next((r for r in rows if r["year"] == year and r["terms"] & terms), None)
        if not row:
            row = {"days": set(), "year": year, "parties": set(), "terms": set(), "areas": set()}
            rows.append(row)
        row["terms"] |= terms
        if member.get("listed"):
            row.setdefault("listed", set()).add(member["listed"])
        row["days"] |= {value for value in days.get(member["name"], ()) if value[:4] in (year, member.get("listed"))}
        for party in [member.get("party"), *[t[1] for t in member.get("terms") or [] if len(t) > 1]]:
            row["parties"].update(part.strip() for part in re.split(r"[/,·]", str(party or "")) if part.strip())
    return out


def wiki_terms(text) -> set:
    found = set()
    for group in TERMS.findall(str(text or "")):
        for part in re.split(r"[·,.]", group):
            ends = [int(n) for n in re.findall(r"\d+", part)]
            found.update(range(ends[0], ends[-1] + 1) if len(ends) == 2 and ends[0] < ends[1] <= 30 else ends)
    return found


def wiki_year(name, summary) -> str:
    """위키백과 첫 문장 '이용호(李龍鎬, 1933년 10월 19일~…)'의 출생연도. 그룹·동음이의 문서면 빈 값."""
    text = str(summary or "")
    match = re.match(re.escape(base_name(name)) + r"\s*\((.*?)\)\s*(?:은|는|이|가)?", text)
    if not match:
        return ""
    year = WIKI_YEAR.search(match[1])
    return year[1] if year else ""


BORROWED_OFFICE = re.compile(r"제\d+대 국회의원|선거구|구·시·군의 장|시·도지사|(?:광역|기초)의원\(비례\)")


def borrowed_birth(profile, summary, people, facts=()):
    """이 프로필의 생년월일이 이름이 같은 다른 공직자의 것이면 {"birth": 바로잡은 연도 또는 "", "owner": 진짜 주인}, 아니면 None.

    summary = 이 위키데이터 항목에 이어진 위키백과 첫 문단, facts = 같은 항목의 위키데이터 직위·정당 이름.
    '연도만 일치'는 우연일 수 있어 정당까지 함께 옮겨 왔을 때만 근거로 쓴다."""
    value = day(profile.get("birth_date"))
    rows = people.get(base_name(profile.get("name"))) or []
    if not str(profile.get("id") or "").startswith("wd-") or not value or not rows:
        return None
    text, terms, year = str(summary or ""), wiki_terms(summary), wiki_year(profile.get("name"), summary)
    org = profile.get("primary_org") or ""
    if year and year == value[:4]:
        return None   # 위키백과도 같은 해라고 한다
    if year and terms:   # 위키백과와 국회 원장이 같은 사람·같은 해라고 하면 그 해가 맞다
        own = [r for r in rows if r["year"] == year and r["terms"] & terms]
        if own:
            return {"birth": year, "owner": next((r for r in rows if value in r["days"]), None)}
    said = " ".join([str(profile.get("description") or ""), text, *map(str, facts),
                     *(str(job) for job in profile.get("occupations") or [] if not OFFICE.search(str(job)))])
    if text and BORROWED_OFFICE.search(str(profile.get("description") or "")):
        # 설명 칸의 의원 직함도 생일과 함께 옮겨 온 것일 수 있다(드라마 작가 이현에게 부산시의원 이현의 직함). 직함을 빼고 판단한다.
        profile = {**profile, "description": ""}
        said = " ".join([text, *map(str, facts), *(str(job) for job in profile.get("occupations") or [] if not OFFICE.search(str(job)))])
    politician = political(profile) or bool(PUBLIC_LIFE.search(said))
    for row in rows:
        exact, same_year = len(value) == 8 and value in row["days"], value[:4] == row["year"]
        exact = exact or value[:4] in row.get("listed", ())   # 원장이 100년 뒤로 적은 연도까지 같으면 우연이 아니다
        moved_party = bool(org) and org != "무소속" and org in row["parties"]
        if not (exact or (same_year and moved_party)):
            continue
        if terms & row["terms"] or any(area in text for area in row["areas"]):
            return None   # 위키백과가 바로 그 의원·단체장을 설명한다
        if politician and (not year or abs(int(year) - int(value[:4])) <= 2 or wiki_birth(profile.get("name"), text)[4:] == value[4:]):
            return None   # 본인인데 호적·음력 때문에 한두 해 다르게 적힌 정치인(임수경·조윤선·신익희)
        # 날짜까지 같을 때만 생일을 바꾼다. 해만 같으면 생일은 본인 것일 수 있어 정당만 걷는다.
        return {"birth": year if exact else profile["birth_date"], "owner": row}
    return None


def find_borrowed(raw_profiles, data) -> dict:
    """{프로필 id: borrowed_birth 결과}. data = 저장소의 data 폴더."""
    def people_of(folder):
        rows = {}
        for path in sorted((data / folder).glob("[0-9a-f][0-9a-f].json")):
            rows.update(json.loads(path.read_text(encoding="utf-8")).get("people", {}))
        return rows
    members, dated = load_members(data), []
    for path in sorted((data / "bio_events").glob("[0-9]*.json.gz")):
        for pid, rows in json.loads(gzip.decompress(path.read_bytes())).items():
            if pid in raw_profiles:
                dated += [(base_name(raw_profiles[pid].get("name")), row[0]) for row in rows
                          if row[2] == "birth" and str(row[5]).startswith(OFFICIAL_BIRTH)]
    people = official_people(load_roster(), members, dated)
    summaries, facts, out = people_of("wikipedia"), people_of("facts"), {}
    for pid, profile in raw_profiles.items():
        if not pid.startswith("wd-") or base_name(profile.get("name")) not in people:
            continue
        known = facts.get(pid) or {}
        found = borrowed_birth({"id": pid, **profile}, (summaries.get(pid) or {}).get("s"), people,
                               [*(known.get("pos") or []), *(known.get("party") or [])])
        if found:
            out[pid] = found
    return out


def return_borrowed(profile, found) -> dict:
    """남의 생년월일과 함께 옮겨 온 정당·직함을 걷어낸 새 프로필."""
    fixed, owner = {**profile, "birth_date": found["birth"]}, found["owner"] or {}
    if fixed.get("primary_org") in (owner.get("parties") or ()):
        fixed["primary_org"] = ""
    office = BORROWED_OFFICE
    if office.search(str(fixed.get("description") or "")) and owner:
        fixed["description"] = ""
    if owner and office.search(str(fixed.get("primary_role") or "")):
        fixed["primary_role"] = ""
    if owner:
        fixed["occupations"] = [job for job in fixed.get("occupations") or [] if not office.search(str(job))]
    return fixed


# ── 한 글이 동명이인 여럿을 소개할 때 ─────────────────────────────────────────
#
# 괴산군의원 이양재(1959년생)의 위키백과 글은 1955년생 서지학자 이양재부터 소개한다. 첫 문장을 그대로 실으면 남의 소개가 된다.
LISTING = re.compile(r"다음[^.]{0,20}(?:가리킨다|가리키는|같다|있다|있습니다)|동명이인(?:은|이 있다)|\(동명이인\)")
ENTRY_YEAR = re.compile(r"(?<!\d)(1[5-9]\d{2}|20[0-2]\d)\s*(?:년(?:\s*(\d{1,2})월\s*(\d{1,2})일)?|(?=[~∼]))")


def article_entries(name, summary) -> list:
    """글에서 이 이름으로 시작하는 소개들 [(시작 위치, 'YYYYMMDD'·'YYYY'·빈 값)]. 문장 안에서 다시 언급한 이름은 세지 않는다."""
    out = []
    for match in re.finditer(r"(?:^|(?<=[\s.]))" + re.escape(base_name(name)) + r"(?:\s?\(([^()]*)\)\s*(?:[은는]|:)|\s?(?:[은는]|:)\s)", str(summary or "")):
        year = ENTRY_YEAR.search(match[1] or "")
        out.append((match.start(), "" if not year else year[1] + (f"{int(year[2]):02d}{int(year[3]):02d}" if year[2] else "")))
    return out


def own_article(name, birth, rec) -> dict:
    """위키백과 자료(s 요약·i 인포박스·x 목록)에서 이 사람의 것만 남긴다. 동명이인 여럿을 다루는 글이 아니면 그대로 돌려준다.

    생년이 맞는 소개가 하나일 때만 그 문장을 쓰고, 가려낼 수 없으면 싣지 않는다. 인포박스와 경력·학력 목록은
    인포박스의 출생연도가 이 사람과 같을 때만 남긴다."""
    summary, mine = str((rec or {}).get("s") or ""), day(birth)
    entries = article_entries(name, summary)
    if not LISTING.search(summary[:60]) and len({date[:4] for _, date in entries if date}) < 2:
        return rec
    same = [i for i, (_, date) in enumerate(entries) if mine and date
            and (date == mine if len(date) == len(mine) == 8 else date[:4] == mine[:4])]
    out = {}
    if len(same) == 1:
        start = entries[same[0]][0]
        end = entries[same[0] + 1][0] if same[0] + 1 < len(entries) else len(summary)
        out["s"] = summary[start:end].strip()
    if mine and (box := re.search(r"\d{4}", str((rec.get("i") or {}).get("birth") or ""))) and box[0] == mine[:4]:
        out.update({key: rec[key] for key in ("i", "x") if rec.get(key)})
    return out


# ── 같은 정치인의 중복 페이지 찾기 ───────────────────────────────────────────
#
# 인물사전에서 온 옛 항목('더불어민주당 서울특별시 마포구제4선거구 시·도의원')은 생년이 없어 위키데이터 항목과 자동으로
# 합쳐지지 않는다. 이름만으로는 합치지 않는다. 옛 항목의 이름·정당·선거구·직함이 선관위 명부에서 한 사람의 생년월일로
# 정해지고, 그 날짜(연·월·일)가 정식 항목의 생년월일과 같을 때만 같은 사람으로 본다.
WINNER_TITLE = re.compile(r"^제\d+회 지방선거 (.+) 당선 · (.+) \(([^()]*)\)$")
SEAT_TITLE = re.compile(r"^제(\d+)대 총선 국회의원(?:\(비례\))? 당선 · (.+) \(([^()]*)\)$")
GOVERNOR = re.compile(r"^(\S+) (?:제+\d+대 )?(\S+?)(?:특별시장/도지사|도지사)$")
ASSEMBLY_TITLE = re.compile(r"^(\S+) 제(\d+)대 국회의원$")
WIKI_BIRTH = re.compile(r"^[^()]{2,12}\([^)]*?(\d{4})년 (\d{1,2})월 (\d{1,2})일")


def described_births(profile, roster) -> set:
    """설명 문구의 직책('국민의힘 충청북도도지사', '더불어민주당 제22대 국회의원')이 명부에서 가리키는 사람의 생년월일."""
    text = str(profile.get("description") or "").split(" | ")[0].strip()
    if match := GOVERNOR.match(text):
        text = f"{match[1]} {match[2]} 시·도지사"
    out = set()
    for title, births in (roster.get(base_name(profile.get("name"))) or {}).items():
        if match := WINNER_TITLE.match(title):
            office, area, party = match.groups()
            words = area.split(" ")
            areas = {area, words[0]} if len(words) == 2 and words[0] == words[1] else {area}
            if any(text == f"{party} {place} {office}".strip() for place in areas):
                out.update(births)
        elif (match := SEAT_TITLE.match(title)) and text in (f"{match[3]} 제{match[1]}대 국회의원", f"{match[3]} {match[2]} 국회의원"):
            out.update(births)
    return out


def wiki_birth(name, summary) -> str:
    """위키백과 첫 문장 '홍순헌(洪淳憲, 1963년 3월 18일~)은 …'의 생년월일. 제목 인물과 이름이 다르면 쓰지 않는다."""
    text = str(summary or "")
    match = WIKI_BIRTH.match(text)
    if not match or not text.startswith(base_name(name) + "("):
        return ""
    return f"{match[1]}{int(match[2]):02d}{int(match[3]):02d}"


def full_births(profile, source_birth="", summary="") -> set:
    """이 프로필의 날짜까지 아는 생년월일. 위키데이터가 연도만 알 때만 위키백과 첫 문장을 쓴다."""
    for value in (day(source_birth), day(profile.get("birth_date"))):
        if len(value) == 8:
            return {value}
    year, written = day(source_birth) or day(profile.get("birth_date")), wiki_birth(profile.get("name"), summary)
    return {written} if written and year and written[:4] == year[:4] else set()


def local_office_duplicates(profiles, births, roster, keep=()) -> dict:
    """{옛 항목 id: 정식 항목 id}. births = {정식 항목 id: 날짜까지 아는 생년월일 집합}."""
    by_name, out = {}, {}
    for pid, profile in profiles.items():
        if pid.startswith("wd-Q") and births.get(pid) and political(profile):
            by_name.setdefault(base_name(profile.get("name")), []).append(pid)
    for pid, profile in profiles.items():
        if not pid.startswith(("p-", "elite-")) or pid in keep:
            continue
        name = base_name(profile.get("name"))
        # 직함 칸이 아니라 설명 전체가 맞아야 한다: 셀트리온 서정진 항목의 직함 칸에는 순천시의원 서정진의 직함이 들어 있었다.
        dates = described_births(profile, roster)
        if len(dates) != 1 or len(day(next(iter(dates)))) != 8:
            continue
        year = day(profile.get("birth_date"))[:4]
        date = next(iter(dates))
        if year and year != date[:4]:
            continue
        same = [other for other in by_name.get(name, []) if date in births[other]]
        if same:
            # 위키데이터에 같은 사람이 두 번 등록된 경우 내용이 더 많은 쪽으로 보낸다.
            out[pid] = min(same, key=lambda other: (-sum(1 for v in profiles[other].values() if v), other))
    return out


def assembly_duplicates(profiles, members, keep=()) -> dict:
    """{옛 항목 id: 그 의원의 정식 항목 id}. 이름·대수·정당이 국회 원장에서 한 명으로 정해질 때만."""
    owner = {(p.get("assembly") or {}).get("id"): pid for pid, p in profiles.items() if p.get("assembly")}
    by_name: dict = {}
    for member in members:
        by_name.setdefault(member["name"], []).append(member)
    out = {}
    for pid, profile in profiles.items():
        match = ASSEMBLY_TITLE.match(profile.get("description") or "")
        if not match or profile.get("assembly") or pid in keep or not pid.startswith(("p-", "elite-")):
            continue
        party, age = match[1], int(match[2])
        hits = [m for m in by_name.get(profile.get("name"), [])
                if any(t[0] == age and party in re.split(r"[/,·]", str(t[1] or "")) for t in m.get("terms") or [] if len(t) > 1)]
        target = owner.get(hits[0]["id"]) if len(hits) == 1 else None
        year = day(profile.get("birth_date"))[:4]
        if target and target != pid and (not year or year == str(hits[0].get("birth_year") or "")):
            out[pid] = target
    return out


OFFICE = re.compile(r"(?:시·도의원|구·시·군의원|(?:광역|기초)의원\(비례\)|구·시·군의 장|시·도지사)$")


def drop_stray_office(profile) -> bool:
    """옛 항목의 직함 칸에만 지방선거 직함이 있고 설명은 다른 사람을 말하면, 직함과 함께 붙은 정당을 지운다."""
    role, description = str(profile.get("primary_role") or ""), str(profile.get("description") or "")
    if str(profile.get("id", "")).startswith("wd-") or not OFFICE.search(role) or not description or role in description:
        return False
    for key in ("primary_role", "primary_org"):
        profile.pop(key, None)
    profile["occupations"] = [job for job in profile.get("occupations") or [] if job != role]
    return True


def fold_official(base, other) -> None:
    """중복 항목에서 명부로 확인되는 것(정당·직함)만 넘긴다.

    학력·수상·가족·사진·위키 설명은 이름만 보고 붙은 다른 동명이인의 것일 수 있어 버린다."""
    broken = GOVERNOR.match(other.get("description") or "")   # '제제8대 부산광역시특별시장/도지사'처럼 깨진 문구는 넘기지 않는다
    for key in ("primary_org",) if broken else ("description", "primary_org", "primary_role"):
        if not base.get(key) and other.get(key):
            base[key] = other[key]
    role = other.get("primary_role") or ""
    if role and not broken and (other.get("description") or "").endswith(role):
        base["occupations"] = list(dict.fromkeys([*(base.get("occupations") or []), role]))[:8]
