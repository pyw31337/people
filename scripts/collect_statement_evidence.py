#!/usr/bin/env python3
"""수집된 위키데이터 QID 전 분야에서 공개 진술의 원문과 날짜를 증분 수집한다."""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "evidence" / "statements.json"
API = "https://www.wikidata.org/w/api.php"
UA = "LetsPeopleEvidence/1.0 (https://pyw31337.github.io/people/)"

FIELDS = {"P69": "educations", "P19": "birth_places", "P166": "awards", "P108": "primary_org",
          "P106": "occupations", "P39": "positions", "P54": "teams", "P512": "degrees", "P800": "notable_works"}
PUBLIC_ID = re.compile(r"wd-Q[1-9][0-9]*")
INSTITUTION_SUFFIXES = (".go.kr", ".gov", ".ac.kr", ".edu", ".mil.kr", ".assembly.go.kr")
# 시상·영화 기관의 공식 주소(www. 는 떼고 비교)
INSTITUTION_HOSTS = {"assembly.go.kr", "info.nec.go.kr", "nec.go.kr", "kofic.or.kr", "kmdb.or.kr", "koreafilm.or.kr",
                     "festival-cannes.com", "oscars.org", "europeanfilmacademy.org", "grammy.com", "emmys.com",
                     "goldenglobes.com", "bafta.org", "berlinale.de", "labiennale.org", "nobelprize.org", "biff.kr",
                     "baeksangartsawards.com", "blueawards.co.kr", "fcbayern.com", "interpol.int", "vatican.va"}
RECHECK_DAYS = 30


# ───────────────────────── 대상 고르기 ─────────────────────────
def targets() -> dict[str, dict]:
    found = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for pid, profile in json.loads(path.read_text(encoding="utf-8"))["profiles"].items():
            if PUBLIC_ID.fullmatch(pid):
                found[pid] = profile
    for pid, item in json.loads((DATA / "editorial_people.json").read_text(encoding="utf-8")).items():
        if PUBLIC_ID.fullmatch(pid):
            found[pid] = {**found.get(pid, {}), **item}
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
            if data.get("error") or not isinstance(data.get("entities"), dict):
                raise RuntimeError("위키데이터 응답에 엔티티가 없습니다")
            return data
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504}:
                raise
            delay = error.headers.get("Retry-After", "")
            if delay and (not delay.isdecimal() or int(delay) > 60):
                raise
            time.sleep(max(int(delay or "0"), 3 * (attempt + 1)))
        except OSError:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("위키데이터 API 요청 실패")


def item_id(snak: dict) -> str:
    value = (snak.get("datavalue") or {}).get("value")
    return value.get("id", "") if isinstance(value, dict) else ""


def snak_text(snak: dict) -> str:
    value = (snak.get("datavalue") or {}).get("value")
    return value if isinstance(value, str) else ""


def snak_time(snak: dict) -> str:
    value = (snak.get("datavalue") or {}).get("value")
    if not isinstance(value, dict):
        return ""
    precision = value.get("precision", 0)
    if precision < 9 or value.get("calendarmodel", "").endswith("Q1985786"):
        return ""
    match = re.fullmatch(r"\+([0-9]{4})-([0-9]{2})-([0-9]{2})T.*", value.get("time", ""))
    if not match:
        return ""
    year, month, day = match.groups()
    try:
        date(int(year), int(month) if precision >= 10 else 1, int(day) if precision >= 11 else 1)
    except ValueError:
        return ""
    return "-".join((year, month, day)[:min(precision - 8, 3)])


