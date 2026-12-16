#!/usr/bin/env python3
"""중대 강력사건·신상공개 수집기 — 렛츠피플 '사건 기록' 화면(crime.html).

두 등급으로 나눠 모은다(policy/tiers.json).

  public       공개 등급. 판결이 확정된 역사적 중대 강력사건만 싣는다.
               원장 data/crime/curated.json(사람이 위키백과·보도를 읽고 쓴 짧은 요약 + 확정 판결 출처)을 기준으로,
               위키데이터에서 생몰연도를 붙이고, 위키백과 분류·위키데이터(연쇄살인범, 살인 유죄)에서 아직 원장에 없는
               후보 수를 센다.                                         → data/crime/cases.json (git, 공개)
  disclosures  로그인 전용(비공개 등급). 경찰·검찰이 신상정보를 공개한 피의자·피고인
               (특정중대범죄 피의자 등 신상정보 공개에 관한 법률, 2024.1.25 이전에는 특정강력범죄법 제8조의2 등).
               공식 게시(경찰청 홈페이지 30일 게시)는 기간이 지나면 지워지고 해외 접속도 막혀 있어, 언론 보도 목록
               (구글 뉴스 RSS 검색)을 월 단위로 훑어 '이름(나이)' 형태로 공개된 사람을 찾고, 같은 이름의 후속 보도에서
               재판 단계(기소·1심·2심·확정)와 형량을 읽는다. 위키백과에 오른 사건 중 확정이 확인되지 않은 것과,
               위키데이터에 성범죄 유죄로 기록된 인물도 이 등급에 둔다.
                                                                     → data/crime_disclosures.json (git 제외)
               이 파일은 scripts/sync_private_store.py 가 렛츠피플 비공개 API로만 올린다.

지키는 것
- 성범죄자 알림e(sexoffender.go.kr) 자료는 받지도 읽지도 않는다. 알림e·신상정보 등록 관련 보도도 걸러 낸다.
- 피해자 이름·신상은 담지 않는다. 보도 제목·본문을 저장하지 않고 이름·나이·날짜·혐의 분류·출처 주소만 남긴다.
- 미성년자(공개 당시 19세 미만으로 보도된 사람)는 담지 않는다.
- 판결 단계를 읽지 못하면 '확인 안 됨'으로 둔다. 추측하지 않는다.
- 외부 오류가 나면 그 단계만 건너뛰고 직전 파일을 둔다(RULE #79).

  python3 scripts/collect_crime.py                         # public + 올해·작년 disclosures (일일 기본값)
  python3 scripts/collect_crime.py --only public
  python3 scripts/collect_crime.py --only disclosures --years 2010-2026   # 전체 다시 만들기(월 1회)
  python3 scripts/collect_crime.py --verify                # 원장 숫자·형량을 출처 본문과 대조
"""
from __future__ import annotations

import argparse
import collections
import email.utils
import hashlib
import html as htmlmod
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "crime"
PRIVATE = DATA / "crime_disclosures.json"
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; LetsPeopleCrime/1.0; +https://pyw31337.github.io/people/)"
WIKI_API = "https://ko.wikipedia.org/w/api.php"
WDQS = "https://query.wikidata.org/sparql"
GNEWS = "https://news.google.com/rss/search"
SLEEP = 1.0
NEWS_SLEEP = 2.5  # 구글 뉴스 RSS 요청 간격(초)
FIRST_YEAR = 2010  # 특정강력범죄법 신상공개 조항(제8조의2) 시행 해

# 위키백과에서 중대 강력사건 인물을 찾는 분류(하위 분류 포함 1단계).
KO_CATEGORIES = ("분류:대한민국의 살인자", "분류:대한민국의 연쇄살인자", "분류:대한민국의 모살죄 기결수",
                 "분류:대한민국의 아동 살인자", "분류:대한민국의 연속살인자", "분류:대한민국의 사형수")
