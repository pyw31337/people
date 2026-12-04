#!/usr/bin/env python3
"""Reuse public NewsBoard history by exact QID, with a bounded refresh queue."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from collect_newsboard_index import OUT as PAGE_INDEX
from collect_statement_evidence import DATA, select_profiles, targets

NEWS = "https://pyw31337.github.io/news/"
ARCHIVE = "https://raw.githubusercontent.com/pyw31337/news/history/h/p/"
OUT = DATA / "evidence" / "newsboard_history.json"
IDENTITY_SCHEMA = 1
USER_AGENT = "LetsPeopleHistory/1.1 (https://pyw31337.github.io/people/)"
SENSITIVE = re.compile(r"재산|체납|탈세|성범죄|범죄|혐의|구속|기소|고발|수사|피해자|사고|음주|사생활|배우자|친인척|가족|자택|가정사|마약|병력")
PUBLIC_EVENT = re.compile(r"취임|퇴임|선출|수상|시상|출간|개봉|공연|출전|발표|위촉|임명|시즌|연설|인터뷰|회담|은퇴|이적")
ATTRIBUTION = re.compile(r"^\s*(?:이?라고\s*|라며\s*|고\s*)?(?:말했다|말해|밝혔다|밝혀|덧붙였다|강조했다|강조|주장했다|주장|호소했다|호소|설명했다|설명|지적했다|지적)(?:$|[\s.!?,])")
SHORT_WORDS = re.compile(r"[\W_]+", re.UNICODE)

def normal(value):
    return SHORT_WORDS.sub("", unicodedata.normalize("NFKC", value).casefold())


def source_url(value):
    if not isinstance(value, str):
        return ""
    try:
        parts = urlsplit(value)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            return ""
    except ValueError:
        return ""
    query = urlencode([(key, val) for key, val in parse_qsl(parts.query, keep_blank_values=True)
                       if not key.lower().startswith("utm_")])
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def date_value(value):
    text = str(value).strip().replace(".", "-")
    if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", text):
        return ""
    parts = text.split("-")
    try:
        date(*map(int, (parts + ["1", "1"])[:3]))
    except ValueError:
        return ""
    return text


def get(url, compressed=False):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json" if not compressed else "application/gzip"})
    time.sleep(0.25)
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                data = response.read(4_000_001)
            if len(data) > 4_000_000:
                raise ValueError("source response exceeds audit limit")
            if compressed:
                with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                    data = stream.read(8_000_001)
            if len(data) > (8_000_000 if compressed else 4_000_000):
                raise ValueError("source response exceeds audit limit")
            return json.loads(data)
        except HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
            retry = exc.headers.get("Retry-After", "")
            if retry.isdecimal() and int(retry) > 30:
                raise
            time.sleep(max(int(retry) if retry.isdecimal() else 0, 4 * (attempt + 1)))


@lru_cache(maxsize=12)
def bundle(bucket):
    return get(NEWS + f"data/p/x/{bucket:03d}.json")


def article_role(subject, title, day, roles):
    """Require a role immediately after the name and within a reviewed tenure."""
    for record in roles:
        if not isinstance(record, list) or len(record) != 3:
            continue
        role, start, end = record
        if not isinstance(role, str) or not role or len(date_value(start)) != 10:
            continue
        if end is not None and len(date_value(end)) != 10:
            continue
        if day < start or (end is not None and day > end):
            continue
        prefix = f"{subject} {role}"
        if title.startswith(prefix) and re.match(r'(?:[이가은는]\s|\s*[,，:：·“"])', title[len(prefix):]):
            return prefix
    return ""


def history_rows(archive, name, roles=None):
    publishers = archive.get("o") or []
    groups = {}
    for row in archive.get("it") or []:
        if not isinstance(row, list) or len(row) < 6:
            continue
        day, title, outlet, category, quote, link = row[:6]
        if not isinstance(title, str) or not isinstance(outlet, int) or not 0 <= outlet < len(publishers):
            continue
        day, url = date_value(day), source_url(link)
        if len(day) != 10 or not url or SENSITIVE.search(title):
            continue
        publisher = publishers[outlet]
        if not isinstance(publisher, str) or not publisher.strip():
            continue
        quote_match = re.search(r'[“"]([^”"]+)[”"]', title)
        if roles is None:
            subject = name if re.match(re.escape(name) + r"(?:[이가은는]\s|[ ,，:：·])", title) else ""
        else:
            subject = article_role(name, title, day, roles)
        if not subject or (roles is not None and urlsplit(url).hostname in {"news.google.com", "search.naver.com"}):
            continue
        if category == "발언" and quote_match:
            prefix = title[:quote_match.start()].strip()
            suffix = title[quote_match.end():].strip()
            named_subject = re.fullmatch(re.escape(subject) + r"(?:[이가은는]|\s+(?:대통령|대표|장관|의원|감독|선수|배우|교수|시장|지사))?\s*[,，:：·]?\s*", prefix)
            if (named_subject and isinstance(quote, str) and not SENSITIVE.search(quote)
                    and normal(quote) == normal(quote_match[1]) and ATTRIBUTION.match(suffix)):
                kind, fingerprint = "quote", normal(quote)
            elif PUBLIC_EVENT.search(suffix) or "발의" in suffix:
                kind, fingerprint = "report", normal(title)
            else:
                continue
        elif category in {"활동", "수상"} or (category == "보도" and PUBLIC_EVENT.search(title)):
            kind, fingerprint = "report", normal(title)
        else:
            continue
        key = (kind, day, fingerprint)
        item = groups.setdefault(key, {"kind": kind, "date": day, "title": title[:200], "sources": []})
        if kind == "quote":
            item["quote"] = quote[:160]
        if all(src["url"] != url for src in item["sources"]):
            item["sources"].append({"publisher": publisher, "url": url, "kind": "secondary"})
    return list(groups.values())


def collect_one(pid, known):
    nid = pid.replace("wd-", "wd:", 1)
    number = int.from_bytes(hashlib.sha1(nid.encode()).digest()[:3], "big") % 256
    record = (bundle(number) or {}).get(nid)
    if not isinstance(record, dict) or record.get("id") != nid:
        return None
    name = record.get("n")
    if not isinstance(name, str) or normal(name) not in known:
        return None
    if not isinstance(record.get("ns"), bool):
        raise ValueError("NewsBoard profile identity status is unavailable")
    roles = (record.get("hr") or []) if record["ns"] else None
    if roles == []:
        return []
    archive_id = record.get("h")
    if not isinstance(archive_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", archive_id):
        return []
    archive = get(ARCHIVE + archive_id + ".json.gz", compressed=True)
    return history_rows(archive, name, roles) if isinstance(archive, dict) else []


def save(store):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(store, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(OUT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=80)
    parser.add_argument("--ids", help="Select comma-separated canonical people IDs")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    day = datetime.now(timezone(timedelta(hours=9))).date()
    store = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"checked": {}, "records": {}}
    people = targets()
    meta = get(NEWS + "data/p/meta.json")
    if not isinstance(meta, dict) or meta.get("identity_schema") != IDENTITY_SCHEMA:
        raise ValueError("NewsBoard identity metadata is unavailable")
    # The shared page index includes every published QID, including both people
    # when a name has multiple owners. Name routing is only a bootstrap fallback.
    index = json.loads(PAGE_INDEX.read_text(encoding="utf-8")) if PAGE_INDEX.exists() else {}
    published_ids = index.get("people", {})
    if not published_ids:
        catalogue = get(NEWS + "data/p/names.json")
        if not isinstance(catalogue, dict) or not catalogue:
            raise ValueError("NewsBoard catalogue is unavailable")
        published_ids = {nid.replace("wd:", "wd-", 1) for nid in catalogue.values()
                         if isinstance(nid, str) and nid.startswith("wd:Q")}
    candidates = {pid: person for pid, person in people.items() if pid in published_ids}
    rechecking = store.get("identity_schema") != IDENTITY_SCHEMA
    if rechecking:
        pending = [pid for pid in store["records"] if pid in people]
        store = {"identity_schema": IDENTITY_SCHEMA, "checked": {}, "records": {}, "pending": pending}
    pending = store.get("pending", [])
    if args.ids:
        pids = list(dict.fromkeys(args.ids.split(",")))
    else:
        pids = list(dict.fromkeys(pending + select_profiles(candidates, store["checked"], args.limit, day)))[:args.limit]
    if any(pid not in people for pid in pids):
        parser.error("An identifier is absent from the LetsPeople public catalogue")
    if rechecking:
        save(store)
    complete = errors = 0
    for pid in pids:
        profile = people[pid]
        try:
            known = {normal(x) for x in [profile.get("name", ""), *profile.get("aliases", [])] if x}
            rows = collect_one(pid, known)
        except (OSError, ValueError) as error:
            errors += 1
            print(f"{pid}: {error}", flush=True)
            if isinstance(error, HTTPError) and error.code in {403, 429}:
                break
            continue
        store["checked"][pid] = day.isoformat()
        if pid in pending:
            pending.remove(pid)
        if rows:
            store["records"][pid] = rows
        else:
            store["records"].pop(pid, None)
        complete += 1
        if complete % 10 == 0:
            save(store)
    if complete:
        save(store)
    print(f"뉴스보드 QID 후보 {len(candidates):,}명 · 확인 {complete:,}명 · 오류 {errors:,}명 · "
          f"공개 원문 연결 {len(store['records']):,}명, {sum(map(len, store['records'].values())):,}건 · 재검증 대기 {len(pending):,}명")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
