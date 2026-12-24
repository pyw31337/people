#!/usr/bin/env python3
"""한국어 위키백과의 기업·단체 문서에서 조직 정보와 변천사를 모은다.

무엇을 모으나
  * 요약(첫 문단)
  * 인포박스: 종류·업종·설립/창립·창립자·본사·대표자·웹사이트·이전 상호·모기업·종목 코드
  * 연혁·역사 절의 목록 줄(연도 + 사건)
  * 사명(상호) 변경, 대표이사 취임/선임, 로고 변경 문장(연도와 함께)
  * 대표 이미지(로고가 등록된 문서만)

저장
  data/org_pages/<버킷>.json  {"schema":1,"orgs":{org-id:{…}}}
  data/org_pages/state.json   {"checked":{org-id:"YYYY-MM-DD"}}

대상은 `data/orgs/candidates.json`(인물 소속 기록에서 만든 조직 목록)이다.
문서가 없거나 인물 문서로 잘못 연결되면 기록하지 않는다(이름만 같은 다른 문서를 붙이지 않는다).

  python3 scripts/collect_wikipedia_orgs.py --limit 6000
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote, urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "org_pages"
CANDIDATES = DATA / "orgs" / "candidates.json"
API = "https://ko.wikipedia.org/w/api.php"
UA = "LetsPeopleOrgs/1.0 (https://pyw31337.github.io/people/)"
RECHECK_DAYS = 45

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collect_wikipedia_facts import find_template, strip_markup  # noqa: E402
from textclip import clip
from wiki_values import is_reserved

ORG_KEYS = {
    "종류": "kind", "형태": "kind", "회사 형태": "kind", "업종": "industry", "산업": "industry", "사업 분야": "industry",
    "창립": "founded", "창립일": "founded", "설립": "founded", "설립일": "founded", "창립자": "founder", "설립자": "founder",
    "본사": "hq", "본사 소재지": "hq", "본사 위치": "hq", "위치": "hq", "소재지": "hq", "본사所在地": "hq",
    "대표자": "ceo", "대표": "ceo", "대표이사": "ceo", "최고경영자": "ceo", "CEO": "ceo",
    "웹사이트": "website", "홈페이지": "website", "사이트": "website",
    "이전 상호": "former", "이전상호": "former", "전신": "former", "전신 상호": "former",
    "모기업": "parent", "자회사": "subsidiary", "종목 코드": "stock", "종목코드": "stock", "상장": "listed",
    "소유자": "owner", "인물": "people", "국가": "country", "면적": "",
}
HISTORY_SECTIONS = ("연혁", "역사", "발자취", "연혁 및 현황", "주요 연혁", "회사 연혁", "변천사")
EVENT_WORDS = {
    "name": re.compile(r"(사명|상호|회사명|법인명|당명|명칭)[^.\n]{0,30}(변경|개칭|바꾸|정함|개명|정했다)"),
    "ceo": re.compile(r"(대표이사|대표자|사장)[^.\n]{0,30}(취임|선임|임명|선출|물러|사퇴|퇴임)"),
    "logo": re.compile(r"(로고|CI|BI|엠블럼)[^.\n]{0,20}(변경|교체|개편|도입)"),
    "founded": re.compile(r"(설립|창립)"),
}


def get(params: dict, pause: float = 1.0) -> dict:
    query = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    req = Request(API + "?" + urlencode(query), headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
            if data.get("error", {}).get("code") == "maxlag":
                time.sleep(5 * (attempt + 1))
                continue
            return data
        except HTTPError as exc:
            if exc.code == 429:                 # 위키백과 rate limit: 잠시 물러났다 다시 요청한다.
                time.sleep(20 * (attempt + 1))
                continue
            if exc.code in (500, 502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except OSError:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("위키백과 API 요청 실패")


def bucket(oid: str) -> str:
    return f"{sum(map(ord, oid)) % 64:02x}"


def raw_fields(wikitext: str) -> tuple[dict[str, str], dict[str, list[str]]]:
    """인포박스의 원래 칸 이름 → 값. 값은 <br>·, 로 나눈 목록도 함께 돌려준다."""
    body = find_template(wikitext, prefixes=("정보상자", "infobox", "회사 정보", "기업 정보", "단체 정보", "조직 정보"))
    fields: list[str] = []
    depth, buf = 0, ""
    for i, ch in enumerate(body):
        pair = body[i:i + 2]
        if pair in ("{{", "[["):
            depth += 1
        elif pair in ("}}", "]]"):
            depth -= 1
        if ch == "|" and depth <= 0:
            fields.append(buf)
            buf = ""
        else:
            buf += ch
    fields.append(buf)
    values, lists = {}, {}
    for field in fields[1:]:
        if "=" not in field:
            continue
        key, value = field.split("=", 1)
        key = strip_markup(key).strip()
        value = strip_markup(value).strip()
        if not key or not value or is_reserved(value):
            continue
        values.setdefault(key, value[:300])
        lists[key] = [part.strip() for part in re.split(r"[,;]", value) if part.strip()]
    return values, lists


def org_info(values: dict[str, str], lists: dict[str, list[str]]) -> dict:
    info: dict = {}
    for key, value in values.items():
        mapped = ORG_KEYS.get(key)
        if not mapped:
            continue
        if mapped in ("former", "parent", "subsidiary", "owner", "people"):
            items = lists.get(key) or [value]
            items = [clean_alias(item) for item in items]
            items = [item for item in dict.fromkeys(items) if item]
            if items:
                info.setdefault(mapped, items)
        elif mapped not in info:
            info[mapped] = clip(value, 160)
    return info


def clean_alias(value: str) -> str:
    text = re.sub(r"\([^()]{0,30}\)", "", value or "").strip(" ,;·")
    return text if 2 <= len(text) <= 50 else ""


def summary_of(extract: str) -> str:
    text = re.sub(r"\s+", " ", extract or "").strip()
    if len(text) <= 500:
        return text
    cut = text[:500]
    stop = max(cut.rfind(". "), cut.rfind("다. "))
    return (cut[:stop + 1] if stop > 120 else cut.rstrip()) + ("" if stop > 120 else "…")


def history_lines(wikitext: str) -> list[dict]:
    rows, kind = [], None
    for line in wikitext.splitlines():
        head = re.match(r"^(={2,4})\s*(.+?)\s*\1\s*$", line)
        if head:
            kind = strip_markup(head.group(2))
            continue
        if kind in HISTORY_SECTIONS and re.match(r"^[*#]", line):
            text = strip_markup(re.sub(r"^[*#:]+\s*", "", line))
            if len(text) < 3:
                continue
            year = re.search(r"(1[89]\d{2}|20\d{2})", text)
            body = re.sub(r"^\s*(1[89]\d{2}|20\d{2})\s*(년|\.|~|–)?\s*", "", text).strip(" :：-")
            if body.startswith("|") or body.startswith("분류") or "=" in body[:16]:
                continue
            if body and len(rows) < 40:
                rows.append({"year": year.group(1) if year else "", "text": clip(body, 180)})
    return rows


def plain(wikitext: str) -> str:
    wikitext = re.sub(r"^\s*\[\[분류:[^\]]*\]\]\s*$", "", wikitext, flags=re.M)
    text = re.sub(r"<ref[^>]*/>", "", wikitext)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", text)
    text = re.sub(r"'{2,}", "", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", text)


def events_of(wikitext: str) -> tuple[list[dict], list[dict]]:
    text = plain(wikitext)
    changes, history = [], []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        sentence = sentence.strip()
        if not (10 <= len(sentence) <= 400) or sentence.startswith("분류:") or "[[분류:" in sentence:
            continue
        if sentence.startswith("|") or "=" in sentence[:18] or sentence.lstrip().startswith("|"):
            continue
        year = re.search(r"(1[89]\d{2}|20\d{2})", sentence)
        if not year:
            continue
        for kind in ("name", "ceo", "logo"):
            if EVENT_WORDS[kind].search(sentence):
                if kind in ("name", "ceo") and re.search(r"설립|창립", sentence) and not re.search(r"사명|상호|대표", sentence):
                    continue
                changes.append({"year": year.group(1), "kind": kind, "text": clip(sentence, 240)})
                break
        if len(history) < 40 and re.search(r"(설립|창립|개업|출범|개국|개원|분사|합병|인수|상장)", sentence):
            history.append({"year": year.group(1), "text": clip(sentence, 200)})
    seen, unique = set(), []
    for row in changes:
        key = (row["kind"], row["year"], row["text"][:60])
        if key not in seen:
            seen.add(key)
            unique.append(row)
    return unique[:30], history[:20]


def fetch(titles: list[str], pause: float = 1.0) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for i in range(0, len(titles), 20):
        part = titles[i:i + 20]
        data = get({"action": "query", "titles": "|".join(part), "redirects": "1",
                    "prop": "extracts|revisions|pageimages", "exintro": "1", "explaintext": "1", "exlimit": "20",
                    "rvprop": "content", "rvslots": "main", "piprop": "thumbnail", "pithumbsize": "240"}, pause)
        query = data.get("query") or {}
        alias = {}
        for row in (query.get("normalized") or []) + (query.get("redirects") or []):
            alias[row["to"]] = alias.get(row["from"], row["from"])
            alias.setdefault(row["from"], row["from"])
        for page in query.get("pages") or []:
            if page.get("missing"):
                continue
            wikitext = ((page.get("revisions") or [{}])[0].get("slots") or {}).get("main", {}).get("content", "")
            origin = alias.get(page.get("title"), page.get("title"))
            thumb = (page.get("thumbnail") or {}).get("source", "")
            out[origin] = {"title": page.get("title"), "wikitext": wikitext,
                           "extract": page.get("extract", ""), "thumb": thumb}
        time.sleep(pause)
    return out


def record(org: dict, page: dict) -> dict | None:
    wikitext = page.get("wikitext") or ""
    values, lists = raw_fields(wikitext)
    info = org_info(values, lists)
    extract = page.get("extract") or ""
    # 이름이 같아 인물 문서로 연결된 경우를 거른다.
    if not info and not re.search(r"(회사|기업|법인|단체|기관|방송사|대학교|구단|정당|협회|재단|공사|공단)", extract[:600]):
        return None
    if info and not extract:
        return None
    changes, history = events_of(wikitext)
    rec = {
        "id": org["id"],
        "name": org["name"],
        "title": page.get("title") or org["name"],
        "url": "https://ko.wikipedia.org/wiki/" + unquote((page.get("title") or org["name"]).replace(" ", "_")),
        "checked": date.today().isoformat(),
    }
    if summary := summary_of(extract):
        if "다음을 가리킨다" not in summary:
            rec["summary"] = summary
    if info:
        rec["info"] = info
    if page.get("thumb"):
        rec["logo"] = page["thumb"]
    rows = history_lines(wikitext)
    if rows:
        rec["history"] = rows
    if history:
        rec["history"] = (rec.get("history") or []) + [row for row in history if row["text"] not in
                                                       {item["text"] for item in rec.get("history") or []}]
    if changes:
        rec["events"] = changes
    return rec


def load_state() -> dict:
    path = OUT / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1, "checked": {}}


def save(found: dict, state: dict) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    touched: dict[str, dict] = {}
    for oid in found:
        path = OUT / f"{bucket(oid)}.json"
        touched.setdefault(bucket(oid), json.loads(path.read_text(encoding="utf-8"))["orgs"] if path.exists() else {})
    for oid, rec in found.items():
        if rec:
            touched[bucket(oid)][oid] = rec
        else:
            touched[bucket(oid)].pop(oid, None)
    for key, orgs in touched.items():
        (OUT / f"{key}.json").write_text(json.dumps({"schema": 1, "orgs": dict(sorted(orgs.items()))},
                                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (OUT / "state.json").write_text(json.dumps({"schema": 1, "checked": dict(sorted(state["checked"].items()))},
                                               ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(touched)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=6000)
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args(argv)
    if not CANDIDATES.exists():
        print("data/orgs/candidates.json이 없습니다 — build_public_site.py를 먼저 실행하세요")
        return 0
    orgs = json.loads(CANDIDATES.read_text(encoding="utf-8"))["orgs"]
    state = load_state()
    today = date.today()
    cutoff = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    due = [org for org in orgs if args.refresh or state["checked"].get(org["id"], "") < cutoff]
    due.sort(key=lambda org: (-int(org.get("count") or 0), org["name"]))
    due = due[:args.limit]
    if not due:
        print("위키백과 조직 문서: 대상이 모두 확인되었습니다")
        return 0
    started = time.time()
    pages = fetch(sorted({org["name"] for org in due}))
    found = {}
    for org in due:
        state["checked"][org["id"]] = today.isoformat()
        page = pages.get(org["name"])
        if page is None:
            continue
        rec = record(org, page)
        if rec:
            found[org["id"]] = rec
    files = save(found, state)
    print(f"위키백과 조직 문서: {len(due):,}곳 확인({time.time() - started:.0f}초, 파일 {files}개) · "
          f"문서 있음 {len(found):,}곳 · 변천사 {sum(1 for r in found.values() if r.get('events')):,}곳 · "
          f"로고 {sum(1 for r in found.values() if r.get('logo')):,}곳")
    return 0


if __name__ == "__main__":
    sys.exit(main())