# 위키데이터: 대한민국 국적 + 직업 '연쇄살인범'(Q484188) 또는 유죄 판결(P1399)이 강력범죄인 사람.
VIOLENT_CONVICTIONS = {"Q132821": "모살", "Q149086": "살인", "Q81672": "살인미수", "Q327541": "방화", "Q318296": "유괴"}
SEX_CONVICTIONS = {"Q47092": "강간", "Q16178298": "강제추행", "Q5801919": "성범죄", "Q751722": "성희롱"}

# 보도 제목에서 신상공개 사실을 찾는 말. 알림e·신상정보 등록(성범죄자 등록·고지 제도) 보도는 뺀다.
DISCLOSE = re.compile(r"신상\s?공개|신상정보\s?공개|머그샷|얼굴\s?공개|실명\s?공개|이름\s?[·ㆍ,]?\s?얼굴|얼굴\s?[·ㆍ,]?\s?이름|신상 공개")
NEGATIVE = re.compile(r"알림e|알림 e|성범죄자\s?(신상|알림|정보)|신상정보\s?등록|아청법|비공개|안\s?한다|않기로|않는다|면해|불발|기각|반려|"
                      r"검토|여부|요구|촉구|청원|국민청원|논란|해야|할까|되나|폭로|사적\s?제재|유포|디지털\s?교도소|유튜버|"
                      r"신상털|협박|무단|허위|오인|동명이인")
NAME_AGE = (re.compile(r"(?<![가-힣\d])(\d{2})\s?세\s?(?:[가-힣]{1,5}\s)?([가-힣]{2,4})(?![가-힣])"),
            re.compile(r"(?<![가-힣])([가-힣]{2,4})\s?\((\d{2})(?:세)?\)"))
SURNAMES = set("김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진나지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용예경봉사부라") | {
    "남궁", "황보", "제갈", "선우", "독고", "사공", "서문"}
NOT_NAMES = set("""피의자 피고인 남성 여성 남자 여자 대학생 고교생 중학생 여친 남친 동거남 동거녀 전처 전남편 아내 남편 부부 모녀 부자 일가족
아버지 어머니 엄마 아빠 아들 딸 의붓 이웃 동료 직원 사장 회장 교사 경찰 검찰 공무원 군인 의사 간호사 택시 기사 운전자
살인범 살해범 강도 범인 용의자 흉기 난동 묻지마 신상 공개 결정 머그샷 얼굴 이름 실명 사건 혐의 구속 기소 송치 체포 검거
공개된 공개한 이별 교제 연인 스토킹 보복 존속 살해 살인 방화 성폭행 강간 마약 유괴 납치 시신 유기 훼손 토막 정체 누구
이번 첫번째 첫 두번째 처음 최초 결국 끝내 오늘 어제 전국 서울 부산 대구 인천 광주 대전 울산 세종 경기 강원 충북 충남 전북 전남 경북 경남
제주 경찰청 검찰청 지검 지청 법원 대법 재판 선고 징역 무기 사형 확정 항소 상고 단독 속보 종합 영상 포토 사진
한국판 강력범 신상정보 엄여인 여성들 여대생 여교사 여고생 한달간 한국인 한인여성 방화범 김모씨 이모씨 박모씨 문신남 마약왕 부기장
조선 공식 강사 현재 인조 배후 이게 소령 장교 사위 부사관 중위 대위 상사 하사 병장 정체는 그놈 그녀 노인 청년 주부 무직""".split())
# 피해자·재심 무죄·성범죄자 알림e 대상으로 알려진 이름은 신상공개 피의자 목록에 넣지 않는다.
NEVER_LIST = {"정인이", "윤성여", "조두순"}
CHARGES = (("강도살인", r"강도\s?살인|강도\s?살해"), ("보복살인", r"보복\s?살인|보복\s?살해|보복\s?범죄"),
           ("교제살인", r"교제\s?(살인|폭력)|이별\s?통보|연인\s?살해|여친\s?살해|여자\s?친구\s?살해|전\s?여친|전\s?연인"),
           ("존속살해", r"존속|부모\s?살해|어머니\s?살해|아버지\s?살해|친모|친부"),
           ("살인", r"살인|살해|숨지게"), ("살인미수", r"살인\s?미수"), ("흉기 난동", r"흉기\s?난동|묻지마|칼부림|무차별"),
           ("방화", r"방화|불\s?질러|불을\s?질러"), ("성폭력", r"성폭행|강간|성폭력|유사강간"),
           ("성착취", r"성착취|N번방|n번방|박사방|딥페이크|불법\s?촬영"), ("납치·유괴", r"납치|유괴|감금"),
           ("시신 훼손·유기", r"시신\s?(훼손|유기)|토막|암매장"), ("마약", r"마약|필로폰"), ("스토킹", r"스토킹"),
           ("아동학대", r"아동\s?학대|학대\s?치사"), ("사기", r"사기|전세\s?사기"), ("테러", r"테러|폭발물|총기"))
