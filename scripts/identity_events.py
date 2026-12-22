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
    return any(same_birth(profile, birth) for birth in births)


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
    if len(day(profile.get("birth_date"))) != 8:
        return []
    rows = []
    for title, births in (roster.get(base_name(profile.get("name"))) or {}).items():
        name = next((n for n in ELECTION_YEARS if title.startswith(n)), "")
        if name and any(len(day(b)) == 8 and same_birth(profile, b) for b in births):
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
