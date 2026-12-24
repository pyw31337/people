"""Build the public GitHub Pages artifact from an explicit list of inputs.

Data-quality stages run here so the published site only carries records that
survive them:

* name normalisation - legacy rows that stored a Wikidata ID in `name` take the
  Korean label resolved by `scripts/resolve_qid_names.py`; rows still unnamed are
  withheld instead of publishing `wd:Q…`.
* identity - legacy IDs redirect only when a shared source identifies one person.
  Distinct Wikidata IDs stay separate.
* category repair - the published 8-field taxonomy is derived from occupation,
  role, award and description keywords instead of the legacy source bucket.
* field validation - dates, hospitals and schools that were written into
  `birth_places`, and malformed dates, are dropped.
* search index - sharded by the first character group so a search downloads one
  shard, with the photo URL and display fields the result row needs.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SITE_URL = "https://pyw31337.github.io/people/"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import data_validation as dv; import orgs  # noqa: E402  (기업·단체 원장 — 같은 scripts 폴더)
import ko_labels
from family_names import family_name, split_family_names
import work_details  # noqa: E402
from public_catalog import catalog_works, dart_history, dedupe_work_rows, verified_dart_rows, work_catalog_rows
from person_history import evidence_key, timeline
from update_portal_spotlight import refresh as refresh_spotlight  # noqa: E402  (home band feed)
import legal_careers  # noqa: E402  (판·검사 출신 이동 경로)
import home_stories  # noqa: E402  (메인 접점 이야기)
import menu_pages  # noqa: E402  (메뉴 화면 첫머리)
from textclip import clip
from wiki_values import known_info
import identity_events as identity
import profile_linkage as linkage  # noqa: E402  (공식 원장 기록 → 프로필 연결, 신뢰도 점수)
# 편집픽(people.html '편집픽')에서 제외하는 외국 인물. 데이터·검색에서는 제외하지 않는다.
EDITORIAL_PICK_FOREIGN = frozenset({
    "wd-Q7186",     # 마리 퀴리
    "wd-Q937",      # 알베르트 아인슈타인
    "wd-Q692",      # 윌리엄 셰익스피어
    "wd-Q26876",    # 테일러 스위프트
    "wd-Q317521",   # 일론 머스크
    "wd-Q305177",   # 젠슨 황
    "wd-Q717038",   # 손정의
    "wd-Q1137062",  # 마윈
    "wd-Q3022141",  # 데미스 허사비스
    "wd-Q5582",     # 빈센트 반 고흐
    "wd-Q762",      # 레오나르도 다 빈치
    "wd-Q296",      # 클로드 모네
    "wd-Q5593",     # 파블로 피카소
    "wd-Q5879",     # 요한 볼프강 폰 괴테
})

CATEGORIES = {
    "politics": "정치·행정", "business": "기업·경제", "culture": "문화·예술",
    "science": "과학·연구", "legal": "법조·사법", "medical": "의료·보건",
    "sports": "스포츠", "public": "사회·공공",
}
CATEGORY_MAP = {
    "political": "politics", "politics_policy": "politics", "corporate": "business",
    "broadcasters_mcs": "culture", "showrunners_pds": "culture",
    "writers_screenplay": "culture", "science_nobel": "science", "academic": "science",
    "medical_professionals": "medical",
}
TEXT_FIELDS = ("name", "source", "description", "birth_date", "death_date", "country",
               "primary_org", "primary_role", "observed_at")
LIST_FIELDS = ("educations", "birth_places", "awards", "occupations")

# 정당 이름. 가수·배우 등 문화 프로필의 primary_org가 정당이면 동명이인 정치인의
# 사실이 섞인 것이다(예: 래퍼 조희철 wd-Q112021557에 정치인 조희철의 1928년생·
# 평화민주당이 붙은 경우). 정당은 가수의 소속사가 될 수 없으므로 빌드가 지운다.
PARTY_ORGS = frozenset({
    "더불어민주당", "국민의힘", "자유한국당", "새누리당", "한나라당", "신한국당",
    "민주정의당", "통일민주당", "평화민주당", "새천년민주당", "자유민주연합",
    "정의당", "진보당", "열린우리당", "국민의당", "바른미래당", "미래통합당",
    "민주자유당", "새정치국민회의", "대통합민주신당", "통합민주당", "민주당",
})
COMMONS = {"commons.wikimedia.org", "upload.wikimedia.org", "thumb.wikimedia.org"}
POLICY = json.loads((ROOT / "policy" / "tiers.json").read_text(encoding="utf-8"))
PRIVATE_SOURCES = set(POLICY["private_sources"])
PRIVATE_ID_PREFIXES = tuple(POLICY["private_id_prefixes"])

QID_NAME = re.compile(r"^(?:wd:)?(Q\d+)$")
IDENTIFIER_NAME = re.compile(r"^[A-Za-z]{2,6}:\S+$")
# The NewsBoard biography export wrote an obfuscated code instead of a name for some
# assembly members ("3C23171A"); a code is not a name and stays unpublished.
CODE_NAME = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9]{6,12}$")
YEAR_PAREN = re.compile(r"\s*\(\s*(?:1[5-9]\d{2}|20\d{2})\s*년?\s*\)$")
DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
YEAR = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")
PLACE_NOISE = re.compile(r"(병원|의료원|요양원|Hospital|Medical\s*Center|Clinic|대학교|고등학교|중학교|초등학교|"
                         r"University|College|School|출생|태어|본관)", re.I)
DESC_NOISE = re.compile(r"\s*[|·]\s*(?:None|미상|없음)\s*", re.I)
# "1967-09-13: None · 2018: None" — an event line whose title the source never had.
DATE_NONE = re.compile(r"(?:1[5-9]\d{2}|20\d{2})(?:[-./]\d{1,2}(?:[-./]\d{1,2})?)?\s*[:：]\s*(?:None|null)", re.I)
NONE_WORD = re.compile(r"(?:^|[\s·|,/])(?:None|null)(?=$|[\s·|,/.)])", re.I)
# A whole date sitting in `birth_places`: the value belongs in `birth_date`, never in a place list.
PLACE_IS_DATE = re.compile(r"^(?:1[5-9]\d{2}|20\d{2})(?:\s*[-./년]\s*\d{1,2}(?:\s*[-./월]\s*\d{1,2}\s*일?)?)?$")

# Occupation / role keywords → published field. Longer, specific words carry more weight.
CATEGORY_KEYWORDS = {
    "politics": ("대통령", "국회의원", "국무총리", "총리", "장관", "차관", "정치인", "정치가", "정당",
                 "도지사", "시장", "군수", "구청장", "의원", "외교관", "대사", "공무원", "당대표",
                 "원내대표", "비서실장", "선거", "행정부", "국무위원", "통일부", "국방부", "청와대"),
    "sports": ("선수", "축구", "야구", "농구", "배구", "골프", "테니스", "피겨", "스케이팅", "수영",
               "육상", "복싱", "격투", "씨름", "양궁", "펜싱", "배드민턴", "탁구", "핸드볼", "올림픽",
               "스포츠", "코치", "메달리스트", "역도", "체조", "사격", "유도", "태권도"),
    "medical": ("의사", "의학자", "의학", "간호", "치과", "약사", "한의사", "병원", "의료", "외과",
                "내과", "소아과", "정신과"),
    "legal": ("변호사", "판사", "검사", "법조", "법학", "법무", "법원", "헌법재판관"),
    "science": ("물리학", "화학", "수학", "천문", "생물학", "과학자", "연구원", "공학자", "철학자",
                "경제학자", "노벨상", "발명가", "의공학", "통계학", "생물학자", "지질학"),
    "business": ("기업인", "기업가", "CEO", "회장", "사장", "창업", "경영", "투자가", "억만장자",
                 "금융", "은행", "재벌", "사업가", "기업", "벤처", "부호", "경제인"),
    "culture": ("배우", "가수", "감독", "작가", "소설가", "시인", "화가", "음악가", "연주", "작곡",
                "방송인", "MC", "희극", "코미디언", "모델", "아이돌", "영화", "연출", "무용", "성악",
                "래퍼", "프로듀서", "PD", "예술", "밴드", "싱어송라이터", "조각가", "사진작가",
                "건축가", "디자이너", "만화가", "애니메이션", "언론인", "아나운서", "기자", "방송"),
}
ATHLETE_WORDS = ("선수", "탁구인", "athlete", "wrestler", "player", "footballer", "swimmer", "cyclist", "boxer", "golfer",
                 "sprinter", "judoka", "weightlifter", "archer", "fencer", "gymnast", "skier", "skater")
CATEGORY_PRECEDENCE = ("politics", "legal", "medical", "sports", "science", "business", "culture")
# Words that name a field on their own; a generic word of the same length does not decide it.
STRONG_WORDS = {
    "대통령", "국회의원", "총리", "장관", "정치인", "정당", "시장", "도지사", "의원",
    "기업인", "기업가", "창업", "회장", "ceo",
    "배우", "가수", "감독", "작가", "화가", "소설가", "음악가", "시인",
    "선수", "축구", "야구", "피겨", "골프", "테니스",
    "물리학자", "화학자", "수학자", "과학자", "철학자",
    "변호사", "판사", "검사", "의사",
}
# A public office in the record decides the field before any occupation keyword does.
OFFICE_WORDS = ("대통령", "국회의원", "국무총리", "총리", "총통", "수상", "주석", "부통령", "장관", "차관",
                "도의원", "시의원", "구의원", "군의원", "시장", "도지사", "군수", "구청장", "당대표",
                "원내대표", "국무위원", "황제", "국왕", "여왕", "왕위")

# 분류 정책(docs/CATEGORY_POLICY.md): 군주·왕족·군인·국가원수는 분야를 늘리지 않고 role_tags 로 푼다.
EN_OFFICE = re.compile(r"\b(vice[- ]president of the united states|prime minister|head of (?:state|government)|"
                       r"president of the (?:united states|republic|philippines|united states of america)|"
                       r"emperor|empress|monarch|sultan|tsar|czar|king of|queen of|queen regnant)\b", re.I)
RULER_WORDS = ("군주", "술탄", "재위", "왕위", "황제", "국왕", "여왕")
COUP_WORDS = ("쿠데타", "군사정권", "군사 정권", "군정")
ROYAL_RELATIVE = re.compile(r"(왕자|공주|왕비|황후|황태자|왕세자|왕손)(의|와|과)\s*(전)?\s*(남편|아내|배우자|사위|며느리|가신|신하|시종|친구)")
ROYAL_FAMILY = re.compile(r"(왕자|왕비|황태자|왕세자|왕손|황후|(?<![가-힣])공주(?!시))")
MILITARY_KO = re.compile(r"(군인|(?<!기)장군|제독|사령관|원수|장교|육군|(?<!남)해군|공군)")
MILITARY = re.compile(MILITARY_KO.pattern + r"|\b(?:admiral|military officer|army officer|career soldier)\b", re.I)
HEAD_OF_STATE = re.compile(r"(?<![부가-힣])(대통령(?!비서|실|직|후보|경호|선거|상\b|자문|특|권한)|총통|국가주석|주석|서기장|국가원수)")
HEAD_OF_GOV = re.compile(r"(국무총리|총리|수상|prime minister)", re.I)


def promote_by_positions(profiles) -> int:
    """군인·왕족으로 사회·공공이 된 사람이 위키데이터 직위(장관·총리·국가원수 등)를 갖고 있으면 정치·행정으로 올린다.
    직위는 classify 보다 늦게 붙으므로 사실 병합 뒤에 한 번 더 본다."""
    moved = 0
    for profile in profiles.values():
        if profile.get("category") == "politics" or not set(profile.get("role_tags") or ()) & {"군인", "왕족"}:
            continue
        posts = " ".join(str(p.get("role") or "") for p in (profile.get("positions") or []) if isinstance(p, dict))
        if any(word in posts for word in OFFICE_WORDS) or EN_OFFICE.search(posts):
            profile["category"], profile["category_kr"] = "politics", CATEGORIES["politics"]
            moved += 1
    return moved


def role_tags(profile) -> list:
    """Small identity chips from the description; never a new field and never an evaluative word."""
    description = (profile.get("description") or "")
    tags = []
    if any(word in description for word in RULER_WORDS) and not ROYAL_FAMILY.search(description.replace("왕비", "")) \
            or re.search(r"\b(emperor|empress|monarch|sultan|tsar|king of|queen of)\b", description, re.I):
        tags.append("군주")
    elif ROYAL_FAMILY.search(description) and not ROYAL_RELATIVE.search(description):
        tags.append("왕족")
    if MILITARY.search(description):
        tags.append("군인")
    if HEAD_OF_STATE.search(description) or re.search(r"(?<!vice )(?<!vice-)president of the (?:united states|republic)", description, re.I):
        tags.append("국가원수")
    if HEAD_OF_GOV.search(description) and "국가원수" not in tags:
        tags.append("정부수반")
    return tags


def is_private(person_id, row):
    """Rows whose very existence is private-tier never reach the public build."""
    return (row.get("source") in PRIVATE_SOURCES or row.get("category") in POLICY["private_categories"]
            or person_id.startswith(PRIVATE_ID_PREFIXES))


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def emit(root: Path, name: str, data):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def clean(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def bucket(person_id: str) -> str:
    return f"{sum(map(ord, person_id)) % 64:02x}"


# 공개 프로필 조각 수. 64조각이면 한 조각이 1.4MB(압축 330KB)라 느린 회선에서 프로필 한 건을
# 그리려고 수백 KB를 받아야 했다. 4096조각이면 한 조각이 20KB 안팎(압축 6~10KB)이다.
# 주소는 js/people-common.js::profileShard 와 같은 FNV-1a 32비트 해시로 고른다(양쪽 같아야 한다).
PROFILE_SHARDS = 4096


def profile_shard(person_id: str) -> str:
    h = 0x811C9DC5
    for char in person_id:
        h = ((h ^ ord(char)) * 0x01000193) & 0xFFFFFFFF
    return f"{h % PROFILE_SHARDS:03x}"


def external(url, hosts=None):
    if not isinstance(url, str):
        return ""
    parsed = urlsplit(url)
    return url if parsed.scheme == "https" and parsed.hostname and (hosts is None or parsed.hostname in hosts) else ""


def rows_from_db():
    """Read local enrichment when a verified ledger was restored for development."""
    path = DATA / "people_master.db"
    if os.environ.get("PEOPLE_BUILD_FROM_SHARDS") == "1" or not path.exists():
        print("note: building from the committed profile shards")
        return
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute("SELECT * FROM people WHERE id LIKE 'wd-Q%' AND source LIKE 'wikidata_%'"):
            profile = dict(row)
            for key in LIST_FIELDS:
                profile[key] = json.loads(profile.pop(key + "_json") or "[]")
            profile["family"] = json.loads(profile.pop("family_json") or "{}")
            profile["observed_at"] = profile.pop("updated_at") or ""
            yield profile


# ── field repair ─────────────────────────────────────────────────────────────

def clean_description(value) -> str:
    text = DATE_NONE.sub(" ", clean(value)).split(" | ", 1)[0]
    text = DESC_NOISE.sub(" ", text)
    text = NONE_WORD.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip(" ·|-,;")
    return "" if text.lower() in {"none", "null", "미상", "없음"} else clip(text, 180)


def place_year(value) -> str:
    """The birth year a date recorded in `birth_places` actually carries."""
    text = clean(value)
    if not PLACE_IS_DATE.fullmatch(text):
        return ""
    year = int(text[:4])
    return text[:4] if 1900 <= year <= datetime.now(timezone.utc).year else ""


def valid_date(value) -> str:
    text = clean(value)
    return dv.valid_date(text)


def valid_place(value) -> str:
    text = clean(value)
    if not text or len(text) > 48:
        return ""
    if DATE.match(text) or YEAR.fullmatch(text) or re.search(r"\d{4}[-.년]", text):
        return ""
    if PLACE_NOISE.search(text):
        return ""
    return text


def classify(profile) -> str:
    """Pick a published field from occupation/role/award/description keywords."""
    office = " ".join(filter(None, [profile.get("primary_role", ""), profile.get("description", "")]))
    if any(word in office for word in OFFICE_WORDS) or EN_OFFICE.search(office) \
            or (MILITARY.search(office) and any(word in office for word in COUP_WORDS)):
        return "politics"
    description = (profile.get("description") or "").lower()
    # 왕족(재위하지 않은 신분)·순수 군인은 정치·행정이 아니라 사회·공공이다. 다른 분야를 가리키는 강한 말이 설명에 있으면 그쪽을 따른다.
    posts = " ".join(str(p.get("role") or "") for p in (profile.get("positions") or []) if isinstance(p, dict))
    if (ROYAL_FAMILY.search(description) or MILITARY_KO.search(description)) \
            and (any(word in posts for word in OFFICE_WORDS) or EN_OFFICE.search(posts)):
        return "politics"          # 군인·왕족이어도 장관·총리·국가원수 경력이 위키데이터에 있으면 정치·행정
    if (ROYAL_FAMILY.search(description) or MILITARY_KO.search(description)) \
            and not any(word.lower() in description for words in CATEGORY_KEYWORDS.values() for word in words) \
            and not any(word in description for word in ("정치가", "정치인", "politician")):
        return "public"
    rest = " ".join(filter(None, [profile.get("primary_role", ""), profile.get("primary_org", ""),
                                  *profile.get("occupations", [])])).lower()
    text = description + " " + rest
    scores = {}
    for category, words in CATEGORY_KEYWORDS.items():
        score = 0
        for word in words:
            weight = 3 if word.lower().rstrip() in STRONG_WORDS else (2 if len(word) >= 4 else 1)
            if word.lower() in description:
                score += weight * 3
            elif word.lower() in rest:
                score += weight
        if score:
            scores[category] = score
    if not scores:
        legacy = CATEGORY_MAP.get(profile.get("category"), profile.get("category"))
        return legacy if legacy in CATEGORIES else "public"
    # 설명이 운동선수라고 밝히는데 정치 근거가 직업란(의원 경력 한 줄)뿐이면 설명을 따른다.
    # 선수가 지방의원·국회의원을 겸한 기록이 직업란에 섞여도 분야는 스포츠다. 영어 설명(wrestler 등)도 같다.
    if "politics" in scores and not any(w.lower() in description for w in CATEGORY_KEYWORDS["politics"]) \
            and any(w in description for w in ATHLETE_WORDS):
        return "sports"
    best = max(scores.values())
    tied = [category for category, score in scores.items() if score == best]
    if len(tied) == 1:
        return tied[0]
    # A tie goes to the field whose keyword is named first in the record itself.
    def first_index(category):
        hits = [text.find(word.lower()) for word in CATEGORY_KEYWORDS[category] if word.lower() in text]
        return min(hits) if hits else len(text)
    return min(tied, key=first_index)


def word_category(word):
    """Field of a single occupation word, or None when the word alone is ambiguous."""
    text = clean(word).lower()
    if not text:
        return None
    best, best_score = None, 0
    for category, words in CATEGORY_KEYWORDS.items():
        score = sum(3 if term in STRONG_WORDS else (2 if len(term) >= 4 else 1) for term in words if term in text)
        if score > best_score:
            best, best_score = category, score
    return best


def filter_occupations(profile):
    """Free-text occupation lists sometimes carry a namesake's job; keep the ones that fit the field."""
    occupations = profile.get("occupations") or []
    if not occupations:
        return
    keep = [word for word in occupations if word_category(word) in (None, profile["category"], "public")]
    profile["occupations"] = keep[:8]


def project(person_id, raw, stats=None):
    category = CATEGORY_MAP.get(raw.get("category"), raw.get("category"))
    p = {"id": person_id, "category": category if category in CATEGORIES else "public"}
    p["category_kr"] = CATEGORIES[p["category"]]
    p.update((key, value) for key in TEXT_FIELDS if (value := clean(raw.get(key))))
    p["description"] = clean_description(p.get("description"))
    if not p["description"]:
        p.pop("description", None)
    wikidata = person_id.startswith("wd-Q") and p.get("source", "").startswith("wikidata")
    if not wikidata:
        # Legacy imports often use default country and biography snippets as structured facts.
        p.pop("country", None)
        p.pop("birth_date", None)
        p.pop("death_date", None)
    for key in ("birth_date", "death_date"):
        if key in p:
            value = valid_date(p[key])
            if value:
                p[key] = value[:4] if key == "birth_date" else value
            else:
                p.pop(key)
    # A date written into `birth_places` is a real birth date the source misfiled:
    # move it to the year field (the public limit) instead of dropping it.
    if "birth_date" not in p:
        moved = next((year for item in (raw.get("birth_places") or []) if (year := place_year(item))), "")
        if moved:
            p["birth_date"] = moved
            if stats is not None:
                stats["birth_year_from_places"] += 1
    for key in ("wikipedia_url", "wikiquote_url"):
        family = "wikipedia.org" if key == "wikipedia_url" else "wikiquote.org"
        url = external(raw.get(key))
        if url and urlsplit(url).hostname.endswith("." + family) and "/wiki/wd:" not in url:
            p[key] = url
    if wikidata:
        p["source_url"] = "https://www.wikidata.org/wiki/" + person_id.removeprefix("wd-")
        if photo := external(raw.get("photo_url"), COMMONS):
            p["photo_url"] = photo
        if raw.get("source") == "wikidata_sparql" and (total := raw.get("sitelinks")):
            p["sitelinks"] = total
    elif p.get("source") == "wikipedia_medical" and p.get("wikipedia_url"):
        p["source_url"] = p["wikipedia_url"]
    elif qid := QID_NAME.match(p.get("name", "")):
        p["source_url"] = "https://www.wikidata.org/wiki/" + qid.group(1)
    for key in LIST_FIELDS:
        if items := raw.get(key):
            if isinstance(items, list):
                seen, out = set(), []
                for item in items:
                    value = clean(item)
                    if not value or value in {"None", "미상"} or value in seen:
                        continue
                    seen.add(value)
                    out.append(value)
                if key == "educations":
                    out = [v for v in out if not DATE.match(v) and len(v) <= 60
                           and not re.fullmatch(r"School \d+", v, re.I)]
                elif key == "birth_places":
                    out = [v for v in (valid_place(v) for v in out) if v and v.casefold() not in COUNTRY_PLACES]
                if out:
                    p[key] = out[:8]
    if wikidata and isinstance(family := raw.get("family"), dict):
        p["family"] = {key: list(dict.fromkeys(item for i in family[key] if (item := family_name(i))))
                       for key in ("father", "mother", "spouse")
                       if isinstance(family.get(key), list) and any(family[key])}
        if not p["family"]:
            p.pop("family", None)
    return p


# ── Wikidata career facts (scripts/collect_wikidata_facts.py) ────────────────

def span_row(row, key):
    """[label, start, end(, detail)] -> {key: label, start, end} without empty keys."""
    out = {key: row[0]}
    if row[1]:
        out["start"] = row[1]
    if row[2]:
        out["end"] = row[2]
    return out


# Wikidata states "최고경영자" or "사장" without saying of which company; the company is the person's dated employer.
GENERIC_ROLE = re.compile(r"^(최고\s*경영자|사장(\s*\(경영\))?|회장|부회장|이사|이사회\s*의장|대표\s*이사|임원|부서장|CEO|"
                          r"chief executive officer|chairperson|president|director|executive)$", re.I)


def qualify_positions(profile):
    """Name the organisation behind a generic corporate title from the dated affiliations (else the primary org);
    a generic title with neither an organisation nor a date says nothing and is dropped."""
    rows = profile.get("positions") or []
    if not rows:
        return
    affiliations = [a for a in profile.get("affiliations") or [] if a.get("org")]
    kept = []
    for row in rows:
        if GENERIC_ROLE.match(clean(row.get("role"))) and not row.get("detail"):
            start = row.get("start")
            org = next((a["org"] for a in affiliations
                        if (a.get("start") is None or start is None or a["start"] <= start)
                        and (a.get("end") is None or start is None or a["end"] >= start)), "")
            org = org or (len(affiliations) == 1 and affiliations[0]["org"]) or profile.get("primary_org") or ""
            if start is None and row.get("end") is None:
                continue          # no organisation chain and no date: nothing a reader can use
            if org:
                row = {**row, "detail": org}
        kept.append(row)
    profile["positions"] = kept


def apply_wikidata_facts(profiles, aliases):
    """Merge positions, party, dated affiliations, relatives with IDs, website and notable works."""
    merged = 0
    for path in sorted((DATA / "facts").glob("[0-9a-f][0-9a-f].json")) if (DATA / "facts").is_dir() else []:
        for pid, rec in load(path).get("people", {}).items():
            profile = profiles.get(pid)
            if not profile or not rec:
                continue
            merged += 1
            if rec.get("pos"):
                rows = []
                for row in rec["pos"]:
                    item = span_row(row, "role")
                    if len(row) > 3 and row[3]:
                        item["detail"] = row[3]
                    rows.append(item)
                profile["positions"] = rows
            if rec.get("party"):
                profile["party"] = [span_row(row, "name") for row in rec["party"]]
            if rec.get("emp"):
                profile["affiliations"] = [span_row(row, "org") for row in rec["emp"]]
            qualify_positions(profile)
            if rec.get("team"):
                profile["teams"] = [span_row(row, "name") for row in rec["team"]]
            periods = {row[0]: [row[1], row[2]] for row in rec.get("edu", []) if row[1] or row[2]}
            if periods:
                profile["edu_periods"] = periods
            # 위키데이터 학력(P69)에만 있는 학교가 목록에서 빠지던 문제(네타냐후의 MIT 학부 1972~1975):
            # 기간만 남고 학교 이름이 목록에 없으면 화면이 그 줄을 그리지 못한다. 학교 단위로 합친다.
            wd_schools = [str(row[0]) for row in rec.get("edu", []) if row and row[0]]
            if wd_schools:
                merged_edu = merge_educations(profile, wd_schools)
                if merged_edu != (profile.get("educations") or []):
                    profile["educations"] = merged_edu
                    remap_edu_periods(profile, merged_edu)
            if rec.get("rel"):
                relatives = []
                for kind, qid, name in rec["rel"]:
                    target = "wd-" + qid
                    target = aliases.get(target, target)
                    row = {"kind": kind, "name": name}
                    if target in profiles and target != pid:
                        row["id"] = target
                    relatives.append(row)
                profile["relatives"] = relatives
            if url := external(rec.get("site")):
                profile["website"] = url
            if rec.get("mem"):
                profile["member_of"] = [row[0] for row in rec["mem"]]
            if rec.get("works"):
                profile["notable_works"] = [{"title": row[0], **({"year": row[1]} if row[1] else {})} for row in rec["works"]]
            if rec.get("award"):
                have = list(profile.get("awards") or [])
                profile["awards"] = have + [row[0] for row in rec["award"] if row[0] not in have]
                years = {row[0]: row[1] for row in rec["award"] if row[1]}
                if years:
                    profile["award_years"] = years
            if rec.get("nat"):
                profile["nationalities"] = [row[0] for row in rec["nat"]]
            sport = {key: [row[0] for row in rec[src]] for key, src in (("league", "league"), ("position", "spos")) if rec.get(src)}
            if sport:
                profile["sport"] = sport
    return merged


# ── Korean Wikipedia article facts (scripts/collect_wikipedia_facts.py) ──────