SENTENCE = re.compile(r"사형|무기징역|무기형|징역\s?\d+년(?:\s?\d+개월)?|징역\s?\d+개월")
STAGES = ("수사중", "재판중", "1심", "2심", "확정")


def log(*args):
    print(*args, file=sys.stderr, flush=True)


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def fetch(url: str, *, accept: str = "*/*", tries: int = 3, timeout: int = 60) -> str:
    last = None
    for attempt in range(tries):
        try:
            req = Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Language": "ko-KR,ko;q=0.9"})
            with urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as error:  # noqa: BLE001 — 외부 오류는 재시도 후 상위에서 단계만 건너뛴다
            last = error
            # 429(요청 과다)는 길게 쉬었다가 다시 — 구글 뉴스 RSS는 짧은 간격의 연속 요청을 막는다.
            time.sleep((45 if "429" in str(error) else 3) * (attempt + 1))
    raise RuntimeError(f"fetch failed: {url[:120]} ({last})")


def wiki(**params) -> dict:
    params["format"] = "json"
    return json.loads(fetch(WIKI_API + "?" + urlencode(params)))


def sparql(query: str) -> list[dict]:
    body = fetch(WDQS + "?" + urlencode({"query": query, "format": "json"}), accept="application/sparql-results+json", timeout=120)
    return json.loads(body)["results"]["bindings"]


def wiki_url(title: str) -> str:
    return "https://ko.wikipedia.org/wiki/" + quote(title.replace(" ", "_"))


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


# ── 위키백과·위키데이터 후보 ─────────────────────────────────────────

def category_titles() -> dict[str, str]:
    """분류 문서 제목 → 위키데이터 QID. 하위 분류는 한 단계만 따라간다."""
    titles: set[str] = set()
    queue = list(KO_CATEGORIES)
    seen: set[str] = set()
    while queue:
        cat = queue.pop(0)
        if cat in seen:
            continue
        seen.add(cat)
        try:
            members = wiki(action="query", list="categorymembers", cmlimit=500, cmtitle=cat)["query"]["categorymembers"]
        except Exception as error:  # noqa: BLE001
            log("category skipped", cat, error)
            continue
        for m in members:
            t = m["title"]
            if t.startswith("분류:") and len(seen) < 20 and any(k in t for k in ("살인", "살해", "사형")):
                queue.append(t)
            elif not t.startswith(("분류:", "파일:", "틀:")):
                titles.add(t)
        time.sleep(SLEEP)
    out: dict[str, str] = {}
    ordered = sorted(titles)
    for i in range(0, len(ordered), 40):
        try:
            pages = wiki(action="query", prop="pageprops", ppprop="wikibase_item", titles="|".join(ordered[i:i + 40]),
                         redirects=1)["query"]["pages"]
        except Exception as error:  # noqa: BLE001
            log("pageprops skipped", error)
            continue
        for p in pages.values():
            if p.get("pageprops", {}).get("wikibase_item"):
                out[p["title"]] = p["pageprops"]["wikibase_item"]
        time.sleep(SLEEP)
    return out


