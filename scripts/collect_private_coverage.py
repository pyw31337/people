#!/usr/bin/env python3
"""비공개 원장 커버리지 1차 수집기 (docs/PRIVATE_COVERAGE.md).

합법적 공개 출처만 쓴다.
- 재산: 공직자 재산공개(관보 공개분)를 정리한 뉴스타파 공직자 재산 정보에서
  역대 대통령·국무총리 등 고위공직자와 최근 국회의원(20~22대)을 조회한다.
  원본은 전자관보 재산공개이며, 각 행에 출처 URL을 남긴다. 동명이인 오인 방지를
  위해 이름+직책 키워드가 모두 맞는 카드가 정확히 1건일 때만 채택한다.
- 국회의원 전원(data/assembly)은 조사 상태(coverage)를 기록한다:
  기록 있음=조사완료, 조회했으나 없음=조사완료(기록 없음), 조회 안 함=미조사.
- 체납·범죄: 공식 공개 명단/확정 판결 행만 data/official_private_rows.json
  (git 밖 볼트)에서 받아들이며, 출처 URL이 없거나 공식 도메인이 아니면 거부한다.
  이 수집기는 체납·범죄 기록을 만들지 않는다.

출력 data/private_coverage.json 은 git에 올리지 않는다(.gitignore). 업로드는
scripts/sync_private_store.py 가 맡는다. 로그에는 건수만 찍는다.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import html as html_lib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "private_coverage.json"
JAESAN = "https://jaesan.newstapa.org"
GWANBO = "https://gwanbo.go.kr/"
SRC_LABEL = "공직자 재산공개 관보 공개분 · 뉴스타파 공직자 재산 정보 정리"
TODAY = datetime.date.today().isoformat()

# 역대 대통령(직책 키워드 대통령)과 역대 국무총리 등 고위공직자 1차 대상.
# 이름만으로 매칭하지 않고 직책 키워드를 함께 요구한다.
HIGH_OFFICIALS = [
    ("이승만", "대통령"), ("윤보선", "대통령"), ("박정희", "대통령"),
    ("최규하", "대통령"), ("전두환", "대통령"), ("노태우", "대통령"),
    ("김영삼", "대통령"), ("김대중", "대통령"), ("노무현", "대통령"),
    ("이명박", "대통령"), ("박근혜", "대통령"), ("문재인", "대통령"),
    ("윤석열", "대통령"), ("이재명", "대통령"),
    ("이범석", "국무총리"), ("장면", "국무총리"), ("정일권", "국무총리"),
    ("김종필", "국무총리"), ("최규하", "국무총리"), ("신현확", "국무총리"),
    ("남덕우", "국무총리"), ("유창순", "국무총리"), ("김상협", "국무총리"),
    ("진의종", "국무총리"), ("노신영", "국무총리"), ("김정렬", "국무총리"),
    ("이현재", "국무총리"), ("강영훈", "국무총리"), ("노재봉", "국무총리"),
    ("정원식", "국무총리"), ("현승종", "국무총리"), ("황인성", "국무총리"),
    ("이회창", "국무총리"), ("이영덕", "국무총리"), ("이홍구", "국무총리"),
    ("이수성", "국무총리"), ("고건", "국무총리"), ("김종필", "국무총리"),
    ("박태준", "국무총리"), ("이한동", "국무총리"), ("장상", "국무총리"),
    ("김석수", "국무총리"), ("이해찬", "국무총리"), ("한덕수", "국무총리"),
    ("정운찬", "국무총리"), ("김황식", "국무총리"), ("정홍원", "국무총리"),
    ("이완구", "국무총리"), ("황교안", "국무총리"), ("이낙연", "국무총리"),
    ("정세균", "국무총리"), ("김부겸", "국무총리"), ("한덕수", "국무총리"),
    ("김민석", "국무총리"),
    ("이용훈", "대법원장"), ("양승태", "대법원장"), ("김명수", "대법원장"),
    ("조희대", "대법원장"), ("박한철", "헌법재판소장"), ("이진성", "헌법재판소장"),
    ("유남석", "헌법재판소장"), ("이종석", "헌법재판소장"), ("김형두", "헌법재판소장"),
]
KNOWN_IDS = {"노무현": "wd-Q14345"}
OFFICIAL_HOSTS = {
    "nts.go.kr", "www.nts.go.kr", "wetax.go.kr", "www.wetax.go.kr",
    "gwanbo.go.kr", "nec.go.kr", "www.nec.go.kr", "scourt.go.kr",
    "www.scourt.go.kr", "ccourt.go.kr", "www.ccourt.go.kr",
    "police.go.kr", "www.police.go.kr", "spo.go.kr", "www.spo.go.kr",
}


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "LetsPeoplePrivateCoverage/1.0 (+https://github.com/pyw31337/people)"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001 - retry then report as 미조사
            last = exc
            time.sleep(1 + attempt)
    raise RuntimeError(str(last))


def strip_tags(fragment: str) -> str:
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", fragment, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html_lib.unescape(text)).strip()


AMOUNT = re.compile(r"-?[\d,]+억(?:\s*[\d,]+만)?\s*원|-?[\d,]+만\s*원")
DATE = re.compile(r"(20\d\d|19\d\d)[-.](\d{2})[-.](\d{2})")


def parse_cards(page: str, name: str, role: str) -> list[dict]:
    """검색 결과에서 이름+직책이 맞는 인물 카드만 뽑는다."""
    cards = []
    hits = list(re.finditer(r'href="(/people/[^"]+)"', page))
    seen = set()
    for i, hit in enumerate(hits):
        path = hit.group(1)
        if path in seen:
            continue
        end = hits[i + 1].start() if i + 1 < len(hits) else hit.start() + 4000
        segment = strip_tags(page[hit.start():min(end, hit.start() + 4000)])
        if name not in segment or role not in segment:
            continue
        seen.add(path)
        amount = AMOUNT.search(segment)
        date = DATE.search(segment)
        cards.append({
            "path": path,
            "amount": amount.group(0) if amount else "",
            "date": "-".join(date.groups()) if date else "",
            "text": segment[:240],
        })
    return cards


def detail_years(page: str) -> list[dict]:
    """상세 페이지의 연도별 신고 총액을 뽑는다(있을 때만)."""
    text = strip_tags(page)
    rows, seen = [], set()
    for m in re.finditer(r"((?:19|20)\d\d)년\s*\(?((?:19|20)\d\d-\d{2}-\d{2})?\)?[^원]{0,40}?(" + AMOUNT.pattern + r")", text):
        key = (m.group(1), m.group(3))
        if key in seen:
            continue
        seen.add(key)
        rows.append({"year": m.group(1), "date": m.group(2) or "", "amount": m.group(3)})
    return rows[:30]


def format_manwon(value) -> str:
    try:
        man = int(value)
    except (TypeError, ValueError):
        return ""
    sign = "-" if man < 0 else ""
    man = abs(man)
    eok, rest = divmod(man, 10000)
    if eok and rest:
        return f"{sign}{eok:,}억 {rest:,}만 원"
    if eok:
        return f"{sign}{eok:,}억 원"
    return f"{sign}{rest:,}만 원"


def asset_items(name: str, role: str, *, detail: bool) -> tuple[list[dict], str]:
    # 공직자 재산공개(관보) 정리본의 공개 검색 API. 이름+직책이 정확히 1건일 때만 채택한다.
    url = JAESAN + "/api/search?q=" + urllib.parse.quote(name)
    try:
        payload = json.loads(fetch(url))
    except Exception:
        return [], "error"
    rows = [r for r in payload.get("results") or [] if isinstance(r, dict)
            and r.get("name") == name and role in str(r.get("position") or "")]
    if not rows:
        return [], "none"
    if len(rows) > 1:
        return [], "ambiguous"
    row = rows[0]
    amount = format_manwon(row.get("price_total_last"))
    if not amount or not row.get("peopleId"):
        return [], "none"
    person_url = JAESAN + "/people/" + str(row.get("uniqueId") or row["peopleId"])
    years = "~" .join(str(row.get(k)) for k in ("open_year_first", "open_year_last") if row.get(k))
    item = {"rel": "본인", "year": str(row.get("open_year_last") or ""),
            "assets": ["신고 총액 " + amount,
                       str(row.get("position") or role) + " · " + str(row.get("belong") or ""),
                       "재산공개 " + years] if years else ["신고 총액 " + amount, role + " 재산공개"],
            "url": person_url, "official_url": GWANBO}
    return [item], "found"


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def assembly_members() -> list[dict]:
    members = {}
    for path in sorted((DATA / "assembly").glob("*.json")):
        payload = load_json(path) or {}
        rows = payload.get("members") or {}
        for row in (rows.values() if isinstance(rows, dict) else rows):
            if isinstance(row, dict) and row.get("id") and row.get("name"):
                members[str(row["id"])] = row
    return list(members.values())


def elite_asset_names() -> set[str]:
    elite = load_json(DATA / "elite_network.json") or {}
    return {str(k).strip() for k in (elite.get("assembly_families") or {})}


def resolve_profile_ids(names: set[str]) -> dict[str, str]:
    """프로필 샤드에서 이름이 정확히 1건인 인물만 ID를 확정한다."""
    found = defaultdict(set)
    for base in (DATA / "profiles", DATA / "politics"):
        if not base.exists():
            continue
        for path in base.rglob("*.json"):
            payload = load_json(path)
            stack = [payload]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    if node.get("name") in names and node.get("id"):
                        found[str(node["name"])].add(str(node["id"]))
                    stack.extend(node.values())
                elif isinstance(node, list):
                    stack.extend(node)
    return {n: next(iter(ids)) for n, ids in found.items() if len(ids) == 1}


def official_rows() -> list[dict]:
    """체납·범죄는 공식 공개 명단/확정 판결 행만, 출처 URL 필수."""
    payload = load_json(DATA / "official_private_rows.json") or {}
    out = []
    for row in payload.get("records") or []:
        if not isinstance(row, dict) or row.get("kind") not in ("tax", "crime"):
            continue
        items = [it for it in row.get("items") or [] if isinstance(it, dict)
                 and urllib.parse.urlparse(str(it.get("url") or "")).hostname in OFFICIAL_HOSTS]
        if items and row.get("key"):
            out.append({"key": str(row["key"]), "kind": row["kind"],
                        "src": str(row.get("src") or "공식 공개 명단"), "items": items})
    return out


def coverage(key: str, status: str, result: str, note: str) -> dict:
    return {"key": key, "kind": "coverage", "src": SRC_LABEL, "items": [{
        "status": status, "result": result, "surveyed_at": TODAY if status == "조사완료" else "",
        "sources": [JAESAN + "/", GWANBO], "note": note,
    }]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembly-limit", type=int,
                        default=int(os.environ.get("PRIVATE_COVERAGE_ASSEMBLY_LIMIT", "1500")))
    parser.add_argument("--skip-assembly-fetch", action="store_true")
    args = parser.parse_args()

    records: list[dict] = []
    counts = Counter()

    # 1) 역대 대통령·고위공직자
    targets = list(dict.fromkeys(HIGH_OFFICIALS))
    ids = resolve_profile_ids({n for n, _ in targets})
    ids.update(KNOWN_IDS)
    done_names = set()
    for name, role in targets:
        items, state = asset_items(name, role, detail=True)
        key = "id:" + ids[name] if name in ids else "name:" + name
        if items:
            records.append({"key": key, "kind": "asset", "src": SRC_LABEL, "items": items})
            counts["high_official_asset_keys"] += 1
            counts["high_official_asset_rows"] += len(items)
        if name in done_names:
            continue
        done_names.add(name)
        if state == "found":
            records.append(coverage(key, "조사완료", "기록 있음", role + " 재산공개 조회"))
            counts["high_official_surveyed_found"] += 1
        elif state == "none":
            records.append(coverage(key, "조사완료", "조사했으나 기록 없음", role + " 재산공개 조회"))
            counts["high_official_surveyed_none"] += 1
        else:
            records.append(coverage(key, "미조사", state, role + " 재산공개 조회 보류(동명이인/오류)"))
            counts["high_official_unsurveyed"] += 1

    # 2) 국회의원 전원 조사 상태 + 최근 대수 재산 조회
    members = assembly_members()
    elite_names = elite_asset_names()
    name_counts = Counter(str(m["name"]) for m in members)
    recent = [m for m in members
              if max([int(a) for a in m.get("ages") or [] if str(a).isdigit()] or [0]) >= 20
              and str(m["name"]) not in elite_names and name_counts[str(m["name"])] == 1]
    recent = recent[:max(0, args.assembly_limit)]
    fetched: dict[str, tuple[list[dict], str]] = {}
    if recent and not args.skip_assembly_fetch:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(asset_items, str(m["name"]), "국회의원", detail=False): str(m["id"])
                       for m in recent}
            for fut in concurrent.futures.as_completed(futures):
                try:
                    fetched[futures[fut]] = fut.result()
                except Exception:
                    fetched[futures[fut]] = ([], "error")
    for m in members:
        mid, name = str(m["id"]), str(m["name"])
        key = "id:" + mid
        items, state = fetched.get(mid, ([], ""))
        if items:
            records.append({"key": key, "kind": "asset", "src": SRC_LABEL, "items": items})
            counts["assembly_asset_keys"] += 1
            counts["assembly_asset_rows"] += len(items)
            records.append(coverage(key, "조사완료", "기록 있음", "국회의원 재산공개 조회"))
            counts["assembly_surveyed_found"] += 1
        elif name in elite_names:
            records.append(coverage(key, "조사완료", "기록 있음", "기존 국회의원 재산공개 원장"))
            counts["assembly_surveyed_found"] += 1
        elif state == "none":
            records.append(coverage(key, "조사완료", "조사했으나 기록 없음", "국회의원 재산공개 조회"))
            counts["assembly_surveyed_none"] += 1
        elif state:
            records.append(coverage(key, "미조사", state, "국회의원 재산공개 조회 보류(동명이인/오류)"))
            counts["assembly_unsurveyed"] += 1
        else:
            records.append(coverage(key, "미조사", "미조사", "1차 수집 범위 밖(역대 의원 등)"))
            counts["assembly_unsurveyed"] += 1
    counts["assembly_total"] = len(members)

    # 3) 체납·범죄 공식 행(있을 때만, 출처 검증 통과분)
    official = official_rows()
    records.extend(official)
    counts["official_tax_crime_keys"] = len(official)

    OUT.write_text(json.dumps({"generated_at": TODAY, "records": records,
                               "counts": dict(counts)}, ensure_ascii=False), encoding="utf-8")
    print("private coverage counts:", json.dumps(dict(counts), ensure_ascii=False, sort_keys=True))
    if counts["assembly_total"] == 0:
        sys.exit("국회의원 프로필을 찾지 못했습니다")


if __name__ == "__main__":
    main()