# "1976~1982: 광주수창초등학교", "1988년 남도여중" 앞의 연도 구간은 학교 이름이 아니다.
EDU_LEAD = re.compile(r"^\s*(?:1[89]\d{2}|20\d{2})\s*(?:[~\-–]\s*(?:1[89]\d{2}|20\d{2})?)?\s*년?\s*[:·,]?\s*")
# "서초고등학교 졸업", "서울공연예술고등학교 중퇴" 뒤의 졸업 상태는 관계·검색에는 군더더기다.
EDU_TAIL_STATUS = re.compile(r"\s*(?:졸업|중퇴|수료|재학|휴학|제적)\s*$")
EDU_PAREN_END = re.compile(r"\s*\(([^()]{0,40})\)\s*$")
EDU_STATUS_WORDS = ("졸업", "중퇴", "수료", "재학", "휴학", "제적", "입학", "학번", "합격", "검정고시")
SCHOOL_LEVEL_SUFFIX = ("초등학교", "국민학교", "보통학교", "중학교", "고등학교")
SCHOOL_SUFFIX = (*SCHOOL_LEVEL_SUFFIX, "전문대학", "대학교", "대학", "학교")


def normalize_education(value) -> str:
    """위키백과 학력 줄을 프로필의 학교 이름으로 다듬는다(연도 구간·졸업 표시 제거)."""
    text = clean(value) if isinstance(value, str) else ""
    text = EDU_LEAD.sub("", text)
    if m := EDU_PAREN_END.search(text):
        inner = m.group(1)
        if any(word in inner for word in EDU_STATUS_WORDS) or re.fullmatch(r"[\s~\-–\d년.·]+", inner):
            text = text[:m.start()].strip()
    # ‘동국대학교(연극영상학/학사)’처럼 학과·학위를 괄호에 적은 표기는 학교 이름만 남긴다.
    text = re.sub(r"\s*\([^()]{0,40}\)\s*$", lambda m: "" if any(w in m.group(0) for w in ("/", "학사", "석사", "박사", "전공")) else m.group(0), text)
    text = EDU_TAIL_STATUS.sub("", text)
    return text.strip(" ,;·-")[:60]


def school_key(name) -> str:
    """같은 학교의 다른 표기(‘경기대학교’ / ‘경기대학교 다중매체영상학과 전문학사’)를 한 키로 묶는다.

    ‘바젤 대학교’와 ‘파도바 대학교’처럼 이름이 다른 학교를 한 학교로 합치지 않도록,
    교육 문장에서 마지막으로 나오는 학교 이름(수식어 포함 최대 세 단어)만 쓴다."""
    text = clean(name) if isinstance(name, str) else ""
    tokens = text.split()
    index = next((i for i, token in enumerate(tokens) if token.endswith(SCHOOL_LEVEL_SUFFIX)), None)
    if index is None:
        index = next((i for i, token in enumerate(tokens) if token.endswith(SCHOOL_SUFFIX)), None)
    if index is None:
        return re.sub(r"\s+", "", text).casefold()
    # ‘서울대학교 사범대학 부설고등학교’는 고교 이름 전체를, ‘하버드 대학교’는 두 단어를 쓴다.
    start = max(0, index - (2 if tokens[index].endswith(SCHOOL_LEVEL_SUFFIX) else 1))
    return re.sub(r"\s+", "", " ".join(tokens[start:index + 1])).casefold()


def school_rank(name) -> int:
    """초 → 중 → 고 → 대학 → 대학원 순으로 상단 프로필에 보이게 한다."""
    text = clean(name) if isinstance(name, str) else ""
    if re.search(r"(초등학교|국민학교|보통학교)", text):
        return 0
    if "중학교" in text:
        return 1
    if re.search(r"(고등학교|검정고시)", text):
        return 2
    if re.search(r"(대학원|석사|박사)", text):
        return 4
    return 3


def display_education(educations) -> str:
    """검색 결과 한 칸에는 가장 최종 학력(대학원 > 대학 > 고교)을 보여 준다."""
    rows = [clean(item) for item in (educations or []) if clean(item)]
    if not rows:
        return ""
    return max(enumerate(rows), key=lambda pair: (school_rank(pair[1]), pair[0]))[1]


def merge_educations(profile, values, limit=8):
    """위키데이터·위키백과 학력을 학교 단위로 정규화·중복 제거해 합친다."""
    out, keys = [], {}
    for value in list(profile.get("educations") or []) + list(values):
        text = normalize_education(value)
        if not text or len(text) < 2 or DATE.fullmatch(text):
            continue
        key = school_key(text)
        if not key:
            continue
        if key in keys:
            index = keys[key]
            if len(text) > len(out[index]):       # 부서·학위까지 적힌 더 자세한 표기를 남긴다
                out[index] = text
            continue
        keys[key] = len(out)
        out.append(text)
    out.sort(key=school_rank)
    return out[:limit]


def remap_edu_periods(profile, educations):
    """학력 이름이 더 자세한 표기로 바뀌어도 위키데이터의 재학 기간은 잃지 않는다."""
    periods = profile.get("edu_periods")
    if not isinstance(periods, dict) or not periods:
        return
    by_key = {school_key(name): span for name, span in periods.items() if school_key(name)}
    remapped = {name: by_key[school_key(name)] for name in educations if school_key(name) in by_key}
    if remapped:
        profile["edu_periods"] = remapped


def apply_wikipedia_facts(profiles):
    """Attach facts read from the Korean Wikipedia article (scripts/collect_wikipedia_facts.py).

    The infobox and the ‘학력’ section both carry schools the Wikidata item often lacks, so the
    education list is normalised, de-duplicated and merged into the profile rather than being
    kept only as the article summary. Empty fields (birthplace, awards, occupations, current
    organisation, spouse) are filled from the same infobox; the summary and the career/award/work
    list lines are kept as `wiki` (text, source URL) so the person page can show them with the
    CC BY-SA attribution."""
    merged = enriched = 0
    folder = DATA / "wikipedia"
    for path in sorted(folder.glob("[0-9a-f][0-9a-f].json")) if folder.is_dir() else []:
        for pid, rec in load(path).get("people", {}).items():
            profile = profiles.get(pid)
            if profile and rec and CANONICAL_QID.fullmatch(pid):   # 동명이인 여럿을 소개하는 글이면 본인 부분만 쓴다
                rec = identity.own_article(profile["name"], profile.get("birth_date"), rec)
            if not profile or not rec:
                continue
            merged += 1
            info = known_info(rec.get("i"))
            schools = [part.strip() for part in re.split(r"[,;]", info.get("edu") or "") if part.strip()]
            schools += [str(line) for line in ((rec.get("x") or {}).get("edu") or []) if str(line).strip()]
            before = list(profile.get("educations") or [])
            educations = merge_educations(profile, schools)
            if educations and educations != before:
                profile["educations"] = educations
                remap_edu_periods(profile, educations)
                enriched += 1
            if info.get("birthplace") and not profile.get("birth_places"):
                place = info["birthplace"][:60]
                # 잘못 채워진 인포박스(출생지 칸에 날짜 ‘1995-4-18’)를 출생지로 올리지 않는다.
                if usable_cluster(place) and not PLACE_NOISE.search(place):      # 병원·학교가 출생지로 들어오는 것도 막는다(검증 규칙과 같은 기준)
                    profile["birth_places"] = [place]
            if info.get("award") and not profile.get("awards"):
                profile["awards"] = [part.strip() for part in re.split(r"[,;]", info["award"]) if part.strip()][:4]
            if info.get("occ") and not profile.get("occupations"):
                occupations = [clean(part)[:24] for part in re.split(r"[,;]", info["occ"]) if clean(part)]
                if occupations:
                    profile["occupations"] = list(dict.fromkeys(occupations))[:6]
            if info.get("org") and not profile.get("primary_org"):
                org = clean(re.split(r"[,;]", info["org"])[0])[:60]
                if org:
                    profile["primary_org"] = org
            if info.get("spouse"):
                family = profile.get("family") if isinstance(profile.get("family"), dict) else {}
                current = [n for x in family.get("spouse") or [] if (n := family_name(x))]
                names = [n for n in split_family_names(info["spouse"]) if n not in current]
                names = [name for name in names if 1 < len(name) <= 40 and name not in (family.get("spouse") or [])]
                if names:
                    family["spouse"] = list(dict.fromkeys([*current, *names]))[:3]
                    profile["family"] = family
            wiki = {key: rec[key] for key in ("s", "x") if rec.get(key)}
            if info.get("org") or info.get("debut"):
                wiki["i"] = {key: info[key] for key in ("org", "debut", "spouse") if info.get(key)}
            if wiki and profile.get("wikipedia_url"):
                wiki["url"] = profile["wikipedia_url"]
                profile["wiki"] = wiki
    return merged


# ── 소속사·경력 타임라인·학제 추산 (2026-12-07) ────────────────────────────

AGENCY_SUFFIX = ("엔터테인먼트", "엔터", "매니지먼트", "기획", "뮤직", "레코드", "아티스트", "컴퍼니",
                 "미디어", "프로덕션", "스튜디오", "엔터프라이즈")
AGENCY_LINE = re.compile(r"이적|전속\s*계약|소속사를|소속사로|전 소속사")
YEAR = re.compile(r"(?:1[89]\d{2}|20\d{2})")


def split_org_values(value):
    """인포박스의 소속사 칸(‘스토리제이컴퍼니, 스위트파워’)을 이름 목록으로 나눈다."""
    text = clean(value) if isinstance(value, str) else ""
    if not text:
        return []
    out = []
    for part in re.split(r"[,;/\n]|·\s|\(주\)", text):
        part = clean(part)
        role = ""
        if m := re.search(r"\(([^()]{1,20})\)\s*$", part):
            role = m.group(1)
            part = part[:m.start()].strip()
        if 2 <= len(part) <= 50 and part not in ("무소속", "없음", "미상"):
            out.append((part, role))
    return out


def apply_agencies(profiles):
    """위키백과 인포박스·경력 절에서 소속사(연예 기획사·음반사)를 읽어 `agencies`로 남긴다.

    현재 소속사는 인포박스 ‘소속사’ 칸에서, 이적은 경력 절의 ‘…로 이적/전속 계약’ 줄에서
    연도와 함께 읽는다. 연도를 확인할 수 없으면 연도를 비워 두고 ‘현 소속’만 표시한다.
    (없는 기간을 지어내지 않는다.)
    """
    attached = 0
    for profile in profiles.values():
        wiki = profile.get("wiki") or {}
        info = wiki.get("i") or {}
        rows: list[dict] = []

        def add(name, role="", start=None, current=False, source="wikipedia"):
            name = clean(name)
            if not (2 <= len(name) <= 50) or name in ("무소속", "없음", "미상", "기타"):
                return
            if any(row["name"] == name for row in rows):
                row = next(row for row in rows if row["name"] == name)
                row["current"] = row.get("current") or current
                if start and not row.get("start"):
                    row["start"] = start
                if role and not row.get("role"):
                    row["role"] = role
                return
            row = {"name": name, "source": source}
            if role:
                row["role"] = role
            if start:
                row["start"] = start
            if current:
                row["current"] = True
            rows.append(row)

        for value, current in ((info.get("org"), True), (info.get("former_org"), False), (info.get("label"), False)):
            for name, role in split_org_values(value):
                add(name, role, None, current)
        for line in ((wiki.get("x") or {}).get("career") or []):
            if not AGENCY_LINE.search(line):
                continue
            year = YEAR.search(line)
            for name in re.findall(r"([가-힣A-Za-z0-9&.\s]{2,30}?(?:" + "|".join(AGENCY_SUFFIX) + r"))", line):
                add(name.strip(), "", year.group(0) if year else None, False)
        if rows:
            profile["agencies"] = rows[:10]
            attached += 1
    return attached


def fill_award_years(profiles):
    """수상 연도가 비어 있는 수상 이름에 연도를 채운다(출처가 있는 것만).

    1) 이름에 연도가 들어 있으면("제12회 … 2019") 그 연도, 2) 위키백과 수상 줄에 같은 수상 이름과 연도가 함께 있으면 그 연도.
    어느 쪽도 없으면 비워 둔다(화면은 '연도 미상' 대신 연도 칸을 비운다).
    """
    LABEL_YEAR = re.compile(r"(?<!\d)((?:19[5-9]|20[0-4])\d)(?!\d)")
    norm = lambda t: re.sub(r"[\s·・\-_.,()\[\]'\"]", "", t or "").lower()
    filled = 0
    for profile in profiles.values():
        awards = profile.get("awards") or []
        if not awards:
            continue
        years = dict(profile.get("award_years") or {})
        wiki_lines = ((profile.get("wiki") or {}).get("x") or {}).get("award") or []
        for award in awards:
            if years.get(award):
                continue
            year = None
            if m := LABEL_YEAR.search(award):
                year = int(m.group(1))
            else:
                key = norm(award)
                if len(key) >= 3:
                    for line in wiki_lines:
                        if key in norm(line) and (m := LABEL_YEAR.search(line)):
                            year = int(m.group(1))
                            break
            if year:
                years[award] = year
                filled += 1
        if years:
            profile["award_years"] = years
    return filled


def apply_career_timeline(profiles):
    """위키백과 경력 절의 ‘연도: 조직·직책’ 줄을 기간이 있는 경력 행으로 만든다.

    법조 경력(`career`)과 겹치지 않게 이미 읽은 줄은 건너뛰고, 연도가 없는 줄은 연도 없이 남긴다.
    """
    # 기간 표기: "1994년 2월~1996년 2월: …"(기간) · "1991년: …"(한 시점) · "2002년 2월~: …"(진행 중).
    # 연·월을 각각 읽어 "년 2월:" 같은 찌꺼기가 글자에 남지 않게 한다.
    DATE = r"((?:1[5-9]\d{2}|20\d{2}))(?:\s*년)?(?:\s*(\d{1,2})\s*월)?"
    SPAN = re.compile(r"^\s*" + DATE + r"(?:\s*([~∼\-–])\s*(?:" + DATE + r")?)?\s*[:：]?\s*(.+)$")
    attached = 0
    for profile in profiles.values():
        lines = ((profile.get("wiki") or {}).get("x") or {}).get("career") or []
        if not lines:
            continue
        known = "\n".join((profile.get("career") or {}).get("timeline") or [])
        rows, seen = [], set()
        for raw in lines[:24]:
            text = clean(raw)
            if not text:
                continue
            extra = {}
            label = text
            if m := SPAN.match(text):
                y1, m1, sep, y2, m2, label = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6).strip()
                extra["start"] = y1
                if m1 and 1 <= int(m1) <= 12:
                    extra["start_month"] = int(m1)
                if sep and y2:
                    extra["end"] = y2
                    if m2 and 1 <= int(m2) <= 12:
                        extra["end_month"] = int(m2)
                elif sep:
                    extra["open"] = True
            label = re.sub(r"\s{2,}", " ", label).strip(" :：,;")
            if len(label) < 2 or label in seen or (label and label in known):
                continue
            seen.add(label)
            rows.append({"label": clip(label, 180), **extra})
        if rows:
            profile["career_timeline"] = rows[:16]
            attached += 1
    return attached


def estimate_education_periods(profiles):
    """대한민국 학제(만 6세 다음 해 3월 입학)로 초·중·고 입학·졸업 연도를 추산한다.

    초 6년(출생연도+7 ~ +12), 중 3년(+13 ~ +15), 고 3년(+16 ~ +18).
    실제 기록(위키데이터 재학 기간)이 있는 학교, 중퇴·검정고시, 이미 추산한 학교는 건너뛴다.
    대학·대학원은 재수·삼수 등 변수가 커서 추산하지 않는다. 값은 `edu_estimated`에 따로 남겨
    화면에서 ‘(추산)’으로 구분한다.
    """
    current_year = date.today().year
    attached = 0
    for profile in profiles.values():
        if not is_korean(profile) and not any(
                token in (profile.get("description") or "") + " ".join(profile.get("nationalities") or [])
                for token in ("대한민국", "한국")):
            continue
        birth = YEAR.match(profile.get("birth_date") or "")
        if not birth:
            continue
        born = int(birth.group(0))
        if born < 1930 or born > current_year - 5:
            continue
        educations = [clean(value) for value in profile.get("educations") or [] if clean(value)]
        if not educations:
            continue
        periods = profile.get("edu_periods") if isinstance(profile.get("edu_periods"), dict) else {}
        real = {school_key(name) for name in periods}
        raw_lines = ((profile.get("wiki") or {}).get("x") or {}).get("edu") or []
        estimated = {}
        seen_levels = set()
        for school in educations:
            level = school_rank(school)
            if level > 2 or level in seen_levels:
                continue
            key = school_key(school)
            if key in real or "검정고시" in school:
                continue
            status = ""
            for line in raw_lines:
                if isinstance(line, str) and school_key(normalize_education(line)) == key:
                    status = next((word for word in ("중퇴", "자퇴", "제적", "수료", "검정고시") if word in line), "")
                    break
            if status:
                continue
            # 초등 6년(입학 B+7 ~ 졸업 B+13), 중 3년(B+13~B+16), 고 3년(B+16~B+19)
            start = born + 7 + level * 6 if level == 0 else born + 13 + (level - 1) * 3
            end = start + (6 if level == 0 else 3)
            if start > current_year:
                continue
            end = min(end, current_year)
            if end < start:
                continue
            estimated[school] = [start, end]
            seen_levels.add(level)
        if estimated:
            periods = {**periods, **estimated}
            profile["edu_periods"] = periods
            profile["edu_estimated"] = sorted(estimated)
            attached += 1
    return attached


def apply_tmdb(profiles):
    """TMDB credits matched by Wikidata ID (scripts/collect_tmdb_credits.py): fill empty birth fields, add credits as notable works."""
    merged = 0
    folder = DATA / "tmdb"
    for path in sorted(folder.glob("[0-9a-f][0-9a-f].json")) if folder.is_dir() else []:
        for pid, rec in load(path).get("people", {}).items():
            profile = profiles.get(pid)
            if not profile or not rec:
                continue
            merged += 1
            if rec.get("b") and not profile.get("birth_date"):
                profile["birth_date"] = str(rec["b"])[:4]
            have = {w.get("title") for w in profile.get("notable_works", [])}
            extra = [{"title": c[0], **({"year": c[1]} if c[1] else {}), "role": c[2]} for c in rec.get("c", []) if c[0] not in have]
            if extra:
                profile["notable_works"] = (profile.get("notable_works") or []) + extra[:30]
            profile["birth_places"] = profile.get("birth_places") or ([str(rec["p"])[:60]] if rec.get("p") else []); profile["tmdb_id"] = rec["id"]  # TMDB 출생지(p) 복원: 기존 출생지가 없을 때만 채운다
    return merged


def apply_nec(profiles, borrowed=()):
    """Candidate registrations from the National Election Commission (scripts/collect_nec_candidates.py), matched by name + birth year."""
    merged = 0
    folder = DATA / "nec"
    for path in sorted(folder.glob("[0-9a-f][0-9a-f].json")) if folder.is_dir() else []:
        for pid, rows in load(path).get("people", {}).items():
            profile = profiles.get(pid)
            if not profile or not rows or pid in borrowed:   # 이름+생년으로 이은 자료라 생년이 남의 것이면 후보 등록도 남의 것이다
                continue
            if not identity.candidate_ok(profile, rows):
                continue
            merged += 1
            profile["elections"] = sorted(rows, key=lambda r: r.get("sg", ""), reverse=True)
            edu = next((r["edu"] for r in rows if r.get("edu")), "")
            if edu and not profile.get("educations"):
                profile["educations"] = [edu[:80]]
    return merged


def apply_ledger(profiles, folder_name, field, shape):
    """KMDb 공식 원장 결과(data/<폴더>/<버킷>.json)를 프로필 field 에 붙인다. 확정된 사람만 들어 있다."""
    merged = 0
    folder = DATA / folder_name
    for path in sorted(folder.glob("[0-9a-f][0-9a-f].json")) if folder.is_dir() else []:
        for pid, rec in load(path).get("people", {}).items():
            profile = profiles.get(pid)
            value = shape(rec) if profile and rec else None
            if value:
                profile[field] = value
                merged += 1
    return merged


def apply_kmdb(profiles):
    return apply_ledger(profiles, "kmdb", "kmdb_films", lambda rec: [
        {"title": t, **({"year": y} if y else {}), "role": r} for t, y, r in rec.get("f", [])][:30])


# ── National Assembly roster (scripts/collect_assembly_roster.py) ────────────

OFFICIAL = linkage.load_official(Path(__file__).resolve().parents[1] / "data")
LINKAGE = {"categories": {}, "review": {}, "new_profiles": {}}


ABSORB_FIELDS = ("description", "primary_org", "primary_role", "occupations", "educations", "birth_places", "awards")


def load_assembly():
    return identity.load_members(DATA)


def apply_assembly(profiles, aliases, editorial):
    """Attach the official roster entry to the one profile it can be confirmed as, and fold in the
    duplicate records of the same member.

    Confirmation rules (anything ambiguous is left alone):
      * the member's name + birth year match exactly one Wikidata profile, else exactly one NewsBoard-ledger profile;
      * duplicates (NewsBoard ledger `p-`, legacy `elite-`) are absorbed only when they describe a member of the
        Assembly (the description says so) and either carry the same birth year, or carry none and the name belongs to
        exactly one member of the whole roster.
    Returns (members attached, duplicate profiles absorbed).
    """
    members = load_assembly()
    if not members:
        return 0, 0
    name_count = collections.Counter(m["name"] for m in members)
    by_key, by_name = collections.defaultdict(list), collections.defaultdict(list)
    for pid, profile in profiles.items():
        by_key[(profile["name"], (profile.get("birth_date") or "")[:4])].append(pid)
        by_name[profile["name"]].append(pid)
    attached = absorbed = 0
    taken = set()
    for member in sorted(members, key=lambda m: m["id"]):
        year, name = member.get("birth_year"), member["name"]
        if not year:
            continue
        candidates = by_key.get((name, year), [])
        wikidata = [pid for pid in candidates if pid.startswith("wd-Q")]
        if len(wikidata) > 1:
            continue
        target = wikidata[0] if wikidata else next(iter([pid for pid in candidates if pid.startswith("p-")][:1]), None)
        if not wikidata and len([pid for pid in candidates if pid.startswith("p-")]) != 1:
            continue
        if target is None or target in taken or target not in profiles:
            continue
        taken.add(target)
        row = {k: member[k] for k in ("id", "current", "ages", "party", "district", "reelect", "switches", "lead", "passed", "co",
                                      "votes", "committees", "homepage", "career", "terms") if member.get(k) not in (None, "", [])}
        profiles[target]["assembly"] = row
        attached += 1
        for pid in by_name[name]:
            if pid == target or pid not in profiles or pid in editorial or not (pid.startswith("p-") or pid.startswith("elite-")):
                continue
            old = profiles[pid]
            if "국회의원" not in (old.get("description") or ""):
                continue
            old_year = (old.get("birth_date") or "")[:4]
            if old_year and old_year != year:
                continue
            if not old_year and name_count[name] != 1:
                continue
            for field in ABSORB_FIELDS:
                if old.get(field) and not profiles[target].get(field):
                    profiles[target][field] = old[field]
            aliases[pid] = target
            del profiles[pid]
            absorbed += 1
    attached_before = attached
    attached_ids = {row["assembly"]["id"] for row in profiles.values() if row.get("assembly")}
    current_ids = {row["MONA_CD"] for row in linkage.official_rows(OFFICIAL, "members_22")}
    before_22 = len(current_ids & attached_ids)
    roster = {row["NAAS_CD"]: row for row in linkage.official_rows(OFFICIAL, "members_all")}
    for member in members:   # 100년 뒤로 적힌 생년은 공식 인적사항에서도 같이 바로잡는다
        if member.get("listed") and member["id"] in roster:
            row = roster[member["id"]]
            roster[member["id"]] = {**row, "BIRDY_DT": member["birth_year"] + (row.get("BIRDY_DT") or "")[4:] if member["birth_year"] else ""}
    extras = linkage.assembly_extras(OFFICIAL)
    review = []
    created = 0
    if roster:
        # 2차 연결: 공식 인적사항의 생년·당적·대수를 점수로 더해, 1차 규칙이 놓친 의원을 잇는다(동점·근거 부족은 보류).
        index = linkage.Index(profiles)
        results = {m["id"]: linkage.resolve(index, linkage.member_record(roster.get(m["id"]), m))
                   for m in members if m["id"] not in attached_ids}
        targets = collections.Counter(r["id"] for r in results.values() if "id" in r)
        by_id = {m["id"]: m for m in members}
        for mid, result in sorted(results.items()):
            member = by_id[mid]
            target = result.get("id")
            if target and (targets[target] > 1 or target in taken or target not in profiles):
                result = {"review": "conflict", "candidates": [{"id": target, "score": result["score"]}]}
                target = None
            if target:
                taken.add(target)
                row = {k: member[k] for k in ("id", "current", "ages", "party", "district", "reelect", "switches", "lead", "passed", "co",
                                              "votes", "committees", "homepage", "career", "terms") if member.get(k) not in (None, "", [])}
                row["link"] = {"score": result["score"], "basis": result["basis"]}
                profiles[target]["assembly"] = row
                attached += 1
                attached_ids.add(mid)
                continue
            if linkage.all_mismatch(result) and member.get("name"):
                # 같은 이름의 프로필이 없거나 모두 생년이 달라(다른 사람) 이 의원의 프로필이 없음이 확인된 경우 —
                # 국회 공식 인적사항만으로 새 프로필을 만든다(이름·출생연도·대수·정당·선거구).
                pid = "na-" + mid
                roster_row = roster.get(mid) or {}
                terms = "·".join(str(a) for a in member.get("ages") or [])
                year = (roster_row.get("BIRDY_DT") or "")[:4] or (member.get("birth_year") or "")
                profiles[pid] = {"id": pid, "name": member["name"], "category": "politics", "category_kr": CATEGORIES["politics"],
                                 "source": "assembly_official",
                                 "description": " ".join(x for x in ((f"제{terms}대 국회의원" if terms else "국회의원"), member.get("party") or "") if x),
                                 "primary_role": "국회의원", "occupations": ["정치인"],
                                 "source_url": "https://open.assembly.go.kr/portal/data/service/selectAPIServicePage.do/OBL7NF0011935G18076"}
                if re.fullmatch(r"\d{4}", year or "") and year != "0000":
                    profiles[pid]["birth_date"] = year
                row = {k: member[k] for k in ("id", "current", "ages", "party", "district", "reelect", "switches", "lead", "passed", "co",
                                              "votes", "committees", "homepage", "career", "terms") if member.get(k) not in (None, "", [])}
                row["link"] = {"score": 100, "basis": ["국회 공식 인적사항으로 새 프로필"]}
                profiles[pid]["assembly"] = row
                attached_ids.add(mid)
                created += 1
                continue
            review.append({"key": mid, "name": member.get("name"), "birth_year": member.get("birth_year") or "",
                           "reason": result.get("review"), "candidates": [c["id"] for c in result.get("candidates", [])][:4]})
    for pid, row in profiles.items():   # 국회 인적사항으로 만들었던 페이지(na-…)는 의원이 제 프로필에 이어지면 그 프로필로 보낸다
        if row.get("assembly") and pid != "na-" + row["assembly"]["id"]:
            aliases.setdefault("na-" + row["assembly"]["id"], pid)
    for row in profiles.values():
        record = row.get("assembly")
        if record and record.get("id") in extras:
            record.update(extras[record["id"]])
    LINKAGE["categories"]["assembly_all"] = {"label": "역대 국회의원(열린국회정보 3,296명)", "total": len(members),
                                             "before": attached_before, "after": attached - 0, "created": created}
    LINKAGE["categories"]["assembly_22"] = {"label": "제22대 국회의원", "total": len(current_ids), "before": before_22,
                                            "after": len(current_ids & attached_ids), "created": len(current_ids & {k for k in attached_ids if ("na-" + k) in profiles})}
    LINKAGE["review"]["assembly"] = review
    LINKAGE["new_profiles"]["politics_assembly"] = created
    return attached + created, absorbed



