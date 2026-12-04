"""Refresh the home spotlight ("지금 핫한 인물") from the newsboard's live collection.

The spotlight is the portal band on the directory home. Everything it shows is
taken from today's collected news and from the person's own Wikipedia/Wikidata
record, never from a made-up trend score:

* candidates come from the newsboard's extracted entities, from the entities of
  today's TOP 10 issues, and from headlines in each news section that carry the
  exact name of a published person in that field;
* "왜 지금" is the most recent headline that actually carries the person's name,
  with its outlet and time;
* the numbers (headline count, outlet count, per-day heat history) are counted
  from this feed, so a quiet day shows a quiet day instead of a fixed ranking.

`build_public_site.py` calls :func:`refresh` while it builds, so the band follows
the news twice a day. Run this file directly to refresh `data/spotlight.json`
(the snapshot the build falls back to when the newsboard is unreachable).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit

import identity_guard

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SNAPSHOT = DATA / "spotlight.json"
NEWS_DATA = "https://pyw31337.github.io/news/data/today.json"
NEWS_HOME = "https://pyw31337.github.io/news/"
NEWS_LABEL = "렛츠뉴스 · 뉴스보드 실시간 수집"
KST = dt.timezone(dt.timedelta(hours=9))

SCHEMA = 1
LEADS = 3
PER_FIELD = 6
WINDOW_HOURS = 48
HISTORY_DAYS = 14

FIELDS = (
    ("politics", "정치·행정"),
    ("business", "기업·경제"),
    ("culture", "문화·예술"),
    ("sports", "스포츠"),
    ("science", "과학·연구"),
    ("legal", "법조·사법"),
    ("medical", "의료·보건"),
    ("public", "사회·공공"),
)
FIELD_RANK = {code: index for index, (code, _) in enumerate(FIELDS)}

# A news section only nominates people of the matching field: that is what keeps
# "이재" in an entertainment headline from becoming a politician's card.
SECTION_FIELDS = {
    "정치": {"politics"},
    "경제": {"business"},
    "세계": {"politics", "public"},
    "IT·과학": {"science", "business"},
    "과학": {"science", "medical"},
    "건강": {"medical"},
    "환경": {"science", "public"},
    "문화": {"culture"},
    "연예": {"culture"},
    "스포츠": {"sports"},
    "사회": {"public", "legal", "politics"},
    "주요": {"politics", "business", "culture", "sports", "science", "legal", "medical", "public"},
}

PERSON_WORDS = (
    "배우", "가수", "선수", "감독", "정치인", "정치가", "대통령", "국회의원", "의원", "판사", "검사",
    "변호사", "교수", "연구원", "연구자", "과학자", "기업인", "사업가", "경영자", "작가", "소설가",
    "시인", "화가", "음악가", "작곡가", "지휘자", "연주자", "코미디언", "희극인", "방송인", "아나운서",
    "목사", "신부", "승려", "장관", "차관", "시장", "도지사", "군수", "구청장", "의사", "약사",
    "간호사", "엔지니어", "공학자", "프로듀서", "모델", "래퍼", "무용가", "성악가", "조각가", "건축가",
    "디자이너", "만화가", "기자", "총리", "대법원장", "헌법재판관", "위원장", "비서실장", "당대표",
    "원내대표", "경제학자", "철학자", "물리학자", "화학자", "수학자", "생물학자", "천문학자", "역사학자",
    "번역가", "평론가", "PD", "감독관", "구단주", "코치", "심판", "의원",
)
ORG_WORDS = (
    "기관", "정당", "회사", "기업 ", "단체", "법인", "지표", "도시", "지역", "학교", "대학", "브랜드",
    "국가", "정부", "부처", "검찰", "경찰", "은행", "공사", "공단", "협회", "재단", "방송사",
    "언론사", "구단", "클럽", "상장사", "증권사", "보험사", "카드사", "병원",
    "관저", "청사", "광장", "본부", "경기장", "구장", "공항", "박물관", "미술관", "도서관", "빌딩",
)
# A person's Wikipedia lead almost always opens the birth date; a place or an
# organisation does not ("(1957년 6월 6일~)는 …").
BIRTH = re.compile(r"\d{4}\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일\s*[~～\-–]")
ORG_SUFFIX = ("당", "청", "부", "처", "원", "회", "사", "국", "시", "군", "구", "도", "단", "협", "재단", "위원회")

DESC_FIELD = (
    ("politics", ("대통령", "국회의원", "총리", "장관", "정치인", "도지사", "시장", "군수", "구청장",
                  "당대표", "원내대표", "의원", "외교관", "대사", "정부", "청와대", "국무")),
    ("legal", ("판사", "검사", "변호사", "법조", "법학", "대법원", "헌법재판", "법원")),
    ("medical", ("의사", "의학", "간호", "치과", "약사", "한의사", "의료")),
    ("sports", ("선수", "축구", "야구", "농구", "배구", "골프", "테니스", "피겨", "수영", "육상",
                "복싱", "격투", "씨름", "양궁", "펜싱", "배드민턴", "탁구", "핸드볼", "올림픽", "코치",
                "감독", "메달", "체조", "유도", "태권도", "스포츠")),
    ("science", ("물리학", "화학", "수학", "천문", "생물학", "과학자", "연구원", "공학자", "철학자",
                 "경제학자", "노벨", "발명가", "통계학", "지질학")),
    ("business", ("기업인", "기업가", "CEO", "회장", "사장", "창업", "경영", "투자가", "억만장자",
                  "금융", "은행", "사업가", "경제인", "부호")),
    ("culture", ("배우", "가수", "감독", "작가", "소설가", "시인", "화가", "음악가", "연주", "작곡",
                 "방송인", "MC", "희극", "코미디언", "모델", "아이돌", "영화", "연출", "무용", "성악",
                 "래퍼", "프로듀서", "PD", "예술", "밴드", "싱어송라이터", "조각가", "사진작가",
                 "건축가", "디자이너", "만화가", "애니메이션", "언론인", "아나운서", "기자", "방송")),
)

SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")
SPACE = re.compile(r"\s+")

# Korean particles that legitimately follow a name in a headline. A Hangul syllable
# that is not one of them means the "name" is only the front of a longer word:
# 「정계은퇴」 must not turn into a person called 정계은.
PARTICLES = ("은", "는", "이", "가", "을", "를", "의", "에", "도", "와", "과", "로", "만", "께",
             "한", "부터", "까지", "처럼", "보다", "에게", "으로", "에서는", "께서")
# A person who died long ago needs a story about the past to be news today.
COMMEMORATION = ("기념", "추모", "서거", "별세", "재조명", "탄생", "유작", "특별전", "회고", "조명",
                 "묘소", "생애", "전시")
DECEASED_GRACE_YEARS = 5
BLOCKLIST = ROOT / "data" / "news_name_blocklist.json"


def hangul(char: str) -> bool:
    return bool(char) and "가" <= char <= "힣"


def name_mentioned(title: str, name: str) -> bool:
    """The name appears as a word of the headline, not inside a longer one."""
    if not name:
        return False
    start = 0
    while True:
        index = title.find(name, start)
        if index < 0:
            return False
        end = index + len(name)
        before = title[index - 1] if index else " "
        after = title[end] if end < len(title) else " "
        if not hangul(before) and (not hangul(after) or title[end:].startswith(PARTICLES)):
            return True
        start = index + 1


def load_blocklist() -> set[str]:
    """Names held back from the band by hand, with a written reason in the file."""
    try:
        data = json.loads(BLOCKLIST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    names = data.get("names") if isinstance(data, dict) else None
    return {SPACE.sub(" ", str(name)).strip() for name in (names or {}) if str(name).strip()}


# ── small helpers ───────────────────────────────────────────────


def kst_now() -> dt.datetime:
    return dt.datetime.now(KST)


def parse_time(value) -> dt.datetime | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        moment = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=KST)


def iso(moment: dt.datetime | None) -> str:
    return moment.astimezone(KST).isoformat(timespec="seconds") if moment else ""


def tidy(text, limit: int) -> str:
    value = SPACE.sub(" ", str(text or "")).strip()
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def wiki_title(url: str) -> str:
    """`…/wiki/도널드_트럼프` → `도널드 트럼프` (the key both feeds agree on)."""
    if not isinstance(url, str) or "/wiki/" not in url:
        return ""
    path = unquote(urlsplit(url).path)
    return path.split("/wiki/", 1)[1].replace("_", " ").strip()


def http_json(url: str, timeout: float = 30) -> dict:
    request = urllib.request.Request(url, headers={
        "User-Agent": "lets-people-spotlight/1 (+https://pyw31337.github.io/people/)",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


# ── people index ────────────────────────────────────────────────


def field_of_text(text: str) -> str:
    value = str(text or "").replace("배우자", "혼인").replace("시장경제", "경제")
    best, hits = "public", 0
    for code, words in DESC_FIELD:
        score = sum(1 for word in words if word in value)
        if score > hits:
            best, hits = code, score
    return best


def wiki_person(wiki: dict) -> tuple[bool, str]:
    """Is this Wikipedia record a person? Returns (yes/no, why not)."""
    desc = str((wiki or {}).get("desc") or "")
    extract = str((wiki or {}).get("extract") or "")
    if not (wiki or {}).get("url"):
        return False, "no wiki url"
    if any(word in desc for word in ORG_WORDS):
        return False, "organisation description"
    if BIRTH.search(extract):
        return True, ""
    if any(word in desc.replace("배우자", "") for word in PERSON_WORDS):
        return True, ""
    return False, "not a person"


def person_like(record: dict) -> bool:
    """A published record is offered as a person only when it reads like one."""
    description = str(record.get("description") or "")
    occupations = " ".join(record.get("occupations") or [])
    blob = description + " " + occupations
    if any(word in description for word in ORG_WORDS):
        return False
    if any(word in blob for word in PERSON_WORDS):
        return True
    return bool(record.get("birth_date")) and record.get("category") not in {"public", None}


class Lookup:
    """Published people indexed by ID, by Korean Wikipedia title and by name.

    Only Wikidata-backed profiles (``wd-Q…``) are used. The legacy import rows
    carry names without a reliable identity (one 「최선희」 there is a district
    council member, not the North Korean minister the headline is about), so a
    name alone is not enough to put someone on the front page.
    """

    def __init__(self, people):
        self.by_id: dict[str, dict] = {}
        self.by_wiki: dict[str, list[dict]] = collections.defaultdict(list)
        self.by_name: dict[str, list[dict]] = collections.defaultdict(list)
        self.bigrams: dict[str, list[str]] = collections.defaultdict(list)
        self.blocked = load_blocklist()
        self._keys: set[str] = set()
        for person in people:
            person_id = str(person.get("id") or "")
            name = SPACE.sub(" ", str(person.get("name") or "")).strip()
            if not person_id.startswith("wd-Q") or not name or person_id in self.by_id:
                continue
            if name in self.blocked:
                continue
            entry = {
                "id": person_id,
                "name": name,
                "category": person.get("category") or "public",
                "category_kr": person.get("category_kr") or dict(FIELDS).get(person.get("category"), ""),
                "description": str(person.get("description") or ""),
                "photo_url": person.get("photo_url") or "",
                "wikipedia_url": person.get("wikipedia_url") or "",
                "birth_date": person.get("birth_date") or "",
                "death_date": person.get("death_date") or "",
                "occupations": list(person.get("occupations") or []),
                "aliases": [str(alias) for alias in (person.get("aliases") or []) if str(alias).strip()],
                "sitelinks": int(person.get("sitelinks") or 0),
            }
            entry["person"] = person_like(entry)
            self.by_id[person_id] = entry
            title = wiki_title(entry["wikipedia_url"])
            if title and entry["person"]:
                self.by_wiki[title].append(entry)
            self.by_name[name].append(entry)
            if entry["person"] and title and len(name) >= 3:
                key = name[:2]
                if key not in self._keys:
                    self._keys.add(key)
                    self.bigrams[key] = []
                self.bigrams[key].append(name)
        # 같은 이름을 쓰는 공개 인물이 한 명뿐인지 기록한다. 동명이인 교차검증에서
        # "이 이름은 한 사람뿐"이 하나의 식별 신호가 된다.
        for entry in self.by_id.values():
            entry["name_unique"] = len(self.by_name.get(entry["name"], [])) == 1

    def exact(self, title: str) -> dict | None:
        """The person whose Wikipedia article is exactly this title."""
        key = SPACE.sub(" ", title or "").strip()
        matches = self.by_wiki.get(key, [])
        if len(matches) != 1:
            return None
        entry = matches[0]
        if key == entry["name"] and len(self.by_name[key]) > 1:
            return None
        return entry

    def named(self, name: str, fields: set[str] | None = None) -> list[dict]:
        """People whose article title is exactly this name (never a same-named stranger)."""
        entry = self.exact(name)
        if not entry or (fields and entry["category"] not in fields):
            return []
        return [entry]

    def names_in(self, title: str) -> list[str]:
        """Names of published people that appear in this headline (exact substring)."""
        found = []
        seen_bigrams = set()
        for index in range(len(title) - 1):
            key = title[index:index + 2]
            if key in seen_bigrams or key not in self.bigrams:
                continue
            seen_bigrams.add(key)
            for name in self.bigrams[key]:
                if len(name) <= len(title) and name_mentioned(title, name) and name not in found:
                    found.append(name)
        return found


# ── today's collection ──────────────────────────────────────────


def build_corpus(today: dict) -> list[dict]:
    """Every headline the collection holds today, with its outlet and time."""
    items: list[dict] = []
    seen: set[str] = set()

    def add(title, url, press, at, ctx):
        title = SPACE.sub(" ", str(title or "")).strip()
        if len(title) < 8 or not url:
            return
        key = str(url).split("#")[0]
        if key in seen:
            return
        seen.add(key)
        items.append({"title": title, "url": key, "press": str(press or ""), "at": parse_time(at), "ctx": ctx})

    for issue in today.get("issues") or []:
        category = issue.get("category") or ""
        add(issue.get("title"), issue.get("url"), issue.get("press"), None, category)
        for source in issue.get("sources") or []:
            add(source.get("title"), source.get("ourl") or source.get("url"), source.get("press"), None, category)
    for section, rows in (today.get("sections") or {}).items():
        for row in rows or []:
            add(row.get("title"), row.get("ourl") or row.get("url"), row.get("press"), row.get("time"), section)
    for row in today.get("more") or []:
        add(row.get("title"), row.get("url"), row.get("press"), None, str(row.get("keywords") or "")[:0])
    for entity in today.get("entities") or []:
        for row in entity.get("timeline") or []:
            add(row.get("title"), row.get("ourl") or row.get("url"), row.get("press"), row.get("t"), "entity")
    for trend in today.get("trends") or []:
        for row in trend.get("news") or []:
            add(row.get("title"), row.get("url"), row.get("press"), None, "trend")
        for row in trend.get("today") or []:
            add(row.get("title"), row.get("ourl") or row.get("url"), row.get("press"), row.get("t"), "trend")
    for word in today.get("words") or []:
        for row in word.get("examples") or []:
            add(row.get("title"), row.get("url"), row.get("press"), None, "word")
    return items


def issue_index(today: dict) -> dict[str, dict]:
    """Name → the best-ranked issue that names them (for real issue keywords)."""
    best: dict[str, dict] = {}
    for issue in today.get("issues") or []:
        for name in issue.get("entities") or []:
            name = SPACE.sub(" ", str(name or "")).strip()
            if not name:
                continue
            rank = int(issue.get("rank") or 99)
            if name not in best or rank < int(best[name].get("rank") or 99):
                best[name] = issue
    return best


# ── scoring / rendering data ────────────────────────────────────


class Desk:
    """Collects candidate people, then writes one card per person."""

    def __init__(self, lookup: Lookup, corpus: list[dict], issues: dict[str, dict], since: dt.datetime,
                 now: dt.datetime | None = None):
        self.lookup = lookup
        self.corpus = corpus
        self.issues = issues
        self.since = since
        self.year = (now or since).year
        self.cards: dict[str, dict] = {}
        self.holds: dict[str, tuple] = {}

    def variants(self, entry: dict, extra=()) -> list[str]:
        names = {entry["name"], *extra}
        for alias in entry.get("aliases") or []:
            if 2 <= len(alias) <= 20:
                names.add(alias)
        if entry["name"].startswith("도널드 "):
            names.add(entry["name"].split(" ", 1)[1])
        return sorted((name for name in names if len(name) >= 2), key=len, reverse=True)

    def evidence(self, names: list[str]) -> list[dict]:
        rows = []
        for item in self.corpus:
            if item["at"] and item["at"] < self.since:
                continue
            if any(name_mentioned(item["title"], name) for name in names):
                rows.append(item)
        rows.sort(key=lambda row: row["at"] or self.since, reverse=True)
        return rows

    def stale(self, entry: dict, rows: list[dict]) -> bool:
        """A person who died long ago is not "today's person" without a retrospective story."""
        death = str(entry.get("death_date") or "")[:4]
        if not death.isdigit() or int(death) >= self.year - DECEASED_GRACE_YEARS:
            return False
        return not any(any(word in row["title"] for word in COMMEMORATION) for row in rows)

    def add(self, entry: dict, heat: float = 0.0, extra_names=(), hint_field: str = "",
            min_evidence: int = 1, news: tuple[str, dict] | None = None) -> None:
        key = entry["id"] or "ext:" + entry["name"]
        names = self.variants(entry, extra_names)
        rows = self.evidence(names)
        if len(rows) < min_evidence or self.stale(entry, rows):
            return
        # 이름이 같다는 것만으로 잇지 않는다. 나이·직업·문서 제목을 교차검증하고,
        # 명예에 치명적인 기사는 식별 신호가 모자라면 프로필에 붙이지 않는다.
        news_name, news_wiki = news if news else (entry["name"],
                                                  {"title": wiki_title(entry.get("wikipedia_url") or "")})
        verdict = identity_guard.assess(news_name, news_wiki, [row["title"] for row in rows], entry)
        if verdict["decision"] != "link":
            verdict["evidence"] = [row["title"] for row in rows[:3]]
            # 이 사람이 다른 경로로 정상 카드를 얻으면 보류로 남기지 않는다.
            self.holds[key] = (news_name, verdict, entry)
            return
        card = self.cards.get(key)
        if card and card["_heat"] >= heat:
            card["_names"] = sorted(set(card["_names"]) | set(names))
            return
        outlets = {row["press"] for row in rows if row["press"]}
        latest = pick_why(rows, names)
        card = {
            "name": entry["name"],
            "profile_id": entry["id"],
            "category": entry["category"],
            "category_kr": entry["category_kr"],
            "role": tidy(entry["description"], 70),
            "photo_url": entry["photo_url"],
            "wikipedia_url": entry["wikipedia_url"],
            "why": tidy(latest["title"], 118),
            "why_url": latest["url"],
            "press": latest["press"],
            "at": iso(latest["at"]),
            "headlines": len(rows),
            "outlets": len(outlets),
            "history": [],
            "_heat": float(heat or 0),
            "_names": names,
            "_evidence": rows[:4],
            "_field": self.field_for(entry, hint_field),
        }
        self.cards[key] = card

    @staticmethod
    def field_for(entry: dict, hint: str) -> str:
        if entry["category"] in FIELD_RANK:
            return entry["category"]
        return field_of_text(entry["description"] + " " + " ".join(entry.get("occupations") or [])) or hint or "public"

    def names(self) -> set[str]:
        return {name for card in self.cards.values() for name in card["_names"]}

    def finish(self) -> list[dict]:
        for card in self.cards.values():
            issue = next((self.issues[name] for name in card["_names"] if name in self.issues), None)
            card["tags"] = tags_from_issue(issue, card["_names"]) if issue else []
            card["issue"] = tidy(issue.get("title"), 90) if issue else ""
            card["issue_url"] = str(issue.get("url") or "") if issue else ""
            # A person inside today's TOP 10 is explained by that issue's own lead
            # line; otherwise the newest headline that names them is the answer.
            if issue and any(name in str(issue.get("title") or "") for name in card["_names"]):
                card["why"] = tidy(issue.get("title"), 118)
                card["why_url"] = str(issue.get("url") or "") or card["why_url"]
                card["press"] = str(issue.get("press") or card["press"])
            card["external"] = "" if card["profile_id"] else (card["wikipedia_url"] or card["why_url"])
            card["evidence"] = [
                {"title": tidy(row["title"], 96), "url": row["url"], "press": row["press"], "at": iso(row["at"])}
                for row in card["_evidence"]
            ]
        return list(self.cards.values())


def pick_why(rows: list[dict], names: list[str]) -> dict:
    """The newest headline where the person is the subject (name near the front)."""
    for row in rows:
        title = row["title"]
        for name in names:
            index = title.find(name)
            if 0 <= index <= 70 and name_mentioned(title, name):
                return row
    return rows[0]


def tags_from_issue(issue: dict, names: list[str]) -> list[str]:
    tags = []
    for keyword in issue.get("keywords") or []:
        keyword = SPACE.sub(" ", str(keyword or "")).strip()
        if len(keyword) < 2 or keyword in tags:
            continue
        if any(keyword in name or name in keyword for name in names):
            continue
        tags.append(keyword)
        if len(tags) == 3:
            break
    return tags


# ── main build ──────────────────────────────────────────────────


def build_spotlight(today: dict, people, now: dt.datetime | None = None) -> dict:
    now = now or kst_now()
    updated = parse_time(today.get("updated")) or now
    since = updated - dt.timedelta(hours=WINDOW_HOURS)
    lookup = Lookup(people)
    corpus = build_corpus(today)
    issues = issue_index(today)
    by_name = {entity.get("name"): entity for entity in today.get("entities") or []}
    desk = Desk(lookup, corpus, issues, since, now)

    # 1. The collection's own entity list. A Wikipedia title that lands on a
    #    published profile identifies the person exactly; without that, the
    #    collection's own type must say person (its entity matcher has been seen
    #    to hand a singer's page to a judge with the same name).
    for entity in today.get("entities") or []:
        wiki = entity.get("wiki") or {}
        title = wiki.get("title") or entity.get("name") or ""
        entry = lookup.exact(title) or lookup.exact(entity.get("name") or "")
        if entry is None:
            if entity.get("type") != "person" or entity.get("kind") != "person":
                continue
            ok, _why = wiki_person(wiki)
            if not ok:
                continue
            field = field_of_text(str(wiki.get("desc") or ""))
            entry = {
                "id": None, "name": SPACE.sub(" ", title).strip() or entity.get("name") or "",
                "category": field, "category_kr": dict(FIELDS).get(field, ""),
                "description": str(wiki.get("desc") or ""), "photo_url": "",
                "wikipedia_url": wiki.get("url") or "", "birth_date": "", "occupations": [],
                "aliases": [], "sitelinks": 0, "person": True,
            }
            if entry["name"] in lookup.blocked:
                continue
        desk.add(entry, float(entity.get("score") or 0), extra_names=[entity.get("name") or ""],
                 news=(str(entity.get("name") or ""), wiki))
        apply_history(desk.cards.get(entry["id"] or "ext:" + entry["name"]), entity)

    # 2. People named in today's TOP 10 issues (article title must be their own name).
    for issue in today.get("issues") or []:
        for name in issue.get("entities") or []:
            name = SPACE.sub(" ", str(name or "")).strip()
            if len(name) < 2 or name in by_name:
                continue
            entry = lookup.exact(name)
            if entry is None:
                continue
            desk.add(entry, float(issue.get("score") or 0) * 0.4, extra_names=[name],
                     news=(name, {"title": wiki_title(entry.get("wikipedia_url") or "")}))
            apply_history(desk.cards.get(entry["id"]), by_name.get(name))

    # 3. Headlines in each section that carry an exact published name of that field.
    for section, rows in (today.get("sections") or {}).items():
        fields = SECTION_FIELDS.get(section)
        if not fields:
            continue
        for row in rows or []:
            title = row.get("title") or ""
            for name in lookup.names_in(title):
                entry = lookup.exact(name)
                if entry and entry["category"] in fields:
                    desk.add(entry, 0.0, hint_field=entry["category"])

    # 4. Any other headline that names a published person outright — this is how a
    #    scientist or a doctor reaches the band on a day when the science desk is
    #    quiet. One passing mention is not enough; the person needs to be named
    #    more than once today.
    starts = desk.names()
    for item in corpus:
        for name in lookup.names_in(item["title"]):
            if name in starts:
                continue
            entry = lookup.exact(name)
            if entry:
                desk.add(entry, 0.0, hint_field=entry["category"], min_evidence=2)
                starts.add(name)

    cards = [card for card in desk.finish() if card["headlines"] >= 1]
    # 다른 경로로 카드가 된 사람은 보류 원장에서 뺀다. 실제로 노출되지 않은 연결만 남긴다.
    for key, (news_name, verdict, entry) in desk.holds.items():
        if key not in desk.cards:
            identity_guard.record_hold(news_name, entry, verdict, source="spotlight")
    # Order by how much today's press actually wrote about the person: the two
    # numbers printed on every card, outlets weighted because breadth of coverage
    # is what makes someone "hot" rather than one desk repeating a wire story.
    cards.sort(key=lambda card: (
        -(card["headlines"] + 2 * card["outlets"]),
        card["at"] or "",
    ))
    live = sum(1 for item in corpus if not item["at"] or item["at"] >= since)
    return assemble(cards, today, updated, now, live)


def apply_history(card: dict | None, entity: dict | None) -> None:
    if not card or not entity:
        return
    history = []
    for row in (entity.get("history") or [])[-HISTORY_DAYS:]:
        if isinstance(row, list) and len(row) == 2:
            history.append([str(row[0]), round(float(row[1]), 1)])
    if len(history) >= 3:
        card["history"] = history
    if entity.get("score") and float(entity["score"]) > card["_heat"]:
        card["_heat"] = float(entity["score"])


def assemble(cards: list[dict], today: dict, updated: dt.datetime, now: dt.datetime, headlines: int) -> dict:
    public = []
    for card in cards:
        entry = {key: value for key, value in card.items() if not key.startswith("_")}
        public.append(entry)

    # Lead cards: the hottest people, one per story and one per field while the
    # fields last, so three cards do not tell the same story three times.
    leads, used_field, used_issue = [], set(), set()
    for card in public:
        if len(leads) >= LEADS:
            break
        if card["category"] in used_field or (card.get("issue_url") and card["issue_url"] in used_issue):
            continue
        leads.append(card)
        used_field.add(card["category"])
        if card.get("issue_url"):
            used_issue.add(card["issue_url"])
    for card in public:
        if len(leads) >= LEADS:
            break
        if card not in leads:
            leads.append(card)

    groups = collections.defaultdict(list)
    for card in public:
        groups[card["category"]].append(card)
    fields = []
    for code, kr in FIELDS:
        rows = groups.get(code) or []
        if not rows:
            continue
        fields.append({"code": code, "kr": kr, "people": [strip_card(card) for card in rows[:PER_FIELD]]})

    return {
        "schema": SCHEMA,
        "generated_at": iso(now),
        "news": {
            "label": NEWS_LABEL,
            "updated_at": iso(updated),
            "date": str(today.get("date") or updated.date().isoformat()),
            "headlines": headlines,
            "issues": len(today.get("issues") or []),
            "url": NEWS_HOME,
            "data_url": NEWS_DATA,
        },
        "leads": [strip_card(card) for card in leads],
        "fields": fields,
        "people": len(public),
        "ranking": {"headlines": 1, "outlets": 2},
        "note": (
            "오늘 수집된 기사 제목에서 이름이 실제로 확인된 인물만 담았습니다. "
            "표시된 건수는 그 제목들에서 센 값이고, 오늘 보도가 없는 분야는 비워 둡니다."
        ),
    }


def strip_card(card: dict) -> dict:
    return {
        key: card.get(key)
        for key in ("name", "profile_id", "category", "category_kr", "role", "photo_url", "wikipedia_url",
                    "why", "why_url", "press", "at", "headlines", "outlets", "tags", "issue", "issue_url",
                    "history", "external", "evidence")
    }


# ── wiring into the site build ──────────────────────────────────


def usable(snapshot: dict | None, profiles: dict) -> dict | None:
    """Keep only the snapshot cards whose profile still exists in this build."""
    if not isinstance(snapshot, dict) or snapshot.get("schema") != SCHEMA:
        return None
    snapshot = json.loads(json.dumps(snapshot))

    names = collections.Counter(person["name"] for person in profiles.values())

    def keep(card):
        person_id = card.get("profile_id")
        if not person_id:
            return True
        profile = profiles.get(person_id)
        if not profile or profile["name"] != card.get("name"):
            return False
        # Snapshot aliases were resolved before the current identity checks.
        return names[profile["name"]] == 1

    snapshot["leads"] = [card for card in snapshot.get("leads") or [] if keep(card)][:LEADS]
    fields = []
    for field in snapshot.get("fields") or []:
        people = [card for card in field.get("people") or [] if keep(card)]
        if people:
            fields.append({**field, "people": people})
    snapshot["fields"] = fields
    total = sum(len(field["people"]) for field in fields)
    snapshot["people"] = total
    if not snapshot["leads"] or not total:
        return None
    return snapshot


def refresh(profiles: dict, log=print) -> dict | None:
    """Called by the site build: fetch today's news, build the band, fall back to the snapshot."""
    people = sorted(profiles.values(), key=lambda person: person.get("id") or "")
    try:
        today = http_json(NEWS_DATA)
        spotlight = build_spotlight(today, people)
        if not spotlight.get("leads"):
            raise ValueError("no lead could be derived from today's headlines")
        log(f"spotlight: {spotlight['people']}명 · {len(spotlight['fields'])}분야 · "
            f"news {spotlight['news']['updated_at']} · headlines {spotlight['news']['headlines']}")
        return spotlight
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
        log(f"spotlight: live news unavailable ({error}); using data/spotlight.json if present")
    if SNAPSHOT.exists():
        try:
            snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        snapshot = usable(snapshot, profiles)
        if snapshot:
            snapshot["stale"] = True
            log(f"spotlight: snapshot {snapshot.get('news', {}).get('updated_at')} (stale)")
        return snapshot
    return None


def people_from_dir(root: Path) -> list[dict]:
    """Read published profiles from a built `_site` directory."""
    people = []
    for path in sorted((root / "data" / "profiles").glob("*.json")):
        people.extend(json.loads(path.read_text(encoding="utf-8"))["profiles"].values())
    return people


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SNAPSHOT)
    parser.add_argument("--site", type=Path, default=ROOT / "_site",
                        help="built site to read published profiles from (default: _site)")
    parser.add_argument("--print", dest="show", action="store_true", help="print the result instead of writing")
    args = parser.parse_args()

    people = people_from_dir(args.site)
    if not people:
        print(f"{args.site} has no built profiles: run scripts/build_public_site.py first", file=sys.stderr)
        return 2
    today = http_json(NEWS_DATA)
    spotlight = build_spotlight(today, people)
    if not spotlight["leads"]:
        print("no lead could be derived from today's headlines", file=sys.stderr)
        return 1
    payload = json.dumps(spotlight, ensure_ascii=False, indent=1) + "\n"
    if args.show:
        print(payload)
    else:
        args.output.write_text(payload, encoding="utf-8")
        print(f"wrote {args.output} — {spotlight['people']}명 · {len(spotlight['fields'])}분야 · "
              f"news {spotlight['news']['updated_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
