#!/usr/bin/env python3
"""Collect public film credits and disclosed executive positions with source IDs."""
from __future__ import annotations

import argparse
import json
import signal
import os
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from collect_statement_evidence import DATA
from person_history import valid_date

KOBIS = "https://www.kobis.or.kr/kobisopenapi/webservice/rest/"
DART = "https://opendart.fss.or.kr/api/"
OUT = DATA / "evidence" / "people_catalog.json"
EVIDENCE = "https://www.kobis.or.kr/kobis/business/mast/"
KST = timezone(timedelta(hours=9))
DIGITS = re.compile(r"[0-9]{8}")
USER_AGENT = "LetsPeopleCatalog/1.0 (https://pyw31337.github.io/people/)"


def save(store):
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(store, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
                    encoding="utf-8")
    temp.replace(OUT)


# 시간 예산과 연속 통신 실패 차단.
# 2026-12-25·28·30 실행은 KOBIS 가 느리거나 끊긴 날(요청마다 약 22초씩 대기) 이 단계에서 75분 작업 제한까지
# 돌다가 취소됐고, 취소되면 그동안 받아 둔 내용도 커밋되지 않았다. 예산이 끝나면 받은 만큼 저장하고 정상 종료해
# 뒤 단계(검증·커밋)가 이어지게 하고, 통신 실패가 잇따르면 그 출처는 이번 실행에서 그만 부른다.
BUDGET_SECONDS = float(os.environ.get("CATALOG_TIME_BUDGET_SECONDS") or 35 * 60)
MAX_NETWORK_FAILURES = 6          # 연속 통신 실패(시간 초과·연결 실패·5xx)가 이만큼이면 출처를 멈춘다
STARTED = time.monotonic()
STATE = {"store": None, "network_failures": 0, "stopped": ""}


class BudgetReached(Exception):
    """이번 실행의 시간 예산이 끝났다."""


class SourceUnavailable(Exception):
    """출처가 잇따라 응답하지 않아 이번 실행에서는 더 부르지 않는다."""


def remaining() -> float:
    return BUDGET_SECONDS - (time.monotonic() - STARTED)


def check_budget() -> None:
    if remaining() <= 0:
        raise BudgetReached()


def note_network_failure() -> None:
    STATE["network_failures"] += 1
    if STATE["network_failures"] >= MAX_NETWORK_FAILURES:
        raise SourceUnavailable()


def save_on_signal(signum, frame):
    # 단계 제한(timeout-minutes)으로 멈출 때도 받아 둔 내용을 남긴다.
    if STATE["store"] is not None:
        save(STATE["store"])
    print(f"catalog: signal {signum}; saved progress", flush=True)
    raise SystemExit(128 + signum)


def date_text(value):
    match = re.fullmatch(r"([0-9]{4})([0-9]{2})([0-9]{2})", value or "")
    value = "-".join(match.groups()) if match else value
    return value if valid_date(value) else ""


def text(value):
    return " ".join(value.split())[:250] if isinstance(value, str) else ""


def source(url, publisher):
    return {"url": url, "publisher": publisher, "kind": "institution"}