def wikidata_people(qids: list[str]) -> dict[str, dict]:
    """QID → {name, birth, death, kowiki, convictions[]}"""
    out: dict[str, dict] = {}
    for i in range(0, len(qids), 80):
        values = " ".join("wd:" + q for q in qids[i:i + 80])
        query = f"""SELECT ?p ?pLabel ?birth ?death ?kowiki ?conv ?convLabel WHERE {{
          VALUES ?p {{ {values} }}
          OPTIONAL {{ ?p wdt:P569 ?birth }} OPTIONAL {{ ?p wdt:P570 ?death }} OPTIONAL {{ ?p wdt:P1399 ?conv }}
          OPTIONAL {{ ?kowiki schema:about ?p ; schema:isPartOf <https://ko.wikipedia.org/> . }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "ko,en". }} }}"""
        try:
            rows = sparql(query)
        except Exception as error:  # noqa: BLE001
            log("wikidata skipped", error)
            continue
        for b in rows:
            q = b["p"]["value"].rsplit("/", 1)[-1]
            o = out.setdefault(q, {"name": b.get("pLabel", {}).get("value", ""), "birth": "", "death": "", "kowiki": "", "convictions": []})
            o["birth"] = o["birth"] or b.get("birth", {}).get("value", "")[:4]
            o["death"] = o["death"] or b.get("death", {}).get("value", "")[:4]
            o["kowiki"] = o["kowiki"] or b.get("kowiki", {}).get("value", "")
            if b.get("conv"):
                c = b["conv"]["value"].rsplit("/", 1)[-1]
                if c not in [x["qid"] for x in o["convictions"]]:
                    o["convictions"].append({"qid": c, "label": b.get("convLabel", {}).get("value", "")})
        time.sleep(SLEEP)
    return out


def wikidata_candidates() -> dict[str, dict]:
    """대한민국 국적 연쇄살인범 + 유죄 판결(P1399)이 있는 사람."""
    query = """SELECT DISTINCT ?p ?pLabel ?conv ?convLabel ?occ ?kowiki WHERE {
      { ?p wdt:P106 wd:Q484188 . BIND(wd:Q484188 AS ?occ) } UNION { ?p wdt:P1399 ?conv . }
      ?p wdt:P27 wd:Q884 .
      OPTIONAL { ?kowiki schema:about ?p ; schema:isPartOf <https://ko.wikipedia.org/> . }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "ko,en". } }"""
    out: dict[str, dict] = {}
    for b in sparql(query):
        q = b["p"]["value"].rsplit("/", 1)[-1]
        o = out.setdefault(q, {"name": b.get("pLabel", {}).get("value", ""), "kowiki": b.get("kowiki", {}).get("value", ""),
                               "serial": False, "convictions": []})
        if b.get("occ"):
            o["serial"] = True
        if b.get("conv"):
            c = b["conv"]["value"].rsplit("/", 1)[-1]
            if c not in [x["qid"] for x in o["convictions"]]:
                o["convictions"].append({"qid": c, "label": b.get("convLabel", {}).get("value", "")})
    return out