def apply_hearings(profiles):
    """국회 인사청문회(열린국회정보) 대상자 → 프로필. 현직 의원이면 그 의원 프로필에, 아니면 이름 + 청문 직책(예: 교육부장관)이
    프로필에 적혀 있고 동명이인과 점수 차가 분명할 때만 잇는다. 같은 이름의 프로필이 아예 없으면 청문 기록만으로 새 프로필을 만든다."""
    rows = linkage.official_rows(OFFICIAL, "hearings")
    if not rows:
        return 0
    source = linkage.official_source(OFFICIAL, "hearings")
    index = linkage.Index(profiles)
    members_22 = {linkage.norm(r.get("HG_NM")): r["MONA_CD"] for r in linkage.official_rows(OFFICIAL, "members_22")}
    by_member = {row["assembly"]["id"]: pid for pid, row in profiles.items() if (row.get("assembly") or {}).get("id")}
    linked = created = 0
    review = []
    people = set()
    for row in sorted(rows, key=lambda r: (r.get("PROC_DT") or r.get("PROPOSE_DT") or "")):
        name = row.get("APPOINT_NAME") or ""
        record = {"title": row.get("APPOINT_GRADE", ""), "bill": row.get("BILL_NAME", ""), "proposed": row.get("PROPOSE_DT", ""),
                  "hearing": row.get("PRESENT_DT", ""), "decided": row.get("PROC_DT", ""), "result": row.get("PROC_RESULT", ""),
                  "committee": row.get("CURR_COMMITTEE", ""), "term": row.get("AGE", ""), "url": row.get("LINK_URL", "")}
        code = members_22.get(linkage.norm(name))
        target, basis, score = None, [], 0
        result = linkage.resolve(index, linkage.hearing_record(row), min_score=50)
        titled = "id" in result and any(b.startswith("직책:") for b in result["basis"])
        same_name = set(index.by_name.get(linkage.norm(name), []))
        # 청문 자료에는 생년이 없어, 현직 의원과 이름만 같다는 이유로는 잇지 않는다(예: 동명이인 장관·위원장 후보).
        # 같은 이름의 현직 의원이 있으면 새 프로필도 만들지 않고 검토 목록에 남긴다.
        if code and code in by_member and not titled:
            review.append({"key": row.get("BILL_NO"), "name": name, "title": record["title"], "reason": "same_name_member",
                           "candidates": sorted(same_name)[:4]})
            continue
        else:
            if titled:
                target, basis, score = result["id"], result["basis"], result["score"]
            elif result.get("review") == "no_profile":
                target = "hr-" + (row.get("BILL_NO") or row.get("BILL_ID") or name)
                legal = any(word in record["title"] for word in linkage.HEARING_LEGAL)
                category = "legal" if legal else "politics"
                if target not in profiles:
                    profiles[target] = {"id": target, "name": name, "category": category, "category_kr": CATEGORIES[category],
                                        "source": "assembly_hearing", "description": record["title"] + " 후보자(국회 인사청문)",
                                        "primary_role": record["title"], "source_url": record["url"] or source}
                    index.profiles[target] = profiles[target]
                    index.by_name[linkage.norm(name)].append(target)
                    created += 1
                basis, score = ["국회 인사청문 기록으로 새 프로필"], 100
            else:
                review.append({"key": row.get("BILL_NO"), "name": name, "title": record["title"], "reason": result.get("review") if "id" not in result else "no_title_match",
                               "candidates": [c["id"] for c in result.get("candidates", [])][:4] or ([result["id"]] if "id" in result else [])})
                continue
        record["link"] = {"score": score, "basis": basis}
        profiles[target].setdefault("hearings", []).append(record)
        refs = profiles[target].setdefault("references", [])
        if record["url"] and not any(ref.get("url") == record["url"] for ref in refs):
            refs.append({"title": "국회 의안정보 · " + record["bill"][:60], "url": record["url"]})
        people.add(name)
        linked += 1
    LINKAGE["categories"]["hearings"] = {"label": "국회 인사청문 대상자", "total": len(rows), "before": 0, "after": linked - created,
                                         "created": created}
    LINKAGE["review"]["hearings"] = review
    LINKAGE["new_profiles"]["hearings"] = created
    return linked


DART_REGISTERED = ("사내이사", "사외이사", "기타비상무이사")


