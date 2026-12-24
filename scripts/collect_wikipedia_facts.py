#!/usr/bin/env python3
"""한국어 위키백과 문서에서 인물의 요약·인포박스·경력/학력/수상/작품 목록을 구조화해 모은다.

왜: 프로필 66,562명 중 위키백과 문서 주소가 있는 사람이 56,293명(84.6%)인데, 본문은 한 줄도 읽지 않고 있었다.
위키데이터에 구조화된 값이 없는 사람(학력 29%·수상 3.6%·직위 2%)의 대부분이 위키백과 본문에는 적혀 있다.

가져오는 것(본문 전체를 복사하지 않고 사실만, 출처 문서 주소를 항상 함께 보관)
  s  첫 문단 요약(400자 이내) — 위키백과 문서, CC BY-SA 4.0 표기 대상
  i  인포박스 항목: 출생·출생지·학력·직업·소속·수상·배우자·데뷔·웹사이트
  x  "경력·학력·수상·작품" 등 절의 목록 줄(절마다 20줄, 줄마다 160자 이내)

저장: data/wikipedia/<버킷>.json {"schema":1,"people":{"wd-Q…":{"t":제목,"s":요약,"i":{…},"x":{절:[줄]}}}}
       data/wikipedia/state.json {"checked":{"wd-Q…":"YYYY-MM-DD"}}
증분(RULE #76·#79): 한 번에 --limit 명(기본 2,000), 지명도(위키백과 언어판 수) 높은 사람부터, 처음 보는 사람 → 오래된 사람 순,
60일 안에 확인한 사람은 건너뜀. 결과는 저장소 파일(로컬)에 먼저 쌓고, API 오류는 예외로 죽지 않고 그날 수집만 멈춘다.
위키백과 API 는 요청 사이 1초·maxlag=5·여러 문서를 묶어서 요청한다.

  python3 scripts/collect_wikipedia_facts.py --limit 2000
  python3 scripts/collect_wikipedia_facts.py --ids wd-Q12612463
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
from textclip import clip
from wiki_values import is_reserved, known_info

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "wikipedia"
API = "https://ko.wikipedia.org/w/api.php"
UA = "LetsPeopleWikipedia/1.0 (https://pyw31337.github.io/people/)"
RECHECK_DAYS = 60
SUMMARY_MAX, ITEM_MAX, ITEMS_PER_SECTION = 400, 160, 20

SECTION_KEYS = {
    "경력": "career", "약력": "career", "경력 사항": "career", "주요 경력": "career", "활동": "career", "학력 및 경력": "career",
    "학력": "edu", "수상": "award", "수상 경력": "award", "수상 내역": "award", "상훈": "award", "수상 및 후보 지명": "award",
    "작품": "work", "출연 작품": "work", "필모그래피": "work", "저서": "work", "주요 작품": "work", "음반": "work", "디스코그래피": "work",
}
INFOBOX_KEYS = {
    "출생": "birth", "출생일": "birth", "birth_date": "birth", "생년월일": "birth",
    "출생지": "birthplace", "birth_place": "birthplace", "출신지": "birthplace",
    "학력": "edu", "모교": "edu", "교육": "edu", "alma_mater": "edu", "최종학력": "edu",
    "직업": "occ", "occupation": "occ", "분야": "occ",
    "소속": "org", "소속사": "org", "현 소속사": "org", "현직": "org", "소속 정당": "org", "정당": "org", "기관": "org",
    "레이블": "label", "음반사": "label", "소속 레이블": "label", "전 소속사": "former_org", "이전 소속사": "former_org",
    "수상": "award", "수상 경력": "award", "awards": "award", "상훈": "award",
    "배우자": "spouse", "spouse": "spouse", "데뷔": "debut", "활동 기간": "active", "웹사이트": "site", "website": "site",
}


def get(params: dict, fetch=None) -> dict:
    query = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    if fetch:
        return fetch(query)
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


# ───────────────────────── 위키 문법 정리 ─────────────────────────
def strip_markup(text: str) -> str:
    """위키 문법을 읽는 글로 바꾼다. 모르는 틀은 버린다."""
    text = re.sub(r"<ref[^>]*/>", "", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<br\s*/?>", ", ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\{\{\s*(?:출생일과 나이|출생일|birth date and age|birth date|생년월일)\s*\|\s*(\d{4})(?:\|(\d{1,2}))?(?:\|(\d{1,2}))?[^}]*\}\}",
                  lambda m: "-".join(p for p in m.groups() if p), text, flags=re.I)
    for _ in range(4):                       # 중첩 틀: 가장 안쪽부터 버린다
        new = re.sub(r"\{\{[^{}]*\}\}", "", text)
        if new == text:
            break
        text = new
    text = re.sub(r"\[\[(?:파일|file|image|그림):[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", text)
    text = re.sub(r"'{2,}", "", text)
    text = re.sub(r"&nbsp;", " ", text)
    return re.sub(r"\s+", " ", text).strip(" ,;·")


def is_infobox(name: str, prefixes=("정보상자", "infobox", "인물 정보", "배우 정보", "가수 정보", "정치인 정보")) -> bool:
    """인포박스 틀 이름인가. 한국어 위키백과는 ‘영화인 정보’·‘텔레비전 방송인 정보’처럼
    끝이 ‘정보’인 틀을 인물·회사 인포박스로 쓴다(예전 목록은 ‘영화인 정보’를 놓쳐 소속사를 버렸다)."""
    clean_name = name.strip().lower()
    return (clean_name.startswith(tuple(p.lower() for p in prefixes))
            or clean_name.endswith("정보") or clean_name.endswith(" infobox"))


def find_template(wikitext: str, prefixes=("정보상자", "infobox", "인물 정보", "배우 정보", "가수 정보", "정치인 정보")) -> str:
    """문서에서 첫 인포박스 틀의 본문(바깥 {{ }} 제외). 없으면 빈 문자열."""
    for m in re.finditer(r"\{\{\s*([^|{}\n]+)", wikitext):
        name = m.group(1)
        if not is_infobox(name, prefixes) or any(word in name for word in ("필요", "정리", "출처", "분류", "둘러보기", "위키데이터")):
            continue
        depth, i = 0, m.start()
        while i < len(wikitext) - 1:
            pair = wikitext[i:i + 2]
            if pair == "{{":
                depth += 1
                i += 2
            elif pair == "}}":
                depth -= 1
                i += 2
                if depth == 0:
                    body = wikitext[m.start() + 2:i - 2]
                    break
            else:
                i += 1
        else:
            body = wikitext[m.start() + 2:]
        if body.count("=") >= 3:            # 인포박스처럼 보이는 틀만(유지보수 틀·안내 틀 제외)
            return body
    return ""


def parse_infobox(wikitext: str) -> dict[str, str]:
    body = find_template(wikitext)
    if not body:
        return {}
    fields, depth, buf = [], 0, ""
    for ch_i, ch in enumerate(body):
        pair = body[ch_i:ch_i + 2]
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
    out: dict[str, str] = {}
    for field in fields[1:]:
        if "=" not in field:
            continue
        key, value = field.split("=", 1)
        mapped = INFOBOX_KEYS.get(key.strip().lower()) or INFOBOX_KEYS.get(key.strip())
        value = strip_markup(value)
        if mapped and value and not is_reserved(value) and mapped not in out:
            out[mapped] = clip(value, ITEM_MAX * 2)
    return out


def parse_sections(wikitext: str) -> dict[str, list[str]]:
    """"경력·학력·수상·작품" 계열 절의 목록 줄. 같은 종류의 절은 한 목록으로 합친다."""
    out: dict[str, list[str]] = {}
    kind = None
    for line in wikitext.splitlines():
        head = re.match(r"^(={2,4})\s*(.+?)\s*\1\s*$", line)
        if head:
            kind = SECTION_KEYS.get(strip_markup(head.group(2)))
            continue
        if kind and re.match(r"^[*#]+", line):
            item = strip_markup(re.sub(r"^[*#:]+\s*", "", line))
            if 2 <= len(item) and item not in out.get(kind, []) and len(out.get(kind, [])) < ITEMS_PER_SECTION:
                out.setdefault(kind, []).append(clip(item, ITEM_MAX))
    return out


def summarize(extract: str) -> str:
    text = re.sub(r"\s+", " ", extract or "").strip()
    if len(text) <= SUMMARY_MAX:
        return text
    cut = text[:SUMMARY_MAX]
    stop = max(cut.rfind(". "), cut.rfind("다. "))
    return (cut[:stop + 1] if stop > 120 else cut.rstrip()) + ("" if stop > 120 else "…")


# ───────────────────────── 수집 ─────────────────────────
def bucket(person_id: str) -> str:
    return f"{sum(map(ord, person_id)) % 64:02x}"


def title_of(url: str) -> str:
    m = re.match(r"https?://ko\.wikipedia\.org/wiki/([^?#]+)", url or "")
    return unquote(m.group(1)).replace("_", " ") if m else ""


def candidates() -> dict[str, tuple[str, int]]:
    found: dict[str, tuple[str, int]] = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for pid, profile in json.loads(path.read_text(encoding="utf-8"))["profiles"].items():
            title = title_of(profile.get("wikipedia_url", ""))
            if title:
                found[pid] = (title, int(profile.get("sitelinks") or 0))
    return found


def due(found: dict, checked: dict, limit: int, today: date, refresh: bool = False) -> list[str]:
    cutoff = (today - timedelta(days=RECHECK_DAYS)).isoformat()
    stale = [pid for pid in found if refresh or checked.get(pid, "") < cutoff]
    stale.sort(key=lambda pid: (bool(checked.get(pid)), checked.get(pid, ""), -found[pid][1], pid))
    return stale[:limit]


def fetch_pages(titles: list[str], fetch=None, pause: float = 1.0) -> dict[str, dict]:
    """제목 → {"wikitext","extract"}. 리다이렉트·정규화를 따라 원래 제목으로 되돌려 준다."""
    out: dict[str, dict] = {}
    for i in range(0, len(titles), 20):
        part = titles[i:i + 20]
        data = get({"action": "query", "titles": "|".join(part), "redirects": "1", "prop": "extracts|revisions",
                    "exintro": "1", "explaintext": "1", "exlimit": "20", "rvprop": "content", "rvslots": "main"}, fetch)
        query = data.get("query") or {}
        alias = {}
        for row in (query.get("normalized") or []) + (query.get("redirects") or []):
            alias[row["to"]] = alias.get(row["from"], row["from"])
            alias[row["from"]] = alias.get(row["from"], row["from"])
        for page in query.get("pages") or []:
            if page.get("missing"):
                continue
            wikitext = ((page.get("revisions") or [{}])[0].get("slots") or {}).get("main", {}).get("content", "")
            origin = alias.get(page.get("title"), page.get("title"))
            out[origin] = {"wikitext": wikitext, "extract": page.get("extract", "")}
        if fetch is None:
            time.sleep(pause)
    return out


def record(page: dict) -> dict:
    rec: dict = {}
    if s := summarize(page.get("extract", "")):
        rec["s"] = s
    if i := parse_infobox(page.get("wikitext", "")):
        rec["i"] = i
    if x := parse_sections(page.get("wikitext", "")):
        rec["x"] = x
    return rec


def collect(pids: list[str], titles: dict[str, str], fetch=None, pause: float = 1.0) -> dict[str, dict]:
    pages = fetch_pages(sorted({titles[p] for p in pids}), fetch, pause)
    found = {}
    for pid in pids:
        page = pages.get(titles[pid])
        if page is not None:
            rec = record(page)
            if rec:
                rec["t"] = titles[pid]
            found[pid] = rec
    return found


def load_state() -> dict:
    path = OUT / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1, "checked": {}}


def save(found: dict[str, dict], state: dict) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    touched: dict[str, dict] = {}
    for pid in found:
        key = bucket(pid)
        path = OUT / f"{key}.json"
        touched.setdefault(key, json.loads(path.read_text(encoding="utf-8"))["people"] if path.exists() else {})
    for people in touched.values():          # 예약값을 거르기 전에 저장된 기록도 파일을 다시 쓸 때 함께 정리한다
        for rec in people.values():
            if "i" in rec and (info := known_info(rec["i"])) != rec["i"]:
                rec["i"] = info
                if not info:
                    del rec["i"]
    for pid, rec in found.items():
        if rec:
            touched[bucket(pid)][pid] = rec
        else:
            touched[bucket(pid)].pop(pid, None)
    for key, people in touched.items():
        (OUT / f"{key}.json").write_text(json.dumps({"schema": 1, "people": dict(sorted(people.items()))},
                                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    state["checked"] = dict(sorted(state["checked"].items()))
    (OUT / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(touched)


def collect_organisations(limit: int = 120) -> None:
    """인물 인포박스에서 조직 이름을 다시 모으고, 기업·단체 문서를 조금씩 이어서 읽는다.

    일일 수집의 같은 단계에서 돌아 별도 워크플로 없이 조직 원장이 따라 오른다.
    (전체 조직을 한 번에 받지 않고 회당 상한을 둔다.)
    """
    try:
        import collect_wikipedia_orgs
        import org_candidates
        org_candidates.main()
        collect_wikipedia_orgs.main(["--limit", str(limit)])
    except Exception as exc:                 # 조직 수집 실패가 인물 수집 결과를 버리지 않게
        print(f"조직 문서 수집 건너뜀: {exc}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=2000)
    ap.add_argument("--ids", help="쉼표로 지정한 인물만")
    ap.add_argument("--ids-file", help="줄마다 인물 ID가 있는 파일(대상이 많을 때 명령줄 길이 제한을 피한다)")
    ap.add_argument("--refresh", action="store_true", help="60일 확인 기간을 무시하고 다시 읽는다(인포박스 규칙을 넓혔을 때)")
    ap.add_argument("--pause", type=float, default=1.0, help="위키백과 요청 사이 대기(초)")
    args = ap.parse_args(argv)
    today = date.today()
    state = load_state()
    found = candidates()
    if args.ids_file:
        wanted = [line.strip() for line in Path(args.ids_file).read_text(encoding="utf-8").splitlines() if line.strip()]
        pids = [pid for pid in wanted if pid in found][:args.limit]
    elif args.ids:
        pids = [p.strip() for p in args.ids.split(",") if p.strip() in found]
    else:
        pids = due(found, state["checked"], args.limit, today, args.refresh)
    if not pids:
        print(f"위키백과 수집: 대상 {len(found):,}명 모두 {RECHECK_DAYS}일 안에 확인했습니다")
        return 0
    started = time.time()
    try:
        result = collect(pids, {p: found[p][0] for p in pids}, pause=args.pause)
    except RuntimeError as exc:
        print(f"위키백과 수집 중단: {exc}")        # 외부 서비스 오류가 하루 수집 전체를 멈추지 않게
        return 0
    for pid in pids:
        state["checked"][pid] = today.isoformat()
    files = save(result, state)
    have = [rec for rec in result.values() if rec]
    print(f"위키백과 수집: {len(pids):,}명 확인({time.time() - started:.0f}초, 파일 {files}개) · 기록 있는 사람 {len(have):,}명 "
          f"(요약 {sum('s' in r for r in have):,} · 인포박스 {sum('i' in r for r in have):,} · 경력/수상 목록 {sum('x' in r for r in have):,}) "
          f"/ 대상 {len(found):,}명 중 누적 확인 {len(state['checked']):,}명")
    if not args.ids and not args.ids_file and not args.refresh:
        collect_organisations()
    return 0


if __name__ == "__main__":
    sys.exit(main())
