#!/usr/bin/env python3
"""Index public speech titles and publication dates from the official board."""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import date
from html import unescape
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from collect_statement_evidence import DATA
from person_history import valid_date

ORIGIN = "https://www.president.go.kr"
BOARD = ORIGIN + "/speeches"
OUT = DATA / "evidence" / "official_speeches.json"
PERSON = "wd-Q12612463"
TERM_START = "2025-06-04"
USER_AGENT = "LetsPeopleSpeechIndex/1.0 (https://pyw31337.github.io/people/)"


def fetch(request):
    with urlopen(request, timeout=20) as response:
        content = response.read(4_000_001)
    if len(content) > 4_000_000:
        raise ValueError("Official board response too large")
    return content


def page(number):
    form = urlencode({"pageNo": number, "pagePerCnt": 10, "MENU_CD": "puvIc0NF",
                      "CONTENTS_CD": "vqNUjDNc", "pSiteNo": 2, "pBoardSeq": 12, "SHORT_URL": "speeches"})
    request = Request(ORIGIN + "/ajaxf/frBoard/bbsViewGalleryList.do", data=form.encode(),
                      headers={"User-Agent": USER_AGENT, "X-Requested-With": "XMLHttpRequest", "Referer": BOARD})
    return json.loads(fetch(request))["data"]


def collect(limit):
    board = fetch(Request(BOARD, headers={"User-Agent": USER_AGENT})).decode("utf-8")
    if not all(text in board for text in ('대통령 이재명', 'name="pBoardSeq" value="12"')):
        raise ValueError("Official board identity changed")
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    records = dict(previous.get("records", {}))
    seen = set()
    for number in range(1, limit + 1):
        if number > 1:
            time.sleep(1)
        result = page(number)
        raw = result["list"]
        if not raw and number == 1:
            raise ValueError("Official board unexpectedly empty")
        for row in raw:
            key = row.get("BBS_CD") or ""
            day = (row.get("WRITE_DATE") or "").replace(".", "-")
            title = " ".join(unescape(re.sub(r"<[^>]*>", "", row.get("SUBJECT") or "")).split())
            if title and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key) and len(day) == 10 and valid_date(day):
                if TERM_START <= day <= date.today().isoformat():
                    seen.add(key)
                    records[key] = {"date": day, "title": title[:200], "sources": [
                        {"publisher": "청와대 연설문 원문", "url": BOARD + "/" + key, "kind": "institution"}]}
        if number * int(result["recordCountPerPage"]) >= int(result["totalRecordCount"]):
            records = {key: records[key] for key in seen}
            break
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps({"id": PERSON, "records": records}, ensure_ascii=False,
                               sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(OUT)
    print(f"청와대 공개 연설문 원문 연결 {len(records):,}건")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=4)
    limit = parser.parse_args().pages
    if not 1 <= limit <= 30:
        parser.error("--pages must be between 1 and 30")
    collect(limit)


if __name__ == "__main__":
    main()