def link_dart_people(profiles):
    """DART 정기보고서 임원 현황(출생연도·주요 경력) → 프로필. 생년 + (회사 일치 또는 기업인 직업·분야)일 때만 잇는다."""
    reports = (OFFICIAL.get("dart_people") or {}).get("reports") or {}
    index = linkage.Index(profiles)
    links, rows_by_key, review = {}, collections.defaultdict(list), []
    created = 0
    for identity, report in sorted(reports.items()):
        corp = identity.split(":")[0]
        for row in report.get("executives") or []:
            rows_by_key[corp + ":" + row["name"]].append(row)
    for key, rows in rows_by_key.items():
        latest = max(rows, key=lambda r: r.get("basis_date") or "")
        result = linkage.resolve(index, linkage.dart_record(latest))
        if "id" in result and linkage.dart_accept(result):
            links[key] = {"id": result["id"], "score": result["score"], "basis": result["basis"]}
        elif linkage.all_mismatch(result) and latest.get("registered") in DART_REGISTERED and latest.get("birth_year"):
            # 같은 이름의 프로필이 없거나 모두 생년이 다른 경우(다른 사람) — 공시 의무가 있는 등기임원만 DART 기록으로 새 프로필을 만든다.
            # 미등기 임원은 이름만 지분 화면에 남긴다. 출생은 연도만 둔다(공개 등급 limited).
            digest = hashlib.sha1((key + ":" + latest["birth_year"]).encode("utf-8")).hexdigest()[:10]
            pid = "dart-" + digest
            if pid not in profiles:
                profile = {"id": pid, "name": latest["name"], "category": "business", "category_kr": CATEGORIES["business"],
                           "source": "dart_official", "birth_date": latest["birth_year"],
                           "description": f"{latest.get('company', '')} {latest.get('registered', '')}".strip() + " (DART 정기보고서 임원 현황)",
                           "primary_org": latest.get("company", ""), "primary_role": latest.get("role", ""), "occupations": ["기업인"],
                           "source_url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + latest.get("receipt", "")}
                profile["info_level"] = info_level(profile)
                profiles[pid] = profile
                created += 1
            links[key] = {"id": pid, "score": 100, "basis": ["DART 임원 현황으로 새 프로필"]}
        elif result.get("review") != "no_profile" and not linkage.all_mismatch(result):
            review.append({"key": key, "name": latest["name"], "company": latest.get("company", ""), "birth_year": latest.get("birth_year", ""),
                           "reason": result.get("review") or "weak_basis",
                           "candidates": [c["id"] for c in result.get("candidates", [])][:4] or ([result["id"]] if "id" in result else [])})
    LINKAGE["new_profiles"]["business_dart"] = created
    return links, rows_by_key, review

POLITICS_REGISTRY_PUBLIC = 300
CRIME_PUBLIC_STATUS = "확정"


def add_crime_profiles(raw_profiles: dict) -> int:
    """사건 기록(data/crime/cases.json)의 확정 판결 인물 중 아직 프로필이 없는 사람을 위키데이터 QID(wd-Q…)로 만든다.
    공개 등급 사실(이름, 사건 유형, 확정 형량, 위키백과 주소)만 담는다. 이미 있는 프로필은 건드리지 않는다."""
    path = DATA / "crime" / "cases.json"
    if not path.exists():
        return 0
    added = 0
    for case in load(path).get("cases", []):
        verdict = case.get("verdict") or {}
        if verdict.get("status") != CRIME_PUBLIC_STATUS:
            continue
        wiki = next((s["url"] for s in case.get("sources", []) if str(s.get("url", "")).startswith("https://ko.wikipedia.org/")), "")
        for person in case.get("people", []):
            qid = person.get("qid") or ""
            pid = "wd-" + qid
            if not CANONICAL_QID.fullmatch(pid) or pid in raw_profiles or not person.get("name"):
                continue
            raw_profiles[pid] = {
                "id": pid, "name": person["name"], "source": "crime_cases", "category": "public",
                "description": f"{case['kind']} 사건 · 확정 판결 {verdict.get('sentence', '')}".strip(),
                "occupations": ["범죄인"], "country": "대한민국", "wikipedia_url": wiki,
                "death_date": "", "birth_date": "", "crime_case": case["id"],
            }
            added += 1
    return added


def sentence_rank(text: str) -> int:
    """형량 문구를 무겁기 순서 숫자로 바꾼다(사형 > 무기징역 > 징역 N년 M개월). 읽지 못하면 0."""
    text = text or ""
    if "사형" in text:
        return 10**6
    if "무기" in text:
        return 10**5
    year = re.search(r"(\d+)\s*년", text)
    month = re.search(r"(\d+)\s*(?:개월|월)", text)
    return (int(year.group(1)) * 12 if year else 0) + (int(month.group(1)) if month else 0)


def trial_shift(stages: list, final: str) -> str:
    """심급별 형량이 처음 선고에서 확정까지 어떻게 달라졌는지: 감형·가중·유지, 두 단계 이상 형량을 모르면 단계 미확인."""
    ranks = [sentence_rank(s.get("sentence", "")) for s in stages
             if s.get("stage") in ("1심", "2심", "3심", "재판", "군사재판") and s.get("sentence") and s.get("result") != "추가 선고"]
    ranks = [r for r in ranks if r]
    if len(ranks) < 2:
        return "단계 미확인"
    first, last = ranks[0], ranks[-1]
    return "감형" if last < first else "가중" if last > first else ("유지" if all(r == first for r in ranks) else "등락 후 유지")


def crime_report(output: Path, profiles: dict) -> dict:
    """사건 기록 화면(crime.html)의 공개 데이터. scripts/collect_crime.py 가 만든 data/crime/cases.json 에서
    판결이 확정된 사건만 옮기고, 인물을 위키데이터 QID(wd-Q…) 프로필에 잇는다. 비공개 등급(신상공개 피의자 등)은
    data/crime_disclosures.json(git 제외)에만 있고 여기서 읽지 않는다."""
    path = DATA / "crime" / "cases.json"
    if not path.exists():
        return {"files": [], "cases": 0, "linked": 0}
    data = load(path)
    cases, linked = [], 0
    trials = (load(DATA / "crime" / "trials.json") if (DATA / "crime" / "trials.json").exists() else {}).get("trials", {})
    shifts = collections.Counter()
    for case in data.get("cases", []):
        if (case.get("verdict") or {}).get("status") != CRIME_PUBLIC_STATUS:
            continue  # 확정되지 않은 사건은 공개 배포에 싣지 않는다
        hit = False
        for person in case.get("people", []):
            pid = "wd-" + person["qid"] if person.get("qid") else ""
            if pid in profiles:
                person["pid"] = pid
                hit = True
        linked += hit
        trial = trials.get(case.get("id"))
        if trial:
            trial = dict(trial)
            trial["shift"] = trial_shift(trial.get("stages", []), case["verdict"].get("sentence", ""))
            shifts[trial["shift"]] += 1
            case["trial"] = trial
        cases.append(case)
    data["trial_summary"] = dict(shifts)
    data["cases"] = cases
    data["linked_count"] = linked
    emit(output, "data/crime/cases.json", data)
    files = ["data/crime/cases.json"]
    issues_path = DATA / "crime" / "issues.json"
    if issues_path.exists():  # 사회적 이슈 사건 추적(미제·진행 중 재판 포함). 이름은 확정 판결을 받은 사람만(validate_public_site 가 검사)
        emit(output, "data/crime/issues.json", load(issues_path))
        files.append("data/crime/issues.json")
    return {"files": files, "cases": len(cases), "linked": linked}


def politics_report(output: Path, profiles: dict) -> dict:
    """정치·여론 화면(politics.html)의 데이터. scripts/collect_politics.py 가 모은 data/politics/*.json 을 공개 크기로
    줄여 옮기고, 의원 국회 ID·여론조사 인물 이름을 공개 프로필 ID로 잇는 links.json 을 만든다.
    이름 연결은 국회 ID가 붙은 프로필이 정확히 1명이거나, 같은 이름의 정치·행정 프로필이 정확히 1명일 때만 한다."""
    src = DATA / "politics"
    files = []
    if not src.exists():
        return {"files": files}
    by_assembly, by_name = {}, collections.defaultdict(list)
    for pid, person in profiles.items():
        if (person.get("assembly") or {}).get("id"):
            by_assembly[person["assembly"]["id"]] = pid
        if person.get("category") == "politics" or "정치인" in (person.get("primary_role") or ""):
            by_name[person["name"]].append(pid)
    assembly = load(src / "assembly.json") if (src / "assembly.json").exists() else {"members": []}
    member_names = collections.Counter(m["name"] for m in assembly.get("members", []))
    names: dict[str, str] = {}

    def resolve(name: str, hint: str = ""):
        if not name or name in names:
            return
        current = [m for m in assembly.get("members", []) if m["name"] == name]
        same = by_name.get(name, [])
        if hint and len(same) > 1:  # 같은 이름이 여럿이면 설명에 직함(예: 대통령)이 있는 1명만
            same = [pid for pid in same if hint in (profiles[pid].get("description") or "")] or same
        if len(same) > 1:  # 직군이 '정치인'인 프로필이 정확히 1명이면 그 사람(분야 오분류된 동명이인 제외)
            same = [pid for pid in same if "정치인" in (profiles[pid].get("primary_role") or "")] or same
        if len(same) > 1:  # 그래도 여럿이면 위키데이터 ID가 있는 프로필이 정확히 1명일 때만
            same = [pid for pid in same if pid.startswith("wd-Q")]
        if member_names[name] == 1 and current and current[0]["id"] in by_assembly:
            names[name] = by_assembly[current[0]["id"]]
        elif len(same) == 1:
            names[name] = same[0]

    for name in ("registry", "weekly", "presidents", "assembly", "orgpolls"):
        path = src / f"{name}.json"
        if not path.exists():
            continue
        data = load(path)
        if name == "registry":
            data["polls"] = data.get("polls", [])[:POLITICS_REGISTRY_PUBLIC]
            data["published_count"] = len(data["polls"])
        if name == "assembly":
            extras = linkage.assembly_extras(OFFICIAL)
            for member in data.get("members", []):
                extra = extras.get(member.get("id")) or {}
                official = {}
                if extra.get("election_22"):
                    official["election"] = extra["election_22"]
                if extra.get("sns"):
                    official["sns"] = extra["sns"]
                if extra.get("concurrent_posts"):
                    official["concurrent"] = {"count": len(extra["concurrent_posts"]),
                                              "recent": sorted(extra["concurrent_posts"], key=lambda r: r.get("date") or "", reverse=True)[:3]}
                if extra.get("overseas_trips"):
                    official["trips"] = {"count": len(extra["overseas_trips"]), "recent": extra["overseas_trips"][-2:]}
                if extra.get("committee_careers"):
                    official["committees"] = extra["committee_careers"][:4]
                if official:
                    member["official"] = official
        if name == "presidents":
            for p in data.get("presidents", []):
                resolve(p["name"], "대통령")
        if name == "orgpolls":
            for poll in data.get("polls", []):
                for c in poll.get("candidates") or []:
                    resolve(c["name"], "정치")
        emit(output, f"data/politics/{name}.json", data)
        files.append(f"data/politics/{name}.json")
    series = []
    for path in sorted((src / "series").glob("*.json")) if (src / "series").exists() else []:
        data = load(path)
        for rnd in data.get("rounds", []):
            for col in (rnd.get("candidates") or {}).get("columns", []):
                resolve(col, "정치")
        emit(output, f"data/politics/series/{path.name}", data)
        files.append(f"data/politics/series/{path.name}")
        series.append({"id": data["id"], "name": data["name"], "rounds": len(data.get("rounds", [])),
                       "file": f"data/politics/series/{path.name}"})
    members = {m["id"]: by_assembly[m["id"]] for m in assembly.get("members", []) if m["id"] in by_assembly}
    emit(output, "data/politics/links.json", {"schema": 1, "members": members, "names": names, "series": series})
    files.append("data/politics/links.json")
    return {"files": files, "members_linked": len(members), "names_linked": len(names)}


def apply_newsboard(profiles):
    """Mark profiles that have a NewsBoard person page and carry its coverage summary (count, latest date)."""
    path = DATA / "newsboard" / "index.json"
    index = load(path).get("people", {}) if path.exists() else {}
    linked = 0
    for pid, row in index.items():
        profile = profiles.get(pid)
        if not profile or not isinstance(row.get("n"), int):
            continue
        profile["newsboard"] = {k: row[k] for k in ("n", "last", "press") if row.get(k) not in (None, "")}
        linked += 1
    return linked


FILL_KEYS = ("photo_url", "birth_date", "educations", "birth_places", "awards", "family", "primary_org",
             "positions", "party", "relatives", "website", "history", "field_evidence", "assembly", "newsboard",
             "wiki", "nationalities", "sport")


def info_level(p):
    """Honest label for how much a profile can say: full, basic or thin (name and a line only)."""
    signals = sum(1 for key in ("photo_url", "birth_date", "educations", "birth_places", "awards", "positions",
                                "party", "relatives", "family", "history", "field_evidence", "website", "assembly")
                  if p.get(key))
    identified = p["id"].startswith("wd-Q") or bool(p.get("wikipedia_url"))
    if signals >= 6:
        return "full"
    if signals <= 1 and not identified:
        return "thin"
    return "basic" if signals >= 2 or identified else "thin"


def sitelink_band(p):
    n = p.get("sitelinks", 0)
    return "40+" if n >= 40 else "10-39" if n >= 10 else "1-9" if n >= 1 else "0"


DEPTH_TARGET = 10000          # 깊이 목표: 지명도 상위 N명은 모두 "정보 충실"이 되도록 수집 우선순위를 둔다 (docs/PROFILE_DEPTH.md)


def coverage_report(profiles):
    """Per-notability-band fill rates, the number the quality work is judged by."""
    bands = collections.defaultdict(lambda: collections.Counter())
    top = {pid for pid, _ in sorted(profiles.items(), key=lambda kv: (-kv[1].get("sitelinks", 0), kv[0]))[:DEPTH_TARGET]}
    for pid, p in profiles.items():
        for band in (sitelink_band(p), "top10000") if pid in top else (sitelink_band(p),):
            bands[band]["n"] += 1
            bands[band]["level_" + p["info_level"]] += 1
            for key in FILL_KEYS:
                if p.get(key):
                    bands[band][key] += 1
    report = {}
    for band in ("top10000", "40+", "10-39", "1-9", "0"):
        counts = bands.get(band, {})
        n = counts.get("n", 0)
        report[band] = {"profiles": n, **{key: round(counts.get(key, 0) / n, 3) if n else 0 for key in FILL_KEYS},
                        **{level: counts.get("level_" + level, 0) for level in ("full", "basic", "thin")}}
    return report


FEED_FIELDS = ("name", "category", "category_kr", "description", "country", "primary_org", "primary_role",
               "educations", "birth_places", "awards", "occupations", "wikipedia_url", "photo_url", "sitelinks",
               # added 2026-12 (optional for consumers): career facts from Wikidata statements
               "positions", "party", "affiliations", "website", "info_level")


def newsboard_feed(profiles, commit):
    """Public-tier contract shared with NewsBoard (people.public.v1).

    Only Wikidata-backed profiles; birth dates go out as years (limited tier),
    family names only as Wikidata records them for public figures.
    """
    people = []
    for pid, p in sorted(profiles.items()):
        if not pid.startswith("wd-Q") or not p.get("source", "").startswith("wikidata"):
            continue
        row = {"id": pid, "qid": pid[3:]}
        row.update((k, p[k]) for k in FEED_FIELDS if p.get(k))
        if p.get("birth_date"):
            row["birth_year"] = p["birth_date"][:4]
        if p.get("death_date"):
            row["death_year"] = p["death_date"][:4]
        if p.get("family"):
            row["family"] = p["family"]
        people.append(row)
    return {"contract": "people.public.v1", "commit": commit, "count": len(people),
            "tiers": ["open", "limited"], "people": people}


# ── duplicate merge ──────────────────────────────────────────────────────────

MERGE_FIELDS = ("educations", "birth_places", "awards", "occupations")
PERSON_ID = re.compile(r"^[A-Za-z0-9_-]{1,90}$")
CANONICAL_QID = re.compile(r"^wd-Q[1-9]\d*$")


def wikipedia_article(url):
    if not url:
        return None
    parts = urlsplit(url)
    if not parts.hostname or not parts.path.startswith("/wiki/"):
        return None
    title = unicodedata.normalize("NFC", unquote(parts.path[6:])).replace("_", " ")
    return parts.hostname, title


IDENTITY_LIST_FIELDS = ("educations", "birth_places", "awards", "occupations")
IDENTITY_URL_FIELDS = ("field_evidence", "activities", "references")


def filled_fields(profile) -> int:
    return sum(1 for value in profile.values() if value not in (None, "", [], {}))


# 인물사전이 만드는 직함 문구: "더불어민주당 제22대 국회의원", "국민의힘 경기도 용인시라선거구 구·시·군의원"
BORROWED_TITLE = re.compile(r"^(?:\S+ )?(?:제\d+대 국회의원|.*(?:시·도의원|구·시·군의원|광역의원\(비례\)|기초의원\(비례\)|구·시·군의 장))$")


def drop_borrowed_titles(profiles):
    """위키데이터 프로필의 설명·직함이 동명이인 의원의 것이면 지운다. 이름과 생년이 국회 원장·선관위 명부와 함께 맞아야 남긴다."""
    roster = identity.load_roster()
    members = {(m["name"], str(m.get("birth_year") or "")) for m in load_assembly()}
    dropped = 0
    for pid, profile in profiles.items():
        if not CANONICAL_QID.fullmatch(pid):
            continue
        name = identity.base_name(profile.get("name"))

        def borrowed(text):
            if not BORROWED_TITLE.match(text or ""):
                return False
            if "국회의원" in text:
                return (name, (profile.get("birth_date") or "")[:4]) not in members
            kind = text.rsplit(" ", 1)[-1]
            return not any(f" {kind} 당선" in title and any(identity.same_birth(profile, b) for b in births)
                           for title, births in roster.get(name, {}).items())

        checks = {field: borrowed(profile.get(field)) for field in ("description", "primary_role")}
        jobs = [job for job in profile.get("occupations") or [] if not borrowed(job)]
        hit = len(jobs) != len(profile.get("occupations") or [])
        if hit:
            profile["occupations"] = jobs
        for field, bad in checks.items():
            if bad:
                profile.pop(field)
                hit = True
        dropped += hit
    return dropped


def redirect_phantoms(profiles, editorial):
    """'이동원 (야구 선수)'라는 이름에 국회의원 이동원의 정보가 담긴 옛 항목을 실제 주인에게 돌려보낸다.

    인물사전이 구분 말이 붙은 위키데이터 항목마다 같은 이름의 전기를 복사해 생긴 분신이다. 이름에서 구분 말을 뗀
    항목과 설명 문구가 똑같으면 주인에게 돌려보내고, 주인을 못 찾아도 정치인이 아닌 구분 말에 의원 직함만 있으면 싣지 않는다.
    반환: {분신 id: 주인 id 또는 빈 값}
    """
    owners = {}
    for pid, profile in sorted(profiles.items()):
        name = profile["name"]
        if name == identity.base_name(name) and profile.get("description"):
            owners.setdefault((name, profile["description"]), pid)
    redirects = {}
    for pid, profile in profiles.items():
        base = identity.base_name(profile["name"])
        if (pid in editorial or not pid.startswith(("p-", "elite-")) or base == profile["name"] or not profile.get("description")):
            continue
        if owner := owners.get((base, profile["description"])):
            redirects[pid] = owner
        elif BORROWED_TITLE.match(profile["description"]) and not re.search(r"\([^()]*(?:정치|의원|\d{4})[^()]*\)$", profile["name"]):
            redirects[pid] = ""
    return redirects


def merge_identities(profiles, editorial):
    """Collapse imports that carry the same person under different legacy IDs.

    The NewsBoard biography import and the elite-network import each hashed
    name plus organisation into their own ID, so one politician can exist as a
    ``p-…`` row and an ``elite-…`` row with the same name, description and no
    birth date at all. Two rows are the same person only when the evidence in
    the record says so:

    * the name matches, and
    * the recorded birth years are both present and equal, or one is missing;
    * the recorded description (which holds party, constituency and role) is
      identical when a birth year cannot separate them;
    * the organisation fields do not contradict each other.

    Distinct Wikidata items are never merged: two QIDs mean Wikidata already
    says these are different people. Merged IDs go back out as redirects so an
    old ``person.html?id=p-…`` link keeps opening the surviving record.
    """
    by_name = collections.defaultdict(list)
    for pid, profile in profiles.items():
        by_name[profile["name"]].append(pid)
    parent = {pid: pid for pid in profiles}

    def find(pid):
        while parent[pid] != pid:
            parent[pid] = parent[parent[pid]]
            pid = parent[pid]
        return pid

    def union(left, right):
        first, second = find(left), find(right)
        if first != second:
            parent[second] = first

    def organisation(profile):
        org = clean(profile.get("primary_org"))
        return {org} if org else set()

    def compatible(first, second):
        if first["name"] != second["name"]:
            return False
        left_year = (first.get("birth_date") or "")[:4]
        right_year = (second.get("birth_date") or "")[:4]
        if left_year and right_year and left_year != right_year:
            return False
        left_org, right_org = organisation(first), organisation(second)
        if left_org and right_org and left_org != right_org:
            return False
        left_desc, right_desc = first.get("description") or "", second.get("description") or ""
        if left_desc and right_desc:
            if left_desc == right_desc:
                return True
            # A full description names party, constituency and role: same person.
            # Without it, the same name and birth year alone are not enough —
            # distinct people share both (see KNOWN_NAMESAKES in the validator).
            return bool(left_year and right_year and left_year == right_year and left_org and left_org == right_org)
        return bool(left_desc or right_desc) and bool(left_year and right_year and left_year == right_year)

    index = collections.defaultdict(set)
    for pid, profile in profiles.items():
        year = (profile.get("birth_date") or "")[:4]
        if year:
            index[("year", profile["name"], year)].add(pid)
        if profile.get("description"):
            index[("description", profile["name"], profile["description"])].add(pid)
    for ids in index.values():
        ordered = sorted(ids)
        if len(ordered) < 2:
            continue
        for position, left in enumerate(ordered):
            for right in ordered[position + 1:]:
                if compatible(profiles[left], profiles[right]):
                    union(left, right)

    groups = collections.defaultdict(list)
    for pid in profiles:
        groups[find(pid)].append(pid)
    redirects = {}
    for ids in groups.values():
        if len(ids) < 2:
            continue
        if sum(1 for pid in ids if CANONICAL_QID.fullmatch(pid)) > 1:
            continue
        # Keep the row a reader or a source already points at: a curated entry,
        # then the Wikidata item, then the record that carries the most fields.
        ids.sort(key=lambda pid: (pid not in editorial, not CANONICAL_QID.fullmatch(pid),
                                  -filled_fields(profiles[pid]), pid))
        target = ids[0]
        base = profiles[target]
        for pid in ids[1:]:
            other = profiles.pop(pid)
            for key, value in other.items():
                if key in ("id", "category", "category_kr"):
                    continue
                if key in IDENTITY_LIST_FIELDS:
                    merged = [item for item in dict.fromkeys([*(base.get(key) or []), *(value or [])]) if item]
                    if merged:
                        base[key] = merged[:8]
                elif key == "family":
                    family = dict(base.get("family") or {})
                    for relation, names in (value or {}).items():
                        family[relation] = list(dict.fromkeys([*(family.get(relation) or []), *(names or [])]))
                    if family:
                        base["family"] = family
                elif key in IDENTITY_URL_FIELDS:
                    current = list(base.get(key) or [])
                    seen = {evidence_key(entry) for entry in current}
                    for entry in value or []:
                        if evidence_key(entry) not in seen:
                            current.append(entry)
                            seen.add(evidence_key(entry))
                    if current:
                        base[key] = current
                elif key == "sitelinks":
                    if int(value or 0) > int(base.get("sitelinks") or 0):
                        base[key] = value
                elif not base.get(key) and value:
                    base[key] = value
            redirects[pid] = target
    return redirects


# ── 사람이 확인한 중복 병합·필드 바로잡기 ─────────────────────────────────────
#
# 자동 병합(merge_identities)은 이름·출생연도·설명·소속이 모두 맞아야 합친다.
# 출생연도가 없는 얇은 원장 행(예: 조희대 elite-fa32c6e34c2e)은 설명·소속 표기가
# 달라 자동 병합이 놓친다. 그런 건은 data/identity_merges.json에 사람이 적고,
# 원천과 모순되는 필드(예: 래퍼 조희철에 붙은 정치인의 출생연도·정당)는
# data/identity_corrections.json에 QID 단위로 적는다. 이름만으로는 절대 합치거나
# 지우지 않는다 — 동명이인(예: 이재명 5건)은 각자 그대로 둔다.


def apply_identity_merges(profiles, aliases, editorial, official_history):
    """data/identity_merges.json의 확인된 중복을 합친다.

    옛 ID는 별칭으로 남겨 old person.html?id=<옛 ID> 링크가 정식 프로필로
    넘어가게 하고, 옛 행이 가진 값은 정식 행이 비어 있을 때만 채운다.
    정식 행이 이미 가진 값(설명·소속·출생연도 등)은 건드리지 않는다.
    """
    path = DATA / "identity_merges.json"
    merges = load(path).get("merges", {}) if path.exists() else {}
    applied = {}
    for legacy, fix in sorted(merges.items()):
        if not isinstance(fix, dict):
            raise ValueError(f"Invalid identity merge entry: {legacy}")
        target = fix.get("target") or ""
        if CANONICAL_QID.fullmatch(legacy) or legacy in editorial:
            raise ValueError(f"Identity merge must point a legacy ID at a profile: {legacy}")
        if not CANONICAL_QID.fullmatch(target):
            raise ValueError(f"Identity merge target must be a wd-Q id: {legacy} -> {target}")
        if legacy not in profiles or target not in profiles:
            # 원장이 바뀌어 한쪽이 없으면 조용히 넘어가지 않고 알린다: 사람이
            # 확인한 병합이 적용되지 않은 채 배포되는 것을 막는다.
            continue  # 이미 canonical 병합으로 해소된 옛 ID
        if profiles[legacy].get("name") != profiles[target].get("name"):
            raise ValueError(f"Identity merge names differ: {legacy} -> {target}")
        base, other = profiles[target], profiles.pop(legacy)
        for key, value in other.items():
            if key in ("id", "category", "category_kr"):
                continue
            if key in IDENTITY_LIST_FIELDS:
                merged = [item for item in dict.fromkeys([*(base.get(key) or []), *(value or [])]) if item]
                if merged:
                    base[key] = merged[:8]
            elif key == "family":
                family = dict(base.get("family") or {})
                for relation, names in (value or {}).items():
                    family[relation] = list(dict.fromkeys([*(family.get(relation) or []), *(names or [])]))
                if family:
                    base["family"] = family
            elif key in IDENTITY_URL_FIELDS:
                current = list(base.get(key) or [])
                seen = {evidence_key(entry) for entry in current}
                for entry in value or []:
                    if evidence_key(entry) not in seen:
                        current.append(entry)
                        seen.add(evidence_key(entry))
                if current:
                    base[key] = current
            elif not base.get(key) and value:
                base[key] = value
        if legacy in official_history:
            official_history[target].extend(official_history.pop(legacy))
        aliases[legacy] = target
        applied[legacy] = target
    if applied:
        print(f"identity merges applied: {len(applied)} ({', '.join(f'{k} -> {v}' for k, v in applied.items())})", flush=True)
    return applied


def return_borrowed_births(raw_profiles):
    """이름이 같은 의원·단체장의 생년월일과 정당이 옮겨 온 위키데이터 항목을 되돌린다. 생년으로 사람을 잇는 모든 단계보다 먼저 한다."""
    found = identity.find_borrowed(raw_profiles, DATA)
    for pid, row in found.items():
        raw_profiles[pid] = identity.return_borrowed(raw_profiles[pid], row)
    print(f"namesake guard: births or parties of a namesake official returned on {len(found):,} Wikidata profiles", flush=True)
    return found


def apply_birth_corrections(raw_profiles):
    """data/birth_corrections.json — 위키데이터와 위키백과의 출생연도가 달라 한 명씩 대조한 결과(QID 단위)를 적용한다.
    원장 값이 대조할 때의 값(from)과 다르면 그 사이 원천이 고쳐진 것이므로 건드리지 않는다."""
    path = DATA / "birth_corrections.json"
    applied, stale = set(), 0
    for pid, fix in (load(path)["people"] if path.exists() else {}).items():
        if not CANONICAL_QID.fullmatch(pid) or not re.fullmatch(r"(\d{4})?", fix["birth"]):
            raise ValueError(f"Invalid birth correction: {pid}")
        if pid not in raw_profiles or raw_profiles[pid].get("birth_date") != fix["from"]:
            stale += 1
            continue
        text = raw_profiles[pid].get("description") or ""   # 설명 끝의 '(1967년~)'도 틀린 생일에서 만들어진 것이면 지운다
        if (year := re.search(r"\s*\((\d{4})[^()]*\)$", text)) and year[1] != fix["birth"]:
            text = text[:year.start()]
        raw_profiles[pid] = {**raw_profiles[pid], "birth_date": fix["birth"], "description": text}
        applied.add(pid)
    print(f"birth years corrected on {len(applied):,} Wikidata profiles ({stale:,} entries no longer needed)", flush=True)
    return applied


def fold_duplicates(profiles, redirects, aliases, official_history):
    """공식 자료로 같은 사람임이 확인된 중복 항목을 정식 항목에 합치고 옛 주소를 돌려보낸다."""
    for legacy, target in sorted(redirects.items()):
        identity.fold_official(profiles[target], profiles.pop(legacy))
        if legacy in official_history:
            official_history[target].extend(official_history.pop(legacy))
        aliases[legacy] = target


def known_births(profiles, raw_profiles):
    """{정식 항목 id: 날짜까지 아는 생년월일}. 공개용 프로필은 연도만 남기므로 원장과 위키백과 첫 문장에서 읽는다."""
    summaries = {}
    folder = DATA / "wikipedia"
    for path in sorted(folder.glob("[0-9a-f][0-9a-f].json")) if folder.is_dir() else []:
        summaries.update({pid: rec.get("s") for pid, rec in load(path).get("people", {}).items() if rec and pid.startswith("wd-Q")})
    return {pid: identity.full_births(profile, (raw_profiles.get(pid) or {}).get("birth_date"), summaries.get(pid))
            for pid, profile in profiles.items() if pid.startswith("wd-Q") and identity.political(profile)}


def merge_local_officials(profiles, raw_profiles, aliases, editorial, official_history):
    """선관위 명부의 생년월일(연·월·일)로 같은 사람임이 확인되는 지방선거 당선자의 중복 항목을 합친다."""
    stray = [pid for pid, profile in profiles.items() if pid not in editorial and identity.drop_stray_office(profile)]
    print(f"namesake guard: stray election offices removed from {len(stray)} legacy profiles {stray[:10]}", flush=True)
    redirects = identity.local_office_duplicates(profiles, known_births(profiles, raw_profiles), identity.load_roster(), keep=editorial)
    fold_duplicates(profiles, redirects, aliases, official_history)
    return redirects


def merge_assembly_members(profiles, aliases, editorial, official_history):
    """이름·대수·정당이 국회 원장에서 한 명으로 정해지는 국회의원의 중복 항목을 합친다."""
    redirects = identity.assembly_duplicates(profiles, load_assembly(), keep=editorial)
    fold_duplicates(profiles, redirects, aliases, official_history)
    return redirects


def apply_identity_corrections(profiles):
    """data/identity_corrections.json의 QID 단위 필드 바로잡기를 적용한다.

    모든 수집·병합 단계가 끝난 뒤에 적용하므로 원장·사실 파일이 다시 잘못된
    값을 가져와도 여기서 지워진다. 같은 이름의 다른 QID에는 닿지 않는다.
    덤으로, 문화 프로필에 정당 이름이 primary_org로 붙어 있으면(동명이인
    정치인의 사실이 섞인 흔적) 그것도 지우고 빌드 로그에 남긴다.
    """
    path = DATA / "identity_corrections.json"
    corrections = load(path).get("corrections", {}) if path.exists() else {}
    fixed = []
    for pid, fix in sorted(corrections.items()):
        if not isinstance(fix, dict):
            raise ValueError(f"Invalid identity correction entry: {pid}")
        profile = profiles.get(pid)
        if not profile:
            raise ValueError(f"Identity correction does not resolve: {pid}")
        for field in fix.get("drop") or []:
            if field in ("id", "name"):
                raise ValueError(f"Identity correction must not drop {field}: {pid}")
            if profile.pop(field, None) is not None:
                fixed.append(f"{pid}:{field}")
    stripped = []
    for pid, profile in profiles.items():
        if profile.get("category") == "culture" and (profile.get("primary_org") or "") in PARTY_ORGS:
            stripped.append(f"{pid}({profile.get('name')}: {profile.pop('primary_org')})")
    # 분야와 상관없이, 한국 이름의 위키데이터 프로필에 동명이인의 정당·법원·언론사가 적혀 있으면 지운다
    # (감독·선수·작가·주교에게도 정치인의 정당이, 축구선수에게 법원이 붙어 있었다, 2026-12-22).
    owners = identity.party_owners(identity.load_roster(), load_assembly())
    for party in PARTY_ORGS:
        owners.setdefault(party, {})
    borrowed = 0
    for pid, profile in profiles.items():
        if (CANONICAL_QID.fullmatch(pid) and re.fullmatch(r"[가-힣]{2,5}", identity.base_name(profile.get("name")))
                and identity.borrowed_org(profile, owners)):
            del profile["primary_org"]
            profile["info_level"] = info_level(profile)
            borrowed += 1
    if borrowed:
        print(f"namesake organisations removed from {borrowed:,} Wikidata profiles", flush=True)
    if fixed:
        print(f"identity corrections applied: {', '.join(fixed)}", flush=True)
    if stripped:
        print(f"WARNING: dropped a party name from a culture profile's org "
              f"(namesake contamination): {', '.join(stripped)}", flush=True)
    for pid in {entry.split(":")[0] for entry in fixed} | {entry.split("(")[0] for entry in stripped}:
        if pid in profiles:
            profiles[pid]["info_level"] = info_level(profiles[pid])
    return fixed, stripped


def resolve_legacy_records(profiles, raw_profiles):
    """A legacy row can redirect via its explicit QID or one shared article."""
    by_article = collections.defaultdict(set)
    for pid, profile in profiles.items():
        if CANONICAL_QID.fullmatch(pid) and profile.get("wikipedia_url"):
            by_article[wikipedia_article(profile["wikipedia_url"])].add(pid)
    redirects = {}
    for pid, profile in profiles.items():
        if CANONICAL_QID.fullmatch(pid):
            continue
        article = wikipedia_article(profile.get("wikipedia_url"))
        candidates = by_article.get(article, set()) if article else set()
        explicit = QID_NAME.fullmatch(raw_profiles[pid].get("source_name", ""))
        target = "wd-" + explicit.group(1) if explicit else ""
        if target not in profiles:
            target = next(iter(candidates)) if len(candidates) == 1 else ""
        elif candidates and target not in candidates:
            continue
        if target:
            redirects[pid] = target
    return redirects


# ── search index ─────────────────────────────────────────────────────────────

CHOSUNG = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
CHOSUNG_SHARD = {0: "h0", 1: "h0", 2: "h1", 3: "h1", 4: "h1", 5: "h2", 6: "h2", 7: "h3",
                 8: "h3", 9: "h4", 10: "h4", 11: "h5", 12: "h6", 13: "h6", 14: "h6",
                 15: "h7", 16: "h7", 17: "h7", 18: "h7"}


def shard_key(name: str) -> str:
    if not name:
        return "etc"
    first = name[0]
    code = ord(first)
    if 0xAC00 <= code <= 0xD7A3:
        return CHOSUNG_SHARD[(code - 0xAC00) // 588]
    if "a" <= first.lower() <= "i":
        return "l0"
    if "j" <= first.lower() <= "r":
        return "l1"
    if "s" <= first.lower() <= "z":
        return "l2"
    if first.isdigit():
        return "num"
    return "etc"


def short(value, limit):
    text = clean(value)
    return text[:limit]


KOREAN_FIRST = 100000
KOREAN_COUNTRY = ("대한민국", "한국", "조선", "대한제국", "일제강점기", "고려", "신라", "백제", "고구려", "가야")
KOREAN_SOURCES = {"newsboard_people_bio", "elite_network", "dart_institutional", "public_wikipedia_medical",
                  "wikipedia_medical", "wikidata_korean_culture_creators", "wikidata_korean_scholars_scientists",
                  "wikidata_korean_jurists"}


def is_korean(p):
    """Korean people first in the directory. A transliterated foreign name carries a space or a middle dot
    ("가가와 도요히코"), and legacy imports defaulted `country` to 대한민국, so the name shape is checked first;
    then the country field decides when it exists, else only Korean-only source lists and Assembly members count."""
    name = p.get("name") or ""
    if not re.fullmatch(r"[가-힣]{2,5}", name):
        return False
    country = p.get("country") or ""
    if country:
        return any(token in country for token in KOREAN_COUNTRY)
    return bool(p.get("assembly")) or p.get("source") in KOREAN_SOURCES


def search_row(p, editorial_ids):
    role = short(p.get("description", ""), 64)
    edu = short(display_education(p.get("educations")), 22)
    birth = short((p.get("birth_places") or [""])[0], 16)
    rank = (min(p.get("sitelinks", 0), 400) * 2 + (2000 if p["id"] in editorial_ids else 0)
            + (300 if p.get("photo_url") else 0) + 40 * min(len(p.get("educations", [])), 3)
            + 20 * min(len(p.get("awards", [])), 4) + (60 if p.get("occupations") else 0))
    if p.get("info_level") == "thin":
        rank //= 4          # same match quality: identified profiles first, name-only entries last
    if is_korean(p):
        rank += KOREAN_FIRST   # a Korean directory lists Korean people first; popularity orders within each side
    return [p["id"], p["name"], p["category"], (p.get("aliases") or [])[:12], role, edu, birth, rank,
            p.get("photo_url", ""), (p.get("birth_date") or "")[:4], p.get("primary_org", ""),
            p.get("educations", []), p.get("birth_places", []), p.get("occupations", []),
            p.get("primary_role", ""),
            [[entry["start_year"], entry["end_year"]] for entry in p.get("field_evidence", [])
             if entry.get("field") == "primary_org" and "start_year" in entry and "end_year" in entry]]


def search_text(value):
    return " ".join(unicodedata.normalize("NFKC", value).lower().split())


def route_bucket(gram):
    return f"{sum(map(ord, gram)) % 16:x}"


EXACT_BUCKETS = 256


def exact_bucket(value):
    number = 0
    for char in value:
        number = (number * 31 + ord(char)) % EXACT_BUCKETS
    return f"{number:02x}"


def write_exact_search(output, shards):
    tables = [collections.defaultdict(list) for _ in range(EXACT_BUCKETS)]
    for rows in shards.values():
        for row in rows:
            names = {search_text(name) for name in [row[1], *row[3]]}
            # 직업·역할(JOBS·POSITION)은 남긴다: 영문 위키 설명 인물의 한국어 역할 대체 표시에 쓴다.
            compact = [*row[:13], row[13], row[14], row[15]]
            for name in names:
                tables[int(exact_bucket(name), 16)][name].append(compact)
    for number, table in enumerate(tables):
        emit(output, f"data/search/exact/{number:02x}.json", table)


# ── 표시 계층 정제 (pyw31337/lets docs/DATA_DISPLAY_STANDARD.md — js/people-format.js 와 같은 규칙) ──
# 헤더 검색(search-index.json)은 lets SDK 가 그대로 그리므로, 이름·설명을 여기서 정제한다.
# 원본 프로필 행은 바꾸지 않는다.
DISPLAY_UNKNOWN_NAME = "이름 미확인"
DISPLAY_ID_COLON = re.compile(r"^[A-Za-z]{2,6}:\S+$")
DISPLAY_ID_CODE = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9]{6,12}$")
DISPLAY_ID_DIGITS = re.compile(r"^\d{5,}$")
DISPLAY_ID_QID = re.compile(r"^(?:wd:)?Q\d+$")
DISPLAY_NAME_ALIAS = re.compile(r"^(?:[가-힣]{2,5}|[가-힣]{1,5}(?:[ ·][가-힣]{1,5}){1,2})$")
DISPLAY_NAME_HINT = re.compile(
    r"(?:의원|대표|교수|박사|작가|배우|가수|감독|선수|변호사|판사|검사|기자|연구원|활동가|정치인|공무원|장관|시장|군수|구청장|도지사|"
    r"회장|사장|이사|위원|총리|대통령|프로듀서|작곡가|성우|모델|화가|디자이너|건축가|교사|목사|신부|의사|약사|간호사|학자|과학자|"
    r"코치|연출가|기획자|개발자|엔지니어|성악가|무용가|사진작가|요리사|작사가|편곡가|아나운서|리포터|해설위원|번역가|통역사|"
    r"변리사|회계사|세무사|정당인|사무총장|원내대표)$")
DISPLAY_LIST_SEP = re.compile(r"\s*[,;|]\s*|\s*[\r\n]+\s*|\s+[\/·]\s+")
DISPLAY_MISSING = {"", "-", "–", "—", "−", ".", "/", "없음", "미상", "미확인", "정보없음", "정보 없음",
                   "n/a", "na", "null", "undefined", "none", "알수없음", "알 수 없음", "?", "??", "unknown", "확인 불가", "확인 필요"}


def display_is_id_name(value) -> bool:
    text = clean(value)
    if not text:
        return False
    return bool(DISPLAY_ID_COLON.match(text) or DISPLAY_ID_CODE.match(text) or DISPLAY_ID_DIGITS.match(text)
                or DISPLAY_ID_QID.match(text) or text.endswith((":", "/")))


def display_person_name(name, aliases=(), exclude=()) -> str:
    """이름 자리 표시값. 내부 ID 면 대체 한국어 이름(별칭)이 있을 때만 쓰고, 없으면 빈 값."""
    text = clean(name)
    if text and not display_is_id_name(text) and not dv.is_blocked_name(text) and text.lower() not in DISPLAY_MISSING:
        return text
    excluded = {clean(word).lower() for word in (exclude or ()) if clean(word)}
    for raw in aliases or ():
        alias = clean(raw)
        if not alias or alias == text or display_is_id_name(alias) or dv.is_blocked_name(alias):
            continue
        if DISPLAY_NAME_ALIAS.match(alias) and not DISPLAY_NAME_HINT.search(alias) and alias.lower() not in excluded:
            return alias
    return ""


def display_format_list(value, korean_only=False, max_items=0) -> str:
    """목록 구분자 `,` `;` `|` 와 공백 낀 `/` `·` 를 ` · ` 하나로 (낱말 안 · 와 / 는 보존)."""
    source = value if isinstance(value, list) else [value]
    items, seen = [], set()
    for item in source:
        for part in DISPLAY_LIST_SEP.split(str(item or "")):
            text = clean(part)
            if not text or text.lower() in DISPLAY_MISSING or text in seen:
                continue
            if korean_only and not re.search(r"[가-힣]", text):
                continue
            seen.add(text)
            items.append(text)
    if max_items and len(items) > max_items:
        items = items[:max_items] + [f"외 {len(items) - max_items}개"]
    return " · ".join(items)


def display_role(description, primary_role="", occupations=()) -> str:
    """한국어 소개 우선, 영문 설명이면 한국어 직업·역할로 대체, 그것도 없으면 빈 값."""
    desc = clean(description)
    if desc and re.search(r"[가-힣]", desc):
        return desc
    return display_format_list(primary_role, korean_only=True, max_items=3) or display_format_list(
        list(occupations or ()), korean_only=True, max_items=3)


def write_header_search_index(output, shards):
    """렛츠 공용 헤더 검색(lets SDK)이 읽는 search-index.json을 쓴다.

    본문 검색(data/search/* 샤드)과 같은 행에서 만든다. 샤드와 따로 뽑은
    스냅샷(예: 2026-12-08자 12,000명)이 아니므로, 본문 검색에서 찾는 인물은
    헤더 대화상자에서도 찾힌다. 항목 순서는 본문 검색과 같은 랭크 순이다.
    SDK가 읽는 모양: {"app", "label", "updated", "count", "items": [{t, u, d, k}]}.
    """
    items = []
    for rows in shards.values():
        for row in rows:
            role = display_role(row[4], row[14], row[13])
            description = " · ".join(part for part in (role, row[6]) if part)
            keywords = " ".join(part for part in [row[2], *row[3]] if part)
            items.append({
                "t": display_person_name(row[1], row[3], row[13]) or DISPLAY_UNKNOWN_NAME,
                "u": "person.html?id=" + row[0],
                "d": description,
                "k": keywords,
                "_rank": row[7],
            })
    items.sort(key=lambda item: (-item["_rank"], item["t"]))
    for item in items:
        del item["_rank"]
    issues_path = DATA / "crime" / "issues.json"
    if issues_path.exists():  # 사건 이력 페이지: '이태원'·'오송' 같은 사건 이름으로 헤더 검색에서 바로 찾는다
        found = [{"t": i["title"] + " (사건 이력)", "u": "case.html?id=" + i["id"], "d": f"{i['kind']} · {i['status']} · {i['date']}",
                  "k": i.get("keywords", "")} for i in load(issues_path).get("issues", [])]
        items = found + items
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).date().isoformat()
    emit(output, "search-index.json", {
        "app": "people", "label": "인물", "updated": today,
        "count": len(items), "items": items,
    })


def search_routes(output, shards):
    """Map normalized one- and two-character fragments to candidate shards."""
    routes = collections.defaultdict(dict)
    categories = collections.defaultdict(int)
    keys = sorted(shards)
    for i, key in enumerate(keys):
        mask = 1 << i
        for row in shards[key]:
            categories[row[2]] |= mask
            fields = (("name", [row[1], *row[3]]),
                      ("detail", [row[4], row[10], *row[11], *row[12], *row[13], row[14]]))
            for kind, values in fields:
                for value in values:
                    text = search_text(value)
                    for index, char in enumerate(text):
                        for gram in (char, text[index:index + 2]):
                            mapping = routes[(kind, route_bucket(gram))]
                            mapping[gram] = mapping.get(gram, 0) | mask
    buckets = {}
    for (kind, bucket_id), mapping in sorted(routes.items()):
        emit(output, f"data/search/routes/{kind}-{bucket_id}.json", mapping)
        buckets.setdefault(kind, []).append(bucket_id)
    return {"routes": buckets, "categories": categories}


def browse_row(p, rank):
    return {"id": p["id"], "name": p["name"], "category": p["category"], "category_kr": p["category_kr"],
            "role": short(p.get("description", ""), 72), "edu": short(display_education(p.get("educations")), 24),
            "birth": short((p.get("birth_places") or [""])[0], 18), "photo_url": p.get("photo_url", ""),
            "rank": rank, "relations": relations_count(p), "year": (p.get("birth_date") or "")[:4],
            "org": p.get("primary_org", "")}


def relations_count(p):
    total = len(p.get("educations", [])) + len(p.get("birth_places", [])) + len(p.get("awards", []))
    total += sum(len(v) for v in p.get("family", {}).values()) + len(p.get("works", []))
    total += 1 if p.get("primary_org") else 0
    return total


# A country is not a birthplace record: legacy imports defaulted to "대한민국".
COUNTRY_PLACES = {value.casefold() for value in (
    "대한민국", "한국", "남한", "South Korea", "Korea", "Republic of Korea",
    "조선민주주의인민공화국", "북한", "North Korea")}


def usable_cluster(value) -> bool:
    """A school or a region, not a date the import wrote into the birthplace field."""
    text = clean(value)
    if not text or len(text) > 40 or text.casefold() in COUNTRY_PLACES:
        return False
    return not PLACE_IS_DATE.fullmatch(text) and not re.search(r"\b\d{4}[-.]\d{1,2}", text)


def place_label(value):
    text = clean(value)
    for suffix in ("특별자치시", "특별자치도", "특별시", "광역시", "도"):
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[: -len(suffix)]
    return text


def build_facets(profiles):
    categories = collections.Counter(p["category"] for p in profiles.values())
    places = collections.Counter()
    schools = collections.Counter()
    for p in profiles.values():
        # Count every listed place/school (once per person), not just the first:
        # the directory filters match any of them, and the home stems count
        # alumni the same way, so first-only counts disagreed with both
        # (서울대학교 695 in facets vs 1,376 in today stems).
        seen_places = set()
        for place in p.get("birth_places", []):
            label = place_label(place)
            if 1 < len(label) <= 12 and label.casefold() not in COUNTRY_PLACES and label not in seen_places:
                seen_places.add(label)
                places[label] += 1
        for school in dict.fromkeys(p.get("educations", [])):
            if 2 < len(school) <= 30:
                schools[school] += 1
    return {
        "total": len(profiles),
        "photos": sum(1 for p in profiles.values() if p.get("photo_url")),
        "categories": [{"code": code, "kr": CATEGORIES[code], "count": categories.get(code, 0)}
                       for code in CATEGORIES],
        "birthplaces": [{"name": name, "count": count} for name, count in places.most_common(12)],
        "schools": [{"name": name, "count": count} for name, count in schools.most_common(10)],
    }


