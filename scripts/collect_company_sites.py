#!/usr/bin/env python3
"""위키데이터에 로고가 없는 회사의 공식 홈페이지 주소를 OpenDART 기업개황에서 모은다.

화면에서는 이 도메인의 파비콘(홈페이지 아이콘)을 회사 이름 왼쪽에 보여 준다.
이미지는 내려받지 않고 주소만 저장한다(파비콘 서버를 가리킨다).

저장: data/logos/sites.json {"schema":1,"sites":{회사이름:"example.co.kr"}}
      data/logos/sites_state.json {"checked":{회사이름:"YYYY-MM-DD"}}  (없어도 기록 → 90일 뒤 재확인)

  OPENDART_API_KEY=... python3 scripts/collect_company_sites.py --limit 1500
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "logos"
API = "https://opendart.fss.or.kr/api/company.json"
RECHECK_DAYS = 90
HOST = re.compile(r"^(?=.{4,100}$)([a-z0-9-]+\.)+[a-z]{2,}$")


def domain_of(raw: str) -> str:
    """hm_url('www.samsung.com', 'http://x.co.kr/index.do') → 호스트만. 쓸 수 없으면 ''."""
    raw = (raw or "").strip().lower()
    if not raw or raw in ("-", "없음"):
        return ""
    host = urlsplit(raw if "//" in raw else "//" + raw).hostname or ""
    if host.startswith("www."):
        host = host[4:]
    return host if HOST.match(host) else ""


def fetch_site(key: str, corp_code: str) -> str:
    url = API + "?" + urlencode({"crtfc_key": key, "corp_code": corp_code})
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": "LetsPeopleSites/1.0"}), timeout=30) as resp:
                data = json.loads(resp.read())
            if data.get("status") == "020":               # 일일 요청 한도 초과 — 멈추고 다음 실행에서 이어간다
                raise RuntimeError("OpenDART 요청 한도 초과")
            return domain_of(data.get("hm_url", "")) if data.get("status") == "000" else ""
        except (HTTPError, URLError, ValueError):
            time.sleep(2 * (attempt + 1))
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=1500)
    ap.add_argument("--minutes", type=float, default=12, help="시간 예산(분). 넘기 전에 저장하고 멈춘다")
    args = ap.parse_args(argv)
    key = os.environ.get("OPENDART_API_KEY", "").strip()
    if not key:
        print("회사 홈페이지 수집: OPENDART_API_KEY가 없어 건너뜁니다")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    sites_path, state_path = OUT / "sites.json", OUT / "sites_state.json"
    sites = json.loads(sites_path.read_text(encoding="utf-8")) if sites_path.exists() else {"schema": 1, "sites": {}}
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"checked": {}}
    logos_path = OUT / "companies.json"
    has_logo = set(json.loads(logos_path.read_text(encoding="utf-8"))["companies"]) if logos_path.exists() else set()
    holdings = json.loads((DATA / "capital_holdings.json").read_text(encoding="utf-8")).get("companies", {})
    cutoff = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()
    todo = sorted(((code, row["name"]) for code, row in holdings.items() if row.get("name")
                   and row["name"] not in has_logo and state["checked"].get(row["name"], "") < cutoff),
                  key=lambda item: -(holdings[item[0]].get("holders") or 0))[:args.limit]
    done = 0
    deadline = time.monotonic() + args.minutes * 60

    def save() -> None:
        sites_path.write_text(json.dumps(sites, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        state_path.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")

    try:
        for code, name in todo:
            if time.monotonic() > deadline:
                break
            host = fetch_site(key, code)
            state["checked"][name] = date.today().isoformat()
            if host:
                sites["sites"][name] = host
            else:
                sites["sites"].pop(name, None)
            done += 1
            if done % 100 == 0:
                save()                      # 중간에 끊겨도 받은 만큼은 남는다(RULE #79)
            time.sleep(0.15)
    except Exception as exc:                  # RULE #79: 외부 오류는 조용히 멈추고 다음 실행에서 이어간다
        print(f"중단(다음 실행에서 이어감): {exc}", file=sys.stderr)
    save()
    print(f"회사 홈페이지 확인 {done:,}곳 · 도메인 보유 {len(sites['sites']):,}곳 · 남은 확인 {max(len(todo) - done, 0):,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
