#!/usr/bin/env python3
"""동명이인 오탐을 막는 교차검증 장치.

뉴스 이름 하나와 공개 인물 프로필을 잇는 일은 "이름이 같다"만으로는 안 된다.
2026-12-05 세종 중학교 흉기살인 피의자 `김건학(35)` 기사가 가수 `이도`(본명 김건학,
1997년생)의 위키백과 문서로 연결되면서, 노래하는 사람이 살인 피의자로 보도 카드에
노출됐다. 이름이 같다는 이유로 잘못이 없는 사람이 범죄자가 되어서는 안 된다.

그래서 이 모듈은 이름 말고 다른 신호를 함께 본다.

* 기사와 위키 요약에 적힌 **나이·출생연도**(`35세`, `35살`, `1997년 7월 26일 ~`)
* 프로필의 **출생연도**와 **직업·분야**(가수·정치인·판사 …)
* 프로필의 **문서 제목**(예명 `이도`와 본명 `김건학`은 서로 다른 이름이다)

명예에 치명적인 말(살인·체포·기소·구속·마약·성범죄 …)이 붙은 기사는 위 신호 두 개
이상이 실제로 맞아떨어지고 충돌하는 신호가 없을 때만 프로필에 잇는다. 그 밖에는
`hold`로 보류해 프로필에 붙이지 않고, 보류 사유를 원장(`data/identity_holds.json`)에
남긴다. 사람이 원문을 확인해 동일 인물임을 확정한 건은
`data/identity_confirmations.json`에 적어 두면 그 판단을 따른다.

  from identity_guard import assess
  verdict = assess(entity_name, wiki, headlines, person)
  verdict["decision"]   # "link" | "hold"
  verdict["reasons"]    # 사람이 읽는 사유 목록

CLI로 오늘 수집분을 훑어 위험한 연결을 찾아볼 수도 있다.

  python3 scripts/identity_guard.py --audit          # 기본: 뉴스보드 today.json
  python3 scripts/identity_guard.py --audit --json   # 기계가 읽는 형태
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
HOLDS = DATA / "identity_holds.json"
CONFIRMATIONS = DATA / "identity_confirmations.json"
NEWS_DATA = "https://pyw31337.github.io/news/data/today.json"

# 명예에 치명적인 맥락. 하나라도 걸리면 "이름만 같다"로는 절대 잇지 않는다.
CRIME_TERMS = (
    "살인", "살해", "피의자", "피고인", "용의자", "체포", "구속", "기소", "송치", "영장",
    "실형", "징역", "유죄", "무죄", "선고", "재판", "법정", "횡령", "배임", "사기", " fraud",
    "성폭력", "성추행", "성매매", "몰카", "불법촬영", "마약", "대마", "필로폰", "음주운전",
    "폭행", "폭력", "협박", "스토킹", "신상공개", "흉기", "시신", "사체", "유기", "납치",
    "감금", "방화", "절도", "강도", "뇌물", "알선", "수뢰", "탈세", "조세포탈", "명의도용",
    "학폭", "학교폭력", "가정폭력", "아동학대", "데이트폭력", "강간", "추행", "음란",
)

# 기사에서 사람을 특정하는 직업·소속 표현. 프로필의 분야와 대조한다.
# '시장·대표·회장·감독·기자·경찰'처럼 뜻이 여러 갈래인 말은 넣지 않는다(시장=mart).
ROLE_WORDS = {
    "가수", "래퍼", "무용가", "아이돌", "배우", "탤런트", "모델", "연기자", "성악가", "작곡가",
    "작가", "소설가", "시인", "화가", "조각가", "건축가", "디자이너",
    "국회의원", "의원", "대통령", "총리", "장관", "차관", "도지사", "군수", "구청장",
    "당대표", "원내대표", "정치인", "공무원", "교사", "교수", "연구원", "과학자", "의사",
    "간호사", "약사", "판사", "검사", "변호사", "법조인", "선수", "코치", "기업인", "사업가",
    "CEO", "목사", "신부", "승려", "아나운서", "방송인", "유튜버", "스트리머",
}

AGE = re.compile(r"(?:만\s*)?(\d{1,2})\s*(?:세|살)")
# 나이는 이름에 괄호로 붙은 「김건학(35)」이나 이름 앞의 「35세 김건학」만 인정한다.
# 「젠슨 황 35세 사위」처럼 이름 뒤 숫자가 다른 사람을 가리키는 경우가 흔하기 때문이다.
AGE_AFTER = re.compile(r"^[\s\"'“”‘’]*[\(\[（]\s*(?:만\s*)?(\d{1,2})\s*(?:세|살)?\s*[\)\]）]")
AGE_BEFORE = re.compile(r"(?:만\s*)?(\d{1,2})\s*(?:세|살)\s*[\"'”’\)\]]*$")
AGE_PAREN = AGE_AFTER
AGE_BEFORE_PAREN = re.compile(r"[\(\[（]\s*(?:만\s*)?(\d{1,2})\s*(?:세|살)?\s*[\)\]）]\s*$")
# 기사 제목에서는 'YYYY년생'·'YYYY년 출생'만 생년으로 읽는다. '2024년-2025년' 같은
# 기간 표기를 출생연도로 오해하지 않기 위해서다.
BIRTH_TEXT = re.compile(r"(\d{4})\s*년\s*(?:생|출생)")
BIRTH_RANGE = re.compile(r"(\d{4})\s*년(?:\s*\d{1,2}\s*월(?:\s*\d{1,2}\s*일)?)?\s*(?:~|～|‐|-)")
BARE_YEAR = re.compile(r"\((\d{4})\s*년생\)|(\d{4})\s*년생")
PAREN = re.compile(r"\(([^()]{1,30})\)")
SPACE = re.compile(r"\s+")
AGE_TOLERANCE = 3  # 기사 나이는 만 나이·연 나이를 섞어 쓰므로 세 해까지는 같은 사람으로 본다.


def _text(*values) -> str:
    return SPACE.sub(" ", " ".join(str(value or "") for value in values)).strip()


def ages_in(text: str) -> list[int]:
    found = []
    for match in AGE.finditer(_text(text)):
        age = int(match.group(1))
        # '2세'는 대(代)를 뜻하는 말이라 나이로 읽지 않는다. 사람을 특정할 나이는 15세부터다.
        if 15 <= age <= 100:
            found.append(age)
    return found


def birth_years_in(text: str) -> list[int]:
    years = []
    for pattern in (BIRTH_TEXT, BIRTH_RANGE):
        for match in pattern.finditer(_text(text)):
            years.append(int(match.group(1)))
    for match in BARE_YEAR.finditer(_text(text)):
        years.append(int(match.group(1) or match.group(2)))
    return [year for year in years if 1800 <= year <= 2100]


# 직업은 이름이 같아도 분야가 다르면 다른 사람이다. 같은 가족으로 묶이는 말은
# 서로 대체 가능한 것으로 보고, 다른 가족끼리만 충돌로 본다.
ROLE_FAMILY = {
    "politics": {"국회의원", "의원", "대통령", "총리", "장관", "차관", "도지사", "군수",
                 "구청장", "당대표", "원내대표", "정치인", "공무원"},
    "culture": {"가수", "래퍼", "무용가", "아이돌", "배우", "탤런트", "모델", "연기자",
                "성악가", "작곡가", "작가", "소설가", "시인", "화가", "조각가", "건축가",
                "디자이너", "아나운서", "방송인", "유튜버", "스트리머"},
    "legal": {"판사", "검사", "변호사", "법조인"},
    "medical": {"의사", "간호사", "약사"},
    "academia": {"교수", "연구원", "과학자", "교사"},
    "sports": {"선수", "코치"},
    "business": {"기업인", "사업가", "CEO"},
    "religion": {"목사", "신부", "승려"},
}
FAMILY_OF = {word: family for family, words in ROLE_FAMILY.items() for word in words}


def families(words) -> set[str]:
    return {FAMILY_OF[word] for word in words if word in FAMILY_OF}


def crime_terms(text: str) -> list[str]:
    value = _text(text)
    return [term.strip() for term in CRIME_TERMS if term.strip() and term.strip() in value]


def role_words(text: str) -> set[str]:
    value = _text(text)
    return {word for word in ROLE_WORDS if word in value}


ROLE_ALT = "|".join(sorted(ROLE_WORDS, key=len, reverse=True))
# 이름 바로 뒤(「이도 판사」)나 바로 앞(「가수 이도」)에 붙은 직업만 읽는다.
ROLE_AFTER = re.compile(r"^[\s\"'“‘(\[]*(?:은|는|이|가|,|·)?\s*(" + ROLE_ALT + r")(?=[\s,·\"'”’)\]]|$)")
ROLE_BEFORE = re.compile(r"(" + ROLE_ALT + r")\s*(?:인|씨)?\s*$")


def roles_near(text: str, name: str, span: int = 14) -> set[str]:
    """기사에서 '이 이름 바로 옆'에 붙은 직업만 본다(다른 사람 직업과 섞지 않는다)."""
    text = SPACE.sub(" ", str(text or ""))
    found = set()
    start = 0
    while name:
        index = text.find(name, start)
        if index < 0:
            return found
        after = text[index + len(name):index + len(name) + span]
        before = text[max(0, index - span):index]
        match = ROLE_AFTER.search(after)
        if match:
            found.add(match.group(1))
        match = ROLE_BEFORE.search(before)
        if match:
            found.add(match.group(1))
        start = index + 1
    return found


def ages_near(text: str, name: str) -> list[int]:
    """'35세 김건학', '김건학(35)' 처럼 이름에 붙은 나이만 읽는다."""
    text = SPACE.sub(" ", str(text or ""))
    found = []
    start = 0
    while name:
        index = text.find(name, start)
        if index < 0:
            break
        after = text[index + len(name):index + len(name) + 12]
        before = text[max(0, index - 12):index]
        for chunk, pattern in ((after, AGE_AFTER), (before, AGE_BEFORE), (before, AGE_BEFORE_PAREN)):
            match = pattern.search(chunk)
            if match:
                age = int(match.group(1))
                if 15 <= age <= 100:
                    found.append(age)
        start = index + 1
    return found


def years_near(text: str, name: str) -> list[int]:
    text = SPACE.sub(" ", str(text or ""))
    found = []
    start = 0
    while name:
        index = text.find(name, start)
        if index < 0:
            break
        after = text[index + len(name):index + len(name) + 14]
        before = text[max(0, index - 16):index]
        for chunk in (after, before):
            for match in re.finditer(r"(\d{4})\s*년\s*(?:생|출생)", chunk):
                found.append(int(match.group(1)))
        start = index + 1
    return found


def birth_year(value: str) -> int | None:
    match = re.match(r"(\d{4})", str(value or ""))
    return int(match.group(1)) if match else None


def person_signals(person: dict) -> dict:
    blob = _text(person.get("name"), person.get("description"), person.get("primary_role"),
                 " ".join(person.get("occupations") or []))
    return {
        "name": SPACE.sub(" ", str(person.get("name") or "")).strip(),
        "birth": birth_year(person.get("birth_date") or ""),
        "roles": role_words(blob),
        "category": person.get("category") or "",
        "sitelinks": int(person.get("sitelinks") or 0),
    }


def name_forms(person: dict) -> set[str]:
    """프로필이 스스로 밝힌 이름들: 문서 제목·표시 이름·별칭."""
    forms = set()
    for value in [person.get("name"), *(person.get("aliases") or [])]:
        value = SPACE.sub(" ", str(value or "")).strip()
        if value:
            forms.add(value)
    title = SPACE.sub(" ", str(person.get("wiki_title") or "")).strip()
    if title:
        forms.add(title)
        forms.add(re.sub(r"\s*\([^()]*\)\s*$", "", title).strip())
    return {form for form in forms if form}


def title_base(title: str) -> str:
    return re.sub(r"\s*\([^()]*\)\s*$", "", SPACE.sub(" ", str(title or "")).strip()).strip()


def _article_evidence(headlines: list[str], name: str) -> dict:
    ages, years, crimes, roles = [], [], [], set()
    for title in headlines:
        title = SPACE.sub(" ", str(title or "")).strip()
        if not title:
            continue
        if name:
            ages.extend(ages_near(title, name))
            years.extend(years_near(title, name))
            roles |= roles_near(title, name)
        crimes.extend(crime_terms(title))
    return {"ages": ages, "years": years, "crimes": crimes, "roles": roles}


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def confirmed(person_id: str, entity_name: str) -> str:
    """사람이 원문을 확인해 동일 인물로 확정한 기록이 있으면 그 사유를 돌려준다."""
    records = _load(CONFIRMATIONS).get("pairs") or []
    for record in records:
        if not isinstance(record, dict):
            continue
        if record.get("person_id") == person_id and record.get("name") == entity_name:
            return str(record.get("reason") or "사람이 확인한 동일 인물")
    return ""


def assess(entity_name: str, wiki: dict | None, headlines, person: dict) -> dict:
    """한 뉴스 이름을 한 프로필에 이어도 되는지 판정한다.

    ``headlines`` 는 그 이름으로 수집된 기사 제목들이다. 위키 요약(``wiki``)의
    문장은 그 이름을 찾은 결과일 뿐 신원의 증거가 아니므로, 나이·직업 대조에는
    기사 제목만 쓴다(가수 문서가 살인 기사에 붙은 이번 사고가 정확히 그 이유다).
    """
    name = SPACE.sub(" ", str(entity_name or "")).strip()
    wiki = wiki or {}
    wiki_title = SPACE.sub(" ", str(wiki.get("title") or "")).strip()
    headlines = [str(title or "") for title in (headlines or []) if str(title or "").strip()]
    evidence = _article_evidence(headlines, name)

    signals = person_signals(person)
    forms = name_forms({**person, "wiki_title": wiki_title})
    matched, conflicts, notes = [], [], []

    if name and name in forms:
        matched.append("이름 일치")
    elif name:
        notes.append(f"기사 이름 '{name}'은(는) 프로필 이름 {'·'.join(sorted(forms)) or '(없음)'}과 다르다")
    if wiki_title and wiki_title in forms:
        matched.append("문서 제목 일치")
    # 같은 이름을 쓰는 공개 인물이 한 명뿐이고 기사 이름이 그 사람의 문서 제목과 같으면
    # 그 자쳴로 동명이인 아님의 증거가 된다. 다만 이름이 짧거나(예명) 널리 알려진
    # 공인이 아니면 근거로 세지 않고, 나이·직업 같은 다른 신호를 더 기다린다.
    if (person.get("name_unique") and name and name == title_base(wiki_title or name) and name in forms
            and (int(person.get("sitelinks") or 0) >= 10 or len(name) >= 3)):
        matched.append("고유 이름(같은 이름 공개 인물 없음)")

    # 1) 나이·출생연도 대조 — 가장 강한 신호이자 가장 흔한 오탐의 원인.
    implied = {year - age for age in evidence["ages"] for year in [_now_year()]}
    implied |= set(evidence["years"])
    if signals["birth"] and implied:
        near = [year for year in implied if abs(year - signals["birth"]) <= AGE_TOLERANCE]
        if near:
            matched.append(f"출생연도 일치({signals['birth']}년생 ↔ 기사 {sorted(near)[0]}년생)")
        else:
            conflicts.append(f"출생연도 충돌(프로필 {signals['birth']}년생 ↔ 기사 {min(implied)}년생)")

    # 2) 직업·분야 대조 (같은 분야 안의 말은 서로 맞는 것으로 본다)
    families_hit = families(evidence["roles"]) & families(signals["roles"])
    if families_hit:
        matched.append("직업 일치(" + "·".join(sorted(evidence["roles"] & signals["roles"] or
                                 families_hit)) + ")")
    elif evidence["roles"] and signals["roles"]:
        left = families(evidence["roles"])
        right = families(signals["roles"])
        if left and right and not (left & right):
            # 기사 제목의 직업어는 다른 사람에게 붙는 일이 흔해(「최혁진 의원 조희대 대법원장」)
            # 그것만으로 다른 사람이라고 단정하지 않는다. 확인용 메모로만 남긴다.
            notes.append("직업 표현이 다르다(기사 " + "·".join(sorted(evidence["roles"])) + " ↔ 프로필 " +
                         "·".join(sorted(signals["roles"])) + ")")

    crime = audit_crime = bool(evidence["crimes"])
    if crime:
        notes.append("명예 관련 표현: " + "·".join(sorted(set(evidence["crimes"]))[:4]))

    # 3) 판정
    if person.get("id") and confirmed(str(person.get("id")), name):
        return {"decision": "link", "reasons": ["사람이 확인한 동일 인물"], "matched": matched,
                "conflicts": conflicts, "notes": notes, "signals": signals}

    if conflicts:
        # 나이·직업이 어긋나면 어떤 경우에도 잇지 않는다.
        return {"decision": "hold", "reasons": conflicts + notes, "matched": matched,
                "conflicts": conflicts, "notes": notes, "signals": signals}

    if crime:
        # 명예에 치명적인 기사는 추가 식별 신호가 두 개 이상 있어야 한다.
        strong = [flag for flag in matched if not flag.startswith("문서 제목")]
        if len(set(strong)) >= 2:
            return {"decision": "link", "reasons": strong, "matched": matched,
                    "conflicts": conflicts, "notes": notes, "signals": signals}
        return {"decision": "hold", "reasons": ["명예 관련 기사인데 식별 신호가 부족하다"] + notes,
                "matched": matched, "conflicts": conflicts, "notes": notes, "signals": signals}

    # 이름이 아예 다르고 다른 단서도 없으면(문서 제목만 같은 경우) 잇지 않는다.
    if name and name not in forms and not any(flag.startswith(("출생연도", "직업")) for flag in matched):
        return {"decision": "hold", "reasons": ["이름이 다르고 다른 식별 신호도 없다"] + notes,
                "matched": matched, "conflicts": conflicts, "notes": notes, "signals": signals}
    return {"decision": "link", "reasons": matched or ["이름 일치"], "matched": matched,
            "conflicts": conflicts, "notes": notes, "signals": signals}


def _now_year() -> int:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).year


def record_hold(entity: str, person: dict, verdict: dict, source: str = "") -> None:
    """보류한 연결을 원장에 남긴다. 같은 이름은 한 줄로 갱신한다."""
    if not entity:
        return
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    ledger = _load(HOLDS) or {"schema": 1, "note": HOLD_NOTE, "holds": {}}
    holds = ledger.setdefault("holds", {})
    key = f"{person.get('id') or person.get('name') or '?'}|{entity}"
    holds[key] = {
        "entity": entity,
        "person_id": person.get("id") or "",
        "person": person.get("name") or "",
        "decision": verdict.get("decision"),
        "reasons": verdict.get("reasons") or [],
        "headlines": (verdict.get("evidence") or [])[:3],
        "checked": today,
        "source": source,
    }
    ledger["holds"] = dict(sorted(holds.items(), key=lambda item: item[1].get("checked") or "",
                                  reverse=True)[:300])
    ledger["schema"] = 1
    ledger["note"] = HOLD_NOTE
    HOLDS.parent.mkdir(parents=True, exist_ok=True)
    HOLDS.write_text(json.dumps(ledger, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


HOLD_NOTE = ("이름만 같아 프로필에 잇지 않고 보류한 뉴스 이름입니다. 나이·직업·문서 제목이 "
             "어긋나거나, 명예 관련 기사에 식별 신호가 모자란 경우입니다. 사람이 원문을 확인해 "
             "동일 인물로 확정하면 data/identity_confirmations.json 에 적고 여기서 지웁니다.")


def fetch_news(url: str = NEWS_DATA) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "LetsPeopleIdentityGuard/1.0"})
    with urllib.request.urlopen(request, timeout=45) as response:
        return json.loads(response.read().decode("utf-8"))


def audit(today: dict, site=ROOT / "_site", limit: int = 40) -> list[dict]:
    """오늘 뉴스 이름들을 공개 프로필과 대조해 위험한 연결을 모은다."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from update_portal_spotlight import Lookup, people_from_dir  # noqa: E402

    people = people_from_dir(Path(site))
    lookup = Lookup(people)
    rows = []
    for entity in today.get("entities") or []:
        name = SPACE.sub(" ", str(entity.get("name") or "")).strip()
        wiki = entity.get("wiki") or {}
        title = str(wiki.get("title") or name)
        entry = lookup.exact(title) or lookup.exact(name)
        if not entry:
            continue
        headlines = [str(row.get("title") or "") for row in entity.get("timeline") or []]
        verdict = assess(name, wiki, headlines, entry)
        if verdict["decision"] != "link":
            rows.append({"entity": name, "wiki": title, "person": entry["name"],
                         "person_id": entry["id"], "reasons": verdict["reasons"],
                         "headlines": headlines[:3]})
    return rows[:limit]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true", help="오늘 뉴스에서 위험한 동명이인 연결을 찾는다")
    parser.add_argument("--json", action="store_true", help="JSON으로 출력")
    parser.add_argument("--news", default=NEWS_DATA, help="뉴스보드 today.json 주소")
    parser.add_argument("--site", type=Path, default=ROOT / "_site", help="프로필을 읽을 빌드 결과")
    args = parser.parse_args()
    if not args.audit:
        parser.print_help()
        return 2
    rows = audit(fetch_news(args.news), args.site)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        print(f"보류해야 할 연결 {len(rows)}건")
        for row in rows:
            print(f"- 기사 '{row['entity']}' ↔ 프로필 '{row['person']}' ({row['person_id']})")
            for reason in row["reasons"]:
                print(f"    · {reason}")
            for title in row["headlines"]:
                print(f"    · {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