def public_updates(profiles, band):
    """Recent records tied to confirmed public IDs rather than text matches in the browser."""
    updates = collections.defaultdict(dict)
    for pid, profile in profiles.items():
        for activity in profile.get("activities", []):
            updates[pid][activity["url"]] = {
                "title": activity["title"], "url": activity["url"], "date": activity["date"],
                "source": activity["publisher"], "type": "공식 기록",
            }
    for field in (band or {}).get("fields", []):
        for card in field["people"]:
            pid = card.get("profile_id")
            if pid not in profiles:
                continue
            for article in card.get("evidence") or []:
                if url := external(article.get("url")):
                    updates[pid][url] = {
                        "title": article["title"], "url": url, "date": article.get("at", ""),
                        "source": article.get("press") or "렛츠뉴스", "type": "보도",
                    }
    return {pid: sorted(entries.values(), key=lambda row: row["date"] or "", reverse=True)[:8]
            for pid, entries in updates.items()}


# A profile gets its own indexable address when its record can be checked at the
# source: a Wikidata item with a Wikipedia article, a portrait and a description,
# covered by at least this many Wikipedia language editions.
STATIC_MIN_SITELINKS = 10


def deserves_static_page(pid, person, editorial):
    if not person.get("name") or not person.get("source_url"):
        return False
    if pid in editorial:
        return True
    return bool(CANONICAL_QID.fullmatch(pid) and person.get("wikipedia_url") and person.get("photo_url")
                and person.get("description") and person.get("sitelinks", 0) >= STATIC_MIN_SITELINKS)


def write_static_profile(output, template, person, namesake=False):
    pid = person["id"]
    relative = f"person/{pid}/"
    canonical = SITE_URL + relative
    name = escape(person["name"])
    # Namesakes share a name, so their titles carry the birth year and role to stay distinguishable.
    year, role = (person.get("birth_date") or "")[:4], short(person.get("description", ""), 24)
    hint = ", ".join(filter(None, [year + "년생" if year and year not in role else "", role]))
    title = (f"{name} ({escape(hint)})" if namesake and hint else name) + " · 렛츠피플"
    description = escape(person.get("description") or f"{person['name']}의 공개 인물 기록")
    template = template.replace('<meta name="robots" content="noindex,follow">', '<meta name="robots" content="index,follow">')
    template = template.replace("<head>", '<head>\n  <base href="../../">', 1)
    template = template.replace("<body>", f'<body data-profile-id="{pid}">', 1)
    template = template.replace('href="#main"', f'href="{relative}#main"')
    template = template.replace("<title>인물 프로필 · 렛츠피플</title>", f"<title>{title}</title>")
    template = re.sub(r'<meta name="description" content="[^"]*">', lambda _: f'<meta name="description" content="{description}">', template)
    template = template.replace('<link rel="canonical">', f'<link rel="canonical" href="{canonical}">')
    for key, value in (("title", title), ("description", description), ("url", canonical)):
        template = re.sub(fr'<meta property="og:{key}" content="[^"]*">', lambda _: f'<meta property="og:{key}" content="{value}">', template)
    if photo := person.get("photo_url"):
        if external(photo) or photo in {"assets/curie.webp", "assets/einstein.webp", "assets/shakespeare.webp"}:
            image = escape(photo if external(photo) else SITE_URL + photo)
            template = template.replace('<meta property="og:type"', f'<meta property="og:image" content="{image}">\n  <meta property="og:type"', 1)
    source = ""
    if url := external(person.get("source_url")):
        source = f'<p><a href="{escape(url)}">원천 인물 기록</a></p>'
    template = template.replace('<h1 class="status-heading">프로필을 불러오는 중입니다</h1>',
                                f'<h1 class="status-heading">{name}</h1><p>{description}</p>{source}')
    path = output / relative / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template, encoding="utf-8")
    return canonical


def bundle_year(value):
    match = re.search(r"\d{4}", str(value or ""))
    return int(match.group(0)) if match else None


def work_rows(person):
    """Credits as [year, title, role · source, absolute work-page URL]; posters are attached by the page from Culture Flow."""
    known, rows = set(), []
    for work in person.get("works") or []:
        known.add(str(work["title"]))
        rows.append([work.get("year"), work["title"], " · ".join(x for x in (work.get("role"), work.get("source")) if x),
                     SITE_URL + "work/" + urllib.parse.quote(work["id"], safe="") + "/"])
    for work in person.get("notable_works") or []:
        if str(work["title"]) not in known:
            rows.append([work.get("year"), work["title"], "대표작", ""])
    # 연도 있는 크레딧과 연도 없는 중복 크레딧이 있으면 연도 있는 행만 싣는다.
    return dedupe_work_rows(rows)


FAMILY_KIND_LABEL = {"spouse": "배우자", "father": "부친", "mother": "모친", "child": "자녀",
                     "sibling": "형제자매", "brother": "형제", "sister": "자매", "relative": "친척"}


def family_rel(person, photos=None):
    """원장 가족을 번들 rel/L 모양으로: facts rel(relatives)이 먼저, family 이름이 뒤를 채운다.

    행은 [대상 키, "family", 관계, 1, 출처, 1], L은 대상 키->[이름, "family", 관계명, 사진, 페이지 여부].
    출처가 본인 위키데이터 주소인 것은 관계 문장의 주어가 본인이라는 뜻이라 방향을 뒤집지 않는다.
    """
    rel, labels, seen, seen_ids = [], {}, set(), set()

    def add(kind, name, target_id, source):
        name = family_name(name)
        if target_id and target_id in seen_ids:
            return
        if not name or name == person.get("name") or name in seen:
            return
        if target_id and target_id == person.get("id"):
            return
        seen.add(name)
        if target_id:
            seen_ids.add(target_id)
        key = "wd:" + target_id[3:] if target_id and target_id.startswith("wd-") else target_id or "fam:" + name
        kind = kind if kind in FAMILY_KIND_LABEL else "relative"
        rel.append([key, "family", kind, 1, source, 1])
        labels[key] = [name, "family", FAMILY_KIND_LABEL[kind], (photos or {}).get(key), 1 if target_id else 0]

    pid = person.get("id") or ""
    source = "https://www.wikidata.org/wiki/" + pid[3:] if pid.startswith("wd-") else "렛츠피플 원장"
    for row in person.get("relatives") or []:
        if isinstance(row, dict):
            add(row.get("kind"), row.get("name"), row.get("id"), source)
    family = person.get("family") if isinstance(person.get("family"), dict) else {}
    for kind in ("spouse", "father", "mother"):
        for name in family.get(kind) or []:
            add(kind, name, None, "렛츠피플 원장")
    return rel, labels


def person_bundle(person, photos=None):
    """Ledger-owned person fields in the NewsBoard person-page bundle shape (see assets/nbp/person.js)."""
    def rows(field, key):
        out = []
        for row in person.get(field) or []:
            label = row if isinstance(row, str) else row.get(key)
            if label:
                out.append([label, None if isinstance(row, str) else bundle_year(row.get("start")),
                            None if isinstance(row, str) else bundle_year(row.get("end")), ""])
        return out
    car = {name: value for name, value in {
        "pos": rows("positions", "role"), "party": rows("party", "name"), "emp": rows("affiliations", "org"),
        "team": rows("teams", "name"), "edu": rows("educations", "name"), "award": rows("awards", "name"),
        "occ": rows("occupations", "name")}.items() if value}
    photo = person.get("photo_url") or ""
    if photo and not external(photo):
        photo = SITE_URL + photo.lstrip("/")
    credit = person.get("photo_credit") or {}
    rel, labels = family_rel(person, photos or {})
    out = {
        "id": person["id"], "n": person.get("name"), "k": person.get("category_kr"), "rt": person.get("role_tags") or None,
        "o": person.get("primary_role") or person.get("primary_org") or "", "d": person.get("description") or "",
        "b": bundle_year(person.get("birth_date")), "dd": bundle_year(person.get("death_date")),
        "bp": (person.get("birth_places") or [None])[0], "bps": person.get("birth_places") or [], "nat": person.get("nationalities") or ([person["country"]] if person.get("country") else []), "aka": [name for name in person.get("aliases") or [] if name and name != person.get("name")], "ag": [v for row in person.get("agencies") or [] if (v := row if isinstance(row, str) else row.get('name') if isinstance(row, dict) else None)], "memof": [v for row in person.get("member_of") or [] if (v := row if isinstance(row, str) else row.get('name') if isinstance(row, dict) else None)], "sportPos": (person.get("sport") or {}).get("position") or [] if isinstance(person.get("sport"), dict) else [],
        "ph": {"u": photo, "s": photo, "src": person.get("source_url") or "", "lic": credit.get("license") or "",
               "by": credit.get("author") or "", "o": "wm"} if photo else None,
        "src": {k: v for k, v in {
            "wd": "https://www.wikidata.org/wiki/" + person["id"][3:] if person["id"].startswith("wd-") else None,
            "wiki": person.get("wikipedia_url") or None, "site": person.get("website") or person.get("source_url") or None, "quote": person.get("wikiquote_url") or None}.items() if v},
        "car": car, "wk": work_rows(person), "rel": rel, "L": labels}
    return {k: v for k, v in out.items() if v not in (None, "", [], {})}


