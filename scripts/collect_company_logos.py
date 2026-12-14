#!/usr/bin/env python3
"""지분·공시 페이지에 나오는 회사의 로고(심볼)를 위키데이터에서 모은다.

흐름: 회사 이름 → 한국어 위키백과 문서(동음이의 문서 제외) → 위키데이터 항목 → 로고 이미지(P154)
      → 위키미디어 공용 파일 이름만 저장한다. 이미지 자체는 내려받지 않고 화면에서 공용 서버를 가리킨다.
이름만 같은 다른 문서를 붙이지 않도록 위키데이터에 종목코드(P414 거래소 상장)나
기업 계열 유형(P31)이 있을 때만 채택한다.

저장: data/logos/companies.json {"schema":1,"companies":{회사이름:{"f":파일,"q":Q번호}}}
      data/logos/state.json     {"checked":{회사이름:"YYYY-MM-DD"}}  (로고가 없어도 기록 → 재확인은 60일 뒤)

  python3 scripts/collect_company_logos.py --limit 800
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "logos"
UA = "LetsPeopleLogos/1.0 (https://pyw31337.github.io/people/)"
WIKI = "https://ko.wikipedia.org/w/api.php"
WD = "https://www.wikidata.org/w/api.php"
RECHECK_DAYS = 60
LOGO_VERSION = 2          # 로고 속성·검색 방식을 넓히면 올린다 → 로고 없던 회사를 다시 확인
# 기업·법인 계열 P31 값: 기업, 회사, 상장기업, 주식회사, 재벌/그룹, 은행, 금융회사, 공기업, 계열사
COMPANY_CLASSES = {"Q4830453", "Q783794", "Q891723", "Q6881511", "Q2085381", "Q22687", "Q1785271", "Q43229",
                   "Q15911314", "Q327333", "Q1058914", "Q161726", "Q2659904", "Q1664720", "Q18127", "Q1616075"}


LOGO_PROPS = ("P154", "P8972", "P2910", "P158")


def api(url: str, params: dict) -> dict:
    req = Request(url + "?" + urlencode({"format": "json", "formatversion": "2", "maxlag": "5", **params}),
                  headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
            if data.get("error", {}).get("code") == "maxlag":
                time.sleep(5 * (attempt + 1))
                continue
            return data
        except HTTPError as exc:
            if exc.code == 429:
                time.sleep(10 * (attempt + 1))
                continue
            raise
        except URLError:
            time.sleep(3)
    return {}


def claim_ids(entity: dict, prop: str) -> list[str]:
    out = []
    for claim in (entity.get("claims") or {}).get(prop, []):
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(value, dict) and value.get("id"):
            out.append(value["id"])
        elif isinstance(value, str):
            out.append(value)
    return out


def lookup(names: list[str]) -> dict[str, dict]:
    """names(≤20) → {이름: {"f": 로고 파일, "q": Q번호}}; 로고가 없으면 빈 dict."""
    found: dict[str, str] = {}
    for variant in (lambda n: n, lambda n: f"{n} (기업)"):
        pending = [n for n in names if n not in found]
        if not pending:
            break
        data = api(WIKI, {"action": "query", "prop": "pageprops", "ppprop": "wikibase_item|disambiguation",
                          "titles": "|".join(variant(n) for n in pending), "redirects": "1"})
        query = data.get("query") or {}
        back = {}
        for row in query.get("normalized", []) + query.get("redirects", []):
            back[row["to"]] = row["from"]
        for page in query.get("pages", []):
            props = page.get("pageprops") or {}
            if page.get("missing") or "disambiguation" in props or not props.get("wikibase_item"):
                continue
            title = page["title"]
            source = back.get(title, title)
            source = back.get(source, source)
            for name in pending:
                if source in (variant(name), name):
                    found[name] = props["wikibase_item"]
    # 위키백과 문서가 없거나 동음이의인 회사는 위키데이터 검색에서 이름이 정확히 같은 항목만 후보로 삼는다.
    for name in names:
        if name in found:
            continue
        hits = (api(WD, {"action": "wbsearchentities", "search": name, "language": "ko", "uselang": "ko",
                         "type": "item", "limit": "5"}).get("search") or [])
        exact = [h["id"] for h in hits if h.get("label") == name]
        if exact:
            found[name] = exact[0]
    result: dict[str, dict] = {name: {} for name in names}
    ids = sorted(set(found.values()))
    entities = {}
    for start in range(0, len(ids), 50):
        data = api(WD, {"action": "wbgetentities", "ids": "|".join(ids[start:start + 50]), "props": "claims"})
        entities.update(data.get("entities") or {})
    for name, qid in found.items():
        entity = entities.get(qid) or {}
        logos = []
        for prop in LOGO_PROPS:                 # 로고 → 소형 로고 → 아이콘 → 인장 순
            logos += [value for value in (((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                                          for c in (entity.get("claims") or {}).get(prop, [])) if isinstance(value, str)]
        company_like = bool(claim_ids(entity, "P414") or claim_ids(entity, "P249") or
                            COMPANY_CLASSES & set(claim_ids(entity, "P31")))
        if logos and company_like:
            result[name] = {"f": logos[0], "q": qid}
    return result


def company_names() -> list[str]:
    names = []
    holdings = DATA / "capital_holdings.json"
    if holdings.exists():
        data = json.loads(holdings.read_text(encoding="utf-8"))
        ranked = sorted((data.get("companies") or {}).values(), key=lambda row: -(row.get("holders") or 0))
        names += [row["name"] for row in ranked if row.get("name")]
    cand = DATA / "orgs" / "candidates.json"
    if cand.exists():
        names += [o["name"] for o in json.loads(cand.read_text(encoding="utf-8")).get("orgs", []) if o.get("type") == "company"]
    seen, out = set(), []
    for name in names:
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1500)
    ap.add_argument("--minutes", type=float, default=15, help="시간 예산(분). 넘기 전에 저장하고 멈춘다")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    comp_path, state_path = OUT / "companies.json", OUT / "state.json"
    comps = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.exists() else {"schema": 1, "companies": {}}
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"checked": {}}
    if state.get("version") != LOGO_VERSION:      # 방식이 넓어졌으니 로고 없던 회사만 다시 확인한다
        state["checked"] = {n: d for n, d in state["checked"].items() if n in comps["companies"]}
        state["version"] = LOGO_VERSION
    cutoff = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()
    todo = [n for n in company_names() if state["checked"].get(n, "") < cutoff][:args.limit]
    done = 0
    deadline = time.monotonic() + args.minutes * 60

    def save() -> None:
        comp_path.write_text(json.dumps(comps, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        state_path.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")

    try:
        for start in range(0, len(todo), 20):
            if time.monotonic() > deadline:
                break
            batch = todo[start:start + 20]
            for name, rec in lookup(batch).items():
                state["checked"][name] = date.today().isoformat()
                if rec:
                    comps["companies"][name] = rec
                else:
                    comps["companies"].pop(name, None)
            done += len(batch)
            save()                          # 배치마다 저장: 중간에 끊겨도 받은 만큼은 남는다(RULE #79)
            time.sleep(1)
    except Exception as exc:                    # RULE #79: 외부 오류는 조용히 멈추고 다음 실행에서 이어간다
        print(f"중단(다음 실행에서 이어감): {exc}", file=sys.stderr)
    save()
    print(f"확인 {done:,}곳 · 로고 보유 {len(comps['companies']):,}곳 · 미확인 남음 {max(len(todo) - done, 0):,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