def run_public() -> dict:
    curated = load(OUT / "curated.json", {"cases": [], "exclude": []})
    cases = curated.get("cases", [])
    known = {p["qid"] for c in cases for p in c.get("people", []) if p.get("qid")} | {c.get("qid") for c in cases if c.get("qid")}
    excluded = {e["qid"] for e in curated.get("exclude", [])}
    people = wikidata_people(sorted({p["qid"] for c in cases for p in c.get("people", []) if p.get("qid")}))
    out_cases = []
    for c in cases:
        row = {k: c[k] for k in ("id", "name", "qid", "kind", "period", "summary", "verdict", "sources") if k in c}
        row["people"] = []
        for p in c.get("people", []):
            info = people.get(p.get("qid") or "", {})
            row["people"].append({**p, "birth": info.get("birth", ""), "death": info.get("death", "")})
        out_cases.append(row)

    # 원장에 아직 없는 후보: 공개 파일에는 수만 남기고, 이름은 로그인 전용 파일로 보낸다.
    pending: dict[str, dict] = {}
    try:
        for title, q in category_titles().items():
            if q not in known and q not in excluded:
                pending.setdefault(q, {"qid": q, "name": re.sub(r"\s*\(.*\)$", "", title), "wiki": wiki_url(title), "via": "위키백과 분류"})
    except Exception as error:  # noqa: BLE001
        log("categories skipped", error)
    sensitive: dict[str, dict] = {}
    try:
        for q, o in wikidata_candidates().items():
            if q in known or q in excluded:
                continue
            violent = [c for c in o["convictions"] if c["qid"] in VIOLENT_CONVICTIONS and c["qid"] not in SEX_CONVICTIONS]
            sex = [c for c in o["convictions"] if c["qid"] in SEX_CONVICTIONS]
            if o["serial"] or violent:
                pending.setdefault(q, {"qid": q, "name": o["name"], "wiki": o["kowiki"], "via": "위키데이터 유죄 판결"})
                pending[q]["convictions"] = [c["label"] for c in o["convictions"]]
            elif sex:
                sensitive[q] = {"qid": q, "name": o["name"], "wiki": o["kowiki"], "convictions": [c["label"] for c in o["convictions"]]}
    except Exception as error:  # noqa: BLE001
        log("wikidata candidates skipped", error)

    report = {"schema": 1, "updated": now_kst(), "about": "판결이 확정된 중대 강력사건(공개 등급). 사건 개요는 출처를 읽고 새로 쓴 요약이며 피해자 신상은 싣지 않는다.",
              "cases": out_cases, "pending_count": len(pending), "excluded_count": len(excluded),
              "sources": ["위키백과", "위키데이터", "언론 보도(판결 확정 기사)"]}
    if out_cases:
        save(OUT / "cases.json", report)
    log(f"public: {len(out_cases)} cases · pending {len(pending)} · sensitive {len(sensitive)}")
    return {"pending": sorted(pending.values(), key=lambda r: r["name"]), "sensitive": sorted(sensitive.values(), key=lambda r: r["name"])}


# ── 신상공개(로그인 전용) ─────────────────────────────────────────

def gnews(query: str) -> list[dict]:
    body = fetch(GNEWS + "?" + urlencode({"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"}), accept="application/rss+xml")
    items = []
    for it in re.findall(r"<item>(.*?)</item>", body, re.S):
        def tag(name):
            m = re.search(rf"<{name}[^>]*>(.*?)</{name}>", it, re.S)
            return htmlmod.unescape(m.group(1)).strip() if m else ""
        title, source = tag("title"), tag("source")
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)]
        try:
            day = email.utils.parsedate_to_datetime(tag("pubDate")).astimezone(KST).date().isoformat()
        except (TypeError, ValueError):
            day = ""
        items.append({"title": title, "link": tag("link"), "date": day, "source": source})
    return items


def valid_name(name: str) -> bool:
    if not 2 <= len(name) <= 4 or name in NOT_NAMES or name in NEVER_LIST:
        return False
    if name[-1] in "씨들범생녀왕판" or any(w in name for w in ("여성", "여인", "모씨")):
        return False
    if any(w in name for w in ("살해", "살인", "공개", "검찰", "경찰", "피의", "피고", "혐의", "사건")):
        return False
    return name[0] in SURNAMES or name[:2] in SURNAMES


Q = "[" + chr(39) + chr(34) + "\u2018\u2019\u201c\u201d]?"  # 곧은·굽은 따옴표
NAME_ROLE = re.compile(r"(?:피의자|피고인|살인범|살해범|범인|용의자)\s?" + Q + r"([가-힣]{2,4})" + Q + r"(?![가-힣])")
NAME_BEFORE = re.compile(r"(?<![가-힣])" + Q + r"([가-힣]{2,4})" + Q + r"\s?(?:씨\s?)?(?:의\s)?"
                         r"(?:신상\s?(?:정보\s?)?공개|얼굴\s?(?:[·및]\s?)?(?:신상\s?|실명\s?)?공개|얼굴\s?[·ㆍ]\s?실명|머그샷)")