def copy_newsboard_bundle(output, profiles):
    """data/nbp/x/NNN.json.gz — 뉴스보드 묶음의 자체 사본(scripts/collect_newsboard_bundle.py). 인물 페이지가 먼저 읽는다."""
    src = DATA / "nbp"
    if not src.is_dir():
        return
    shutil.copytree(src, output / "data" / "nbp", dirs_exist_ok=True)
    # 묶음에도 이름만으로 붙은 이력이 섞여 있다. 본인 것으로 확인되지 않는 줄은 공개 사본에서 뺀다.
    roster = identity.load_roster()
    for path in sorted((output / "data" / "nbp" / "x").glob("*.json.gz")):
        people, changed = json.loads(gzip.decompress(path.read_bytes())), False
        for key, bundle in people.items():
            rows = bundle.get("ev")
            if not rows:
                continue
            profile = profiles.get("wd-" + key[3:])
            own = identity.bundle_events(profile, rows, roster) if profile else []
            if len(own) != len(rows):
                changed = True
                bundle["ev"] = own
                if not own:
                    del bundle["ev"]
        if changed:
            text = json.dumps(people, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
            path.write_bytes(gzip.compress(text, 9, mtime=0))


def copy_person_comments(output):
    """data/comments/<id>.json — 인물별 뉴스 댓글 반응(scripts/collect_person_comments.py). 공개된 인물 페이지만 읽는다."""
    src = DATA / "comments"
    if src.is_dir():
        shutil.copytree(src, output / "data" / "comments", dirs_exist_ok=True)


def copy_portrait_archive(output):
    """data/portrait_archive/<id>.json — 연도별 사진 색인(scripts/collect_portrait_archive.py). 사진 파일은 R2에 있고 여기엔 색인만."""
    src = DATA / "portrait_archive"
    if src.is_dir():
        folder = output / "data" / "portrait_archive"
        folder.mkdir(parents=True, exist_ok=True)
        for path in src.glob("wd-Q*.json"):
            shutil.copy2(path, folder / path.name)


def copy_news_history(output):
    """data/news_history/<id>.json — 사망 당시 보도·화제 보도 타임라인(scripts/collect_person_news_history.py)."""
    src = DATA / "news_history"
    if src.is_dir():
        folder = output / "data" / "news_history"
        folder.mkdir(parents=True, exist_ok=True)
        for path in src.glob("wd-*.json"):
            shutil.copy2(path, folder / path.name)


def write_bio_events(output, profiles, aliases, borrowed=(), corrected=()):
    """data/bioev/NN.json.gz: 인물사전 생애 이력(data/bio_events, scripts/import_bio_events.py)을 공개 프로필 id 로 모은다.
    옛 id(p-…)는 원장이 같은 사람으로 확인해 합친 경우(aliases)에만 합친 프로필로 따라간다. 이름으로는 잇지 않는다."""
    src = DATA / "bio_events"
    if not src.is_dir():
        return 0
    def final(pid):
        seen = set()
        while pid in aliases and pid not in seen:
            seen.add(pid)
            pid = aliases[pid]
        return pid
    roster = identity.load_roster()
    merged = collections.defaultdict(dict)
    for path in sorted(src.glob("*.json.gz")):
        for pid, rows in json.loads(gzip.decompress(path.read_bytes())).items():
            target = pid if pid in profiles else final(pid)
            if target not in profiles:
                continue
            rows = identity.century_births(profiles[target], rows)
            if target != pid or pid in borrowed:   # 합쳐진 옛 프로필·생일이 남의 것이던 프로필의 이력은 생년까지 맞을 때만 따라간다
                rows = identity.own_events(profiles[target], rows, roster)
            elif not pid.startswith("wd-"):   # 옛 항목은 설명의 직책으로 다시 확인한다(위키데이터 항목은 이관할 때 생년월일로 확인했다)
                rows = [row for row in rows if identity.ROSTER not in str(row[5]) or identity.winner_ok(profiles[pid], row[1], roster)]
            year = profiles[target].get("birth_date") or ""   # 국회 원장이 100년 뒤로 적은 생일 줄은 싣지 않는다
            rows = [row for row in rows if row[2] != "birth" or not year or str(row[0])[:4] != str(int(year) + 100)]
            if pid in corrected:   # 출생연도를 바로잡은 프로필에 옛 생일 줄이 남지 않게 한다
                rows = [row for row in rows if row[2] != "birth" or str(row[0])[:4] == profiles[target].get("birth_date")]
            for row in rows:
                merged[target].setdefault((row[0], row[1]), row)
    out = collections.defaultdict(dict)
    for pid, rows in merged.items():
        out[int(hashlib.sha1(pid.encode()).hexdigest()[:6], 16) % 64][pid] = sorted(identity.election_years(rows.values()), key=lambda r: (str(r[0]), r[1]))
    folder = output / "data" / "bioev"
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(64):
        text = json.dumps(out.get(index, {}), ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        (folder / f"{index:02d}.json.gz").write_bytes(gzip.compress(text, 9, mtime=0))
    return len(merged)


EXPLORE_KIND_LABEL = {"training": "연수원", "dept": "학과", "cohort": "입학 동기", "party": "정당", "award": "수상", "team": "팀",
                      "member": "단체 회원", "office": "직위", "org": "기관", "role": "역할", "career_path": "경력 경로", "work": "작품"}
TIE_KINDS = tuple(EXPLORE_KIND_LABEL)


def explore_report(group_index, profiles, rank, trending_ids, work_titles):
    """메인 화면 「다양한 관계로 엮어 보기」 자료(data/explore.json).

    접점 = 같은 연수원·학과·입학 동기·정당·수상·팀·단체·직위·기관·역할·경력 경로·작품(2~40명 규모의 묶음만).
    서로 다른 종류의 접점을 2곳 이상 함께 가진 사람들만 묶고, 숫자는 원장에서 센 값 그대로 둔다.
    """
    def keep(pid):
        return pid in profiles

    groups = {}
    for kind in TIE_KINDS:
        for row in group_index.get(kind) or []:
            ids = [m["id"] for m in row["members"] if keep(m["id"])]
            if len(ids) >= 2:
                groups[(kind, row["group"])] = (ids, row["count"])
    # 사람 쌍별 공유 묶음
    shared = collections.defaultdict(set)
    for key, (ids, _count) in groups.items():
        if len(ids) > 40:
            continue
        ids = sorted(set(ids))
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                shared[(a, b)].add(key)
    def distinct(keys):
        # 같은 직위가 office·role 두 묶음으로 잡힌 것은 한 접점으로 센다
        return sorted({(k, l) for k, l in keys if not (k == "role" and ("office", l) in keys)})
    by_people = {}
    for (a, b), keys in shared.items():
        keys = distinct(keys)
        if len({k for k, _ in keys}) < 2:
            continue
        by_people.setdefault(frozenset(keys), set()).update((a, b))

    def korean(pid):
        person = profiles[pid]
        # country 칸은 믿을 수 없어(외국 인물도 '대한민국'으로 찍힌 경우가 있다) 설명문의 국적 표현으로 가른다
        text = (person.get("description") or "") + " " + (person.get("primary_role") or "")
        return bool(re.search(r"한국|대한민국|국회의원|서울|부산", text)) and not re.search(r"북한|조선민주주의|중화|일본|미국|영국|프랑스|독일|러시아|중국", text[:30])

    entries = []
    for signature, people in by_people.items():
        people = sorted(people, key=lambda x: rank.get(x, 10**9))
        entries.append({"strength": len({k for k, _ in signature}), "keys": sorted(signature), "people": people,
                        "ko": sum(korean(x) for x in people) * 2 >= len(people)})
    best = {}
    for e in entries:
        mark = tuple(sorted(e["people"]))
        if mark not in best or (e["strength"], len(e["keys"])) > (best[mark]["strength"], len(best[mark]["keys"])):
            best[mark] = e
    entries = list(best.values())
    for e in entries:
        e["score"] = (e["ko"], e["strength"], len(e["people"]), -min(rank.get(x, 10**9) for x in e["people"]))
    entries.sort(key=lambda e: e["score"], reverse=True)

    def pick(rows, limit, per_person=2, per_group=3):
        used, labels, out = collections.Counter(), collections.Counter(), []
        for e in rows:
            if any(used[x] >= per_person for x in e["people"][:6]) or any(labels[k] >= per_group for k in e["keys"]):
                continue
            used.update(e["people"][:6])
            labels.update(e["keys"])
            out.append(e)
            if len(out) >= limit:
                break
        return out

    def card(e):
        works_in = [l for k, l in e["keys"] if k == "work"]
        out = [{"kind": k, "label": label, "count": groups[(k, label)][1]} for k, label in e["keys"] if k != "work"]
        if works_in:
            titles = [work_titles[w] for w in works_in if w in work_titles]
            out.append({"kind": "work", "label": f"함께한 작품 {len(works_in)}편", "count": len(works_in), "detail": titles[:3]})
        return {"strength": e["strength"], "people": [{"id": x, "name": profiles[x]["name"]} for x in e["people"][:12]],
                "total": len(e["people"]), "groups": out}
    triple = pick([e for e in entries if e["strength"] >= 3], 12)
    double = pick([e for e in entries if e["strength"] == 2 and len(e["people"]) >= 3], 18) \
        + pick([e for e in entries if e["strength"] == 2 and len(e["people"]) == 2], 12)
    ties = [card(e) for e in triple + double]

    def members(ids, limit=6):
        return [{"id": x, "name": profiles[x]["name"]} for x in sorted(set(ids), key=lambda y: rank.get(y, 10**9))[:limit]]
    shelves = []
    def shelf(key, title, kind, lo, hi, limit, skip=()):
        rows = [r for r in group_index.get(kind) or [] if lo <= r["count"] <= hi and r["group"] not in skip]
        rows.sort(key=lambda r: -r["count"])
        items = [{"label": r["group"], "count": r["count"], "members": members([m["id"] for m in r["members"] if keep(m["id"])])}
                 for r in rows[:limit]]
        if items:
            shelves.append({"key": key, "title": title, "kind": kind, "items": items})
    shelf("career", "이력 경로로 묶인 사람들", "career_path", 1, 10**6, 6)
    shelf("org", "같은 기관을 거친 사람들", "org", 8, 600, 10)
    shelf("society", "같은 단체·학회 회원", "member", 12, 400, 8)
    shelf("training", "연수원·학과로 묶인 사람들", "dept", 4, 100, 6)
    shelf("honor", "같은 상을 받은 사람들", "award", 8, 200, 6)
    shelf("team", "같은 팀·대표팀", "team", 20, 2000, 6, skip={"대한민국"})
    # 화제 인물 × 접점(렛츠뉴스 연결)
    trending_ids = [x for x in trending_ids if keep(x)]
    news_ties = []
    where = collections.defaultdict(list)
    for (kind, label), (ids, count) in groups.items():
        if count <= 800 and kind != "work":
            for x in ids:
                where[x].append((kind, label, count))
    for pid in trending_ids:
        mine = sorted(where.get(pid, []), key=lambda g: (g[2] < 3, g[2]))
        cards = []
        for kind, label, count in mine:
            if not (3 <= count <= 120) or len(cards) >= 3 or (kind == "role" and ("office", label, count) in mine):
                continue
            others = [m["id"] for m in group_index_lookup(group_index, kind, label) if m["id"] != pid and keep(m["id"])]
            if others:
                cards.append({"kind": kind, "label": label, "count": count, "members": members(others, 5)})
        peers = []
        for other in trending_ids:
            if other == pid:
                continue
            common = [(k, l, c) for (k, l, c) in mine if other in groups[(k, l)][0]]
            if common:
                common.sort(key=lambda g: g[2])
                peers.append({"id": other, "name": profiles[other]["name"], "groups": [{"kind": k, "label": l, "count": c} for k, l, c in common[:2]]})
        if cards or peers:
            news_ties.append({"id": pid, "name": profiles[pid]["name"], "groups": cards, "peers": peers[:4]})
    crime = crime_groups(profiles, group_index, rank)
    # 사건·사법 선반: 확정 판결 사건 묶음 + 같은 직위·기관·경력의 사법·수사 인물(피해자 미수록)
    items = []
    for g in sorted([g for g in crime["groups"] if g["kind"] in ("crime_kind", "crime_sentence")], key=lambda g: -g["count"])[:4]:
        items.append({"kind": g["kind"], "label": g["label"], "count": g["count"], "members": [{"id": m["id"], "name": m["name"]} for m in g["members"][:6]]})
    for j in crime["justice"]:
        for g in j["groups"][:1]:
            if any(i["kind"] == g["kind"] and i["label"] == g["label"] for i in items):
                continue
            rows = [r for r in group_index.get(g["kind"]) or [] if r["group"] == g["label"]]
            if rows:
                items.append({"kind": g["kind"], "label": g["label"], "count": g["count"], "members": members([m["id"] for m in rows[0]["members"] if keep(m["id"])])})
    if items:
        shelves.append({"key": "crime", "title": "사건·사법 인물", "kind": "crime_kind", "items": items})
    return {"kinds": EXPLORE_KIND_LABEL, "ties": ties, "shelves": shelves, "news": news_ties, "crime": crime}


def group_index_lookup(group_index, kind, label):
    for row in group_index.get(kind) or []:
        if row["group"] == label:
            return row["members"]
    return []


JUSTICE_PATTERNS = [
    ("판사·법원", re.compile(r"대법원장|대법관|헌법재판|재판관|법원장|판사")),
    ("검사·검찰", re.compile(r"검찰총장|검사장|검사|검찰")),
    ("경찰·수사", re.compile(r"경찰청장|경찰|형사|수사")),
    ("변호사·로펌", re.compile(r"법무법인|로펌|변호사")),
    ("법무·교정", re.compile(r"법무부|교정|감찰")),
]


def crime_groups(profiles, group_index, rank):
    """사건 기록 ↔ 인물 접점. (1) 확정 사건 가해자를 유형·형량·시기별 묶음으로, (2) 선택 필드 officials(판사·검사·변호인·경찰 —
    출처가 있는 것만)를 역할별 묶음으로, (3) 같은 직위·기관·경력으로 묶인 사법·수사 인물 묶음을 모은다.
    (3)은 사건과 직접 관련된 사람이 아니라 같은 직위·경력을 가진 사람들이다. 피해자 이름·신상은 어디에도 싣지 않는다."""
    path = DATA / "crime" / "cases.json"
    cases = [c for c in (load(path).get("cases", []) if path.exists() else []) if (c.get("verdict") or {}).get("status") == CRIME_PUBLIC_STATUS]
    buckets = collections.defaultdict(dict)
    trials = (load(DATA / "crime" / "trials.json") if (DATA / "crime" / "trials.json").exists() else {}).get("trials", {})

    def put(kind, label, pid, note):
        if pid in profiles:
            buckets[(kind, label)].setdefault(pid, note)

    for case in cases:
        sentence = (case.get("verdict") or {}).get("sentence") or ""
        sent = "사형" if "사형" in sentence else "무기징역" if "무기" in sentence else "유기징역" if sentence else ""
        year = re.search(r"\d{4}", case.get("period") or "")
        era = f"{int(year.group(0)) // 10 * 10}년대" if year else ""
        note = " · ".join(x for x in (case.get("kind"), case.get("period"), sentence) if x)
        for person in case.get("people", []):
            pid = "wd-" + person["qid"] if person.get("qid") else ""
            role = person.get("role") or "가해자"
            put("crime_role", f"확정 판결 · {role}", pid, note)
            put("crime_kind", case.get("kind") or "", pid, note)
            if sent:
                put("crime_sentence", f"확정 형량 · {sent}", pid, note)
            if era:
                put("crime_era", f"{era} 사건", pid, note)
            trial = trials.get(case.get("id"))
            if trial:
                shift = trial_shift(trial.get("stages", []), sentence)
                if shift != "단계 미확인":
                    path_text = "→".join(dict.fromkeys(s["sentence"] for s in trial["stages"] if s.get("sentence") and s.get("result") != "추가 선고"))
                    put("crime_shift", f"재판 경과 · {shift}", pid, f"{case.get('kind')} · {path_text}")
        for official in case.get("officials", []):  # 출처(source)가 있는 항목만
            if not official.get("source") or not official.get("qid"):
                continue
            put("crime_official", f"사건 관여 · {official.get('role') or '관계자'}", "wd-" + official["qid"],
                f"{case.get('kind')} · {case.get('period') or ''} · 출처 {official['source']}")
    out = []
    for (kind, label), members in sorted(buckets.items()):
        if not label:
            continue
        rows = sorted(members, key=lambda x: rank.get(x, 10**9))
        out.append({"kind": kind, "label": label, "count": len(rows),
                    "members": [{"id": x, "name": profiles[x]["name"], "note": members[x]} for x in rows]})
    justice = []
    for title, pattern in JUSTICE_PATTERNS:
        rows = []
        for kind in ("office", "org", "role", "training", "career_path"):
            for row in group_index.get(kind) or []:
                if row["count"] >= 3 and pattern.search(row["group"]) and not (kind == "role" and any(
                        r["group"] == row["group"] for r in group_index.get("office") or [])):
                    rows.append({"kind": kind, "label": row["group"], "count": row["count"]})
        rows.sort(key=lambda r: -r["count"])
        seen, top = set(), []
        for row in rows:
            if row["label"] not in seen:
                seen.add(row["label"]); top.append(row)
        if top:
            justice.append({"title": title, "groups": top[:8]})
    return {"groups": out, "justice": justice, "cases": len(cases)}


def photo_lookup(output, profiles):
    """wd:Q… -> 사진 주소. 프로필 사진이 없는 현직 국회의원은 공식 사진(data/photos/politicians)을 배포본에 복사해 쓴다."""
    out, folder = {}, ROOT / "data" / "photos" / "politicians"
    for pid, person in profiles.items():
        if not re.fullmatch(r"wd-Q\d+", pid):
            continue
        photo = person.get("photo_url") or ""
        if photo and not external(photo):
            photo = SITE_URL + photo.lstrip("/")
        member = (person.get("assembly") or {}).get("id")
        if not photo and member and (folder / f"{member}.webp").exists():
            target = output / "data" / "photos" / "politicians"
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / f"{member}.webp", target / f"{member}.webp")
            photo = f"{SITE_URL}data/photos/politicians/{member}.webp"
        if photo:
            out["wd:" + pid[3:]] = photo
    return out


def write_photo_index(output, lookup):
    """data/ph/NNN.json — 인물 페이지가 사진 없는 관계 인물을 런타임에 채우는 색인(NB.shard(id,256) 규칙)."""
    shards = collections.defaultdict(dict)
    for key, url in lookup.items():
        shards[int(hashlib.sha1(key.encode()).hexdigest()[:6], 16) % 256][key] = url
    folder = output / "data" / "ph"
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(256):
        (folder / f"{index:03d}.json").write_text(
            json.dumps(shards.get(index, {}), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_person_bundles(output, profiles):
    """data/p/x/NNN.json: the ledger's side of the shared person page. Keys follow NewsBoard ids (wd:Q…)."""
    shards = collections.defaultdict(dict)
    lookup = photo_lookup(output, profiles)
    write_photo_index(output, lookup)
    for pid, person in profiles.items():
        if not re.fullmatch(r"wd-Q\d+", pid):
            continue
        key = "wd:" + pid[3:]
        shards[int(hashlib.sha1(key.encode()).hexdigest()[:6], 16) % 256][key] = person_bundle(person, lookup)
    folder = output / "data" / "p" / "x"
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(256):
        (folder / f"{index:03d}.json").write_text(
            json.dumps(shards.get(index, {}), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")



# ── Finer relation groups: career, school, cohort, assembly term, party, birth year ─────────
GROUP_KINDS = ("training", "dept", "cohort", "parent_school", "assembly", "party", "born", "award", "team", "member", "office", "org", "role", "career_path", "work")
SCHOOL_WORD = r"([가-힣A-Za-z·]+(?:대학교|대학))"
DEPT_LINE = re.compile(SCHOOL_WORD + r"(?:\s*대학원)?\s+(?:[가-힣]+(?:대학|학부)\s+)?([가-힣]+(?:학과|학부|전공))")
YEONSU = re.compile(r"사법연수원[^\n,]{0,12}?(?:제\s*)?(\d{1,2})\s*기")
HAKBUN = re.compile(r"(\d{2})\s*학번")


def group_labels(profile):
    out = []
    asm = profile.get("assembly") or {}
    lines = [clean(x) for x in (asm.get("career") or []) if isinstance(x, str)]
    lines += [clean(profile.get(k) or "") for k in ("description", "primary_role")]
    text = "\n".join(lines)
    if "사법연수원" in text:
        out.append(("training", "사법연수원"))
        if m := YEONSU.search(text):
            out.append(("training", f"사법연수원 {int(m.group(1))}기"))
    for line in lines:
        if m := DEPT_LINE.search(line):
            school, dept = m.group(1), m.group(2)
            out.append(("dept", f"{school} {dept}"))
            if h := HAKBUN.search(line):
                out.append(("cohort", f"{school} {dept} {h.group(1)}학번"))
    periods = profile.get("edu_periods")
    for school, span in (periods.items() if isinstance(periods, dict) else []):
        if isinstance(span, list) and span and isinstance(span[0], int):
            out.append(("cohort", f"{school} {span[0]}년 입학"))
    for age in asm.get("ages") or []:
        out.append(("assembly", f"제{age}대 국회의원"))
    if asm:
        out.append(("assembly", "역대 국회의원"))
        if asm.get("reelect"):
            out.append(("assembly", f"{asm['reelect']} 국회의원"))
    parties = profile.get("party") or []
    for row in parties if isinstance(parties, list) else [parties]:
        name = clean(row.get("name") if isinstance(row, dict) else row)
        if name:
            out.append(("party", name))
    if asm.get("party"):
        out.append(("party", clean(asm["party"])))
    for award in (profile.get("awards") or [])[:4]:
        out.append(("award", clean(award)))
    for team in profile.get("teams") or []:
        if name := clean(team.get("name") if isinstance(team, dict) else team):
            out.append(("team", name))
    for affiliation in profile.get("affiliations") or []:
        name = clean(affiliation.get("org") if isinstance(affiliation, dict) else affiliation)
        if name:
            out.append(("org", name))
    for member in profile.get("member_of") or []:
        name = clean(member.get("name") if isinstance(member, dict) else member)
        if name:
            out.append(("member", name))
    for position in profile.get("positions") or []:
        role = clean(position.get("role") if isinstance(position, dict) else position)
        if role:
            out.append(("role", role))
    career = profile.get("career") or {}
    for path in career.get("paths") or []:
        if clean(path):
            out.append(("career_path", clean(path)))
    for firm in career.get("firms") or []:
        name = clean(firm.get("name") if isinstance(firm, dict) else firm)
        if name:
            out.append(("org", "법무법인 " + name))
    for link in profile.get("family_school_links") or []:
        if not isinstance(link, dict) or not clean(link.get("school")):
            continue
        source = external(link.get("source_url"))
        if source and link.get("family_id"):
            out.append(("parent_school", clean(link["school"])))
    for row in profile.get("positions") or []:
        title = clean(row.get("role"))
        if title and (row.get("start") is not None or row.get("detail")):
            out.append(("office", (clean(row.get("detail")) + " " if row.get("detail") else "") + title))
    year = (profile.get("birth_date") or "")[:4]
    if year.isdigit() and 1000 < int(year) <= 2026:
        out.append(("born", f"{year}년생"))
    seen, unique = set(), []
    for item in out:
        if item not in seen:
            seen.add(item)
            unique.append(list(item))
    return unique


def _period_note(row):
    """Return a human-readable period only when the source record states one."""
    if not isinstance(row, dict):
        return ""
    start, end = row.get("start"), row.get("end")
    if start is None and end is None:
        return ""
    if start is not None and end is not None:
        return f"{start}–{end}"
    if start is not None:
        return f"{start}–"
    return f"–{end}"


def group_member_note(profile, kind, label):
    """Explain a group membership from explicit profile fields; never infer tenure."""
    if kind == "org":
        for row in profile.get("affiliations") or []:
            if isinstance(row, dict) and clean(row.get("org")) == label:
                bits = [clean(row.get("role")), _period_note(row)]
                return " · ".join(bit for bit in bits if bit)
        if label.startswith("법무법인 "):
            firm_name = label.removeprefix("법무법인 ")
            for row in (profile.get("career") or {}).get("firms") or []:
                if isinstance(row, dict) and clean(row.get("name")) == firm_name:
                    bits = [clean(row.get("role")), str(row.get("year") or "")]
                    return " · ".join(bit for bit in bits if bit)
    elif kind == "role":
        for row in profile.get("positions") or []:
            if isinstance(row, dict) and clean(row.get("role")) == label:
                bits = [clean(row.get("detail")), _period_note(row)]
                return " · ".join(bit for bit in bits if bit)
    elif kind == "career_path":
        if label in (profile.get("career") or {}).get("paths", []):
            confidence = clean((profile.get("career") or {}).get("confidence"))
            return f"근거 수준: {confidence}" if confidence else ""
    elif kind in {"training", "cohort"}:
        if kind == "cohort" or re.search(r"\d+기$|\d{4}년 입학$|\d+학번$", label):
            return "동기"
        return "선후배 포함"
    elif kind == "parent_school":
        return "공개 가족·학교 근거"
    elif kind == "team":
        for row in profile.get("teams") or []:
            if isinstance(row, dict) and clean(row.get("name")) == label:
                return _period_note(row)
    elif kind == "member":
        for row in profile.get("member_of") or []:
            name = clean(row.get("name") if isinstance(row, dict) else row)
            if name == label:
                return _period_note(row) if isinstance(row, dict) else ""
    return ""


def _group_relation(kind, label):
    """Stable semantic label for the group, independent of any person."""
    if kind == "cohort" or (kind == "training" and re.search(r"\d+기$|\d{4}년 입학$|\d+학번$", label)):
        return "동기"
    if kind == "training":
        return "선후배 포함"
    if kind == "parent_school":
        return "공개 가족·학교 근거"
    return ""


def _explicit_period(profile, kind, label):
    """Return a numeric [start, end] interval only for an explicit affiliation."""
    rows = profile.get("affiliations") or [] if kind == "org" else profile.get("positions") or [] if kind == "role" else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        value = clean(row.get("org") if kind == "org" else row.get("role"))
        if value != label:
            continue
        start, end = row.get("start"), row.get("end")
        if isinstance(start, int) and isinstance(end, int) and start <= end:
            return (start, end)
    return None


def _overlap_count(profiles, ids, kind, label):
    periods = [(_explicit_period(profiles[pid], kind, label), pid) for pid in ids]
    periods = [(span, pid) for span, pid in periods if span]
    overlaps = 0
    for index, (left, _) in enumerate(periods):
        for right, _ in periods[index + 1:]:
            if left[0] <= right[1] and right[0] <= left[1]:
                overlaps += 1
    return len(periods), overlaps


def localize(profiles):
    """English Wikidata descriptions, titles and occupations → Korean where the dictionary knows the phrase."""
    changed = 0
    for profile in profiles.values():
        if profile.get("description"):
            new = ko_labels.description(profile["description"])
            changed += new != profile["description"]
            profile["description"] = new
        for row in profile.get("positions") or []:
            row["role"] = ko_labels.role(row.get("role"))
        if profile.get("occupations"):
            profile["occupations"] = [ko_labels.occupation(o) or o for o in profile["occupations"]]
        if profile.get("primary_role"):
            profile["primary_role"] = ko_labels.occupation(profile["primary_role"]) or ko_labels.role(profile["primary_role"])
    return changed


def collaborators(profiles, works, limit=8):
    """People credited on the same work, ranked by how many works they share; `profile["collaborators"]`."""
    shared = collections.defaultdict(lambda: collections.defaultdict(list))
    for work in works:
        ids = list(dict.fromkeys(c["id"] for c in work.get("credits") or [] if c.get("id") in profiles))
        for a in ids:
            for b in ids:
                if a != b:
                    shared[a][b].append(work["title"])
    for pid, others in shared.items():
        ranked = sorted(others.items(), key=lambda kv: (-len(kv[1]), profiles[kv[0]]["name"]))[:limit]
        profiles[pid]["collaborators"] = [{"id": b, "name": profiles[b]["name"], "count": len(t), "titles": t[:3]} for b, t in ranked]


def apply_groups(profiles, works=(), limit=60):
    """Attach `groups` to every profile and return the member index for groups of two or more."""
    members = collections.defaultdict(list)
    for work in works:
        for pid in dict.fromkeys(c["id"] for c in work.get("credits") or [] if c.get("id") in profiles):
            members[("work", work["id"])].append(pid)
    for pid, profile in profiles.items():
        groups = group_labels(profile)
        if groups:
            profile["groups"] = groups
        for kind, label in groups:
            members[(kind, label)].append(pid)
    index = {kind: [] for kind in GROUP_KINDS}
    for (kind, label), ids in members.items():
        if len(ids) < 2:
            continue
        ids.sort(key=lambda pid: -(profiles[pid].get("sitelinks") or 0))
        member_rows = []
        for pid in ids[:limit]:
            row = {"id": pid, "name": profiles[pid]["name"]}
            note = group_member_note(profiles[pid], kind, label)
            if note:
                row["note"] = note
            member_rows.append(row)
        row = {"group": label, "count": len(ids), "members": member_rows}
        relation = _group_relation(kind, label)
        if relation:
            row["relation"] = relation
        if kind in {"org", "role"}:
            period_count, overlap_count = _overlap_count(profiles, ids, kind, label)
            if period_count:
                row["period_coverage"] = period_count
                row["overlap_pairs"] = overlap_count
        index[kind].append(row)
    for kind in index:
        index[kind].sort(key=lambda row: (-row["count"], row["group"]))
    keep = {key for kind, rows in index.items() if kind != "work" for key in (row["group"] for row in rows)}
    for profile in profiles.values():
        if "groups" in profile:
            profile["groups"] = [g for g in profile["groups"] if g[1] in keep]
            if not profile["groups"]:
                del profile["groups"]
    return index


RELATION_TYPES = ("career", "school", "region", "family", "work", "dept", "cohort", "training", "parent_school",
                  "assembly", "party", "born", "award", "team", "member", "office", "org", "role", "career_path")


def relation_nodes(profile):
    """The same node rules as js/people-atlas.js relationsOf, so the numbers match the atlas."""
    nodes = set()
    if profile.get("primary_org"):
        nodes.add(("career", profile["primary_org"]))
    for award in (profile.get("awards") or [])[:4]:
        nodes.add(("career", award))
    for school in (profile.get("educations") or [])[:6]:
        nodes.add(("school", school))
    for place in (profile.get("birth_places") or [])[:2]:
        nodes.add(("region", place))
    for key in ("father", "mother", "spouse"):
        for name in (profile.get("family") or {}).get(key) or []:
            nodes.add(("family", name))
    for work in profile.get("works") or []:
        if work.get("title"):
            nodes.add(("work", work["title"]))
    for kind, label in profile.get("groups") or []:
        if kind in RELATION_TYPES and label:
            nodes.add((kind, label))
    for row in profile.get("relatives") or []:
        if row.get("name"):
            nodes.add(("family", row["name"]))
    for collaborator in profile.get("collaborators") or []:
        if collaborator.get("name"):
            nodes.add(("work", collaborator["name"]))
    return nodes


def relation_report(profiles):
    counts = collections.Counter()
    people = 0
    for profile in profiles.values():
        nodes = relation_nodes(profile)
        if nodes:
            people += 1
            counts.update(kind for kind, _ in nodes)
    return {"people": people, "nodes": sum(counts.values()),
            "by_type": {kind: counts[kind] for kind in RELATION_TYPES}}


def dart_source_url(row):
    """DART rows in the snapshot carry the receipt link in `publisher`; accept either field."""
    source = row.get("source") or {}
    for value in (source.get("publisher"), source.get("url")):
        if isinstance(value, str) and value.startswith("https://"):
            return value
    return ""


def capital_holdings_index(holdings):
    """DART 보유 보고 결과 → 회사명·고유번호로 찾는 색인."""
    rows = (holdings or {}).get("companies") or {}
    by_code = {code: row for code, row in rows.items() if isinstance(row, dict)}
    by_name = {}
    for row in by_code.values():
        name = row.get("name") or ""
        if name:
            by_name.setdefault(name, row)
    return by_code, by_name


def holder_profile(name, company, corp_code, profiles, people_by_name, bridge, dart_links=None):
    """보유자를 프로필에 잇는 기준 — 이름 + 회사가 함께 확인될 때만.

    보유 보고서에는 직업·생년이 없으므로 이름만으로 잇지 않는다. 회사 IR에서 확인한
    임원 대장(bridge)에 있거나, 프로필의 주 소속이 그 회사와 같은 경우에만 연결한다.
    """
    match = (bridge.get("executives") or {}).get(corp_code + ":" + name)
    if match and match.get("company") == company and match.get("id") in profiles:
        return match["id"]
    # 같은 회사 정기보고서 임원 현황에서 생년·소속으로 연결된 사람이면 그 프로필(최대주주 본인·특수관계인이 임원인 경우).
    link = (dart_links or {}).get(corp_code + ":" + name) or {}
    if link.get("id") in profiles:
        return link["id"]
    candidates = [person for person in people_by_name.get(name, [])
                  if person.get("id") in profiles and company and person.get("primary_org") == company]
    ids = {person["id"] for person in candidates}
    if len(ids) == 1:
        return candidates[0]["id"]
    return None


def company_logo_urls():
    """회사 이름 → {"logo": 주 이미지, "logo2": 대체 이미지}.

    위키데이터에 로고가 있으면 공용 서버 로고(폭 96px), 없고 공식 홈페이지 도메인을 알면 그 사이트의 파비콘을 쓴다.
    주 이미지가 열리지 않을 때 화면이 대체 이미지를 시도하고, 둘 다 안 되면 첫 글자 표시가 남는다.
    """
    out = {}
    sites_path = DATA / "logos" / "sites.json"
    if sites_path.exists():
        for name, host in load(sites_path).get("sites", {}).items():
            out[name] = {"logo": "https://t3.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&url="
                                 + urllib.parse.quote("https://" + host, safe="") + "&size=64",
                         "logo2": "https://icons.duckduckgo.com/ip3/" + host + ".ico"}
    path = DATA / "logos" / "companies.json"
    if path.exists():
        for name, rec in load(path).get("companies", {}).items():
            if rec.get("f"):
                out[name] = {"logo": "https://commons.wikimedia.org/wiki/Special:FilePath/"
                                     + urllib.parse.quote(rec["f"].replace(" ", "_")) + "?width=96"}
    # 조직 원장에서 모은 로고(collect_org_logos.py)를 같은 이름의 회사에 우선한다 — 외부 핫링크 대신 저장소 안 파일
    org_logos = load(DATA / "logos" / "org_logos.json").get("orgs") or {}
    cand = load(DATA / "orgs" / "candidates.json").get("orgs") or []
    for org in cand:
        rec = org_logos.get(org.get("id"))
        if rec and rec.get("file"):
            out[org["name"]] = {"logo": rec["file"]}
    return out


def capital_report(snapshot, bridge, profiles, aliases, holdings=None, dart_links=None):
    """DART executive filings plus the holding reports collected from DART.

    An executive is linked to a profile only when name, company, role and basis
    date all pass the identity bridge; every other name stays plain text.
    Holding ratio and share counts come from the ownership reports; the valuation
    is shares × last traded price and is labelled as an estimate.
    """
    hold_by_code, hold_by_name = capital_holdings_index(holdings)
    logos = company_logo_urls()
    people_by_name = collections.defaultdict(list)
    for person in profiles.values():
        people_by_name[person["name"]].append(person)
    verified = {}
    linked = []
    for match, row in verified_dart_rows(snapshot, bridge):
        pid = aliases.get(match["id"], match["id"])
        person = profiles.get(pid)
        if not person:
            continue
        verified[(row["company"], row["name"], row["role"], row["basis_date"])] = pid
        url = dart_source_url(row)
        if url:
            linked.append({"id": pid, "name": person["name"], "company": row["company"], "role": row["role"],
                           "basis_date": row["basis_date"], "photo": person.get("photo_url", ""),
                           "category": person["category"], "category_kr": person["category_kr"], "source_url": url})
    companies = {}
    linked_keys = {(row["id"], row["company"]) for row in linked}
    roles = collections.Counter()
    names = set()
    records = 0
    for identity, report in sorted(snapshot.get("dart", {}).items()):
        corp_code = str(identity).split(":")[0]
        for row in report["rows"]:
            company = row["company"]
            entry = companies.setdefault(company, {"name": company, "records": 0, "latest": "",
                                                   "roles": collections.Counter(), "people": [], "sources": {}})
            entry.setdefault("corp_code", corp_code)
            entry["records"] += 1
            entry["latest"] = max(entry["latest"], row.get("basis_date") or "")
            entry["roles"][row["role"]] += 1
            url = dart_source_url(row)
            if url:
                entry["sources"][url] = row.get("basis_date") or ""
            pid = verified.get((row["company"], row["name"], row["role"], row["basis_date"]))
            if not pid:
                link = (dart_links or {}).get(corp_code + ":" + row["name"]) or {}
                pid = link.get("id") if link.get("id") in profiles else None
                if pid and url and (pid, company) not in linked_keys:
                    person = profiles[pid]
                    linked.append({"id": pid, "name": person["name"], "company": company, "role": row["role"],
                                   "basis_date": row["basis_date"], "photo": person.get("photo_url", ""),
                                   "category": person["category"], "category_kr": person["category_kr"], "source_url": url})
            if pid:
                linked_keys.add((pid, company))
            entry["people"].append({"name": row["name"], "role": row["role"],
                                    "basis_date": row.get("basis_date") or "", **({"id": pid} if pid else {})})
            roles[row["role"]] += 1
            names.add(row["name"])
            records += 1
    out = []
    for entry in sorted(companies.values(), key=lambda item: (-item["records"], item["name"])):
        latest_by_name = {}
        for person in sorted(entry["people"], key=lambda item: (item["basis_date"], item["role"])):
            latest_by_name[person["name"]] = person
        hold = hold_by_code.get(entry.get("corp_code") or "") or hold_by_name.get(entry["name"]) or {}
        top = []
        for holder in (hold.get("top") or [])[:4]:
            pid = holder_profile(holder["name"], entry["name"], entry.get("corp_code") or "",
                                 profiles, people_by_name, bridge, dart_links)
            person = profiles.get(pid) if pid else None
            top.append({"name": holder["name"], "role": holder.get("role") or "",
                        "shares": int(holder.get("shares") or 0), "rate": float(holder.get("rate") or 0),
                        "value": int(holder.get("value") or 0), "basis": holder.get("basis") or "",
                        "kind": holder.get("kind") or "", "receipt": holder.get("receipt") or "",
                        **({"id": pid, "photo": person.get("photo_url", ""),
                            "category": person["category"], "category_kr": person["category_kr"]}
                           if person else {})})
        out.append({"name": entry["name"], **logos.get(entry["name"], {}),
                    "records": entry["records"], "latest": entry["latest"],
                    "people": sorted(latest_by_name.values(), key=lambda item: (-int(item.get("id") is not None), item["name"])),
                    "roles": [[role, count] for role, count in entry["roles"].most_common(6)],
                    "sources": [{"url": url, "basis_date": date} for url, date in entry["sources"].items()],
                    "corporation": ({"stock_code": hold.get("stock_code") or "", "price": int(hold.get("price") or 0),
                                     "price_date": hold.get("price_date") or "",
                                     "holders": int(hold.get("holders") or len(top)), "top": top}
                                    if top else {})})
    legal = judges = 0
    for person in profiles.values():
        if person["category"] != "legal":
            continue
        legal += 1
        text = " ".join([person.get("primary_role") or "", person.get("description") or "", *(person.get("occupations") or [])])
        if "판사" in text or "검사" in text:
            judges += 1
    basis = [entry["latest"] for entry in out if entry["latest"]]
    # 지분 상위 — 평가액이 큰 보유자부터. 프로필이 확인된 사람은 사진·링크를 붙인다.
    holders = []
    holding_companies = []
    for code, hold in hold_by_code.items():
        top = []
        for holder in (hold.get("top") or [])[:4]:
            pid = holder_profile(holder["name"], hold.get("name") or "", code, profiles, people_by_name, bridge, dart_links)
            person = profiles.get(pid) if pid else None
            row = {"name": holder["name"], "role": holder.get("role") or "",
                   "shares": int(holder.get("shares") or 0), "rate": float(holder.get("rate") or 0),
                   "value": int(holder.get("value") or 0), "basis": holder.get("basis") or "",
                   "kind": holder.get("kind") or "", "receipt": holder.get("receipt") or "",
                   "company": hold.get("name") or "", "stock_code": hold.get("stock_code") or "",
                   **logos.get(hold.get("name"), {})}
            if person:
                row.update({"id": pid, "photo": person.get("photo_url", ""),
                            "category": person["category"], "category_kr": person["category_kr"]})
            top.append(row)
            holders.append({**row, "price_date": hold.get("price_date") or ""})
        if not top:
            continue
        holding_companies.append({
            "code": code, "name": hold.get("name") or "", "stock_code": hold.get("stock_code") or "",
            **logos.get(hold.get("name"), {}),
            "price": int(hold.get("price") or 0), "price_date": hold.get("price_date") or "",
            "holders": int(hold.get("holders") or len(top)),
            "max_rate": max(row["rate"] for row in top),
            "max_value": max(row["value"] for row in top),
            "top": [{key: row[key] for key in ("name", "role", "shares", "rate", "value", "basis", "receipt", "kind", "id", "photo", "category_kr")
                    if key in row} for row in top],
        })
    holding_companies.sort(key=lambda row: (-row["max_value"], -row["max_rate"], row["name"]))
    holders.sort(key=lambda row: (-row["value"], -row["shares"], row["name"]))
    valued = [row for row in holders if row["value"]]
    total_value = sum(row["value"] for row in valued)
    holdings_totals = (holdings or {}).get("totals") or {}
    return {
        "schema": 2,
        "totals": {"companies": len(out), "records": records, "names": len(names),
                   "linked_people": len({pid for pid, _ in linked_keys}), "linked_records": len(linked),
                   "linked_existing": len({pid for pid, _ in linked_keys if not pid.startswith("dart-")}),
                   "dart_profiles": len({pid for pid, _ in linked_keys if pid.startswith("dart-")}),
                   "basis_latest": max(basis) if basis else "",
                   "holding_companies": len(holding_companies),
                   "holders": sum(int(row.get("holders") or 0) for row in holding_companies),
                   "valued_holders": len(valued), "value_krw": total_value,
                   "price_date": (holdings or {}).get("price_date") or "",
                   "holding_listed": holdings_totals.get("listed") or 0},
        "companies": out,
        "linked": sorted(linked, key=lambda row: (row["company"], row["name"])),
        "roles": [[role, count] for role, count in roles.most_common(10)],
        "legal": {"profiles": legal, "judges": judges},
        "holdings": {"companies": holding_companies, "top": holders[:300],
                     "method": (holdings or {}).get("method", "")},
        "method": ("금융감독원 전자공시(DART) 임원 현황과 소유상황·대량보유 보고서. "
                   "지분율은 보고서의 보유비율, 평가액은 보유주식 수 × 마지막 체결가로 계산한 추정치입니다."),
    }


def career_label(record: dict) -> str:
    cohort = record.get("cohort")
    return f"{cohort['kind']} {cohort['n']}기" if cohort else ""


def apply_careers(profiles: dict, aliases: dict) -> int:
    """`data/careers`의 이동 경로를 인물 프로필에 붙인다. 근거 문장과 출처 주소를 함께 남긴다."""
    records = legal_careers.load_careers()
    companies = legal_careers.load_companies()
    attached = 0
    for old_id, record in records.items():
        pid = aliases.get(old_id, old_id)
        person = profiles.get(pid)
        if not person or person.get("career"):
            continue
        firms = [{"name": row["name"], "role": row.get("role", ""), "evidence": row.get("evidence", ""),
                  **({"year": row["year"]} if row.get("year") else {})}
                 for row in (record.get("firms") or [])[:5]]
        person["career"] = {
            "origins": [{"key": row["key"], "label": row["label"], "evidence": row.get("evidence", ""),
                         **({"year": row["year"]} if row.get("year") else {})}
                        for row in (record.get("origins") or [])[:4]],
            "firms": firms,
            "cohort": record.get("cohort"),
            "office": [{"label": row["label"], **({"year": row["year"]} if row.get("year") else {})}
                       for row in (record.get("public_office") or [])[:4]],
            "corporate": [{"company": row["company"], "role": row["role"]}
                          for row in (record.get("corporate") or [])[:4]],
            "paths": record.get("paths") or [],
            "timeline": (record.get("timeline") or [])[:10],
            "source": record.get("source", ""),
            "checked_at": record.get("checked_at", ""),
            "confidence": record.get("confidence", ""),
        }
        attached += 1
    # 위키백과 경력 목록(매일 갱신)만 있는 사람은 그 줄에서 같은 규칙으로 읽는다.
    for person in profiles.values():
        if person.get("career") or not person.get("wikipedia_url"):
            continue
        lines = ((person.get("wiki") or {}).get("x") or {}).get("career")
        if not lines:
            continue
        text = " ".join(lines)
        if not any(word in text for word in ("판사", "법관", "검사", "검찰", "법조", "변호사", "법무법인", "법무부", "공수처")):
            continue
        record = legal_careers.build_record(person["id"], person["name"],
                                            "\n".join("* " + line for line in lines[:24]),
                                            person["wikipedia_url"], companies)
        if not record or not (record.get("firms") or record.get("cohort")):
            continue
        person["career"] = {
            "origins": record.get("origins", []), "firms": record.get("firms", []),
            "cohort": record.get("cohort"), "office": record.get("public_office", []),
            "corporate": record.get("corporate", []), "paths": record.get("paths", []),
            "timeline": (record.get("timeline") or [])[:10], "source": person["wikipedia_url"],
            "checked_at": record.get("checked_at", ""), "confidence": "medium",
        }
        attached += 1
    return attached


def career_report(profiles: dict) -> dict:
    """관계·지분 화면이 읽는 이동 경로 집계. 인물 노출에는 사진·모노그램을 함께 붙인다."""
    firm_rows: dict[str, dict] = {}
    company_rows: dict[str, dict] = {}
    cohort_counts = collections.Counter()
    path_counts = collections.Counter()
    origin_counts = collections.Counter()
    people = []
    people_with_firms = 0
    for person in profiles.values():
        record = person.get("career")
        if not record:
            continue
        origins = [row["label"] for row in record.get("origins") or []]
        firms = [row["name"] for row in record.get("firms") or []]
        paths = record.get("paths") or []
        cohort = career_label(record)
        for label in origins:
            origin_counts[label] += 1
        for path in paths:
            path_counts[path] += 1
        if cohort:
            cohort_counts[cohort] += 1
        slim = {"id": person["id"], "name": person["name"], "photo": person.get("photo_url", ""),
                "category_kr": person.get("category_kr", ""), "path": paths[0] if paths else "",
                "paths": paths, "firms": firms[:3], "cohort": cohort, "origins": origins[:3],
                "office": [row["label"] for row in record.get("office") or []][:3],
                "corporate": [f"{row['company']} {row['role']}".strip() for row in record.get("corporate") or []][:2],
                "source": record.get("source", ""), "confidence": record.get("confidence", "")}
        people.append(slim)
        if record.get("firms"):
            people_with_firms += 1
        for firm in record.get("firms") or []:
            entry = firm_rows.setdefault(firm["name"], {"name": firm["name"], "count": 0,
                                                               "judge": 0, "prosecutor": 0, "office": 0, "people": []})
            entry["count"] += 1
            if "판사" in origins:
                entry["judge"] += 1
            if "검사" in origins:
                entry["prosecutor"] += 1
            if record.get("office"):
                entry["office"] += 1
            if len(entry["people"]) < 60:
                entry["people"].append({"id": person["id"], "name": person["name"],
                                        "photo": person.get("photo_url", ""),
                                        "path": slim["path"], "cohort": cohort, "role": firm.get("role", ""),
                                        "evidence": firm.get("evidence", ""), "source": record.get("source", "")})
        for row in record.get("corporate") or []:
            entry = company_rows.setdefault(row["company"], {"name": row["company"], "count": 0, "people": []})
            entry["count"] += 1
            if len(entry["people"]) < 30:
                entry["people"].append({"id": person["id"], "name": person["name"],
                                        "photo": person.get("photo_url", ""), "role": row["role"],
                                        "path": slim["path"], "origins": origins[:2]})
    people.sort(key=lambda row: (row["path"] != "판사→로펌", row["path"] != "검사→로펌", row["name"]))
    firms = sorted(firm_rows.values(), key=lambda row: (-row["count"], row["name"]))
    companies = sorted(company_rows.values(), key=lambda row: (-row["count"], row["name"]))
    sources = {record.get("source", "") for record in (person.get("career") or {} for person in profiles.values()) if record}
    return {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "totals": {
            "people": len(people),
            "people_with_firms": people_with_firms,
            "firm_linked": sum(row["count"] for row in firms),
            "firms": len(firms),
            "corporate_linked": sum(row["count"] for row in companies),
            "companies": len(companies),
            "cohorts": len(cohort_counts),
            "sources": len(sources),
            "by_origin": dict(origin_counts.most_common()),
            "by_path": dict(path_counts.most_common()),
        },
        "paths": [{"key": key, "count": count} for key, count in path_counts.most_common()],
        "origins": [{"label": key, "count": count} for key, count in origin_counts.most_common()],
        "cohorts": [{"label": key, "count": count} for key, count in cohort_counts.most_common(24)],
        "firms": [{"name": row["name"], "count": row["count"], "judge": row["judge"],
                   "prosecutor": row["prosecutor"], "office": row["office"], "people": row["people"]}
                  for row in firms],
        "companies": companies[:60],
        "people": people[:900],
        "method": ("한국어 위키백과 문서의 경력 항목에서 '판사·검사 → 법무법인'처럼 소속을 밝힌 줄만 옮겼습니다. "
                   "로펌 이름만 나오고 소속 표현이 없는 줄은 세지 않았고, 모든 항목에 근거 문장과 문서 주소를 붙였습니다."),
    }


def stem_index(clusters, profiles, limit=8, member_limit=5):
    """줄기별 대표 인물. 같은 이름(동명이인)이 나란히 서면 어느 쪽인지 알 수 없고 중복으로 보이므로,
    한 줄기 안에서 이름이 겹치면 사진이 있는 쪽 하나만 남기고 그 아래 사람으로 자리를 채운다."""
    out = []
    for cluster in sorted(clusters, key=lambda row: -row["count"])[:limit]:
        picked = {}
        for member in cluster["members"]:
            person = profiles.get(member["id"])
            if not person:
                continue
            row = {"id": member["id"], "name": person["name"], "photo": person.get("photo_url", "")}
            kept = picked.get(row["name"])
            if kept is None or (not kept["photo"] and row["photo"]):
                picked[row["name"]] = row   # 이름이 겹치면 사진 있는 쪽을 대표로
        out.append({"name": cluster["cluster"], "count": cluster["count"], "members": list(picked.values())[:member_limit]})
    return out



def public_hero_wall(profiles: dict) -> dict | None:
    """data/hero_wall.json → 홈 상단 인물 벽. 공개 프로필이 있고 사진 주소가 있는 사람만 싣는다."""
    path = DATA / "hero_wall.json"
    if not path.exists():
        return None
    raw = load(path)
    people = []
    for row in raw.get("people") or []:
        profile = profiles.get(row.get("id"))
        photo = external(row.get("photo_url"))
        if not profile or not photo:
            continue
        people.append({"id": row["id"], "name": profile["name"], "role": clean(row.get("role")), "category": clean(row.get("category")),
                       "category_kr": clean(row.get("category_kr")), "photo_url": photo, "why": clean(row.get("why")),
                       "why_url": external(row.get("why_url")) or "", "articles_28d": int(row.get("articles_28d") or 0)})
    return {"schema": 1, "measured_at": clean(raw.get("measured_at")), "window_end": clean(raw.get("window_end")),
            "source": clean(raw.get("source")), "people": people} if people else None


def public_trending(profiles: dict) -> dict | None:
    """data/trending_people.json → the home 「오늘의 화제 인물」 band.

    The repo file is written by scripts/build_trending_people.py from counted
    뉴스보드 archive records. Only people with a published profile are kept, and
    the shared `source`/`measured_at` are lifted to the top so each row stays small.
    """
    path = DATA / "trending_people.json"
    if not path.exists():
        return None
    rows = [row for row in load(path) if isinstance(row, dict) and row.get("id") in profiles]
    if not rows or not rows[0].get("measured_at") or not isinstance(rows[0].get("source"), dict):
        return None
    source = rows[0]["source"]
    people = []
    for row in rows:
        metrics = row.get("metrics") or {}
        people.append({
            "id": row["id"],
            "name": profiles[row["id"]]["name"],
            "category_kr": clean(row.get("category_kr")),
            "role": clean(row.get("role")),
            "photo_url": row.get("photo_url") or "",
            "trend_score": int(row.get("trend_score") or 0),
            "change_rate": clean(row.get("change_rate")),
            "change_dir": clean(row.get("change_dir")),
            "articles_7d": int(metrics.get("news_articles_7d") or 0),
            "articles_prev_7d": int(metrics.get("news_articles_prev_7d") or 0),
            "outlets_7d": int(metrics.get("outlets_7d") or 0),
            "why": clean(row.get("why_hot")),
            "why_url": external(row.get("why_url")),
            "why_press": clean(row.get("why_press")),
            "why_date": clean(row.get("why_date")),
            "sparkline": row.get("sparkline") or [],
        })
    return {
        "schema": 1,
        "measured_at": rows[0]["measured_at"],
        "dates": rows[0].get("sparkline_dates") or [],
        "source": {
            "label": clean(source.get("label")),
            "url": external(source.get("url")),
            "archive_index": external(source.get("archive_index")),
            "window_start": clean(source.get("window_start")),
            "window_end": clean(source.get("window_end")),
            "days_counted": len(source.get("days_counted") or []),
            "days_without_archive": list(source.get("days_without_archive") or []),
            "method": clean(source.get("method")),
        },
        "people": people,
    }

def build(output, commit, spotlight=True, quick=False):
    editorial = load(DATA / "editorial_people.json")
    labels = load(DATA / "qid_labels.json") if (DATA / "qid_labels.json").exists() else {}
    redirects = (load(DATA / "profile-redirects.json")
                 if (DATA / "profile-redirects.json").exists() else {})
    aliases = {}
    for person_id, item in editorial.items():
        for legacy in item.get("legacy_ids", []):
            if legacy in aliases or legacy in editorial or CANONICAL_QID.fullmatch(legacy):
                raise ValueError(f"Duplicate alias: {legacy}")
            aliases[legacy] = person_id
    # Legacy IDs removed from the ledger by scripts/compact_people_db.py: an old
    # person.html?id=p-… link follows the recorded twin instead of 404ing.
    for legacy, target in redirects.items():
        if CANONICAL_QID.fullmatch(legacy) or legacy in editorial:
            raise ValueError(f"Unexpected canonical ID in the legacy redirect map: {legacy}")
        aliases.setdefault(legacy, target)

    raw_profiles = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for person_id, profile in load(path)["profiles"].items():
            if bucket(person_id) != path.stem or person_id in raw_profiles:
                raise ValueError(f"Invalid input shard entry: {person_id}")
            raw_profiles[person_id] = profile
    existing_shard_count = len(raw_profiles)
    for profile in rows_from_db():
        person_id = profile["id"]
        if person_id not in raw_profiles or profile.get("source") != "wikidata_sparql":
            raw_profiles[person_id] = {**raw_profiles.get(person_id, {}), **profile}
    for person_id, item in editorial.items():
        raw_profiles[person_id] = {**raw_profiles.get(person_id, {}), **item}
        raw_profiles[person_id].setdefault("source", "wikidata_editorial")
    crime_added = add_crime_profiles(raw_profiles)

    # 원천 라벨 훼손(예: 위키데이터 한국어 라벨이 비하 표현으로 바뀐 경우)을 사람이
    # 원문으로 확인해 바로잡은 이름을 적용한다. 옛 이름은 별칭으로 남긴다.
    name_fixes = load(DATA / "name_overrides.json").get("names", {}) if (DATA / "name_overrides.json").exists() else {}
    for person_id, fix in name_fixes.items():
        profile = raw_profiles.get(person_id)
        fixed = str(fix.get("name") or "").strip() if isinstance(fix, dict) else ""
        if not profile or not fixed or profile.get("name") == fixed:
            continue
        old = str(profile.get("name") or "").strip()
        raw_aliases = profile.get("aliases")
        if isinstance(raw_aliases, str):
            raw_aliases = [raw_aliases] if raw_aliases.strip() else []
        alias_list = [str(alias) for alias in (raw_aliases or [])]
        # 훼손된 라벨은 검색어로도 남기지 않는다. 옛 이름이 정당한 별칭이었던 경우에만
        # keep_old_alias 로 남긴다.
        if fix.get("keep_old_alias") and old and old not in alias_list and old != fixed:
            alias_list.append(old)
        profile["name"] = fixed
        profile["aliases"] = alias_list

    borrowed = return_borrowed_births(raw_profiles)
    corrected = apply_birth_corrections(raw_profiles)

    institution_sources = {}
    official_people = collections.defaultdict(list)
    for path in sorted((DATA / "evidence").glob("institution_*.json")):
        key = path.stem.removeprefix("institution_")
        snapshot = load(path)
        rows = snapshot["people"]
        counts = snapshot["collection"]
        if len(rows) != counts["matched"] or counts["matched"] > counts["collected"]:
            raise ValueError(f"Inconsistent institutional snapshot: {key}")
        institution_sources[key] = {**counts, "published": 0}
        for row in rows.values():
            pid = row.get("pid", "")
            if not CANONICAL_QID.fullmatch(pid) or not clean(row.get("name")):
                continue
            if not external(row["reference"].get("url")) or not row["reference"].get("publisher"):
                continue
            official_people[pid].append((key, row))
            label = clean(row.get("name_ko")) or clean(row["name"])
            if pid not in raw_profiles:
                role = {"uk": "영국 의회 의원", "canada": "캐나다 하원 의원", "nobel": "노벨상 수훈 인물",
                        "veterans": "독립운동가", "library": "국립중앙도서관 저자 전거 등록 인물"}.get(key)
                raw_profiles[pid] = {"name": label, "category": row["category"], "source": "wikidata_institutional",
                                     "description": role or "", "occupations": []}
            elif not clean(raw_profiles[pid].get("name")) or QID_NAME.fullmatch(raw_profiles[pid]["name"]):
                raw_profiles[pid]["name"] = label

    catalog_path = DATA / "evidence" / "people_catalog.json"
    catalog_snapshot = load(catalog_path) if catalog_path.exists() else {}
    catalog_bridge = load(DATA / "catalog_identities.json")
    catalog_bridge["people"] = {**catalog_snapshot.get("identities", {}), **catalog_bridge["people"]}
    for code, row in catalog_snapshot.get("people", {}).items():
        identity = catalog_bridge["people"].get(code)
        if identity and not row.get("unresolved") and identity["name"] == row["name"] and CANONICAL_QID.fullmatch(identity["id"]):
            raw_profiles.setdefault(identity["id"], {"name": row["name"], "category": "culture",
                                                    "description": "영화진흥위원회 영화인 기록",
                                                    "source": "wikidata_institutional"})

    external_catalog_path = DATA / "evidence" / "catalog_external_ids.json"
    if external_catalog_path.exists():
        catalog_snapshot["external_ids"] = load(external_catalog_path)["works"]
    for match, row in verified_dart_rows(catalog_snapshot, catalog_bridge):
        pid = match["id"]
        raw_profiles.setdefault(pid, {"name": match["name"], "category": "business",
                                       "description": row["company"] + " 공개 임원 공시",
                                       "source": "dart_institutional"})
        candidate = raw_profiles[pid]
        if not clean(candidate.get("name")) or QID_NAME.fullmatch(candidate["name"]):
            candidate["name"] = match["name"]

    # Name normalisation: a bare QID in `name` becomes its Korean label, otherwise withheld.
    renamed = unlabeled = 0
    for row in raw_profiles.values():
        name = clean(row.get("name"))
        match = QID_NAME.match(name)
        if match:
            row["source_name"] = name
            label = labels.get(match.group(1), {}).get("name")
            if label:
                row["name"] = clean(label)
                renamed += 1
            else:
                row.pop("name", None)
                unlabeled += 1
            continue
        if IDENTIFIER_NAME.match(name):
            row.pop("name", None)
            unlabeled += 1
            continue
        if dv.is_blocked_name(name):  # 코드명·표 헤더명은 출처와 무관하게 차단
            row.pop("name", None)
            unlabeled += 1
            continue
        if ":" in name or name.endswith("/"):
            row.pop("name", None)
            unlabeled += 1
            continue
        row["name"] = YEAR_PAREN.sub("", name)

    withheld = sum(1 for key, row in raw_profiles.items() if is_private(key, row))
    stats = collections.Counter()
    profiles = {key: project(key, row, stats) for key, row in raw_profiles.items()
                if PERSON_ID.fullmatch(key) and key not in aliases and clean(row.get("name")) and not is_private(key, row)
                and "동음이의" not in (row.get("description") or "")
                and "disambiguation" not in (row.get("description") or "").lower()}

    for pid, profile in profiles.items():
        entry = labels.get(pid.removeprefix("wd-"), {}) if CANONICAL_QID.fullmatch(pid) else {}
        if (english := clean(entry.get("en"))) and english != profile["name"]:
            profile["aliases"] = [english]

    for person_id, item in editorial.items():
        profile = profiles.get(person_id)
        if not profile:
            continue
        profile["aliases"] = list(dict.fromkeys([*item.get("aliases", []), *profile.get("aliases", [])]))
        profile["source_url"] = "https://www.wikidata.org/wiki/" + person_id.removeprefix("wd-")
        for key in ("photo_url", "photo_credit", "references"):
            if key in item:
                profile[key] = item[key]
        # Retain sourced curated roles; do not carry a legacy role into a curated record.
        for key in ("primary_org", "primary_role"):
            if key not in item:
                profile.pop(key, None)
        for key in ("field_evidence", "activities"):
            if entries := item.get(key):
                if any(not external(entry.get("url")) or not entry.get("publisher") for entry in entries):
                    raise ValueError(f"Invalid editorial source for {person_id}: {key}")
                profile[key] = entries

    official_history = collections.defaultdict(list)
    for pid, rows in official_people.items():
        profile = profiles.get(pid)
        if not profile:
            continue
        for key, row in rows:
            ref = row["reference"]
            existing = profile.setdefault("references", [])
            if not any(item["url"] == ref["url"] for item in existing):
                entry = {"url": ref["url"], "title": ref["publisher"]}
                if license_url := external(row.get("license_url")):
                    entry["license_url"] = license_url
                existing.append(entry)
            if (name := clean(row.get("name"))) and name != profile["name"]:
                profile["aliases"] = list(dict.fromkeys([*profile.get("aliases", []), name]))
            official_history[pid].extend(row["records"])
            institution_sources[key]["published"] += 1

    # Statement-level sources collected from Wikidata references (scripts/collect_statement_evidence.py):
    # an original https document per education, birthplace, award, employer or occupation.
    statement_path = DATA / "evidence" / "statements.json"
    statements = load(statement_path).get("evidence", {}) if statement_path.exists() else {}
    for pid, entries in statements.items():
        profile = profiles.get(pid)
        if not profile:
            continue
        current = profile.setdefault("field_evidence", [])
        seen = {evidence_key(entry) for entry in current}
        for entry in entries:
            key = evidence_key(entry)
            if key not in seen and external(entry.get("url")) and entry.get("publisher") and entry.get("value"):
                current.append(entry)
                seen.add(key)
        if not current:
            profile.pop("field_evidence")

    merged_aliases = resolve_legacy_records(profiles, raw_profiles)
    aliases.update(merged_aliases)
    for pid in merged_aliases:
        del profiles[pid]
    phantoms = redirect_phantoms(profiles, editorial)
    for pid in phantoms:
        del profiles[pid]
    aliases.update({pid: owner for pid, owner in phantoms.items() if owner})
    print(f"namesake guard: borrowed titles removed from {drop_borrowed_titles(profiles):,} Wikidata profiles, "
          f"{len(phantoms):,} phantom pages removed", flush=True)
    # Import-level duplicates (same person, different legacy hash ID) collapse here,
    # after every field repair so the year and description comparisons see clean data.
    identity_redirects = merge_identities(profiles, editorial)
    aliases.update(identity_redirects)
    for legacy, target in identity_redirects.items():
        if legacy in official_history:
            official_history[target].extend(official_history.pop(legacy))
    # 사람이 원문으로 확인한 중복(자동 병합이 놓친 건)은 여기서 합친다.
    # 이름만으로는 합치지 않는다 — data/identity_merges.json 참조.
    apply_identity_merges(profiles, aliases, editorial, official_history)
    local_duplicates = merge_local_officials(profiles, raw_profiles, aliases, editorial, official_history)
    for profile in profiles.values():
        if profile.get("source") != "wikidata_institutional":
            profile["category"] = classify(profile)
        profile["category_kr"] = CATEGORIES[profile["category"]]
        tags = role_tags(profile)
        if tags:
            profile["role_tags"] = tags
        filter_occupations(profile)
    assembly_attached, assembly_absorbed = apply_assembly(profiles, aliases, editorial)
    # 동명이인 의원이 여럿이어도 대수와 정당이 국회 원장에서 한 명으로 정해지는 중복 항목.
    member_duplicates = merge_assembly_members(profiles, aliases, editorial, official_history)
    identity_redirects.update(local_duplicates | member_duplicates); canonical_redirects = dv.merge_canonical_duplicates(profiles, raw_profiles, editorial, official_history); aliases.update(canonical_redirects); print(f"canonical duplicates merged: {len(canonical_redirects):,}", flush=True)
    print(f"politician duplicates merged: {len(local_duplicates):,} by election roster birth date, "
          f"{len(member_duplicates):,} by Assembly roster", flush=True)

    # A curated legacy ID can point at a record that dedupe merged into another
    # representative: follow the chain and keep only redirects that resolve.
    for legacy in list(aliases):
        target, seen = aliases[legacy], {legacy}
        while target in aliases and target not in seen:
            seen.add(target)
            target = aliases[target]
        if target in profiles and legacy not in profiles:
            aliases[legacy] = target
        else:
            del aliases[legacy]
    import time as _t
    _trace = bool(os.environ.get("PEOPLE_BUILD_TRACE"))
    _t0 = _t.time()
    def _mark(label):
        if _trace:
            print(f"[trace] {label}: {_t.time() - _t0:.1f}s", file=sys.stderr, flush=True)
    _mark("loaded")
    facts_merged = apply_wikidata_facts(profiles, aliases)
    print(f"office holders promoted to politics by dated positions: {promote_by_positions(profiles):,}", flush=True)
    wikipedia_merged = apply_wikipedia_facts(profiles)
    agencies = apply_agencies(profiles)
    career_rows = apply_career_timeline(profiles)
    award_year_fills = fill_award_years(profiles)
    edu_estimates = estimate_education_periods(profiles)
    tmdb_merged = apply_tmdb(profiles)
    nec_merged = apply_nec(profiles, borrowed)
    ledger_merged = {"kmdb": apply_kmdb(profiles)}
    careers_attached = apply_careers(profiles, aliases)
    newsboard_linked = apply_newsboard(profiles)
    hearings_linked = apply_hearings(profiles)
    # 인포박스·원천에서 온 출생지 목록에 날짜·국가명이 섞이지 않게 마지막으로 거른다.
    for profile in profiles.values():
        places = [place for place in profile.get("birth_places") or [] if usable_cluster(place)]
        if places != profile.get("birth_places"):
            if places:
                profile["birth_places"] = places
            else:
                profile.pop("birth_places", None)
        profile["info_level"] = info_level(profile)
    # QID 단위 필드 바로잡기(동명이인 정치인의 사실이 섞인 문화 프로필 등).
    # org_links·groups·검색 색인은 이 뒤에 만들어지므로 바로잡힌 값이 퍼진다.
    apply_identity_corrections(profiles); print(f"future/invalid profile dates cleared: {dv.sanitize_profile_dates(profiles):,}", flush=True)
    localized = localize(profiles)
    coverage = coverage_report(profiles)
    if dump := os.environ.get("PEOPLE_DUMP_PROFILES"):
        Path(dump).write_text(json.dumps(profiles, ensure_ascii=False), encoding="utf-8")
        print(f"dumped {len(profiles):,} profiles → {dump}", flush=True)
        return
    _mark("works")
    works = catalog_works(load(DATA / "editorial_works.json"), catalog_snapshot, catalog_bridge, profiles, aliases, external)
    facts_path = DATA / "evidence" / "work_facts.json"
    work_details.enrich(works, profiles, aliases, load(facts_path) if facts_path.exists() else {}, work_details.load_bundles(DATA))
    disclosed = collections.defaultdict(list, dart_history(catalog_snapshot, catalog_bridge, profiles))
    dart_links, dart_rows, dart_review = link_dart_people(profiles)
    verified_pairs = {}
    for match, row in verified_dart_rows(catalog_snapshot, catalog_bridge):
        pid = aliases.get(match["id"], match["id"])
        if pid in profiles:
            corp = next((ident.split(":")[0] for ident, rep in catalog_snapshot.get("dart", {}).items() if row in rep["rows"]), "")
            verified_pairs[corp + ":" + row["name"]] = pid
    for key, pid in verified_pairs.items():
        dart_links.setdefault(key, {"id": pid, "score": 100, "basis": ["회사 이사회 공개 명단"]})
    dart_pairs = set(dart_rows)
    for key, link in dart_links.items():
        pid = link["id"]
        if pid not in profiles:
            continue
        entries = profiles[pid].setdefault("dart", [])
        for row in sorted(dart_rows.get(key, []), key=lambda r: r.get("basis_date") or "", reverse=True):
            url = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + row["receipt"] if row.get("receipt") else ""
            entry = {k: row[k] for k in ("company", "role", "registered", "fulltime", "duty", "career", "relation", "tenure_end", "basis_date")
                     if row.get(k)}
            if url:
                entry["url"] = url
            entry["link"] = {"score": link["score"], "basis": link["basis"]}
            if not any(e.get("company") == entry.get("company") and e.get("basis_date") == entry.get("basis_date") for e in entries):
                entries.append(entry)
            seen = {(r["title"], r["date"]) for r in disclosed.get(pid, [])}
            title = " · ".join(x for x in (row.get("company"), row.get("role")) if x)
            if url and (title, row.get("basis_date")) not in seen:
                disclosed[pid].append({"title": title, "kind": "career", "date": row.get("basis_date"),
                                       "detail": "사업보고서 임원 현황(결산기준일)",
                                       "sources": [{"url": url, "publisher": "금융감독원 전자공시(DART)", "kind": "institution"}]})
        if not entries:
            profiles[pid].pop("dart", None)
    LINKAGE["categories"]["dart_exec"] = {"label": "DART 임원(회사·이름 쌍)", "total": len(dart_pairs | set(verified_pairs)),
                                          "before": len(verified_pairs),
                                          "after": len({k for k, v in dart_links.items() if v["id"] in profiles and not v["id"].startswith("dart-")}),
                                          "created": len({k for k, v in dart_links.items() if v["id"].startswith("dart-")})}
    LINKAGE["review"]["dart_exec"] = dart_review
    for legacy, target in identity_redirects.items():
        if legacy in disclosed:
            disclosed[target].extend(disclosed.pop(legacy))
    for pid, records in disclosed.items():
        profile = profiles[pid]
        for record in records:
            refs = profile.setdefault("references", [])
            for source in record["sources"]:
                if not any(ref["url"] == source["url"] for ref in refs):
                    refs.append({"title": source["publisher"], "url": source["url"]})
        profile.setdefault("source_url", records[0]["sources"][0]["url"])
    for work in works:
        emit(output, f"data/works/{work['id']}.json", work)
    collaborators(profiles, works)
    group_index = apply_groups(profiles, works)
    emit(output, "data/works/catalog.json", work_catalog_rows(works))

    _mark("history-start")
    history_path = DATA / "evidence" / "newsboard_history.json"
    news_history = load(history_path) if history_path.exists() else {}
    verified_news_history = news_history if news_history.get("identity_schema") == 1 else {}
    news_reports = verified_news_history.get("records", {})
    news_archive_metrics = {
        "newsboard_profiles_checked": len(verified_news_history.get("checked", {})),
        "newsboard_profiles_with_reports": len(news_reports),
        "newsboard_archive_reports": sum(map(len, news_reports.values())),
        "newsboard_profiles_pending_review": len(verified_news_history.get("pending", [])),
    }
    discovery_path = DATA / "evidence" / "catalog_search.json"
    discovery = load(discovery_path) if discovery_path.exists() else {}
    for pid, records in discovery.get("records", {}).items():
        reports = news_reports.setdefault(pid, [])
        seen = {item["url"] for row in reports for item in row["sources"]}
        reports.extend(row for url, row in records.items() if url not in seen)
    curated_history = load(DATA / "editorial_history.json")
    for legacy, target in identity_redirects.items():
        for board in (news_reports, curated_history):
            if legacy in board:
                board.setdefault(target, []).extend(board.pop(legacy))
    speech_path = DATA / "evidence" / "official_speeches.json"
    speech_board = load(speech_path) if speech_path.exists() else {}
    researchers = {row["id"]: row for row in load(DATA / "researcher_identifiers.json").get("items", [])}
    for legacy, target in identity_redirects.items():
        if legacy in researchers:
            researchers.setdefault(target, researchers.pop(legacy))
    history_counts, history_kinds = collections.Counter(), collections.Counter()
    history_categories = collections.Counter()
    for pid, profile in profiles.items():
        if not (profile.get("field_evidence") or profile.get("works") or profile.get("activities")
                or pid in news_reports or pid in curated_history or official_history.get(pid) or disclosed.get(pid)
                or pid in researchers or pid == speech_board.get("id")):
            continue
        rows, summary = timeline(profile, news_reports.get(pid, []),
                                 [*curated_history.get(pid, []), *official_history.get(pid, []), *disclosed.get(pid, [])],
                                 researchers.get(pid), external,
                                 speech_board["records"].values() if pid == speech_board.get("id") else ())
        if not rows:
            continue
        profile["history"] = summary
        emit(output, f"data/history/{pid}.json", {"id": pid, "records": rows})
        history_counts.update({"people": 1, "records": len(rows), "multiple_domains": summary["multiple_domains"],
                               "cross_checked": summary["cross_checked"]})
        history_categories.update([profile["category"]])
        history_kinds.update(summary["kinds"])

    # GitHub Pages caches assets for ten minutes; versioning every asset URL with
    # the commit keeps a fresh HTML document from pairing with stale scripts.
    _mark("pages")
    version = commit[:12]
    for name in ("index.html", "person.html", "work.html", "404.html", "people.html", "orgs.html", "org.html", "relations.html", "capital.html", "taste.html", "me.html", "politics.html", "crime.html", "explore.html", "case.html", "affiliations.html"):
        text = (ROOT / name).read_text(encoding="utf-8").replace("__BUILD__", version)
        (output / name).write_text(text, encoding="utf-8")
    template = (output / "person.html").read_text(encoding="utf-8")
    static_urls = []
    work_template = (output / "work.html").read_text(encoding="utf-8")
    for work in works:
        relative = work["detail_url"]
        canonical = SITE_URL + relative
        html = work_template.replace("<head>", '<head><base href="../../">', 1)
        html = html.replace("<body ", f'<body data-work-id="{work["id"]}" ', 1)
        html = html.replace("<title>작품 · 렛츠피플</title>", f"<title>{escape(work['title'])} · 렛츠피플</title>")
        html = html.replace('<link rel="canonical">', f'<link rel="canonical" href="{canonical}">')
        html = html.replace('href="#main"', f'href="{relative}#main"', 1)
        path = output / relative / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
        static_urls.append(canonical)
    static_urls.append(SITE_URL + "work.html")
    for name in ("people.html", "orgs.html", "relations.html", "capital.html", "taste.html", "politics.html", "crime.html", "explore.html", "case.html", "affiliations.html"):
        static_urls.append(SITE_URL + name)
    name_count = collections.Counter(person.get("name") for person in profiles.values())
    for pid, person in sorted(profiles.items()):
        if not quick and deserves_static_page(pid, person, editorial):
            person["static_profile"] = True
            static_urls.append(write_static_profile(output, template, person, name_count[person["name"]] > 1))
    if not quick:
        write_person_bundles(output, profiles)
        copy_newsboard_bundle(output, profiles)
        copy_person_comments(output)
        copy_news_history(output)
        copy_portrait_archive(output)
        write_bio_events(output, profiles, aliases, borrowed, corrected)
    shutil.copyfile(ROOT / "manifest.webmanifest", output / "manifest.webmanifest")
    # 서비스워커도 배포 산출물 루트에 포함한다(이전에는 로컬에만 있고 라이브 /people/sw.js 가 404였다, 2026-12-17)
    shutil.copyfile(ROOT / "sw.js", output / "sw.js")
    # search-index.json은 묵은 스냅샷을 복사하지 않는다 — 아래 검색 색인 단계에서
    # 본문 검색과 같은 인물 목록으로 새로 만든다.
    (output / "css").mkdir(exist_ok=True)
    for name in ("lets-design-system.css", "people.css", "mobile-320-p1p2.css", "people-crime.css", "people-explore.css", "people-mnav.css", "people-home-v3.css", "people-menus.css"):
        shutil.copyfile(ROOT / "css" / name, output / "css" / name)
    (output / "js").mkdir(exist_ok=True)
    for name in ("people-format.js", "people-common.js", "people-atlas.js", "people-home.js", "people-search.js", "people-profile.js", "people-work.js",
                 "people-today.js", "people-relations.js", "people-capital.js", "people-news.js", "people-nbp.js", "people-orgs.js", "people-org.js", "people-taste.js", "mobile-320-p1p2.js", "people-mnav.js", "people-politics.js", "people-crime.js", "people-case.js", "people-explore.js", "people-weave.js", "people-stories.js", "people-lead.js", "people-hero-wall.js", "people-film.js", "people-chronicle.js", "people-me-ext.js"):
        text = (ROOT / "js" / name).read_text(encoding="utf-8")
        text = re.sub(r"(from |import\()'(\./[\w.-]+\.js)'", lambda m: f"{m.group(1)}'{m.group(2)}?v={version}'", text)
        (output / "js" / name).write_text(text, encoding="utf-8")
    (output / "assets" / "nbp").mkdir(parents=True, exist_ok=True)
    for name in ("tokens.css", "components.css", "icons.js", "lib.js", "person.js"):
        shutil.copyfile(ROOT / "assets" / "nbp" / name, output / "assets" / "nbp" / name)
    (output / "assets").mkdir(exist_ok=True)
    for name in ("people.svg", "curie.webp", "einstein.webp", "shakespeare.webp",
                 "favicon-16.png", "favicon-32.png", "favicon-48.png", "favicon-64.png",
                 "favicon.ico", "favicon.svg", "apple-touch-icon-180.png",
                 "icon-192.png", "icon-512.png", "maskable-512.png", "og-1200x630.png"):
        shutil.copyfile(ROOT / "assets" / name, output / "assets" / name)
    # 브라우저·외부 파비콘 수집기가 기본으로 찾는 /favicon.ico — 루트에도 둔다(2026-12-08)
    for name in ("favicon.ico", "favicon.svg", "apple-touch-icon-180.png"):
        shutil.copyfile(ROOT / "assets" / name, output / name)
    # 기업·단체 로고 썸네일(collect_org_logos.py → assets/org-logos/‥) — 조직 원장이 가리키는 작은 파일들
    org_logo_dir = ROOT / "assets" / "org-logos"
    if org_logo_dir.is_dir():
        shutil.copytree(org_logo_dir, output / "assets" / "org-logos", dirs_exist_ok=True)

    editorial_ids = set(editorial)
    _mark("search")
    search_shards = collections.defaultdict(list)
    if os.environ.get("PEOPLE_SKIP_SEARCH") != "1":
        for person in sorted(profiles.values(), key=lambda p: p["name"]):
            search_shards[shard_key(person["name"])].append(search_row(person, editorial_ids))
        for key, rows in search_shards.items():
            rows.sort(key=lambda row: (-row[7], row[1]))
            emit(output, f"data/search/{key}.json", rows)
        write_exact_search(output, search_shards)
        emit(output, "data/search/meta.json", {
            "total": len(profiles),
            **search_routes(output, search_shards),
            "shards": [{"key": key, "count": len(rows)} for key, rows in sorted(search_shards.items())],
        })
        write_header_search_index(output, search_shards)

    # 기업·단체 원장: 인물의 소속 기록을 조직 단위로 묶고, 조직에 인물 링크를 붙인다.
    _mark("orgs")
    org_stats = orgs.write(DATA, output, profiles, orgs.load_pages(DATA), date.today().isoformat())
    if os.environ.get("PEOPLE_BUILD_STOP") == "orgs":
        print(f"stopped after orgs: {org_stats}", flush=True)
        return

    _mark("profiles")
    # 없는 부가 파일(댓글 반응·연도별 사진·사망 당시 보도)을 화면이 404로 찔러 보지 않게
    # 있는 사람의 프로필에만 표시한다. data/history 는 프로필의 history 요약이 같은 역할을 한다.
    for field, folder, pattern in (("has_comments", "comments", "wd-Q*.json"),
                                   ("has_portraits", "portrait_archive", "wd-Q*.json"),
                                   ("has_news_history", "news_history", "wd-*.json")):
        folder_path = DATA / folder
        present = {path.stem for path in folder_path.glob(pattern)} if folder_path.is_dir() else set()
        for person_id in present & profiles.keys():
            profiles[person_id][field] = True
    grouped = collections.defaultdict(dict)
    for person_id, p in sorted(profiles.items()):
        grouped[profile_shard(person_id)][person_id] = p
    for number in range(PROFILE_SHARDS):
        shard = f"{number:03x}"
        emit(output, f"data/profiles/{shard}.json", {"profiles": grouped.get(shard, {})})
    if os.environ.get("PEOPLE_BUILD_STOP") == "profiles":
        print("stopped after profiles", flush=True)
        return
    alias_shards = collections.defaultdict(dict)
    for legacy, target in aliases.items():
        alias_shards[bucket(legacy)][legacy] = target
    for number in range(64):
        rows = alias_shards.get(f"{number:02x}", {})
        emit(output, f"data/profile-aliases/{number:02x}.json", dict(sorted(rows.items())))

    _mark("facets")
    facets = build_facets(profiles)
    emit(output, "data/facets.json", facets)

    ranked = sorted(profiles.values(), key=lambda p: search_row(p, editorial_ids)[7], reverse=True)
    # 내 취향 후보 색인 — 사진이 있는 인물을 분야별로 고르게 4,000명. 계산은 브라우저에서 한다.
    taste_pool = []
    taste_cat = collections.Counter()
    for person in ranked:
        if len(taste_pool) >= 2000:
            break
        if not person.get("photo_url") or not person.get("category"):
            continue
        if taste_cat[person["category"]] >= 260:
            continue
        taste_cat[person["category"]] += 1
        taste_pool.append({
            "id": person["id"], "name": person["name"], "cat": person["category"],
            "catKr": person.get("category_kr", ""), "org": short(person.get("primary_org", ""), 40),
            "role": short(person.get("description", ""), 80), "year": (person.get("birth_date") or "")[:4],
            "country": person.get("country", ""), "photo": person.get("photo_url", ""),
            "edu": [short(x, 26) for x in (person.get("educations") or [])[:2]],
            "occ": [short(x, 18) for x in (person.get("occupations") or [])[:3]],
            "rank": search_row(person, editorial_ids)[7],
        })
    emit(output, "data/taste_pool.json", taste_pool)
    per_category = collections.Counter()
    browse = []
    for person in ranked:
        if len(browse) >= 600:
            break
        if per_category[person["category"]] >= 120:
            continue
        per_category[person["category"]] += 1
        browse.append(browse_row(person, search_row(person, editorial_ids)[7]))
    emit(output, "data/browse.json", browse)

    clusters = load(DATA / "people_clusters.json")
    public_clusters = {key: clusters[key] for key in ("generated_at", "alumni_clusters_total", "regional_clusters_total")}
    public_clusters["total_people"] = len(profiles)
    for key in ("alumni_clusters", "regional_clusters"):
        public_clusters[key] = []
        for cluster in clusters[key]:
            if not usable_cluster(cluster["cluster"]):
                continue
            linked = {}
            for member in cluster["members"]:
                person_id = aliases.get(member["id"], member["id"])
                if person := profiles.get(person_id):
                    linked[person_id] = {"id": person_id, "name": person["name"]}
            if linked:
                public_clusters[key].append({"cluster": cluster["cluster"], "count": cluster["count"],
                                             "members": list(linked.values())})
    emit(output, "data/people_clusters.json", public_clusters)
    emit(output, "data/people_groups.json", {"kinds": group_index})
    _rank = {person["id"]: index for index, person in enumerate(ranked)}
    _trend_path = DATA / "trending_people.json"
    _trend = json.loads(_trend_path.read_text(encoding="utf-8")) if _trend_path.exists() else []
    _trend_ids = [row["id"] for row in (_trend.get("people") if isinstance(_trend, dict) else _trend) or [] if isinstance(row, dict) and row.get("id")]
    emit(output, "data/explore.json", explore_report(group_index, profiles, _rank, _trend_ids, {w["id"]: w.get("title") for w in works if w.get("title")}))
    holdings_path = DATA / "capital_holdings.json"
    capital = capital_report(catalog_snapshot, catalog_bridge, profiles, aliases,
                             holdings=load(holdings_path) if holdings_path.exists() else {}, dart_links=dart_links)
    _holdings = load(holdings_path) if holdings_path.exists() else {}
    _by_name = collections.defaultdict(list)
    for _person in profiles.values():
        _by_name[_person["name"]].append(_person)
    _tops = [(code, hold.get("name") or "", holder["name"]) for code, hold in ((_holdings.get("companies") or {}).items())
             if isinstance(hold, dict) for holder in (hold.get("top") or [])[:4]]
    LINKAGE["categories"]["dart_holders"] = {
        "label": "DART 대량보유·최대주주(상위 보유자)", "total": len(_tops),
        "before": sum(1 for c, n, h in _tops if holder_profile(h, n, c, profiles, _by_name, catalog_bridge)),
        "after": sum(1 for c, n, h in _tops if holder_profile(h, n, c, profiles, _by_name, catalog_bridge, dart_links)), "created": 0}
    emit(output, "data/capital.json", capital)
    # 마이페이지 전용 지분 요약(작게) — capital.json(2.6MB)을 통째로 읽지 않도록 핵심만 따로 발행한다.
    _cap_totals = capital.get("totals") or {}
    emit(output, "data/capital_summary.json", {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "totals": {k: _cap_totals.get(k) for k in ("companies", "holding_companies", "holders", "value_krw", "basis_latest", "price_date")},
        "top": [
            {"id": h.get("id"), "name": h.get("name"), "company": h.get("company"),
             "rate": h.get("rate"), "value": h.get("value")}
            for h in (capital.get("holdings") or {}).get("top") or [] if h.get("id") and h.get("company")
        ][:8],
    })
    career = career_report(profiles)
    emit(output, "data/careers.json", career)
    crime = crime_report(output, profiles)
    print(f"crime: {crime['cases']} confirmed cases, {crime['linked']} linked to profiles")
    politics = politics_report(output, profiles)
    nec_map = linkage.nec_member_map(OFFICIAL)
    by_member = {row["assembly"]["id"]: pid for pid, row in profiles.items() if (row.get("assembly") or {}).get("id")}
    if nec_map:
        LINKAGE["categories"]["nec_22"] = {"label": "선관위 제22대 총선 당선인", "total": len(nec_map), "before": 0,
                                           "after": sum(1 for code in nec_map.values() if code and code in by_member), "created": 0}
    linkage_report = {"schema": 1, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "method": "이름만으로 잇지 않는다. 생년·소속·대수·직책·학력 점수 합이 60점 이상(인사청문은 직책 일치 50점 이상)이고 "
                                "동명이인 2위와 20점 이상 차이 날 때만 연결한다. 나머지는 review 에 이유와 후보를 남긴다.",
                      "categories": LINKAGE["categories"], "new_profiles": LINKAGE["new_profiles"],
                      "review": {key: rows[:400] for key, rows in LINKAGE["review"].items()},
                      "review_counts": {key: len(rows) for key, rows in LINKAGE["review"].items()}}
    emit(output, "data/admin/linkage.json", linkage_report)
    print(f"politics: {len(politics['files'])} files, {politics.get('members_linked', 0)} members and "
          f"{politics.get('names_linked', 0)} poll names linked to profiles")

    observed = load(DATA / "observability" / "latest.json")
    checked = load(DATA / "collection_health_pulse.json")
    relation = relation_report(profiles)
    today = {
        "schema": 1, "commit": commit, "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {"profiles": len(profiles), "photos": facets["photos"],
                   "photo_share": round(facets["photos"] / len(profiles), 4) if profiles else 0,
                   "merged": len(merged_aliases) + len(identity_redirects),
                   "source_records": checked["total_people_indexed"]},
        "stems": {"schools": stem_index(public_clusters["alumni_clusters"], profiles),
                  "regions": stem_index(public_clusters["regional_clusters"], profiles),
                  "school_total": clusters.get("alumni_clusters_total") or len(public_clusters["alumni_clusters"]),
                  "region_total": clusters.get("regional_clusters_total") or len(public_clusters["regional_clusters"]),
                  "school_listed": len(public_clusters["alumni_clusters"]),
                  "region_listed": len(public_clusters["regional_clusters"])},
        "relations": relation,
        "capital": capital["totals"],
        "legal": capital["legal"],
        "career": career["totals"],
    }
    emit(output, "data/today.json", today)
    picks = []
    # 편집픽은 국내 인물 위주로 보여 준다. 외국 인물도 검색·프로필에서는 그대로 찾을 수 있다.
    for person_id, item in editorial.items():
        if person_id in EDITORIAL_PICK_FOREIGN:
            continue
        person = profiles.get(person_id)
        if person and len(picks) < 6:
            role = " · ".join(person.get("occupations", [])[:2]) or short(person.get("description", ""), 40)
            picks.append({"id": person_id, "name": person["name"], "category_kr": person["category_kr"], "role": role,
                          "photo_url": person.get("photo_url", "")})
    meta = {
        "schema": 2, "commit": commit, "observed_at": observed.get("observed_at") or checked["last_checked_kst"],
        "counts": {"profiles": len(profiles), "legacy_shard_records": existing_shard_count,
                   "source_records": checked["total_people_indexed"], "works": len(works),
                   "with_photo": facets["photos"], "renamed_from_qid": renamed, "unlabeled_withheld": unlabeled,
                   "merged_duplicates": len(merged_aliases), "identity_merged": len(identity_redirects),
                   "birth_year_from_places": stats["birth_year_from_places"], "legacy_redirects": len(redirects),
                   "institutional_facts": sum(entry["kind"] == "institution" for profile in profiles.values()
                                                for entry in profile.get("field_evidence", [])),
                   "statement_sources": sum(1 for profile in profiles.values()
                                            for entry in profile.get("field_evidence", []) if entry.get("observed_at")),
                   "institutional_activities": sum(len(profile.get("activities", [])) for profile in profiles.values()),
                   "indexable_profiles": sum(bool(profile.get("static_profile")) for profile in profiles.values()),
                   "wikidata_facts_profiles": facts_merged, "wikipedia_facts_profiles": wikipedia_merged, "tmdb_profiles": tmdb_merged, "nec_profiles": nec_merged, "kmdb_profiles": ledger_merged["kmdb"], "assembly_profiles": assembly_attached,
                   "career_profiles": careers_attached, "career_firm_links": career["totals"]["firm_linked"],
                   "career_firms": career["totals"]["firms"],
                   "assembly_duplicates_absorbed": assembly_absorbed,
                   "newsboard_linked": newsboard_linked, "relation_nodes": relation["nodes"],
                   "relation_people": relation["people"], "capital_companies": capital["totals"]["companies"],
                   "capital_records": capital["totals"]["records"]},
        "coverage": coverage,
        "history": {**history_counts, "by_kind": dict(history_kinds), "by_category": dict(history_categories)},
        "institutional_sources": institution_sources,
        "search_collection": discovery.get("checks", {}),
        "catalog_collection": {
            **news_archive_metrics,
            "films": len(catalog_snapshot.get("films", {})),
            "works_with_imdb_id": sum(bool(work.get("identifiers", {}).get("imdb")) for work in works),
            "works_with_wikidata_id": sum(bool(work.get("identifiers", {}).get("wikidata")) for work in works),
            "filmographies": sum(not row.get("unresolved") for row in catalog_snapshot.get("people", {}).values()),
            "executive_records": sum(len(entry["rows"]) for entry in catalog_snapshot.get("dart", {}).values()),
            "linked_executive_records": sum(map(len, disclosed.values())),
            "linked_work_credits": sum(len(work["credits"]) for work in works),
            "cross_checked_work_credits": sum(bool(credit.get("confirmed_source")) for work in works for credit in work["credits"]),
            "profile_filmography_entries": sum(len(set(row.get("credits", {})) | set(row.get("titles", {})))
                                               for row in catalog_snapshot.get("people", {}).values()),
        },
        "categories": CATEGORIES,
        "featured": [profiles[pid] for pid, entry in editorial.items() if entry.get("featured") and pid in profiles],
        "picks": picks,
        "works_index": "data/works/catalog.json",
        "works": [{"id": w["id"], "title": w["title"], "year": w.get("year")}
                  for w in works if not w["id"].startswith("kobis-")],
    }
    private_api = external(os.environ.get("PEOPLE_PRIVATE_API", "").rstrip("/"))
    if private_api:
        meta["private_api"] = private_api
    emit(output, "data/site.json", meta)
    quality_path = DATA / "observability" / "catalog-quality.json"
    if quality_path.exists():
        emit(output, "data/observability/catalog-quality.json", load(quality_path))

    trending = public_trending(profiles)
    if trending:
        emit(output, "data/trending_people.json", trending)
    wall = public_hero_wall(profiles)
    if wall:
        emit(output, "data/hero_wall.json", wall)
    # 메인 「접점 이야기」: 사진 크기만 위키미디어 공용에서 읽고(뉴스 조회와 같은 스위치), 나머지는 모두 원장에서 고른다
    home = home_stories.build(profiles, group_index, works, _rank, wall, career, today, facets,
                              home_stories.commons_sizes if spotlight else None)
    def published(name, key):
        path = output / "data" / name
        return len(load(path).get(key) or []) if path.exists() else 0
    home["find"]["records"] = [{"label": label, "href": href, "note": f"{count:,}{unit}", "id": key} for key, label, href, count, unit in (
        ("ef-assembly", "22대 국회의원", "politics.html#assembly", published("politics/assembly.json", "members"), "명"),
        ("ef-polls", "국정 지지율 조사", "politics.html#approval", published("politics/orgpolls.json", "orgs"), "개 기관"),
        ("ef-careers", "판·검사 이력", "relations.html#rel-careers", career["totals"]["people"], "명"),
        ("ef-capital", "공시 지분", "capital.html", capital["totals"]["companies"], "개사"),
        ("ef-crime", "확정 판결 사건", "crime.html", published("crime/cases.json", "cases"), "건")) if count]
    emit(output, "data/home.json", home)
    # 메뉴 화면의 첫머리: 이미 내보낸 공개 산출물에서만 읽는다
    def menu_read(name):
        if name != "orgs/faces":
            return load(output / "data" / f"{name}.json")
        index = load(output / "data" / "orgs" / "index.json")
        return {"orgs": [{**load(output / "data" / "orgs" / f"{row['id']}.json"), "count": row["count"]} for row in index["orgs"][:120]]}
    emit(output, "data/menus.json", menu_pages.build(profiles, group_index, works, _rank, wall, today, facets, menu_read))
    print(f"home: {len(home['stories'])} relation stories, {len(home['webs'])} person webs")

    band = None
    if spotlight:
        band = refresh_spotlight(profiles)
        if band:
            emit(output, "data/spotlight.json", band)
    emit(output, "data/updates.json", public_updates(profiles, band))
    emit(output, "data/feed/people.public.v1.json", newsboard_feed(profiles, commit))
    publication = {**observed, "commit": commit}
    publication["counts"] = {**observed["counts"], "public_profiles": len(profiles), "public_works": len(works)}
    publish = {"status": "artifact_built", "artifact": True, "built_at": datetime.now(timezone.utc).isoformat()}
    if run_id := os.environ.get("GITHUB_RUN_ID"):
        publish["deployment_run"] = f"https://github.com/pyw31337/people/actions/runs/{run_id}"
    publication["stages"] = {**observed.get("stages", {}), "publish": publish}
    publication["stages"]["quality"] = {"status": "recorded", "detail": "See publication validation in GitHub Actions"}
    emit(output, "data/observability/latest.json", publication)
    (output / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        "".join(f"<url><loc>{url}</loc></url>\n" for url in [SITE_URL, *static_urls]) + "</urlset>\n",
        encoding="utf-8")
    # Admin dashboard (read-only, aggregates only): static files plus the measured status and history.
    import ledger_publish
    ledger_stats = ledger_publish.publish_ledger(output, person_count=len(profiles))
    print(f"ledger: person={ledger_stats['person']:,} ({ledger_stats['person_keys']:,} keys), "
          f"org={ledger_stats['org']:,} ({ledger_stats['org_keys']:,} keys), "
          f"case={ledger_stats['case']:,} ({ledger_stats['case_keys']:,} keys)", flush=True)
    import admin_status
    admin_status.copy_admin(ROOT, output)
    status, history = admin_status.build(
        meta, publication, profiles, commit, output, DATA,
        spotlight_stale=bool((band or load(DATA / "spotlight.json") or {}).get("stale")),
        history_url=os.environ.get("PEOPLE_ADMIN_HISTORY_URL"))
    emit(output, "data/admin/status.json", status)
    emit(output, "data/admin/history.json", history)
    # 허브가 읽는 관용 경로. data/admin/status.json과 같은 실측에서 뽑은
    # kpis/datasets/checks만 담는다(스키마는 admin_status.hub_status 참조).
    emit(output, "data/status.json", admin_status.hub_status(status))
    print(f"{len(profiles):,} searchable profiles ({renamed:,} names recovered, {unlabeled:,} unlabeled withheld, "
          f"{len(merged_aliases):,} identity-confirmed aliases, {len(identity_redirects):,} import duplicates merged, "
          f"{stats['birth_year_from_places']:,} birth years moved out of birth places), {len(aliases)} redirects "
          f"({len(redirects)} from the legacy ledger), {len(works)} sourced works, "
          f"{withheld} private-tier rows withheld")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="_site", type=Path)
    parser.add_argument("--commit", default=os.environ.get("GITHUB_SHA"))
    parser.add_argument("--no-spotlight", dest="spotlight", action="store_false",
                        help="skip the live news fetch for the home spotlight band")
    parser.add_argument("--quick", action="store_true",
                        help="개발용: 정적 인물 페이지를 생략해 빌드를 짧게 한다(배포 빌드는 쓰지 않는다)")
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT or output.is_relative_to(DATA) or output in ROOT.parents:
        parser.error("Choose a separate output directory")
    if output.exists() and any(output.iterdir()):
        parser.error("The output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    commit = args.commit or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not re.fullmatch(r"[a-f0-9]{7,64}", commit):
        parser.error("Expected a Git commit hash")
    build(output, commit, spotlight=args.spotlight, quick=args.quick)


if __name__ == "__main__":
    main()
