#!/usr/bin/env python3
"""정치인·영화인 프로필의 항목별 원문 근거를 위키데이터 진술 출처에서 모은다.

위키데이터는 개별 진술(학력 P69·출생지 P19·수상 P166·소속 P108·직업 P106)에 출처(reference)와
기간(qualifier)을 붙일 수 있다. 그중 원문 주소(P854, https)가 있는 출처만 근거로 삼는다.
'위키백과에서 가져옴(P143)'처럼 원문이 없는 출처는 근거가 아니다.

결과: data/evidence/statements.json
  {"schema": 1, "checked": {"wd-Q…": "YYYY-MM-DD"}, "evidence": {"wd-Q…": [entry, …]}}
  entry = {field, value, publisher, url, kind, observed_at, checked_at?, period?, start_year?, end_year?}
  → build_public_site.py 가 프로필 field_evidence 에 합치고, 화면은 항목 옆 '근거'에서 원문을 연다.

증분(RULE #76): 한 번에 --limit 명(기본 1,500)만, 가장 오래 확인하지 않은 사람부터. 30일 안에
확인한 사람은 건너뛴다. 위키데이터 API 는 50명씩, 요청 사이 1초, maxlag=5.

  python3 scripts/collect_statement_evidence.py --limit 1500
  python3 scripts/collect_statement_evidence.py --ids wd-Q28699707,wd-Q495980   # 특정 인물만
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "evidence" / "statements.json"
API = "https://www.wikidata.org/w/api.php"
UA = "LetsPeopleEvidence/1.0 (https://pyw31337.github.io/people/)"

FIELDS = {"P69": "educations", "P19": "birth_places", "P166": "awards", "P108": "primary_org", "P106": "occupations"}
# 대상: 정치인과 영화인(직업 이름 기준). 화면의 직업 표기와 같은 한국어 라벨이다.
TARGET_OCCUPATIONS = {"정치인", "영화 감독", "영화 배우", "배우", "각본가", "영화 프로듀서", "텔레비전 배우", "연극 배우"}
TARGET_WORDS = ("국회의원", "정치인", "영화 감독", "영화감독", "영화 배우", "영화배우", "배우", "각본가")
# 기관이 직접 낸 기록으로 보는 주소(정부·국회·선관위·대학·학교·공공기관)
INSTITUTION_SUFFIXES = (".go.kr", ".gov", ".ac.kr", ".edu", ".or.kr", ".mil.kr", ".assembly.go.kr")
# 시상·영화 기관의 공식 주소(www. 는 떼고 비교)
INSTITUTION_HOSTS = {"assembly.go.kr", "info.nec.go.kr", "nec.go.kr", "kofic.or.kr", "kmdb.or.kr", "koreafilm.or.kr",
                     "festival-cannes.com", "oscars.org", "europeanfilmacademy.org", "grammy.com", "emmys.com",
                     "goldenglobes.com", "bafta.org", "berlinale.de", "labiennale.org", "nobelprize.org", "biff.kr",
                     "baeksangartsawards.com", "blueawards.co.kr"}
RECHECK_DAYS = 30


# ───────────────────────── 대상 고르기 ─────────────────────────
def is_target(profile: dict) -> bool:
    if set(profile.get("occupations") or []) & TARGET_OCCUPATIONS:
        return True
    text = profile.get("description") or ""
    return any(word in text for word in TARGET_WORDS)


def targets() -> dict[str, dict]:
    found = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for pid, profile in json.loads(path.read_text(encoding="utf-8"))["profiles"].items():
            if pid.startswith("wd-Q") and is_target(profile):
                found[pid] = profile
    db = DATA / "people_master.db"
    if db.exists():
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as con:
            con.row_factory = sqlite3.Row
            for row in con.execute("SELECT id, description, occupations_json FROM people WHERE id LIKE 'wd-Q%'"):
                profile = {"description": row["description"], "occupations": json.loads(row["occupations_json"] or "[]")}
                if is_target(profile):
                    found.setdefault(row["id"], profile)
    for pid, item in json.loads((DATA / "editorial_people.json").read_text(encoding="utf-8")).items():
        if pid.startswith("wd-Q") and is_target(item):
            found.setdefault(pid, item)
    return found


# ───────────────────────── 위키데이터 ─────────────────────────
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


def snak_date(snak: dict) -> str:
    value = (snak.get("datavalue") or {}).get("value")
    if isinstance(value, dict) and isinstance(value.get("time"), str) and value.get("precision", 0) >= 11:
        return value["time"][1:11]
    return ""


def kind_of(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return "institution" if host in INSTITUTION_HOSTS or host.endswith(INSTITUTION_SUFFIXES) else "secondary"


def raw_entries(entity: dict) -> list[dict]:
    """한 사람의 진술 → 출처마다 근거 한 줄(라벨은 아직 QID)."""
    out = []
    for prop, field in FIELDS.items():
        for claim in (entity.get("claims") or {}).get(prop, []):
            if claim.get("rank") == "deprecated":
                continue
            value_qid = item_id(claim.get("mainsnak") or {})
            if not value_qid:
                continue
            quals = claim.get("qualifiers") or {}
            start = next((y for s in quals.get("P580", []) if (y := snak_year(s))), None)
            end = next((y for s in quals.get("P582", []) if (y := snak_year(s))), None)
            for ref in claim.get("references") or []:
                snaks = ref.get("snaks") or {}
                for url in (snak_text(s) for s in snaks.get("P854", [])):
                    if not url.startswith("https://") or not urlsplit(url).hostname:
                        continue   # 화면은 https 원문만 연다
                    out.append({
                        "field": field, "value_qid": value_qid, "url": url,
                        "publisher_qid": next((q for s in snaks.get("P248", []) + snaks.get("P123", []) if (q := item_id(s))), ""),
                        "checked_at": next((d for s in snaks.get("P813", []) if (d := snak_date(s))), ""),
                        "start_year": start, "end_year": end,
                    })
    return out


def labels(qids: set[str], fetch=None, pause=1.0) -> dict[str, str]:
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


def finish(raw: list[dict], names: dict, today: str) -> list[dict]:
    """QID → 한국어 라벨. 값의 한국어 라벨이 없으면 화면 항목과 맞출 수 없어 뺀다."""
    out, seen = [], set()
    for e in raw:
        value = names.get(e["value_qid"], {}).get("ko", "")
        if not value:
            continue
        pub = names.get(e["publisher_qid"], {}) if e["publisher_qid"] else {}
        publisher = pub.get("ko") or pub.get("en") or (urlsplit(e["url"]).hostname or "").removeprefix("www.")
        key = (e["field"], value, e["url"])
        if key in seen:
            continue
        seen.add(key)
        entry = {"field": e["field"], "value": value, "publisher": publisher, "url": e["url"],
                 "kind": kind_of(e["url"]), "observed_at": today}
        if e["checked_at"]:
            entry["checked_at"] = e["checked_at"]
        if e["start_year"] or e["end_year"]:
            entry["period"] = f"{e['start_year'] or ''}–{e['end_year'] or ''}"
        if e["start_year"] and e["end_year"]:
            entry["start_year"], entry["end_year"] = e["start_year"], e["end_year"]
        out.append(entry)
    return out


def collect(pids: list[str], fetch=None, pause=1.0, today: str | None = None) -> dict[str, list[dict]]:
    today = today or date.today().isoformat()
    raw_by_pid: dict[str, list[dict]] = {}
    for i in range(0, len(pids), 50):
        part = pids[i:i + 50]
        data = get({"action": "wbgetentities", "ids": "|".join(p.removeprefix("wd-") for p in part),
                    "props": "claims"}, fetch)
        for qid, entity in (data.get("entities") or {}).items():
            raw_by_pid["wd-" + qid] = raw_entries(entity)
        for pid in part:
            raw_by_pid.setdefault(pid, [])
        if fetch is None:
            time.sleep(pause)
    need = {q for rows in raw_by_pid.values() for e in rows for q in (e["value_qid"], e["publisher_qid"]) if q}
    names = labels(need, fetch, pause)
    return {pid: finish(rows, names, today) for pid, rows in raw_by_pid.items()}


# ───────────────────────── 저장 ─────────────────────────
def load_store() -> dict:
    if OUT.exists():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {"schema": 1, "checked": {}, "evidence": {}}


def save_store(store: dict) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    store["evidence"] = {k: v for k, v in sorted(store["evidence"].items()) if v}
    store["checked"] = dict(sorted(store["checked"].items()))
    OUT.write_text(json.dumps(store, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def due(all_targets: list[str], checked: dict, limit: int, today: date) -> list[str]:
    cutoff = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    stale = [p for p in all_targets if checked.get(p, "") < cutoff]
    stale.sort(key=lambda p: (checked.get(p, ""), p))      # 한 번도 안 본 사람 → 오래된 순
    return stale[:limit]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=1500)
    ap.add_argument("--ids", help="쉼표로 지정한 인물만(wd-Q…)")
    args = ap.parse_args(argv)
    today = date.today()
    store = load_store()
    if args.ids:
        pids = [p.strip() for p in args.ids.split(",") if p.strip()]
        total = len(pids)
    else:
        all_targets = sorted(targets())
        total = len(all_targets)
        pids = due(all_targets, store["checked"], args.limit, today)
    if not pids:
        print(f"근거 수집: 대상 {total:,}명 모두 {RECHECK_DAYS}일 안에 확인했습니다")
        return 0
    started = time.time()
    try:
        found = collect(pids)
    except RuntimeError as exc:
        print(f"근거 수집 중단: {exc}")       # 수집 실패가 하루 수집 전체를 멈추지 않게
        return 0
    for pid, entries in found.items():
        store["evidence"][pid] = entries
        store["checked"][pid] = today.isoformat()
    save_store(store)
    got = sum(1 for p in pids if found.get(p))
    rows = sum(len(found.get(p, [])) for p in pids)
    have = sum(1 for v in store["evidence"].values() if v)
    print(f"근거 수집: {len(pids):,}명 확인({time.time() - started:.0f}초) · 원문 근거가 있는 사람 {got:,}명 · "
          f"근거 {rows:,}줄 / 누적 {have:,}명 (대상 {total:,}명)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