PARTICLE = re.compile(r"(?<=[가-힣]{2})(?:는|은|이|가|의|를|을|도|씨)$")


def names_in(title: str) -> list[tuple[str, int | None]]:
    """신상공개 보도 제목의 이름(나이). '26세 김레아', '김레아(26)', '피의자 김성수', '김성수 신상공개' 형태.
    나이가 붙지 않은 형태는 나이를 None 으로 둔다."""
    found: list[tuple[str, int | None]] = []
    for m in NAME_AGE[0].finditer(title):
        found.append((m.group(2), int(m.group(1))))
    for m in NAME_AGE[1].finditer(title):
        found.append((m.group(1), int(m.group(2))))
    for pat in (NAME_ROLE, NAME_BEFORE):
        for m in pat.finditer(title):
            name = PARTICLE.sub("", m.group(1)) if len(m.group(1)) == 4 else m.group(1)
            found.append((name, None))
    out: list[tuple[str, int | None]] = []
    for n, a in found:
        if not valid_name(n):
            continue
        prev = next((i for i, (m, _) in enumerate(out) if m == n), None)
        if prev is None:
            out.append((n, a))
        elif out[prev][1] is None and a is not None:
            out[prev] = (n, a)
    return out


def charges_of(titles: list[str]) -> list[str]:
    text = " ".join(titles)
    out = [label for label, pat in CHARGES if re.search(pat, text)]
    if "강도살인" in out or "보복살인" in out or "교제살인" in out or "존속살해" in out:
        out = [c for c in out if c != "살인"]
    return out[:4]


def agency_of(titles: list[str]) -> str:
    text = " ".join(titles)
    pros = len(re.findall(r"검찰|檢|지검|검사", text))
    pol = len(re.findall(r"경찰|警|경찰청|경찰서|수사본부", text))
    if pros and pros >= pol:
        return "검찰"
    if pol:
        return "경찰"
    return "확인 안 됨"


def disclosure_hits(items: list[dict]) -> list[dict]:
    """신상공개 보도 제목 → [{name, age, date, link, source}] (알림e·미성년·부정문 제외)"""
    out = []
    for it in items:
        t = it["title"]
        if not DISCLOSE.search(t) or NEGATIVE.search(t):
            continue
        for name, age in names_in(t):
            out.append({"name": name, "age": age, "date": it["date"], "link": it["link"], "source": it["source"], "title": t})
    return out


def month_windows(year: int, today: date) -> list[tuple[str, str]]:
    out = []
    for m in range(1, 13):
        start = date(year, m, 1)
        if start > today:
            break
        end = date(year + (m == 12), 1 if m == 12 else m + 1, 1)
        out.append((start.isoformat(), end.isoformat()))
    return out


DISCLOSE_QUERIES = ('신상공개 피의자', '신상정보 공개 결정', '머그샷 공개', '피의자 얼굴 공개', '신상공개 살해')
OLD_QUERIES = ('신상공개 피의자', '피의자 얼굴 공개')  # 보도가 적은 2018년 이전은 두 가지만


def collect_year(year: int, today: date) -> dict[str, dict]:
    groups: dict[str, dict] = {}
    for start, end in month_windows(year, today):
        for q in (DISCLOSE_QUERIES if year >= 2018 else OLD_QUERIES):
            try:
                items = gnews(f"{q} after:{start} before:{end}")
            except Exception as error:  # noqa: BLE001
                log("gnews skipped", q, start, error)
                continue
            for h in disclosure_hits(items):
                if not h["date"] or not (start <= h["date"] < end):
                    continue
                g = groups.setdefault(h["name"], {"name": h["name"], "ages": [], "dates": [], "titles": [], "links": {}})
                g["ages"].append(h["age"])
                g["dates"].append(h["date"])
                g["titles"].append(h["title"])
                g["links"].setdefault(h["link"], {"label": (h["source"] or "보도") + " · " + h["date"], "url": h["link"], "date": h["date"]})
            time.sleep(NEWS_SLEEP)
    return groups


