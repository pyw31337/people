"""Build the public GitHub Pages artifact from an explicit list of inputs.

Data-quality stages run here so the published site only carries records that
survive them:

* name normalisation - legacy rows that stored a Wikidata ID in `name` take the
  Korean label resolved by `scripts/resolve_qid_names.py`; rows still unnamed are
  withheld instead of publishing `wd:Q…`.
* duplicate merge - same name (and birth year when known) collapse into one
  representative record; every merged ID becomes a redirect alias.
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
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_portal_spotlight import refresh as refresh_spotlight  # noqa: E402  (home band feed)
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
COMMONS = {"commons.wikimedia.org", "upload.wikimedia.org", "thumb.wikimedia.org"}
POLICY = json.loads((ROOT / "policy" / "tiers.json").read_text(encoding="utf-8"))
PRIVATE_SOURCES = set(POLICY["private_sources"])
PRIVATE_ID_PREFIXES = tuple(POLICY["private_id_prefixes"])

QID_NAME = re.compile(r"^(?:wd:)?(Q\d+)$")
IDENTIFIER_NAME = re.compile(r"^[A-Za-z]{2,6}:\S+$")
YEAR_PAREN = re.compile(r"\s*\(\s*(?:1[5-9]\d{2}|20\d{2})\s*년?\s*\)$")
DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
YEAR = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")
PLACE_NOISE = re.compile(r"(병원|의료원|요양원|Hospital|Medical\s*Center|Clinic|대학교|고등학교|중학교|초등학교|"
                         r"University|College|School|출생|태어|본관)", re.I)
DESC_NOISE = re.compile(r"\s*[|·]\s*(?:None|미상|없음)\s*", re.I)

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


def external(url, hosts=None):
    if not isinstance(url, str):
        return ""
    parsed = urlsplit(url)
    return url if parsed.scheme == "https" and parsed.hostname and (hosts is None or parsed.hostname in hosts) else ""


def rows_from_db():
    """Newest enrichment per Wikidata row, when the ledger is present.

    The ledger is kept as the `data-ledger` release asset rather than a git blob
    (GitHub refuses files over 100 MB and the file grows every day). A build
    without it still works from the committed profile shards.
    """
    path = DATA / "people_master.db"
    if not path.exists():
        print("note: people_master.db is absent; building from the committed shards only")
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
    text = clean(value).split(" | ", 1)[0]
    text = DESC_NOISE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip(" ·|-")
    return text[:180]


def valid_date(value) -> str:
    text = clean(value)
    return text if DATE.match(text) else ""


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
    if any(word in office for word in OFFICE_WORDS):
        return "politics"
    description = (profile.get("description") or "").lower()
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


def project(person_id, raw):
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
                p[key] = value
            else:
                p.pop(key)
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
                    out = [v for v in (valid_place(v) for v in out) if v]
                if out:
                    p[key] = out[:8]
    if wikidata and isinstance(family := raw.get("family"), dict):
        p["family"] = {key: [item for i in family[key] if (item := clean(i))]
                       for key in ("father", "mother", "spouse")
                       if isinstance(family.get(key), list) and any(family[key])}
        if not p["family"]:
            p.pop("family", None)
    return p


FEED_FIELDS = ("name", "category", "category_kr", "description", "country", "primary_org", "primary_role",
               "educations", "birth_places", "awards", "occupations", "wikipedia_url", "photo_url", "sitelinks")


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
SOURCE_PRIORITY = {"wikidata_sparql": 5, "wikidata_editorial": 6, "wikipedia_medical": 4,
                   "wikidata_korean_jurists": 3, "wikidata_korean_culture_creators": 3,
                   "newsboard_people_bio": 2, "elite_network": 1}


def merge_score(p, editorial_ids):
    score = SOURCE_PRIORITY.get(p.get("source", ""), 0) * 100
    score += min(p.get("sitelinks", 0), 300)
    score += 400 if p.get("photo_url") else 0
    score += 300 if p["id"].startswith("wd-Q") else 0
    score += 150 if p["id"] in editorial_ids else 0
    score += 40 * min(len(p.get("educations", [])), 3) + 20 * min(len(p.get("awards", [])), 4)
    score += len(p.get("description", "")) // 20
    return score


def merge_into(base, extra):
    """Fill gaps in `base` from a duplicate record."""
    for key, value in extra.items():
        if key in {"id", "category", "category_kr"}:
            continue
        if key in {"educations", "birth_places", "awards"}:
            merged = list(dict.fromkeys([*base.get(key, []), *value]))
            if merged:
                base[key] = merged[:8]
        elif key in {"occupations", "primary_role", "primary_org", "country"}:
            # Free-text occupations from a low-quality duplicate can belong to a namesake;
            # the representative record wins unless it has none.
            if not base.get(key):
                base[key] = value
        elif key == "family":
            family = {k: list(v) for k, v in base.get("family", {}).items()}
            for rel, names in value.items():
                family[rel] = list(dict.fromkeys([*family.get(rel, []), *names]))
            base["family"] = family
        elif key == "works":
            works = {w["id"]: w for w in base.get("works", [])}
            for work in value:
                works.setdefault(work["id"], work)
            base["works"] = list(works.values())
        elif key == "aliases":
            base["aliases"] = list(dict.fromkeys([*base.get("aliases", []), *value]))
        elif key == "sitelinks":
            base[key] = max(base.get(key, 0), value)
        elif key in {"references", "photo_credit"}:
            continue
        elif not base.get(key):
            base[key] = value


def dedupe(profiles, editorial_ids):
    """Collapse same-name records; returns (profiles, aliases)."""
    by_name = collections.defaultdict(list)
    for person in profiles.values():
        by_name[person["name"]].append(person)
    merged = {}
    aliases = {}
    for name, group in by_name.items():
        years = {p["birth_date"][:4] for p in group if p.get("birth_date")}
        clusters = collections.defaultdict(list)
        if not years:
            # No birth dates to tell homonyms apart: cluster by the role they are recorded with.
            for person in group:
                signature = (clean(person.get("primary_org", ""))[:30],
                             clean_description(person.get("description", ""))[:40])
                clusters[signature].append(person)
        elif len(years) == 1:
            clusters["*"] = group
        else:
            for person in group:
                year = (person.get("birth_date") or "")[:4]
                clusters[year or "*"].append(person)
            blanks = clusters.pop("*", [])
            if blanks:
                if clusters:
                    max(clusters.values(), key=len).extend(blanks)
                else:
                    clusters["*"] = blanks
        for key, members in clusters.items():
            members.sort(key=lambda p: merge_score(p, editorial_ids), reverse=True)
            rep = dict(members[0])
            rep["category"] = classify(rep)
            rep["category_kr"] = CATEGORIES[rep["category"]]
            for other in members[1:]:
                merge_into(rep, other)
                aliases[other["id"]] = rep["id"]
            filter_occupations(rep)
            merged[rep["id"]] = rep
    return merged, aliases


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


def search_row(p, editorial_ids):
    role = short(p.get("description", ""), 64)
    edu = short((p.get("educations") or [""])[0], 22)
    birth = short((p.get("birth_places") or [""])[0], 16)
    rank = (min(p.get("sitelinks", 0), 400) * 2 + (2000 if p["id"] in editorial_ids else 0)
            + (300 if p.get("photo_url") else 0) + 40 * min(len(p.get("educations", [])), 3)
            + 20 * min(len(p.get("awards", [])), 4) + (60 if p.get("occupations") else 0))
    return [p["id"], p["name"], p["category"], (p.get("aliases") or [])[:3], role, edu, birth, rank,
            p.get("photo_url", "")]


def browse_row(p, rank):
    return {"id": p["id"], "name": p["name"], "category": p["category"], "category_kr": p["category_kr"],
            "role": short(p.get("description", ""), 72), "edu": short((p.get("educations") or [""])[0], 24),
            "birth": short((p.get("birth_places") or [""])[0], 18), "photo_url": p.get("photo_url", ""),
            "rank": rank, "relations": relations_count(p)}


def relations_count(p):
    total = len(p.get("educations", [])) + len(p.get("birth_places", [])) + len(p.get("awards", []))
    total += sum(len(v) for v in p.get("family", {}).values()) + len(p.get("works", []))
    total += 1 if p.get("primary_org") else 0
    return total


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
        for place in p.get("birth_places", [])[:1]:
            label = place_label(place)
            if 1 < len(label) <= 12:
                places[label] += 1
        for school in p.get("educations", [])[:1]:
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


def build(output, commit, spotlight=True):
    editorial = load(DATA / "editorial_people.json")
    labels = load(DATA / "qid_labels.json") if (DATA / "qid_labels.json").exists() else {}
    redirects = (load(DATA / "profile-redirects.json")
                 if (DATA / "profile-redirects.json").exists() else {})
    aliases = {}
    for person_id, item in editorial.items():
        for legacy in item.get("legacy_ids", []):
            if legacy in aliases or legacy in editorial:
                raise ValueError(f"Duplicate alias: {legacy}")
            aliases[legacy] = person_id
    # Legacy IDs removed from the ledger by scripts/compact_people_db.py: an old
    # person.html?id=p-… link follows the recorded twin instead of 404ing.
    for legacy, target in redirects.items():
        if legacy in editorial:
            raise ValueError(f"Redirect points at an editorial record: {legacy}")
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

    # Name normalisation: a bare QID in `name` becomes its Korean label, otherwise withheld.
    renamed = unlabeled = 0
    for row in raw_profiles.values():
        name = clean(row.get("name"))
        match = QID_NAME.match(name)
        if match:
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
        if ":" in name or name.endswith("/"):
            row.pop("name", None)
            unlabeled += 1
            continue
        row["name"] = YEAR_PAREN.sub("", name)

    withheld = sum(1 for key, row in raw_profiles.items() if is_private(key, row))
    profiles = {key: project(key, row) for key, row in raw_profiles.items()
                if key not in aliases and clean(row.get("name")) and not is_private(key, row)
                and "동음이의" not in (row.get("description") or "")
                and "disambiguation" not in (row.get("description") or "").lower()}

    for person_id, item in editorial.items():
        profile = profiles.get(person_id)
        if not profile:
            continue
        profile["aliases"] = item.get("aliases", [])
        profile["source_url"] = "https://www.wikidata.org/wiki/" + person_id.removeprefix("wd-")
        for key in ("photo_url", "photo_credit", "references"):
            if key in item:
                profile[key] = item[key]
        # Prefer the curated Wikidata description to legacy job/org classifications.
        profile.pop("primary_role", None)
        profile.pop("primary_org", None)

    works = load(DATA / "editorial_works.json")
    if len({work["id"] for work in works}) != len(works):
        raise ValueError("Duplicate work ID")
    for work in works:
        if not external(work.get("source_url")):
            raise ValueError(f"Missing work source: {work['id']}")
        work_id = work["id"]
        work["credits"] = [credit for credit in work["credits"] if credit["id"] in profiles]
        for credit in work["credits"]:
            profiles[credit["id"]].setdefault("works", []).append(
                {"id": work_id, "title": work["title"], "role": credit["role"]})

    profiles, merged_aliases = dedupe(profiles, set(editorial))
    aliases.update(merged_aliases)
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
    # Works credits that point at a merged duplicate follow the alias.
    for profile in profiles.values():
        if profile.get("works"):
            profile["works"] = [w for w in profile["works"] if w["id"] in {x["id"] for x in works}]
    for work in works:
        # Each credit carries its person's portrait so the dialog can show a face
        # beside every name, the same badge the rest of the site uses.
        credits = []
        for credit in work["credits"]:
            pid = aliases.get(credit["id"], credit["id"])
            credits.append({**credit, "id": pid, "photo": profiles.get(pid, {}).get("photo_url", "")})
        work["credits"] = credits
        emit(output, f"data/works/{work['id']}.json", work)

    # GitHub Pages caches assets for ten minutes; versioning every asset URL with
    # the commit keeps a fresh HTML document from pairing with stale scripts.
    version = commit[:12]
    for name in ("index.html", "person.html"):
        text = (ROOT / name).read_text(encoding="utf-8").replace("__BUILD__", version)
        (output / name).write_text(text, encoding="utf-8")
    shutil.copyfile(ROOT / "manifest.webmanifest", output / "manifest.webmanifest")
    (output / "css").mkdir(exist_ok=True)
    for name in ("lets-design-system.css", "people.css"):
        shutil.copyfile(ROOT / "css" / name, output / "css" / name)
    (output / "js").mkdir(exist_ok=True)
    for name in ("people-common.js", "people-atlas.js", "people-home.js", "people-search.js", "people-profile.js", "people-spotlight.js"):
        text = (ROOT / "js" / name).read_text(encoding="utf-8")
        text = re.sub(r"from '(\./[\w.-]+\.js)'", lambda m: f"from '{m.group(1)}?v={version}'", text)
        (output / "js" / name).write_text(text, encoding="utf-8")
    (output / "assets").mkdir(exist_ok=True)
    for name in ("people.svg", "curie.webp", "einstein.webp", "shakespeare.webp"):
        shutil.copyfile(ROOT / "assets" / name, output / "assets" / name)

    editorial_ids = set(editorial)
    search_shards = collections.defaultdict(list)
    for person in sorted(profiles.values(), key=lambda p: p["name"]):
        search_shards[shard_key(person["name"])].append(search_row(person, editorial_ids))
    for key, rows in search_shards.items():
        rows.sort(key=lambda row: (-row[7], row[1]))
        emit(output, f"data/search/{key}.json", rows)
    emit(output, "data/search/meta.json", {
        "total": len(profiles),
        "shards": [{"key": key, "count": len(rows)} for key, rows in sorted(search_shards.items())],
    })

    grouped = collections.defaultdict(dict)
    for person_id, p in sorted(profiles.items()):
        grouped[bucket(person_id)][person_id] = p
    for shard, rows in sorted(grouped.items()):
        emit(output, f"data/profiles/{shard}.json", {"profiles": rows})
    emit(output, "data/profile-aliases.json", dict(sorted(aliases.items())))

    facets = build_facets(profiles)
    emit(output, "data/facets.json", facets)

    ranked = sorted(profiles.values(), key=lambda p: search_row(p, editorial_ids)[7], reverse=True)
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
            linked = {}
            for member in cluster["members"]:
                person_id = aliases.get(member["id"], member["id"])
                if person := profiles.get(person_id):
                    linked[person_id] = {"id": person_id, "name": person["name"]}
            if linked:
                public_clusters[key].append({"cluster": cluster["cluster"], "count": cluster["count"],
                                             "members": list(linked.values())})
    emit(output, "data/people_clusters.json", public_clusters)

    observed = load(DATA / "observability" / "latest.json")
    checked = load(DATA / "collection_health_pulse.json")
    picks = []
    for person_id, item in editorial.items():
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
                   "merged_duplicates": len(merged_aliases), "legacy_redirects": len(redirects)},
        "categories": CATEGORIES,
        "featured": [profiles[pid] for pid, entry in editorial.items() if entry.get("featured") and pid in profiles],
        "picks": picks,
        "works": [{"id": w["id"], "title": w["title"], "year": w["year"]} for w in works],
    }
    private_api = external(os.environ.get("PEOPLE_PRIVATE_API", "").rstrip("/"))
    if private_api:
        meta["private_api"] = private_api
    emit(output, "data/site.json", meta)
    if spotlight:
        band = refresh_spotlight(profiles)
        if band:
            emit(output, "data/spotlight.json", band)
    emit(output, "data/feed/people.public.v1.json", newsboard_feed(profiles, commit))
    publication = {**observed, "commit": commit}
    publication["counts"] = {**observed["counts"], "public_profiles": len(profiles), "public_works": len(works)}
    publication["stages"] = {**observed.get("stages", {}), "publish": {"status": "artifact_built", "artifact": True}}
    publication["stages"]["quality"] = {"status": "recorded", "detail": "See publication validation in GitHub Actions"}
    emit(output, "data/observability/latest.json", publication)
    (output / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        '<url><loc>https://pyw31337.github.io/people/</loc></url>\n' +
        "".join(f'<url><loc>https://pyw31337.github.io/people/person.html?id={p["id"]}</loc></url>\n'
                for p in meta["featured"]) + "</urlset>\n", encoding="utf-8")
    print(f"{len(profiles):,} searchable profiles ({renamed:,} names recovered, {unlabeled:,} unlabeled withheld, "
          f"{len(merged_aliases):,} duplicates merged), {len(aliases)} redirects "
          f"({len(redirects)} from the legacy ledger), {len(works)} sourced works, "
          f"{withheld} private-tier rows withheld")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="_site", type=Path)
    parser.add_argument("--commit", default=os.environ.get("GITHUB_SHA"))
    parser.add_argument("--no-spotlight", dest="spotlight", action="store_false",
                        help="skip the live news fetch for the home spotlight band")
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
    build(output, commit, spotlight=args.spotlight)


if __name__ == "__main__":
    main()
