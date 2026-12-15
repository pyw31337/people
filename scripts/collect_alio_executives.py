#!/usr/bin/env python3
"""알리오(공공기관 경영정보 공개시스템) 공공기관 임원 목록을 내려받아 프로필에 연결한다.

요청 주소는 공공데이터포털 활용신청 상세 화면의 "요청 URL" 이 서비스마다 달라서 환경변수 ALIO_URL 로 받는다.
  예) https://apis.data.go.kr/…/getExecutiveList?serviceKey={key}&pageNo={page}&numOfRows=100&type=json
  (자리표시자 {key}, {page} 가 들어 있어야 한다. 키는 DATA_GO_KR_KEY 를 쓴다.)
응답은 JSON·XML 어느 쪽이든, 임원 한 명이 한 행인 목록이면 필드 이름 후보(성명·직위·기관명)로 읽는다.

정확도: 이름이 같고, 프로필의 소속·직위 글에 그 기관 이름이 들어 있으며, 그런 프로필이 단 하나일 때만 연결한다.
저장: data/alio/<버킷>.json {"pid":[{"o":기관,"p":직위,"t":임기}…]}, data/alio/state.json {"page":다음 쪽,"done":bool}
증분(RULE #76·#79): 한 번에 --pages 쪽(기본 60), 중간에 끊겨도 다음 쪽부터 이어서 한다.

  ALIO_URL='…{key}…{page}…' DATA_GO_KR_KEY=… python3 scripts/collect_alio_executives.py --pages 60
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_store as L  # noqa: E402

OUT = L.DATA / "alio"
NAME_KEYS = ("name", "nm", "empName", "exctvNm", "imwonNm", "성명", "임원명", "이름")
POS_KEYS = ("position", "jobTitle", "jikwi", "ofcps", "직위", "직책", "임원구분")
ORG_KEYS = ("instNm", "orgNm", "apbaNm", "agencyName", "기관명", "공공기관명", "기관")
TERM_KEYS = ("term", "tenure", "임기", "임기시작일", "임기종료일")


def fetch_page(url: str, key: str, page: int) -> str:
    req = Request(url.format(key=key, page=page), headers={"User-Agent": "LetsPeopleALIO/1.0"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8", "replace")
        except HTTPError as exc:
            if exc.code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"알리오 HTTP {exc.code}") from exc
        except OSError:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("알리오 요청 실패")


def rows_of(body: str) -> list[dict]:
    """JSON 또는 XML 본문에서 '딕셔너리 목록' 하나를 찾는다."""
    body = body.strip()
    if body.startswith("<"):
        root = ET.fromstring(body)
        items = [el for el in root.iter() if len(el) and all(len(c) == 0 for c in el)]
        return [{c.tag.rsplit("}", 1)[-1]: (c.text or "").strip() for c in el} for el in items]
    found: list[dict] = []

    def walk(node):
        nonlocal found
        if isinstance(node, list) and node and all(isinstance(x, dict) for x in node):
            if len(node) > len(found):
                found = node
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
    walk(json.loads(body))
    return found


def pick(row: dict, keys: tuple) -> str:
    for k in keys:
        if row.get(k):
            return str(row[k]).strip()
    return ""


def index_profiles() -> dict[str, list[tuple[str, str]]]:
    by_name = defaultdict(list)
    for pid, p in L.profiles():
        text = " ".join([p.get("primary_org") or "", p.get("primary_role") or "", p.get("description") or "",
                         *(str(x.get("org") or x.get("role") or x.get("name") or "") if isinstance(x, dict) else str(x)
                           for key in ("positions", "affiliations") for x in p.get(key) or [])])
        by_name[p["name"]].append((pid, L.norm(text)))
    return by_name


def link(rows: list[dict], by_name: dict) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    for row in rows:
        name, org = pick(row, NAME_KEYS), pick(row, ORG_KEYS)
        org_key = L.norm(org)
        if not name or len(org_key) < 3:
            continue
        hits = [pid for pid, text in by_name.get(name, []) if org_key in text]
        if len(hits) != 1:                              # 없거나 둘 이상이면 확정하지 않는다
            continue
        rec = {"o": org, "p": pick(row, POS_KEYS), "t": pick(row, TERM_KEYS)}
        rec = {k: v for k, v in rec.items() if v}
        if rec not in found.setdefault(hits[0], []):
            found[hits[0]].append(rec)
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", type=int, default=60)
    args = ap.parse_args(argv)
    url, key = os.environ.get("ALIO_URL", "").strip(), unquote(os.environ.get("DATA_GO_KR_KEY", "").strip())
    if not (url and key):
        print("알리오 수집: ALIO_URL 또는 DATA_GO_KR_KEY가 없어 건너뜁니다")
        return 0
    path = OUT / "state.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"page": 1, "done": False}
    if state.get("done"):
        state = {"page": 1, "done": False}               # 한 바퀴를 마쳤으면 처음부터 새로 받는다
    by_name, matched, used = index_profiles(), {}, 0
    for _ in range(args.pages):
        try:
            rows = rows_of(fetch_page(url, key, state["page"]))
        except (RuntimeError, ET.ParseError, ValueError) as exc:
            print(f"알리오 수집 중단({type(exc).__name__}: {exc}): {state['page']}쪽부터 다음에 이어갑니다")
            break
        if not rows:
            state["done"] = True
            break
        for pid, recs in link(rows, by_name).items():
            matched.setdefault(pid, []).extend(recs)
        state["page"] += 1
        used += 1
        time.sleep(0.3)
    OUT.mkdir(parents=True, exist_ok=True)
    touched = {}
    for pid in matched:
        f = OUT / f"{L.bucket(pid)}.json"
        touched.setdefault(L.bucket(pid), json.loads(f.read_text(encoding="utf-8"))["people"] if f.exists() else {})
    for pid, recs in matched.items():
        have = touched[L.bucket(pid)].setdefault(pid, [])
        have.extend(r for r in recs if r not in have)
    for k, people in touched.items():
        (OUT / f"{k}.json").write_text(json.dumps({"schema": 1, "people": dict(sorted(people.items()))},
                                                  ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    path.write_text(json.dumps(state, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"알리오 수집: {used}쪽 확인 · 프로필에 연결된 사람 {len(matched):,}명 · 다음 쪽 {state['page']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