def summarize_group(g: dict) -> dict | None:
    """같은 이름 묶음 → 신상공개 기록 하나. 출처 2건(서로 다른 보도) 미만이거나 미성년이면 버린다."""
    if len(g["links"]) < 2:
        return None
    ages = [a for a in g["ages"] if a is not None]
    age = collections.Counter(ages).most_common(1)[0][0] if ages else None
    if age is not None and age < 19:
        return None
    if len(g["name"]) == 2 and age is None:  # 두 글자는 낱말과 헷갈리기 쉬워 나이와 함께 보도된 경우만 받는다
        return None
    first = min(g["dates"])
    sources = sorted(g["links"].values(), key=lambda s: s["date"])[:4]
    key = hashlib.sha1(f"{g['name']}|{age}|{first[:7]}".encode()).hexdigest()[:10]
    return {"id": "d-" + key, "name": g["name"], "age": age, "disclosed": first, "charges": charges_of(g["titles"]),
            "agency": agency_of(g["titles"]), "basis": "특정중대범죄 피의자 등 신상정보 공개에 관한 법률" if first >= "2024-01-25" else "특정강력범죄법 등(2024.1.25 이전)",
            "sources": [{"label": s["label"], "url": s["url"]} for s in sources]}


def read_status(name: str, after: str, titles: list[dict]) -> dict:
    """같은 이름의 후속 보도 제목에서 가장 앞선 재판 단계와 형량. 공개일 이전 보도는 쓰지 않는다."""
    best = {"stage": "확인 안 됨", "sentence": "", "date": "", "source": None}
    rank = {s: i for i, s in enumerate(STAGES)}
    for it in titles:
        t = it["title"]
        if name not in t or not it["date"] or it["date"] < after:
            continue
        sent = SENTENCE.search(t)
        sentence = sent.group(0).replace("무기형", "무기징역") if sent else ""
        asked = "구형" in t and "선고" not in t
        stage = None
        if not asked and ("확정" in t or re.search(r"대법\S*\s?(상고\s?)?기각", t)) and (sentence or "확정" in t):
            stage = "확정"
        elif not asked and re.search(r"항소심|2심|고법|항소\s?기각", t) and sentence:
            stage = "2심"
        elif not asked and re.search(r"1심|선고", t) and sentence:
            stage = "1심"
        elif re.search(r"기소|재판|공판|구형|첫\s?재판", t):
            stage = "재판중"
            sentence = ""
        elif re.search(r"송치|구속", t):
            stage = "수사중"
            sentence = ""
        if stage and (best["stage"] == "확인 안 됨" or rank[stage] > rank[best["stage"]] or
                      (rank[stage] == rank[best["stage"]] and it["date"] > best["date"])):
            best = {"stage": stage, "sentence": sentence if stage in ("1심", "2심", "확정") else "", "date": it["date"],
                    "source": {"label": (it["source"] or "보도") + " · " + it["date"], "url": it["link"]}}
    return best


