#!/usr/bin/env python3
"""Use supported search APIs as discovery only; publish independently read official documents."""
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from collect_newsboard_history import PUBLIC_EVENT, SENSITIVE, source_url
from collect_statement_evidence import DATA
from person_history import valid_date

OUT = DATA / "evidence" / "catalog_search.json"
HOSTS = {"www.festival-cannes.com", "www.oscars.org", "www.biff.kr", "www.koreanfilm.or.kr",
         "koreanfilm.or.kr", "a24films.com", "news.samsung.com", "www.interpol.int"}
USER_AGENT = "LetsPeopleDiscovery/1.0 (https://pyw31337.github.io/people/)"


def approved(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme == "https" and parts.hostname in HOSTS and not parts.username
                and not parts.password and parts.port in {None, 443})
    except ValueError:
        return False


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not approved(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Article(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.structured = []
        self.ld = False
        self.buffer = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            self.meta[attrs.get("property") or attrs.get("name")] = attrs.get("content", "")
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.ld = True
            self.buffer = ""

    def handle_data(self, data):
        if self.ld:
            self.buffer += data

    def handle_endtag(self, tag):
        if tag == "script" and self.ld:
            try:
                row = json.loads(self.buffer)
                if isinstance(row, dict):
                    self.structured.extend([row, *row.get("@graph", [])])
                elif isinstance(row, list):
                    self.structured.extend(row)
            except (ValueError, TypeError):
                pass
            self.ld = False

    def proof(self):
        title = self.meta.get("og:title", "")
        stamp = self.meta.get("article:published_time", "")
        for row in self.structured:
            if isinstance(row, dict) and row.get("datePublished") and row.get("headline"):
                title = row["headline"]
                stamp = row["datePublished"]
                break
        if not isinstance(title, str) or not isinstance(stamp, str):
            return "", ""
        day = stamp[:10]
        return (" ".join(title.split())[:200], day) if len(day) == 10 and valid_date(day) else ("", "")


def links(provider, query, naver):
    if provider == "naver":
        url = "https://naverapihub.apigw.ntruss.com/search/v1/news?"
        params = {"query": query, "display": 10, "format": "json"}
        headers = {"X-NCP-APIGW-API-KEY-ID": naver[0], "X-NCP-APIGW-API-KEY": naver[1]}
    else:
        url = "https://api.gdeltproject.org/api/v2/doc/doc?"
        params = {"query": query, "maxrecords": 10, "mode": "ArtList", "timespan": "3months", "format": "json"}
        headers = {}
    req = Request(url + urlencode(params), headers={**headers, "User-Agent": USER_AGENT})
    with urlopen(req, timeout=15) as response:
        data = json.loads(response.read(1_000_000))
    if provider == "naver":
        return [row.get("originallink", "") for row in data.get("items", [])]
    return [row.get("url", "") for row in data.get("articles", [])]


def record(url, names, context):
    if not approved(url):
        return None
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with build_opener(OfficialRedirect).open(req, timeout=12) as response:
        page = Article()
        page.feed(response.read(1_600_000).decode("utf-8", errors="replace"))
        canonical = source_url(response.url)
    title, day = page.proof()
    folded = title.casefold()
    if not (title and day and canonical and any(folded.startswith(name.casefold()) for name in names)
            and any(value.casefold() in folded for value in context) and not SENSITIVE.search(title)):
        return None
    if not (PUBLIC_EVENT.search(title) or re.search(r"\b(?:wins?|award|appointed|elected|joins?|presents?|premieres?|receives?)\b", title, re.I)):
        return None
    return {"date": day, "kind": "report", "title": title, "date_role": "published",
            "sources": [{"publisher": urlsplit(canonical).hostname, "url": canonical, "kind": "institution"}]}


def main():
    naver = (os.environ.get("NAVER_HUB_CLIENT_ID") or os.environ.get("NAVER_CLIENT_ID"),
             os.environ.get("NAVER_HUB_CLIENT_SECRET") or os.environ.get("NAVER_CLIENT_SECRET"))
    providers = ["gdelt"]
    if all(naver):
        providers.append("naver")
    subjects = [
        ("wd-Q495980", ("봉준호", "Bong Joon Ho", "Bong Joon-ho"), ("기생충", "Parasite")),
        ("wd-Q552176", ("스티븐 연", "Steven Yeun"), ("미나리", "Minari")),
        ("wd-Q200534", ("틸다 스윈튼", "Tilda Swinton"), ("옥자", "Okja")),
    ]
    day = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    state = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"records": {}, "checks": {}}
    for provider in providers:
        stats = {"date": day, "queries": 0, "uris": 0, "verified": 0, "errors": 0}
        for pid, names, context in subjects:
            query = " ".join((names[0], context[0])) if provider == "naver" else f'"{names[1]}" "{context[1]}"'
            if provider == "gdelt" and stats["queries"]:
                time.sleep(6)
            try:
                candidates = links(provider, query, naver)
            except (OSError, ValueError) as error:
                stats["errors"] += 1
                print(f"{provider}: HTTP {error.code}" if isinstance(error, HTTPError)
                      else f"{provider}: {type(error).__name__}", flush=True)
                if isinstance(error, HTTPError) and error.code in {401, 403, 429}:
                    break
                continue
            stats["queries"] += 1
            stats["uris"] += len(candidates)
            for uri in list(dict.fromkeys(uri for uri in candidates if approved(uri)))[:3]:
                try:
                    row = record(uri, names, context)
                except (OSError, ValueError):
                    continue
                if row:
                    url = row["sources"][0]["url"]
                    records = state["records"].setdefault(pid, {})
                    records[url] = row
                    stats["verified"] += 1
        state["checks"][provider] = stats
        print(f"{provider}: {stats['queries']} queries, {stats['verified']} verified official records, {stats['errors']} errors")
    if not all(naver):
        state["checks"]["naver"] = {"date": day, "status": "credentials_unavailable"}
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(OUT)


if __name__ == "__main__":
    main()
