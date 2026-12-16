#!/usr/bin/env python3
"""판·검사·관료 출신의 로펌·기업 이동(전관예우) 경로를 한국어 위키백과 문서에서 수집한다.

`scripts/legal_careers.py`의 판독 규칙을 쓰고, 프로필 원장(`data/profiles/*.json`)에서
법조·공직 후보를 골라 문서 원문(위키텍스트)을 읽는다. 저장은 `data/careers/<버킷>.json`.

  python3 scripts/collect_legal_careers.py --limit 400
  python3 scripts/collect_legal_careers.py --ids wd-Q16180894
  python3 scripts/collect_legal_careers.py --report

증분: `data/careers/state.json`에 확인일을 적고 45일 안에 확인한 사람은 건너뛴다.
API는 요청 사이 0.25초, 문서 40개씩 묶어 부른다. 실패한 문서는 다음 실행에서 다시 읽는다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import legal_careers as lc
from textclip import is_midcut as midcut  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
API = "https://ko.wikipedia.org/w/api.php"
UA = "LetsPeopleLegalCareer/1.0 (https://pyw31337.github.io/people/)"
RECHECK_DAYS = 45
BATCH = 40
PAUSE = 0.25


def load_profiles() -> dict[str, dict]:
    profiles: dict[str, dict] = {}
    for path in sorted((DATA / "profiles").glob("[0-9a-f][0-9a-f].json")):
        profiles.update(json.loads(path.read_text(encoding="utf-8")).get("profiles", {}))
    return profiles


def companies() -> set[str]:
    path = DATA / "evidence" / "people_catalog.json"
    if not path.exists():
        return set()
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    return {row["company"] for entry in (snapshot.get("dart") or {}).values()
            for row in entry.get("rows", []) if row.get("company")}


LEGAL_WORDS = ("판사", "법관", "검사", "검찰", "법조", "변호사", "법무부", "법원", "공수처",
               "사법연수원", "로스쿨", "법무법인")


def candidates(profiles: dict[str, dict]) -> dict[str, tuple[str, str]]:
    """pid → (이름, 위키백과 문서 제목). 법조·공직 경력이 설명에 있는 한국어 문서만."""
    out = {}
    for pid, person in profiles.items():
        url = person.get("wikipedia_url") or ""
        if not url.startswith("https://ko.wikipedia.org/wiki/"):
            continue
        text = " ".join(str(person.get(key) or "") for key in ("description", "primary_role", "primary_org"))
        text += " " + " ".join(person.get("occupations") or [])
        if person.get("category") != "legal" and not any(word in text for word in LEGAL_WORDS):
            continue
        title = urllib.parse.unquote(url.split("/wiki/", 1)[1]).replace("_", " ")
        if not title or title.startswith(("분류:", "위키백과:", "파일:")):
            continue
        out[pid] = (person.get("name") or pid, title)
    return out


def state_path() -> Path:
    return lc.OUT / "state.json"


def load_state() -> dict:
    path = state_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1, "checked": {}}


def save_state(state: dict) -> None:
    lc.OUT.mkdir(parents=True, exist_ok=True)
    state_path().write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def fetch(titles: list[str]) -> dict[str, str]:
    """위키텍스트. 리다이렉트는 넘겨받은 제목에도 채워 둔다."""
    query = {
        "action": "query", "format": "json", "formatversion": "2", "prop": "revisions",
        "rvprop": "content", "rvslots": "main", "redirects": "1", "titles": "|".join(titles),
    }
    url = API + "?" + urllib.parse.urlencode(query)
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    result = {title: "" for title in titles}
    pages = (payload.get("query") or {}).get("pages") or []
    for page in pages:
        if "revisions" not in page:
            continue
        result[page["title"]] = page["revisions"][0]["slots"]["main"].get("content") or ""
    redirects = (payload.get("query") or {}).get("normalized", []) + (payload.get("query") or {}).get("redirects", [])
    for row in redirects:
        if result.get(row["to"]) and not result.get(row["from"]):
            result[row["from"]] = result[row["to"]]
    return result


def run(limit: int, ids: list[str], every: float = PAUSE) -> dict:
    profiles = load_profiles()
    pool = candidates(profiles)
    if ids:
        pool = {pid: row for pid, row in pool.items() if pid in set(ids)}
    records = lc.load_careers()
    checked = load_state()["checked"]
    fresh_after = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()
    # 예전 수집에서 문장 중간이 잘린 기록은 신선도와 상관없이 먼저 다시 읽는다(자가 치유).
    damaged = {pid for pid, rec in records.items() if pid in pool and any(
        midcut(row.get("label", ""), 160) or midcut(row.get("label", ""), 300) for row in rec.get("timeline", []))}
    todo = []
    for pid, (name, title) in pool.items():
        last = checked.get(pid, "")
        if not ids and last >= fresh_after and pid not in damaged:
            continue
        todo.append(pid)
    todo.sort(key=lambda pid: (pid not in damaged, pid))
    if limit:
        todo = todo[:limit]
    print(f"대상 {len(pool):,}명 · 이번에 읽을 {len(todo):,}명 · 기존 기록 {len(records):,}명", flush=True)
    if not todo:
        return {"pool": len(pool), "fetched": 0, "records": len(records)}

    names = companies()
    fetched = 0
    for index in range(0, len(todo), BATCH):
        chunk = todo[index:index + BATCH]
        titles = [pool[pid][1] for pid in chunk]
        try:
            pages = fetch(titles)
        except Exception as error:      # API 오류는 그날 수집만 멈춘다
            print(f"  ! 요청 실패 {index}: {error}", flush=True)
            time.sleep(2)
            continue
        stamp = date.today().isoformat()
        for pid in chunk:
            name, title = pool[pid]
            wikitext = pages.get(title, "")
            source = "https://ko.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
            if not wikitext or wikitext.lstrip().upper().startswith("#REDIRECT"):
                checked[pid] = stamp
                continue
            record = lc.build_record(pid, name, wikitext, source, names)
            checked[pid] = stamp
            fetched += 1
            if record:
                records[pid] = record
        lc.write_careers(records)
        save_state({"schema": 1, "checked": checked})
        print(f"  {min(index + BATCH, len(todo)):,}/{len(todo):,} · 기록 {len(records):,}", flush=True)
        time.sleep(every)
    return {"pool": len(pool), "fetched": fetched, "records": len(records)}


def report() -> dict:
    records = lc.load_careers()
    firms: dict[str, int] = {}
    paths: dict[str, int] = {}
    cohorts: dict[str, int] = {}
    for record in records.values():
        for row in record.get("firms") or []:
            firms[row["name"]] = firms.get(row["name"], 0) + 1
        for path in record.get("paths") or []:
            paths[path] = paths.get(path, 0) + 1
        cohort = record.get("cohort")
        if cohort:
            key = f"{cohort['kind']} {cohort['n']}기"
            cohorts[key] = cohorts.get(key, 0) + 1
    return {
        "people": len(records),
        "with_firms": sum(1 for record in records.values() if record.get("firms")),
        "with_cohort": sum(1 for record in records.values() if record.get("cohort")),
        "firms": sorted(firms.items(), key=lambda row: -row[1])[:15],
        "paths": sorted(paths.items(), key=lambda row: -row[1]),
        "cohorts": sorted(cohorts.items(), key=lambda row: -row[1])[:10],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--ids", nargs="*", default=[])
    parser.add_argument("--pause", type=float, default=PAUSE)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.report:
        print(json.dumps(report(), ensure_ascii=False, indent=1))
        return
    result = run(args.limit, args.ids, args.pause)
    print("완료", json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