def run_disclosures(years: list[int], public: dict | None) -> None:
    today = datetime.now(KST).date()
    prev = load(PRIVATE, {})
    out = {"schema": 1, "updated": now_kst(), "tier": "private",
           "about": "경찰·검찰 신상공개 피의자·피고인(로그인 전용). 유죄 판결이 확정될 때까지는 무죄로 추정된다. 재판 단계는 보도 제목에서 읽은 것이며 원문 확인이 필요하다.",
           "years": dict(prev.get("years") or {}), "unverified": prev.get("unverified") or [], "sensitive": prev.get("sensitive") or []}
    # 최근 연도부터 모은다. CRIME_BUDGET_MIN(분)을 넘기면 남은 (오래된) 연도는 다음 실행으로 미룬다 — 작업 시간 제한 안에서 끝내려고.
    budget = float(os.environ.get("CRIME_BUDGET_MIN") or 0) * 60
    started = time.monotonic()
    for year in sorted(years, reverse=True):
        if budget and time.monotonic() - started > budget:
            print(f"budget reached; skipped {year} and earlier", file=sys.stderr)
            break
        groups = collect_year(year, today)
        rows = []
        for g in groups.values():
            rec = summarize_group(g)
            if not rec:
                continue
            charge = rec["charges"][0] if rec["charges"] else ""
            try:
                follow = gnews(f'"{rec["name"]}" {charge} 선고 OR 확정 OR 기소 OR 징역'.strip())
            except Exception as error:  # noqa: BLE001
                log("status skipped", rec["name"], error)
                follow = []
            rec["status"] = read_status(rec["name"], rec["disclosed"], follow)
            rows.append(rec)
            time.sleep(NEWS_SLEEP)
        rows.sort(key=lambda r: r["disclosed"], reverse=True)
        if rows or str(year) not in out["years"]:
            out["years"][str(year)] = rows[:200]
        log(f"disclosures {year}: {len(rows)} people from {len(groups)} name groups")
    if public:
        out["unverified"] = public.get("pending", [])
        out["sensitive"] = public.get("sensitive", [])
    out["years"] = {y: out["years"][y] for y in sorted(out["years"])}
    out["counts"] = {"disclosed": sum(len(v) for v in out["years"].values()), "unverified": len(out["unverified"]),
                     "sensitive": len(out["sensitive"])}
    save(PRIVATE, out)
    log("private file:", PRIVATE.relative_to(ROOT), out["counts"])


# ── 원장 대조 ─────────────────────────────────────────

def verify() -> int:
    """원장(curated.json) 요약·기간·판결일의 숫자와 형량이 위키백과 본문(또는 판결 보도 제목·날짜)에 있는지 확인."""
    curated = load(OUT / "curated.json", {"cases": []})
    problems = 0
    for c in curated["cases"]:
        title = re.sub(r"^https://ko.wikipedia.org/wiki/", "", c["sources"][0]["url"])
        try:
            from urllib.parse import unquote
            pages = wiki(action="query", prop="extracts", explaintext=1, titles=unquote(title).replace("_", " "), redirects=1)["query"]["pages"]
            text = re.sub(r"\s+", " ", next(iter(pages.values())).get("extract", ""))
        except Exception as error:  # noqa: BLE001
            log("verify skipped", c["name"], error)
            continue
        evidence = text + " " + c["verdict"]["source"].get("label", "")
        if "news.google" in c["verdict"]["source"].get("url", ""):
            evidence += " " + " ".join(x["title"] + " " + x["date"] for x in gnews(f'"{c["people"][0]["name"]}" 확정')[:20])
            time.sleep(SLEEP)
        for tok in set(re.findall(r"\d+", c["summary"] + " " + c.get("period", "") + " " + c["verdict"].get("date", ""))):
            if tok.lstrip("0") not in evidence:
                problems += 1
                log("unverified number", c["name"], tok)
        sentence = c["verdict"]["sentence"].replace(" ", "")
        if sentence not in evidence.replace(" ", "") and sentence.replace("징역", "") not in evidence.replace(" ", ""):
            problems += 1
            log("unverified sentence", c["name"], c["verdict"]["sentence"])
        time.sleep(SLEEP)
    log(f"verify: {len(curated['cases'])} cases, {problems} problems")
    return problems


def parse_years(spec: str, today: date) -> list[int]:
    if not spec:
        return sorted({today.year - 1, today.year})
    years: set[int] = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            years |= set(range(int(a), int(b) + 1))
        elif part.strip():
            years.add(int(part))
    return sorted(y for y in years if FIRST_YEAR <= y <= today.year)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="public,disclosures")
    ap.add_argument("--years", default="", help="신상공개 연도(예: 2024,2025 또는 2010-2026). 기본: 작년·올해")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        sys.exit(1 if verify() else 0)
    only = {s.strip() for s in args.only.split(",")}
    public = None
    if "public" in only:
        try:
            public = run_public()
        except Exception as error:  # noqa: BLE001
            log("public skipped", error)
    if "disclosures" in only:
        run_disclosures(parse_years(args.years, datetime.now(KST).date()), public)


if __name__ == "__main__":
    main()