def request(base, path, credential, params):
    name, secret = credential
    req = Request(base + path + "?" + urlencode({**params, name: secret}),
                  headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    check_budget()
    time.sleep(0.35)
    for attempt in range(2):
        try:
            with urlopen(req, timeout=max(1.0, min(22.0, remaining()))) as response:
                raw = response.read(4_000_001)
            if len(raw) > 4_000_000:
                raise ValueError("Response too large")
            doc = json.loads(raw)
            STATE["network_failures"] = 0
            return doc
        except HTTPError as error:
            retry = error.headers.get("Retry-After", "")
            if attempt or error.code not in {429, 500, 502, 503, 504} or (retry and not retry.isdecimal()):
                if error.code >= 500:
                    note_network_failure()
                raise
            if retry and int(retry) > 20:
                raise
            time.sleep(max(int(retry or "0"), 3))
        except OSError:
            # URLError·TimeoutError·연결 끊김. 예산이 끝나 짧게 끊긴 요청은 예산 종료로 본다.
            check_budget()
            note_network_failure()
            raise


def kobis(path, key, params):
    row = request(KOBIS, path + ".json", ("key", key), params)
    if row.get("faultInfo"):
        raise ValueError("KOBIS returned a fault")
    return row


def film(code, row):
    if row.get("movieCd") != code or not (title := text(row.get("movieNm"))):
        raise ValueError("Film code or title mismatch")
    year = date_text(row.get("prdtYear", "")) or ""
    url = EVIDENCE + "mvie/searchMovieDtl.do?code=" + code
    credited = []
    for rows, default in ((row.get("directors", []), "감독"), (row.get("actors", []), "배우"),
                          (row.get("staffs", []), "제작진")):
        for entry in rows:
            if name := text(entry.get("peopleNm")):
                work_role = text(entry.get("cast")) or text(entry.get("staffRoleNm"))
                role = " · ".join(filter(None, [default if default != "제작진" or not work_role else "", work_role]))
                credited.append({"name": name, "role": role})
    return {"id": "kobis-" + code, "title": title, "title_en": text(row.get("movieNmEn")),
            "type": text(row.get("typeNm")) or "영화", "year": int(year) if len(year) == 4 else None,
            "release_date": date_text(row.get("openDt", "")), "runtime": text(row.get("showTm")),
            "genres": list(dict.fromkeys(text(r["genreNm"]) for r in row.get("genres", []) if r.get("genreNm"))),
            "countries": list(dict.fromkeys(text(r["nationNm"]) for r in row.get("nations", []) if r.get("nationNm"))),
            "production_status": text(row.get("prdtStatNm")), "source": "영화진흥위원회 KOBIS", "source_url": url,
            "credited_names": credited, "credits": []}


def filmography(code, row):
    if row.get("peopleCd") != code or not text(row.get("peopleNm")):
        raise ValueError("Person code or name mismatch")
    credits = {}
    titles = {}
    for entry in row.get("filmos", []):
        movie = entry.get("movieCd") or ""
        role = text(entry.get("moviePartNm"))
        if DIGITS.fullmatch(movie):
            if title := text(entry.get("movieNm")):
                titles[movie] = title
            if role:
                credits.setdefault(movie, set()).add(role)
    return {"name": text(row.get("peopleNm")), "name_en": text(row.get("peopleNmEn")),
            "url": EVIDENCE + "peop/searchPeopleDtl.do?code=" + code,
            "credits": {code: sorted(roles) for code, roles in credits.items()}, "titles": titles}


def discover_people(store, bridge):
    """Advance through Wikidata's numeric KOBIS person IDs, retaining both ID and label."""
    cursor = store.get("people_cursor", "")
    if cursor and not DIGITS.fullmatch(cursor):
        cursor = ""
    query = f"""SELECT ?person ?code ?label WHERE {{
      ?person wdt:P11237 ?code; wdt:P31 wd:Q5; rdfs:label ?label.
      FILTER(LANG(?label) = 'ko' && STR(?code) > "{cursor}")
    }} ORDER BY ?code LIMIT 35"""
    req = Request("https://query.wikidata.org/sparql?" + urlencode({"query": query}),
                  headers={"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json"})
    try:
        check_budget()
        with urlopen(req, timeout=max(1.0, min(18.0, remaining()))) as response:
            rows = json.loads(response.read(500_000))["results"]["bindings"]
    except (OSError, ValueError, KeyError) as error:
        print(f"KOBIS identity discovery: {type(error).__name__}", flush=True)
        return
    candidates = {}
    ambiguous = set()
    assigned = {row["id"] for row in bridge["people"].values()}
    for row in rows:
        code = row["code"]["value"]
        qid = row["person"]["value"].rsplit("/", 1)[-1]
        label = text(row["label"]["value"])
        if not DIGITS.fullmatch(code) or not re.fullmatch(r"Q[1-9][0-9]*", qid) or not label:
            continue
        pid = "wd-" + qid
        if code in candidates and candidates[code]["id"] != pid:
            ambiguous.add(code)
        if code not in bridge["people"] and pid not in assigned:
            candidates[code] = {"id": pid, "name": label}
    identities = store.setdefault("identities", {})
    for code, match in candidates.items():
        if code not in ambiguous and (code not in identities or identities[code]["id"] == match["id"]):
            identities[code] = match
    store["people_cursor"] = rows[-1]["code"]["value"] if len(rows) == 35 else ""


def collect_films(store, bridge, key, day, person_limit, film_limit):
    people = store.setdefault("people", {})
    movies = store.setdefault("films", {})
    policy = store.setdefault("film_cursor", {})
    failed = False
    stale = (day - timedelta(days=30)).isoformat()
    all_identities = {**store.get("identities", {}), **bridge["people"]}
    pending = [code for code in all_identities
               if (people.get(code, {}).get("checked", "") < stale
                   or ("titles" not in people.get(code, {}) and not people.get(code, {}).get("unresolved")))]
    pending.sort(key=lambda code: (code not in bridge["people"], code not in people,
                                   people.get(code, {}).get("checked", ""), code))
    for code in pending[:person_limit]:
        try:
            check_budget()
            doc = kobis("people/searchPeopleInfo", key, {"peopleCd": code})["peopleInfoResult"]["peopleInfo"]
            person = filmography(code, doc)
            if all_identities[code]["name"] != person["name"]:
                if code not in people or people[code].get("unresolved"):
                    people[code] = {"name": person["name"], "credits": {}, "checked": day.isoformat(),
                                    "unresolved": True}
                    save(store)
                print(f"KOBIS person {code}: source name needs review", flush=True)
                continue
            people[code] = {**person, "checked": day.isoformat()}
            save(store)
        except (BudgetReached, SourceUnavailable):
            raise
        except (OSError, ValueError, KeyError) as error:
            print(f"KOBIS person {code}: {type(error).__name__}", flush=True)
            failed = True
            if isinstance(error, HTTPError) and error.code == 429:
                return False
    filmography_queue = [code for row in people.values()
                         for code in sorted(set(row["credits"]) | set(row.get("titles", {})))]
    queue = list(bridge["works"])
    discovered = None
    try:
        check_budget()
        target = (day - timedelta(days=1)).strftime("%Y%m%d")
        box = kobis("boxoffice/searchDailyBoxOfficeList", key, {"targetDt": target})
        queue.extend(row["movieCd"] for row in box["boxOfficeResult"]["dailyBoxOfficeList"])
        # Descend through the catalog by release-year cohort and persist progress
        # only after the current page's film IDs have been resolved.
        page = policy.get("page", 1)
        release_year = policy.get("year", day.year)
        result = kobis("movie/searchMovieList", key, {"curPage": page, "itemPerPage": 25,
                       "openStartDt": release_year, "openEndDt": release_year})["movieListResult"]
        discovered = [row["movieCd"] for row in result["movieList"] if DIGITS.fullmatch(row.get("movieCd") or "")]
        queue.extend(discovered)
    except (BudgetReached, SourceUnavailable):
        raise
    except (OSError, ValueError, KeyError) as error:
        print(f"KOBIS film discovery: {type(error).__name__}", flush=True)
        failed = True
        if isinstance(error, HTTPError) and error.code == 429:
            return False
    queue.extend(filmography_queue)
    stale_movies = (day - timedelta(days=365)).isoformat()
    due = [code for code in dict.fromkeys(queue) if DIGITS.fullmatch(code)
           and movies.get(code, {}).get("checked", "") < (stale if not movies.get(code, {}).get("release_date") else stale_movies)]
    # 한 번도 받지 않은 작품이 먼저다. 미개봉작을 30일마다 다시 받느라 새 작품이 끝없이 밀리던 문제(2026-12-24).
    # 코드 앞 네 자리가 등록 연도이므로 최근 작품부터 받는다. 오늘의 박스오피스·새 목록은 그대로 맨 앞에 둔다.
    first = {code: i for i, code in enumerate(queue[:len(queue) - len(filmography_queue)])}
    due.sort(key=lambda code: (code in movies, code not in first, first.get(code, 0), -int(code[:4])))
    for code in due[:film_limit]:
        try:
            check_budget()
            doc = kobis("movie/searchMovieInfo", key, {"movieCd": code})["movieInfoResult"]["movieInfo"]
            movies[code] = {**film(code, doc), "checked": day.isoformat()}
            if not len(movies) % 10:
                save(store)
        except (BudgetReached, SourceUnavailable):
            raise
        except (OSError, ValueError, KeyError) as error:
            print(f"KOBIS film {code}: {type(error).__name__}", flush=True)
            failed = True
            if isinstance(error, HTTPError) and error.code == 429:
                break
    if discovered is not None and all(code in movies for code in discovered):
        policy.update({"page": page + 1, "year": release_year} if len(discovered) == 25
                      else {"page": 1, "year": release_year - 1 if release_year > 1900 else day.year})
    discover_people(store, bridge)
    save(store)
    print(f"KOBIS normalized films: {len(movies)}; verified filmographies fetched: {sum(not row.get('unresolved') for row in people.values())}", flush=True)
    return not failed


def dart(path, key, params):
    doc = request(DART, path + ".json", ("crtfc_key", key), params)
    if doc.get("status") not in {"000", "013"}:
        code = str(doc.get("status"))
        raise ValueError("DART application code " + (code if re.fullmatch(r"[0-9]{3}", code) else "unknown"))
    return doc


def collect_dart(store, key, day, limit):
    reports = store.setdefault("dart", {})
    def dates(value):
        return value.strftime("%Y%m%d")

    start = day - timedelta(days=45)
    disclosed = dart("list", key, {"bgn_de": dates(start), "end_de": dates(day), "pblntf_ty": "A",
                                   "last_reprt_at": "Y", "page_count": 100}).get("list", [])
    candidates = [("00126380", str(day.year - 1), "11011")]
    report_codes = {"사업보고서": "11011", "반기보고서": "11012", "분기보고서": ""}
    for row in disclosed:
        if row.get("corp_cls") not in {"Y", "K", "Q"} or not DIGITS.fullmatch(row.get("corp_code") or ""):
            continue
        match = re.search(r"(사업보고서|반기보고서|분기보고서)\s*\(([0-9]{4})\.([0-9]{2})\)", row.get("report_nm") or "")
        if match:
            category, year, month = match.groups()
            report_code = report_codes[category] or {"03": "11013", "09": "11014"}.get(month)
            if report_code:
                candidates.append((row["corp_code"], year, report_code))
    stale = (day - timedelta(days=14)).isoformat()
    for code, year, report_code in [row for row in dict.fromkeys(candidates)
                                   if reports.get(":".join(row), {}).get("checked", "") < stale][:limit]:
        key_id = ":".join((code, year, report_code))
        items = []
        check_budget()
        for row in dart("exctvSttus", key, {"corp_code": code, "bsns_year": year, "reprt_code": report_code}).get("list", []):
            receipt = row.get("rcept_no") or ""
            name, company = text(row.get("nm")), text(row.get("corp_name"))
            role = text(row.get("ofcps"))
            day_text = date_text(row.get("stlm_dt"))
            if name and company and role and re.fullmatch(r"[0-9]{14}", receipt):
                items.append({"name": name, "company": company, "role": role, "basis_date": day_text,
                              "receipt": receipt, "source": source("금융감독원 전자공시",
                               "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + receipt)})
        reports[key_id] = {"checked": day.isoformat(), "rows": items}
        save(store)
    print(f"OpenDART normalized executive rows: {sum(len(row['rows']) for row in reports.values())}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film-limit", type=int, default=600)
    parser.add_argument("--person-limit", type=int, default=24)
    parser.add_argument("--dart-limit", type=int, default=20)
    opt = parser.parse_args()
    if min(opt.film_limit, opt.person_limit, opt.dart_limit) < 1:
        parser.error("Limits must be positive")
    bridge = json.loads((DATA / "catalog_identities.json").read_text(encoding="utf-8"))
    store = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    STATE["store"] = store
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, save_on_signal)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, save_on_signal)
    day = datetime.now(KST).date()
    failed = False
    for provider, env in (("KOBIS", "KOBIS_API_KEY"), ("OpenDART", "OPENDART_API_KEY")):
        key = os.environ.get(env, "").strip()
        if not key:
            print(f"{provider}: credentials unavailable", flush=True)
            failed = True
            continue
        STATE["network_failures"] = 0
        try:
            if provider == "KOBIS":
                failed |= not collect_films(store, bridge, key, day, opt.person_limit, opt.film_limit)
            else:
                collect_dart(store, key, day, opt.dart_limit)
        except BudgetReached:
            STATE["stopped"] = "budget"
            print(f"{provider}: 시간 예산 {BUDGET_SECONDS:.0f}초를 다 써서 받은 만큼 저장하고 멈춤 — 다음 실행이 이어받음",
                  flush=True)
            break
        except SourceUnavailable:
            STATE["stopped"] = "source"
            print(f"{provider}: 통신 실패가 {MAX_NETWORK_FAILURES}번 잇따라 이번 실행에서는 그만 부름 — 다음 실행이 이어받음",
                  flush=True)
            failed = True
        except (OSError, ValueError, KeyError) as error:
            print(f"{provider}: {type(error).__name__}", flush=True)
            failed = True
    save(store)
    if STATE["stopped"] == "budget":
        # 예산 종료는 실패가 아니다: 뒤 단계가 저장된 부분 결과를 검증·커밋한다.
        return 0
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
