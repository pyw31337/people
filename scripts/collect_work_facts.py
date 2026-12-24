#!/usr/bin/env python3
"""작품 정보를 위키데이터·한국어 위키백과에서 모은다 → data/evidence/work_facts.json

이름이나 제목으로 찾지 않는다. 위키데이터 항목에 적힌 KOBIS 영화 코드(P8921)가 우리 작품 코드와
정확히 같고, 그 코드를 쓰는 항목이 하나뿐일 때만 잇는다(동명 작품 혼입 방지).

모으는 것: 개봉일·상영시간·장르·국가·원작·제작진·제작사·배급사·촬영지·수상·후보, 한국어 위키백과 첫 문단(CC BY-SA).
평점·순위는 담지 않는다. 키가 필요 없다. 위키미디어 요청 제한을 지키려고 요청 사이를 띄우고 Retry-After 를 따른다.
한 번에 전체를 새로 받고, 끝까지 성공했을 때만 파일을 바꾼다(실패하면 직전 결과 유지, RULE #79).

  python3 scripts/collect_work_facts.py            # 마지막 수집이 6일 지났을 때만
  python3 scripts/collect_work_facts.py --force
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DATA = Path(__file__).resolve().parents[1] / "data"
OUT = DATA / "evidence" / "work_facts.json"
WIKIDATA = "https://www.wikidata.org/w/api.php"
KOWIKI = "https://ko.wikipedia.org/w/api.php"
UA = "LetsPeopleCatalog/1.0 (https://pyw31337.github.io/people/)"
KST = timezone(timedelta(hours=9))
CODE = re.compile(r"[0-9]{8}")
KOREA = "Q884"
MINUTE = "Q7727"
# 항목 속성 → 저장 이름. 값이 다른 항목(QID)인 것만.
LINKS = {"P136": "genres", "P495": "countries", "P57": "directors", "P58": "writers", "P161": "cast", "P162": "producers",
         "P86": "music", "P344": "camera", "P1040": "editors", "P272": "companies", "P750": "distributors",
         "P144": "based_on", "P915": "locations", "P449": "platforms"}
LIMIT = {"cast": 12}
PAUSE = 1.2


def api(base, params, fetch=None):
    params = {**params, "format": "json", "maxlag": 5}
    if fetch:
        return fetch(base, params)
    for attempt in range(6):
        try:
            req = Request(base + "?" + urlencode(params), headers={"User-Agent": UA, "Accept": "application/json", "Accept-Encoding": "gzip"})
            with urlopen(req, timeout=60) as response:
                raw = response.read()
            doc = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
            if "error" not in doc:
                time.sleep(PAUSE)
                return doc
            wait = 5
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504}:
                raise
            retry = error.headers.get("Retry-After", "")
            wait = min(int(retry), 90) if retry.isdecimal() else 10
        time.sleep(wait * (attempt + 1))
    raise RuntimeError("위키미디어 응답이 계속 제한됨")


def value(snak):
    return (snak.get("datavalue") or {}).get("value") if snak.get("snaktype") == "value" else None


def best(entity, prop):
    """폐기된 값은 빼고, 우선 순위가 매겨진 값이 있으면 그것만."""
    rows = [r for r in entity.get("claims", {}).get(prop, []) if r.get("rank") != "deprecated"]
    return [r for r in rows if r.get("rank") == "preferred"] or rows


def ids(entity, prop):
    return list(dict.fromkeys(v["id"] for r in best(entity, prop) if isinstance(v := value(r["mainsnak"]), dict) and v.get("id")))


def day(raw):
    """위키데이터 시각 → 정밀도만큼만(YYYY · YYYY-MM · YYYY-MM-DD)."""
    match = re.match(r"\+(\d{4})-(\d\d)-(\d\d)", (raw or {}).get("time", ""))
    if not match:
        return ""
    return "-".join(match.groups()[:max(1, min(3, raw.get("precision", 9) - 8))]) if raw.get("precision", 0) >= 9 else ""


def qualifier(row, prop):
    return next((v for s in row.get("qualifiers", {}).get(prop, []) if (v := value(s))), None)


def honours(entity, prop):
    out = []
    for row in entity.get("claims", {}).get(prop, []):
        if row.get("rank") == "deprecated" or not isinstance(v := value(row["mainsnak"]), dict) or not v.get("id"):
            continue
        who = [w["id"] for p in ("P1346", "P2453") for s in row.get("qualifiers", {}).get(p, [])
               if isinstance(w := value(s), dict) and w.get("id")]
        out.append({"award": v["id"], "year": day(qualifier(row, "P585"))[:4], "who": list(dict.fromkeys(who))[:4]})
    return out[:30]


def facts(entity):
    """항목 하나 → 우리가 쓰는 사실만."""
    out = {name: ids(entity, prop)[:LIMIT.get(name, 8)] for prop, name in LINKS.items()}
    dates, korea = [], []
    for row in best(entity, "P577"):
        if text := day(value(row["mainsnak"])):
            dates.append(text)
            if (place := qualifier(row, "P291")) and place.get("id") == KOREA:
                korea.append(text)
    out["first_release"] = min(dates, default="")
    out["korea_release"] = min(korea, default="")
    for row in best(entity, "P2047"):
        amount = value(row["mainsnak"]) or {}
        if str(amount.get("unit", "")).endswith("/" + MINUTE):
            out["runtime"] = round(float(amount["amount"]))
            break
    out["awards"], out["nominations"] = honours(entity, "P166"), honours(entity, "P1411")
    imdb = {v for r in best(entity, "P345") if re.fullmatch(r"tt[0-9]+", str(v := value(r["mainsnak"])))}
    tmdb = {v for r in best(entity, "P4947") if re.fullmatch(r"[0-9]+", str(v := value(r["mainsnak"])))}
    out["imdb"] = next(iter(imdb)) if len(imdb) == 1 else ""
    out["tmdb"] = next(iter(tmdb)) if len(tmdb) == 1 else ""
    out["title_en"] = ((entity.get("labels") or {}).get("en") or {}).get("value", "")
    out["wiki_title"] = ((entity.get("sitelinks") or {}).get("kowiki") or {}).get("title", "")
    return {k: v for k, v in out.items() if v}


def match(entities, codes):
    """KOBIS 코드가 한 항목에만 적혀 있을 때만 잇는다. 한 항목에 코드가 여럿이면 판본이 섞인 것이라 건너뛴다."""
    owners = {}
    for qid, entity in entities.items():
        own = {v for r in best(entity, "P8921") if CODE.fullmatch(str(v := value(r["mainsnak"])))}
        if len(own) == 1:
            owners.setdefault(own.pop(), []).append(qid)
    return {code: found[0] for code, found in owners.items() if code in codes and len(found) == 1}


def lead(text, limit=360):
    """첫 문단만, 문장 단위로 자른다. 어원·원어 괄호 앞뒤의 빈칸도 다듬는다."""
    text = re.sub(r"\s+", " ", (text or "").split("\n")[0]).strip()
    text = re.sub(r"\(\s*[,;]?\s*\)", "", text)
    out = ""
    for sentence in re.split(r"(?<=[다요음함임]\.)\s+", text):
        if out and len(out) + len(sentence) > limit:
            break
        out = (out + " " + sentence).strip()
    return out if len(out) <= limit + 200 else ""


def chunks(rows, size):
    rows = list(rows)
    return (rows[i:i + size] for i in range(0, len(rows), size))


def work_codes():
    snapshot = json.loads((DATA / "evidence" / "people_catalog.json").read_text(encoding="utf-8"))
    codes = set(snapshot.get("films", {}))
    for person in snapshot.get("people", {}).values():
        codes |= set(person.get("titles", {}))
    return {c for c in codes if CODE.fullmatch(c)}


def collect(codes, fetch=None, log=print):
    qids, offset = [], 0
    while True:
        doc = api(WIKIDATA, {"action": "query", "list": "search", "srsearch": "haswbstatement:P8921", "srnamespace": 0,
                             "srprop": "", "srlimit": 500, "sroffset": offset, "srsort": "create_timestamp_asc"}, fetch)
        qids += [row["title"] for row in doc["query"]["search"]]
        if "continue" not in doc:
            break
        offset = doc["continue"]["sroffset"]
    qids = [q for q in dict.fromkeys(qids) if re.fullmatch(r"Q[1-9][0-9]*", q)]
    log(f"KOBIS 코드가 적힌 위키데이터 작품 {len(qids)}편")
    entities = {}
    for part in chunks(qids, 50):
        found = api(WIKIDATA, {"action": "wbgetentities", "ids": "|".join(part), "props": "claims|labels|sitelinks",
                               "languages": "ko|en", "sitefilter": "kowiki"}, fetch)["entities"]
        entities.update({q: e for q, e in found.items() if "missing" not in e})
    works = {code: {"qid": qid, **facts(entities[qid])} for code, qid in match(entities, codes).items()}
    log(f"우리 작품과 코드가 같은 항목 {len(works)}편")

    wanted = set()
    for work in works.values():
        for name in LINKS.values():
            wanted |= set(work.get(name, []))
        for row in work.get("awards", []) + work.get("nominations", []):
            wanted |= {row["award"], *row["who"]}
    labels = {}
    for part in chunks(sorted(wanted), 50):
        found = api(WIKIDATA, {"action": "wbgetentities", "ids": "|".join(part), "props": "labels", "languages": "ko|en"}, fetch)["entities"]
        for qid, row in found.items():
            names = row.get("labels") or {}
            if text := (names.get("ko") or names.get("en") or {}).get("value"):
                labels[qid] = text
    titles = {w["wiki_title"]: code for code, w in works.items() if w.get("wiki_title")}
    for part in chunks(sorted(titles), 20):
        pages = api(KOWIKI, {"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 20,
                             "titles": "|".join(part)}, fetch)["query"]["pages"]
        for page in pages.values():
            if page.get("title") in titles and (text := lead(page.get("extract"))):
                works[titles[page["title"]]]["intro"] = text
    return {"schema": 1, "measured_at": datetime.now(KST).isoformat(timespec="seconds"),
            "source": "위키데이터(CC0) · 한국어 위키백과(CC BY-SA 4.0)", "labels": labels, "works": works}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    fresh = (datetime.now(KST) - timedelta(days=6)).isoformat()
    if not args.force and old.get("measured_at", "") > fresh:
        print(f"작품 정보: {old['measured_at']} 수집본이 아직 새것이라 건너뜀")
        return 0
    try:
        doc = collect(work_codes())
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print(f"작품 정보: {type(error).__name__} — 직전 결과를 유지합니다")
        return 0 if old else 1
    if len(doc["works"]) < len(old.get("works", {})) * 0.8:
        print("작품 정보: 결과가 직전보다 크게 줄어 바꾸지 않습니다")
        return 1
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=0) + "\n", encoding="utf-8")
    temp.replace(OUT)
    works = doc["works"].values()
    print(f"작품 정보 {len(works)}편 · 소개문 {sum('intro' in w for w in works)} · 수상·후보 {sum(bool(w.get('awards') or w.get('nominations')) for w in works)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