def qualifier_time(qualifiers, key):
    values = {value for snak in qualifiers.get(key, []) if (value := snak_time(snak))}
    return next(iter(values)) if len(values) == 1 else ""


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
            start = qualifier_time(quals, "P580")
            end = qualifier_time(quals, "P582")
            point = qualifier_time(quals, "P585")
            if start and end and start[:min(len(start), len(end))] > end[:min(len(start), len(end))]:
                start = end = ""
            for ref in claim.get("references") or []:
                snaks = ref.get("snaks") or {}
                for url in (snak_text(s) for s in snaks.get("P854", [])):
                    if not url.startswith("https://") or not urlsplit(url).hostname:
                        continue   # 화면은 https 원문만 연다
                    out.append({
                        "field": field, "value_qid": value_qid, "url": url,
                        "publisher_qid": next((q for s in snaks.get("P248", []) + snaks.get("P123", []) if (q := item_id(s))), ""),
                        "checked_at": next((d for s in snaks.get("P813", []) if len(d := snak_time(s)) == 10), ""),
                        "start_date": start, "end_date": end, "point_date": point,
                        "claim_id": claim.get("id", ""),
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
        label = names.get(e["value_qid"], {})
        value = label.get("ko") or (label.get("en") if e["field"] in {"positions", "teams", "degrees", "notable_works"} else "")
        if not value:
            continue
        pub = names.get(e["publisher_qid"], {}) if e["publisher_qid"] else {}
        publisher = pub.get("ko") or pub.get("en") or (urlsplit(e["url"]).hostname or "").removeprefix("www.")
        key = (e["field"], e["value_qid"], e["start_date"], e["end_date"], e["point_date"], e["url"])
        if key in seen:
            continue
        seen.add(key)
        entry = {"field": e["field"], "value": value, "publisher": publisher, "url": e["url"],
                 "kind": kind_of(e["url"]), "observed_at": today}
        if e["checked_at"]:
            entry["checked_at"] = e["checked_at"]
        entry["value_qid"] = e["value_qid"]
        for key in ("start_date", "end_date", "point_date", "claim_id"):
            if e[key]:
                entry[key] = e[key]
        start, end = e["start_date"], e["end_date"]
        if start or end:
            entry["period"] = f"{start or ''}–{end or ''}"
        if start and end:
            entry["start_year"], entry["end_year"] = int(start[:4]), int(end[:4])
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
            pid = "wd-" + qid
            if pid in part and "missing" not in entity and "redirect" not in entity and "claims" in entity:
                raw_by_pid[pid] = raw_entries(entity)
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
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(store, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(OUT)


def due(all_targets: list[str], checked: dict, limit: int, today: date) -> list[str]:
    cutoff = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    stale = [p for p in all_targets if checked.get(p, "") < cutoff]
    stale.sort(key=lambda p: (checked.get(p, ""), p))  # 한 번도 안 본 사람 → 오래된 순
    return stale[:limit]


def select_profiles(profiles, checked, limit, today):
    groups = defaultdict(deque)
    for pid in due(list(profiles), checked, len(profiles), today):
        profile = profiles[pid]
        groups[profile.get("category") or "public"].append(pid)
    result = []
    while groups and len(result) < limit:
        for key in sorted(groups, key=lambda key: (checked.get(groups[key][0], ""), key)):
            result.append(groups[key].popleft())
            if not groups[key]:
                del groups[key]
            if len(result) == limit:
                break
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=500)
    ap.add_argument("--undercovered", action="store_true", help="Reserve a quarter of the batch for underrepresented fields")
    ap.add_argument("--ids", help="쉼표로 지정한 인물만(wd-Q…)")
    args = ap.parse_args(argv)
    today = datetime.now(timezone(timedelta(hours=9))).date()
    store = load_store()
    profiles = targets()
    if args.ids:
        pids = list(dict.fromkeys(p.strip() for p in args.ids.split(",")))
    else:
        priority = []
        if args.undercovered:
            from build_public_site import classify
            focused = {pid: {**row, "category": category} for pid, row in profiles.items()
                       if (category := classify(row)) in {"public", "sports", "legal"}}
            priority = select_profiles(focused, store["checked"], args.limit // 4, today)
            print(f"사회·공공, 스포츠, 법조·사법 우선 조회 {len(priority):,}명", flush=True)
        chosen = set(priority)
        remaining = {pid: row for pid, row in profiles.items() if pid not in chosen}
        pids = priority + select_profiles(remaining, store["checked"], args.limit - len(priority), today)
    if args.limit < 1 or any(not PUBLIC_ID.fullmatch(pid) or pid not in profiles for pid in pids):
        ap.error("공개 데이터의 QID 또는 양의 수집 건수를 지정해 주세요.")
    checked = rows = 0
    for i in range(0, len(pids), 50):
        found = collect(pids[i:i + 50], today=today.isoformat())
        for pid, evidence in found.items():
            store["evidence"][pid] = evidence
            store["checked"][pid] = today.isoformat()
        save_store(store)
        checked += len(found)
        rows += sum(map(len, found.values()))
        print(f"근거 확인 {checked:,}/{len(pids):,}명 · 원문 {rows:,}건", flush=True)
    print(f"근거 수집 대상 {len(profiles):,}명 · 누적 원문 연결 {len(store['evidence']):,}명")
    return 0


if __name__ == "__main__":
    sys.exit(main())
