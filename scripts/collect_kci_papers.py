#!/usr/bin/env python3
"""KCI(한국학술지인용색인) 논문 검색으로 학술·연구 인물의 국내 논문 목록을 모은다.

정확도: 저자 이름 검색은 동명이인이 많다. 프로필의 소속(primary_org)이 논문의 저자 소속에 들어 있는 논문만 인정하고,
그런 논문이 2편 이상일 때만 그 사람의 논문으로 확정한다.
키: KCI_API_KEY (없으면 정상 종료). 저장: data/kci/<버킷>.json {"pid":{"n":확정 논문 수,"p":[[제목,연도,학술지]…]}}

  KCI_API_KEY=… python3 scripts/collect_kci_papers.py --limit 400
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_store as L  # noqa: E402

OUT = L.DATA / "kci"
API = os.environ.get("KCI_URL", "https://open.kci.go.kr/po/openapi/openApiSearch.kci")
CATEGORIES = {"학술·연구"}
RECHECK_DAYS = 120
MAX_PAPERS = 20
MIN_CONFIRMED = 2


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def text_of(node: ET.Element, name: str) -> str:
    for el in node.iter():
        if local(el.tag) == name and (el.text or "").strip():
            return el.text.strip()
    return ""


def parse(xml: str) -> list[dict]:
    """KCI 응답 → [{title, year, journal, authors:[(이름, 소속)…]}]. 태그 이름만 보고 읽어 구조 변화에 느슨하다."""
    root = ET.fromstring(xml)
    out = []
    for rec in (el for el in root.iter() if local(el.tag) == "record"):
        authors = []
        for el in rec.iter():
            if local(el.tag) == "author":
                name = (el.text or "").strip()
                affil = el.attrib.get("affiliation", "") or text_of(el, "affiliation")
                if not affil:                          # "홍길동(서울대학교)" 꼴
                    if "(" in name and name.endswith(")"):
                        name, affil = name[:-1].split("(", 1)
                authors.append((name.strip(), affil.strip()))
        out.append({"title": text_of(rec, "article-title"), "year": text_of(rec, "pub-year"),
                    "journal": text_of(rec, "journal-name"), "authors": authors})
    return out


def fetch_author(name: str, key: str, fetch=None) -> list[dict]:
    params = {"apiCode": "articleSearch", "key": key, "author": name, "displayCount": "100"}
    if fetch:
        return parse(fetch(params))
    req = Request(API + "?" + urlencode(params), headers={"User-Agent": "LetsPeopleKCI/1.0"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as resp:
                return parse(resp.read().decode("utf-8", "replace"))
        except HTTPError as exc:
            if exc.code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"KCI HTTP {exc.code}") from exc
        except (OSError, ET.ParseError):
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("KCI 요청 실패")


def papers_for(name: str, org: str, key: str, fetch=None) -> dict:
    org_key = L.norm(org)
    if len(org_key) < 3:                              # 소속을 모르면 동명이인을 가릴 수 없다
        return {}
    mine = [r for r in fetch_author(name, key, fetch) if r["title"]
            and any(a == name and org_key in L.norm(f) for a, f in r["authors"])]
    if len(mine) < MIN_CONFIRMED:
        return {}
    mine.sort(key=lambda r: r["year"], reverse=True)
    return {"n": len(mine), "p": [[r["title"][:140], int(r["year"]) if r["year"].isdigit() else None, r["journal"][:60]]
                                  for r in mine[:MAX_PAPERS]]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=400)
    args = ap.parse_args(argv)
    key = os.environ.get("KCI_API_KEY", "").strip()
    if not key:
        print("KCI 수집: KCI_API_KEY가 없어 건너뜁니다")
        return 0
    state, today = L.load_state(OUT), date.today()
    cands, info = {}, {}
    for pid, p in L.profiles(CATEGORIES, 1):
        if p.get("primary_org"):
            cands[pid], info[pid] = int(p.get("sitelinks") or 0), (p["name"], p["primary_org"])
    result, done = {}, 0
    for pid in L.due(cands, state["checked"], args.limit, RECHECK_DAYS, today):
        try:
            result[pid] = papers_for(*info[pid], key)
        except (RuntimeError, ET.ParseError) as exc:
            print(f"KCI 수집 중단({exc}): 확인한 {done}명까지 저장합니다")
            break
        state["checked"][pid] = today.isoformat()
        done += 1
        if done % 50 == 0:
            L.save(OUT, result, state)
        time.sleep(0.3)
    L.save(OUT, result, state)
    print(f"KCI 수집: {done:,}명 확인 · 확정 {sum(1 for r in result.values() if r):,}명 · 대상 {len(cands):,}명")
    return 0


if __name__ == "__main__":
    sys.exit(main())
