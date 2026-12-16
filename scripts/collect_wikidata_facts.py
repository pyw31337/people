#!/usr/bin/env python3
"""위키데이터 진술에서 경력 흐름에 필요한 사실을 모은다 — 직위·정당·소속과 학력의 기간·가족 ID·공식 사이트·대표작.

지금까지의 수집기는 직업·학력·출생지·수상·가족 이름만 가져왔다. 그래서 대통령 프로필에도 '대통령 2025~',
'경기도지사 2018~2021', '더불어민주당' 같은 직위·정당이 없었다(뉴스보드 인물 페이지와의 차이의 가장 큰 부분).

가져오는 진술(모두 위키데이터 원문, 폐기된 진술 제외)
  P39  직위(기간 P580/P582, 지역구·소속 P768/P642)   → pos
  P102 정당(기간)                                    → party
  P108 고용주(기간)                                  → emp
  P69  학력(기간)                                    → edu
  P22 부 · P25 모 · P26 배우자 · P3373 형제자매 · P40 자녀 → rel (위키데이터 ID 포함 → 프로필로 연결)
  P856 공식 사이트(https만)                          → site
  P463 소속 단체 · P54 소속 팀(기간) · P800 대표작    → mem · team · works
  P166 수상(연도 P585) · P27 국적 · P118 리그 · P413 포지션 · P1532 국가대표팀 → award · nat · league · spos · team

가족 중 자녀·형제자매는 그 사람의 출생연도가 확인되고 19세 이상일 때만 싣는다(미성년 보호).

저장: data/facts/<버킷>.json  {"schema":1,"people":{"wd-Q…": 기록}}   (버킷은 프로필 조각과 같은 규칙)
       data/facts/state.json   {"checked":{"wd-Q…":"YYYY-MM-DD"}}
증분(RULE #76): 한 번에 --limit 명(기본 3,000), 지명도(위키백과 언어판 수) 높은 사람부터, 처음 보는 사람 →
오래 확인하지 않은 사람 순, 30일 안에 확인한 사람은 건너뜀. 위키데이터 API 는 50명씩·요청 사이 1초·maxlag=5.

  python3 scripts/collect_wikidata_facts.py --limit 3000
  python3 scripts/collect_wikidata_facts.py --ids wd-Q12612463
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "facts"
RECHECK_DAYS = 30
ADULT_YEARS = 19
LIMITS = {"pos": 14, "party": 5, "emp": 8, "edu": 8, "rel": 14, "mem": 8, "team": 10, "works": 8, "award": 12, "nat": 3, "league": 3, "spos": 3}
FIELDS_VERSION = 2          # 수집하는 진술 종류를 늘리면 올린다 → 이미 확인한 사람도 다시 모은다
RELATIVES = {"P22": "father", "P25": "mother", "P26": "spouse", "P3373": "sibling", "P40": "child"}
NEEDS_ADULT = {"sibling", "child"}


API = "https://www.wikidata.org/w/api.php"
UA = "LetsPeopleFacts/1.0 (https://pyw31337.github.io/people/)"


# 다른 수집기와 묶이지 않도록 필요한 위키데이터 도우미는 이 파일 안에 둔다.
def get(params: dict, fetch=None) -> dict:
    query = {"format": "json", "maxlag": "5", **params}
    if fetch:
        return fetch(query)
    req = Request(API + "?" + urlencode(query), headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
            if data.get("error", {}).get("code") == "maxlag":
                time.sleep(5 * (attempt + 1))
                continue
            return data
        except OSError:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("위키데이터 API 요청 실패")


def item_id(snak: dict) -> str:
    value = (snak.get("datavalue") or {}).get("value")
    return value.get("id", "") if isinstance(value, dict) else ""


def snak_text(snak: dict) -> str:
    value = (snak.get("datavalue") or {}).get("value")
    return value if isinstance(value, str) else ""


def snak_year(snak: dict) -> int | None:
    value = (snak.get("datavalue") or {}).get("value")
    if isinstance(value, dict) and isinstance(value.get("time"), str) and value.get("precision", 0) >= 9:
        try:
            return int(value["time"][1:5])
        except ValueError:
            return None
    return None


def labels(qids: set[str], fetch=None, pause: float = 1.0) -> dict[str, dict]:
    out, ids = {}, sorted(qids)
    for i in range(0, len(ids), 50):
        data = get({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "labels",
                    "languages": "ko|en", "languagefallback": "1"}, fetch)
        for qid, entity in (data.get("entities") or {}).items():
            lab = entity.get("labels") or {}
            out[qid] = {"ko": (lab.get("ko") or {}).get("value", ""), "en": (lab.get("en") or {}).get("value", "")}
        if fetch is None:
            time.sleep(pause)
    return out


def bucket(person_id: str) -> str:
    return f"{sum(map(ord, person_id)) % 64:02x}"


# ───────────────────────── 대상 고르기 ─────────────────────────
def candidates() -> dict[str, int]:
    """위키데이터 ID 가 있는 모든 프로필 → 위키백과 언어판 수(지명도)."""
    found: dict[str, int] = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for pid, profile in json.loads(path.read_text(encoding="utf-8"))["profiles"].items():
            if pid.startswith("wd-Q"):
                found[pid] = int(profile.get("sitelinks") or 0)
    db = DATA / "people_master.db"
    if db.exists():
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as con:
            for pid, sitelinks in con.execute("SELECT id, sitelinks FROM people WHERE id LIKE 'wd-Q%'"):
                found[pid] = max(found.get(pid, 0), int(sitelinks or 0))
    return found


def due(sitelinks: dict[str, int], checked: dict[str, str], limit: int, today: date) -> list[str]:
    cutoff = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    stale = [pid for pid in sitelinks if checked.get(pid, "") < cutoff]
    stale.sort(key=lambda pid: (bool(checked.get(pid)), checked.get(pid, ""), -sitelinks[pid], pid))
    return stale[:limit]


# ───────────────────────── 진술 읽기 ─────────────────────────
def time_year(snak: dict) -> int | None:
    return snak_year(snak)


def period(quals: dict) -> tuple[int | None, int | None]:
    start = next((y for s in quals.get("P580", []) if (y := time_year(s))), None)
    end = next((y for s in quals.get("P582", []) if (y := time_year(s))), None)
    return start, end


def usable(claim: dict) -> bool:
    return claim.get("rank") != "deprecated" and (claim.get("mainsnak") or {}).get("snaktype") == "value"


def raw_facts(entity: dict) -> dict:
    """한 사람의 진술 → 라벨 풀기 전의 사실(값은 QID)."""
    claims = entity.get("claims") or {}
    out: dict[str, list] = {key: [] for key in ("pos", "party", "emp", "edu", "rel", "mem", "team", "works", "award", "nat", "league", "spos")}
    for claim in filter(usable, claims.get("P39", [])):
        quals = claim.get("qualifiers") or {}
        start, end = period(quals)
        detail = next((q for p in ("P768", "P642") for s in quals.get(p, []) if (q := item_id(s))), "")
        out["pos"].append((item_id(claim["mainsnak"]), start, end, detail))
    for prop, key in (("P102", "party"), ("P108", "emp"), ("P69", "edu"), ("P54", "team"), ("P1532", "team")):
        for claim in filter(usable, claims.get(prop, [])):
            start, end = period(claim.get("qualifiers") or {})
            out[key].append((item_id(claim["mainsnak"]), start, end))
    for prop, kind in RELATIVES.items():
        for claim in filter(usable, claims.get(prop, [])):
            out["rel"].append((kind, item_id(claim["mainsnak"])))
    for prop, key in (("P463", "mem"), ("P800", "works")):
        for claim in filter(usable, claims.get(prop, [])):
            quals = claim.get("qualifiers") or {}
            year = next((y for s in quals.get("P577", []) if (y := time_year(s))), None)
            out[key].append((item_id(claim["mainsnak"]), year))
    for claim in filter(usable, claims.get("P166", [])):
        quals = claim.get("qualifiers") or {}
        # 수상 연도: 수여 시점(P585) → 시작(P580)·종료(P582) → 최초·최종 시점(P1319·P1326) 순으로 찾는다.
        year = next((y for prop in ("P585", "P580", "P582", "P1319", "P1326") for s in quals.get(prop, []) if (y := time_year(s))), None)
        out["award"].append((item_id(claim["mainsnak"]), year))
    for prop, key in (("P27", "nat"), ("P118", "league"), ("P413", "spos")):
        for claim in filter(usable, claims.get(prop, [])):
            out[key].append((item_id(claim["mainsnak"]), None))
    site = next((url for claim in filter(usable, claims.get("P856", []))
                 if (url := snak_text(claim["mainsnak"])).startswith("https://") and urlsplit(url).hostname), "")
    if site:
        out["site"] = site
    return out


def birth_years(qids: set[str], fetch=None, pause: float = 1.0) -> dict[str, int | None]:
    """가족 중 자녀·형제자매의 출생연도(미성년 보호용)."""
    out, ids = {}, sorted(qids)
    for i in range(0, len(ids), 50):
        data = get({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "claims"}, fetch)
        for qid, entity in (data.get("entities") or {}).items():
            claims = (entity.get("claims") or {}).get("P569", [])
            out[qid] = next((y for c in claims if usable(c) and (y := time_year(c["mainsnak"]))), None)
        if fetch is None:
            time.sleep(pause)
    return out


def finish(raw: dict, names: dict, years: dict, this_year: int) -> dict:
    """QID → 한국어 라벨. 라벨 없는 값은 뺀다. 미성년·연령 미확인 자녀·형제자매는 뺀다."""
    def name(qid):
        entry = names.get(qid) or {}
        return entry.get("ko") or entry.get("en") or ""

    def span(start, end):
        return [start, end]

    rec: dict = {}
    pos = []
    for qid, start, end, detail in raw["pos"]:
        if label := name(qid):
            row = [label, start, end]
            if detail and (d := name(detail)):
                row.append(d)
            pos.append(row)
    pos.sort(key=lambda r: (r[1] is None, -(r[1] or 0), r[0]))        # 최근 시작 순, 연도 없는 것은 뒤
    seen = set()
    pos = [r for r in pos if not (tuple(r[:3]) in seen or seen.add(tuple(r[:3])))]
    if pos:
        rec["pos"] = pos[:LIMITS["pos"]]
    for key in ("party", "emp", "edu", "team"):
        rows, seen = [], set()
        for qid, start, end in raw[key]:
            label = name(qid)
            if label and (label, start, end) not in seen:
                seen.add((label, start, end))
                rows.append([label, start, end])
        rows.sort(key=lambda r: (r[1] is None, -(r[1] or 0), r[0]))
        if rows:
            rec[key] = rows[:LIMITS[key]]
    rel, seen = [], set()
    for kind, qid in raw["rel"]:
        if not qid or (kind, qid) in seen:
            continue
        if kind in NEEDS_ADULT:
            born = years.get(qid)
            if not born or this_year - born < ADULT_YEARS:
                continue
        if label := name(qid):
            seen.add((kind, qid))
            rel.append([kind, qid, label])
    if rel:
        rec["rel"] = rel[:LIMITS["rel"]]
    for key in ("mem", "works", "award", "nat", "league", "spos"):
        rows, seen = [], set()
        for qid, year in raw[key]:
            label = name(qid)
            if label and label not in seen:
                seen.add(label)
                if key == "award" and not year:   # 이름에 연도가 들어 있으면("제12회 … 2019") 그 연도를 쓴다
                    found = re.search(r"(?<!\d)((?:19[5-9]|20[0-4])\d)(?!\d)", label)
                    year = int(found.group(1)) if found else None
                rows.append([label, year] if key in ("works", "award") else [label])
        if rows:
            rec[key] = rows[:LIMITS[key]]
    if raw.get("site"):
        rec["site"] = raw["site"]
    return rec


def collect(pids: list[str], fetch=None, pause: float = 1.0, today: date | None = None) -> dict[str, dict]:
    today = today or date.today()
    raws: dict[str, dict] = {}
    for i in range(0, len(pids), 50):
        part = pids[i:i + 50]
        data = get({"action": "wbgetentities", "ids": "|".join(p.removeprefix("wd-") for p in part),
                    "props": "claims"}, fetch)
        for qid, entity in (data.get("entities") or {}).items():
            raws["wd-" + qid] = raw_facts(entity)
        if fetch is None:
            time.sleep(pause)
    refs: set[str] = set()
    adult_check: set[str] = set()
    for raw in raws.values():
        for key in ("pos",):
            refs.update(q for row in raw[key] for q in (row[0], row[3]) if q)
        for key in ("party", "emp", "edu", "team", "mem", "works", "award", "nat", "league", "spos"):
            refs.update(row[0] for row in raw[key] if row[0])
        for kind, qid in raw["rel"]:
            if qid:
                refs.add(qid)
                if kind in NEEDS_ADULT:
                    adult_check.add(qid)
    names = labels(refs, fetch, pause)
    years = birth_years(adult_check, fetch, pause)
    return {pid: finish(raw, names, years, today.year) for pid, raw in raws.items()}


# ───────────────────────── 저장 ─────────────────────────
def load_state() -> dict:
    path = OUT / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1, "checked": {}}


def save(found: dict[str, dict], state: dict) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    touched: dict[str, dict] = {}
    for pid in found:
        touched.setdefault(bucket(pid), {})
    for key in touched:
        path = OUT / f"{key}.json"
        touched[key] = json.loads(path.read_text(encoding="utf-8"))["people"] if path.exists() else {}
    for pid, rec in found.items():
        if rec:
            touched[bucket(pid)][pid] = rec
        else:
            touched[bucket(pid)].pop(pid, None)
    for key, people in touched.items():
        (OUT / f"{key}.json").write_text(json.dumps({"schema": 1, "people": dict(sorted(people.items()))},
                                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    state["checked"] = dict(sorted(state["checked"].items()))
    (OUT / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(touched)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=3000)
    ap.add_argument("--ids", help="쉼표로 지정한 인물만(wd-Q…)")
    args = ap.parse_args(argv)
    today = date.today()
    state = load_state()
    if state.get("fields", 1) < FIELDS_VERSION:      # 수집 항목이 늘었으면 확인 기록을 비워 처음부터 다시 모은다
        state["checked"] = {}
    state["fields"] = FIELDS_VERSION
    sitelinks = candidates()
    pids = [p.strip() for p in args.ids.split(",") if p.strip()] if args.ids else due(sitelinks, state["checked"], args.limit, today)
    if not pids:
        print(f"사실 수집: 대상 {len(sitelinks):,}명 모두 {RECHECK_DAYS}일 안에 확인했습니다")
        return 0
    started = time.time()
    try:
        found = collect(pids, today=today)
    except RuntimeError as exc:
        print(f"사실 수집 중단: {exc}")          # 수집 실패가 하루 수집 전체를 멈추지 않게
        return 0
    for pid in found:
        state["checked"][pid] = today.isoformat()
    files = save(found, state)
    have = sum(1 for rec in found.values() if rec)
    pos = sum(1 for rec in found.values() if rec.get("pos"))
    party = sum(1 for rec in found.values() if rec.get("party"))
    rel = sum(1 for rec in found.values() if rec.get("rel"))
    print(f"사실 수집: {len(pids):,}명 확인({time.time() - started:.0f}초, 파일 {files}개) · 기록 있는 사람 {have:,}명 "
          f"(직위 {pos:,} · 정당 {party:,} · 가족ID {rel:,}) / 대상 {len(sitelinks):,}명 중 누적 확인 {len(state['checked']):,}명")
    return 0


if __name__ == "__main__":
    sys.exit(main())
