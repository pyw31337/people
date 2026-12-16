#!/usr/bin/env python3
"""정치·여론 데이터 수집기 — 중앙선거여론조사심의위원회(NESDC)·한국갤럽·열린국회정보(뉴스보드 politicians 브랜치).

렛츠피플 '정치·여론' 화면(politics.html)이 읽는 data/politics/*.json 을 만든다. 숫자는 모두 원문 파일에서 읽은
값이며, 읽지 못한 값은 비워 두고 추측하지 않는다. 각 레코드에 원문 주소가 남는다.

  registry  NESDC '여론조사결과 등록현황'(B0000005) — 등록된 선거여론조사의 조사기관·의뢰자·기간·표본·접촉률·응답률·
            표본오차·공표일·첨부(설문지/결과분석) 주소.            → data/politics/registry.json
  weekly    NESDC '선거여론조사결과 주요 데이터'(B0000025) — 주간 전국단위 조사별 정당지지율 표(PDF 1쪽).
                                                                 → data/politics/weekly.json
  series    추적 조사(SERIES)의 결과분석 PDF — '대통령 국정 평가'·'차기 대선 후보 적합도' 교차표(전체·지지정당·이념 등).
                                                                 → data/politics/series/<id>.json
  gallup    한국갤럽 데일리 오피니언 — 역대 대통령 분기별 직무 긍정률 표 + 주간 직무 평가 헤드라인.
                                                                 → data/politics/presidents.json
  assembly  현직 국회의원 — 뉴스보드 politicians 브랜치(열린국회정보 의원·의안·표결 API, 국회공보 재산공개를 정리한 것).
            렛츠피플 공개 등급에 맞춰 재산은 본인 신고 총액·연도만 담는다(policy/tiers.json 'limited').
                                                                 → data/politics/assembly.json
상태: data/politics/state.json (끝까지 읽은 글·파일 ID — 같은 PDF를 다시 받지 않는다, RULE #76 체크포인트).
키: 필요 없음. NESDC·갤럽은 공개 웹, 국회 자료는 뉴스보드가 ASSEMBLY_KEY로 받아 둔 공개 파일을 읽는다.
외부 오류는 예외로 죽지 않고 그 단계만 건너뛰며 직전 파일을 그대로 둔다(RULE #79).
PDF 해석에는 poppler-utils(pdftotext)가 필요하다.

  python3 scripts/collect_politics.py                       # 전부(일일 실행 기본값)
  python3 scripts/collect_politics.py --only weekly,series  # 일부만
  python3 scripts/collect_politics.py --backfill            # 처음 한 번: 과거 글을 더 깊이
"""
from __future__ import annotations

import argparse
import html as htmlmod
import json
import re
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from poll_pdf import find_table, pdf_pages, pdf_text, read_weekly  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "politics"
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; LetsPeoplePolitics/1.0; +https://pyw31337.github.io/people/)"
NESDC = "https://www.nesdc.go.kr"
REG_LIST = NESDC + "/portal/bbs/B0000005/list.do"
REG_VIEW = NESDC + "/portal/bbs/B0000005/view.do?nttId={ntt}&menuNo=200467"
WEEK_LIST = NESDC + "/portal/bbs/B0000025/list.do"
WEEK_VIEW = NESDC + "/portal/bbs/B0000025/view.do?nttId={ntt}&menuNo=200500"
GALLUP = "https://www.gallup.co.kr/gallupdb/"
NEWS_RAW = "https://raw.githubusercontent.com/pyw31337/news/politicians/"
ASSEMBLY_SRC = "https://open.assembly.go.kr/portal/data/service/selectAPIServicePage.do/OOWY4R001216HX11439"
REGISTRY_KEEP = 3000
SLEEP = 0.4

# 회차별 결과분석 PDF를 교차표까지 읽는 정례 조사. 의뢰자 검색으로 글을 찾고, 조사기관이 같을 때만 쓴다.
SERIES = [
    {"id": "straightnews", "name": "스트레이트뉴스 정례조사", "client": "스트레이트뉴스", "agency": "조원씨앤아이",
     "url": "https://www.straightnews.co.kr/"},
]
APPROVAL_TITLE = re.compile(r"(대통령|이재명).{0,6}(국정|직무)\s*(운영|수행)?\s*평가")
CANDIDATE_TITLE = re.compile(r"(차기\s*대선|대선\s*후보|대통령\s*후보|차기\s*대통령).{0,8}(적합|선호|지지)")


def now_kst() -> str:
    return datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00")


def log(*args):
    print("[politics]", *args, flush=True)


def fetch(url: str, *, binary: bool = False, encoding: str = "utf-8", timeout: int = 60, tries: int = 3):
    req = Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    last = None
    for attempt in range(tries):
        try:
            with urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                time.sleep(SLEEP)
                return body if binary else body.decode(encoding, "replace")
        except HTTPError as exc:
            last = exc
            if exc.code not in (429, 500, 502, 503, 504):
                break
        except (URLError, OSError) as exc:
            last = exc
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def load(name: str, default):
    path = OUT / name
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return default


def save(name: str, data) -> None:
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
        log("wrote", path.relative_to(ROOT), f"{len(text):,} bytes")


def flat(html: str) -> str:
    html = re.sub(r"<script[\s\S]*?<\/script>|<style[\s\S]*?</style>|<!--[\s\S]*?-->", " ", html)
    text = htmlmod.unescape(re.sub(r"<[^>]+>", " ", html))
    return re.sub(r"\s+", " ", text).strip()


def grab(pattern: str, text: str, group: int = 1) -> str:
    m = re.search(pattern, text)
    return m.group(group).strip() if m else ""


# ── registry (B0000005) ──────────────────────────────────────────────────────────

def list_registry(page: int, search: dict | None = None) -> list[dict]:
    params = {"menuNo": "200467", "pageIndex": str(page), **(search or {})}
    body = fetch(REG_LIST + "?" + urlencode(params))
    rows = []
    for m in re.finditer(r'<a href="[^"]*?view\.do\?nttId=(\d+)[^"]*" class="row tr">([\s\S]*?)</a>', body):
        cols = [flat(c) for c in re.findall(r'<span class="col[^"]*">([\s\S]*?)</span>', m.group(2).replace("</br>", " "))]
        if len(cols) >= 8:
            rows.append({"ntt": int(m.group(1)), "reg": int(re.sub(r"\D", "", cols[0]) or 0), "agency": cols[1], "client": cols[2],
                         "method": cols[3], "frame": cols[4], "title": cols[5], "registered": cols[6], "area": cols[7]})
    return rows


def parse_detail(body: str, ntt: int) -> dict:
    t = flat(body)
    cut_at = t.find("여론조사 기본 등록")
    t = t[cut_at:] if cut_at >= 0 else t
    rec: dict = {"ntt": ntt, "url": REG_VIEW.format(ntt=ntt)}
    rec["reg"] = int(grab(r"글번호\s*(\d+)", t) or 0)
    rec["election"] = grab(r"선거구분\s*(.+?)\s+지역\s", t)
    rec["region"] = grab(r"선거구분\s*.+?\s지역\s*(.+?)\s+선거명", t)
    rec["title"] = grab(r"선거명\s*(.+?)\s+조사의뢰자", t)
    client = grab(r"조사의뢰자\s*(.+?)\s+조사기관명", t)
    rec["client_kind"], _, rec["client"] = client.partition(":") if ":" in client else ("", "", client)
    rec["client_kind"], rec["client"] = rec["client_kind"].strip(), rec["client"].strip()
    rec["agency"] = grab(r"조사기관명\s*(.+?)\s+공동조사기관명", t)
    rec["co_agency"] = grab(r"공동조사기관명\s*(.*?)\s*조사지역", t)
    span = grab(r"조사일시\s*(.+?)\s*조사일수", t)
    days = sorted(set(re.findall(r"\d{4}-\d{2}-\d{2}", span)))
    rec["dates"] = [days[0], days[-1]] if days else []
    rec["target"] = grab(r"조사대상\s*(.+?)\s+표본의 크기", t)
    m = re.search(r"표본의 크기.*?전체\s+(\d+)\s+(\d+)", t)
    rec["n"] = int(m.group(1)) if m else None
    rec["methods"] = [{"method": a.strip(), "share": float(b)}
                      for a, b in re.findall(r"조사방법 \d ([가-힣A-Za-z][가-힣A-Za-z ()/·]*?) (\d+(?:\.\d+)?) %", t)]
    m = re.search(r"전체 접촉률\s*([\d.]+)%\s*전체 응답률\s*([\d.]+)%", t)
    rec["contact"], rec["response"] = (float(m.group(1)), float(m.group(2))) if m else (None, None)
    moe = grab(r"표본오차\s*(.+?)\s+여론조사결과 공표", t)
    rec["moe_text"] = moe
    rec["moe"] = float(grab(r"±\s*([\d.]+)", moe) or 0) or None
    rec["media"] = grab(r"공표·보도 매체명\s*(.+?)\s+최초 공표", t)
    m = re.search(r"최초 공표·보도 지정일시\s*(\d{4}-\d{2}-\d{2})\s*(\d{2})\s*시\s*(\d{2})\s*분", t)
    rec["published"] = f"{m.group(1)}T{m.group(2)}:{m.group(3)}:00+09:00" if m else None
    cut = body.find("결과분석 자료")
    files = []
    for fm in re.finditer(r"view\('([^']+)',\s*'([^']+)',\s*'(B\d+)',\s*'([^']+)'\);\"\s*>\s*([^<]+?)\s*</a>", body):
        url = f"{NESDC}/portal/cmm/fms/FileDown.do?atchFileId={fm.group(1)}&fileSn={fm.group(2)}&bbsId={fm.group(3)}&bbsKey={fm.group(4)}"
        kind = "result" if cut >= 0 and fm.start() > cut else "questionnaire"
        files.append({"kind": kind, "name": htmlmod.unescape(fm.group(5)).strip(), "url": url})
    rec["files"] = files
    return rec


def run_registry(state: dict, pages: int, deep: bool = False) -> dict:
    data = load("registry.json", {"schema": 1, "polls": []})
    have = {p["ntt"]: p for p in data["polls"]}
    pending = state.setdefault("registry_pending", {})
    added = 0
    for page in range(1, pages + 1):
        try:
            rows = list_registry(page)
        except RuntimeError as exc:
            log("registry list stopped:", exc)
            break
        if not rows:
            break
        fresh = 0
        for row in rows:
            if deep and row["area"] != "전국" and row["ntt"] not in have:
                continue  # 과거로 깊게 받을 때는 전국 조사만(기관별 추이에 쓰는 것) 상세를 연다
            old = have.get(row["ntt"])
            if old and (old.get("files") and any(f["kind"] == "result" for f in old["files"]) or old.get("final")):
                continue
            try:
                rec = parse_detail(fetch(REG_VIEW.format(ntt=row["ntt"])), row["ntt"])
            except RuntimeError as exc:
                log("registry detail skipped:", exc)
                continue
            rec.update({"registered": row["registered"], "area": row["area"], "list_title": row["title"],
                        "method_short": row["method"], "frame": row["frame"]})
            rec["agency"] = rec["agency"] or row["agency"]
            rec["client"] = rec["client"] or row["client"]
            # 결과분석 자료는 공표 24~48시간 뒤에 붙는다. 열흘이 지나도 없으면 더 묻지 않는다.
            if not any(f["kind"] == "result" for f in rec["files"]):
                reg_day = date.fromisoformat(row["registered"]) if re.match(r"\d{4}-\d{2}-\d{2}$", row["registered"]) else date.today()
                rec["final"] = (date.today() - reg_day).days > 10
            have[row["ntt"]] = rec
            added += 1
            fresh += 1
        if not fresh and page > 2 and not deep:
            break
    polls = sorted(have.values(), key=lambda p: p["ntt"], reverse=True)[:REGISTRY_KEEP]
    data = {"schema": 1, "source": {"name": "중앙선거여론조사심의위원회 여론조사결과 등록현황",
                                    "url": REG_LIST + "?menuNo=200467"},
            "updated": now_kst(), "count": len(polls), "polls": polls}
    save("registry.json", data)
    log(f"registry: {added} new/updated, {len(polls)} kept")
    pending.clear()
    return data


# ── weekly key data (B0000025) ───────────────────────────────────────────────────

def list_weekly(page: int) -> list[dict]:
    body = fetch(WEEK_LIST + "?" + urlencode({"menuNo": "200500", "pageIndex": str(page)}))
    rows = []
    for m in re.finditer(r'<p class="row tr">([\s\S]*?)</p>', body):
        block = m.group(1)
        ntt = re.search(r"nttId=(\d+)", block)
        file = re.search(r'href="(/portal/cmm/fms/FileDown\.do\?[^"]+)"', block)
        cols = [flat(c) for c in re.findall(r'<span class="col[^"]*">([\s\S]*?)</span>', block)]
        if ntt and len(cols) >= 4:
            rows.append({"ntt": int(ntt.group(1)), "title": cols[1], "posted": cols[3],
                         "file": NESDC + htmlmod.unescape(file.group(1)) if file else None})
    return rows


def week_period(text: str) -> list[str]:
    m = re.search(r"등록기간\s*:?\s*(\d{4})\.(\d{2})\.(\d{2})\.?\s*~\s*(\d{4})\.(\d{2})\.(\d{2})", text)
    return [f"{m.group(1)}-{m.group(2)}-{m.group(3)}", f"{m.group(4)}-{m.group(5)}-{m.group(6)}"] if m else []


def run_weekly(state: dict, pages: int, limit: int, registry: dict, deep: bool = False) -> None:
    data = load("weekly.json", {"schema": 1, "weeks": []})
    weeks = {w["ntt"]: w for w in data["weeks"]}
    done = state.setdefault("weekly_done", {})
    failed = state.setdefault("weekly_failed", {})
    by_reg = {p["reg"]: p for p in registry.get("polls", []) if p.get("reg")}
    todo = []
    for page in range(1, pages + 1):
        try:
            rows = list_weekly(page)
        except RuntimeError as exc:
            log("weekly list stopped:", exc)
            break
        if not rows:
            break
        todo += [r for r in rows if str(r["ntt"]) not in done and str(r["ntt"]) not in failed and r["file"]]
        if not deep and all(str(r["ntt"]) in done for r in rows):
            break
    for row in todo[:limit]:
        try:
            blob = fetch(row["file"], binary=True)
        except RuntimeError as exc:
            log("weekly file skipped:", exc)
            continue
        if not blob.startswith(b"%PDF"):
            # 어떤 주는 목록 첨부가 누적 엑셀이고 PDF는 본문 두 번째 첨부다 — 글을 열어 .pdf 첨부를 찾는다.
            try:
                view = fetch(WEEK_VIEW.format(ntt=row["ntt"]))
                m = re.search(r'href="(/portal/cmm/fms/FileDown.do?[^"]+)"[^>]*>s*(?:<[^>]+>s*)*[^<]*?.pdf', view)
                if m:
                    row["file"] = NESDC + htmlmod.unescape(m.group(1))
                    blob = fetch(row["file"], binary=True)
            except RuntimeError as exc:
                log("weekly view skipped:", exc)
        if not blob.startswith(b"%PDF"):
            failed[str(row["ntt"])] = "not a pdf"
            continue
        with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
            tmp.write(blob)
            tmp.flush()
            parsed = read_weekly(pdf_pages(Path(tmp.name)))
            text = pdf_text(Path(tmp.name))
        if not parsed:
            failed[str(row["ntt"])] = "table not found"
            log("weekly: no table in", row["title"])
            continue
        parties = parsed["parties"]
        polls = []
        for r in parsed["rows"]:
            if len(r["values"]) != len(parties):
                continue
            reg = by_reg.get(r["reg"], {})
            polls.append({"reg": r["reg"], "agency": reg.get("agency"), "client": reg.get("client"),
                          "dates": reg.get("dates") or [], "n": r["n"], "contact": r["contact"], "response": r["response"],
                          "moe": r["moe"], "raw": r["raw"], "values": r["values"],
                          "url": reg.get("url")})
        weeks[row["ntt"]] = {"ntt": row["ntt"], "title": row["title"], "posted": row["posted"],
                             "period": week_period(text), "parties": parties, "polls": polls,
                             "url": WEEK_VIEW.format(ntt=row["ntt"]), "file": row["file"]}
        done[str(row["ntt"])] = date.today().isoformat()
    # fill agency/client for weeks parsed before the registry knew the poll
    for w in weeks.values():
        prev_org = ""
        for p in w["polls"]:
            reg = by_reg.get(p["reg"])
            if reg and not p.get("agency"):
                p.update({"agency": reg.get("agency"), "client": reg.get("client"), "dates": reg.get("dates") or [], "url": reg.get("url")})
            p["org"] = weekly_org(p, prev_org)
            prev_org = p["org"]
    out = sorted(weeks.values(), key=lambda w: w["ntt"], reverse=True)
    save("weekly.json", {"schema": 1, "source": {"name": "중앙선거여론조사심의위원회 선거여론조사결과 주요 데이터",
                                                 "url": WEEK_LIST + "?menuNo=200500"},
                         "updated": now_kst(), "count": len(out), "weeks": out})
    log(f"weekly: {len(out)} weeks ({len(todo[:limit])} fetched, {len(todo) - min(len(todo), limit)} left)")


# ── tracked series (result PDFs) ─────────────────────────────────────────────────

GROUPS = [
    ("party", {"더불어민주당", "국민의힘", "조국혁신당", "진보당", "개혁신당", "그 외 정당", "기타 정당", "무당층(없음+모름)", "무당층", "없음", "지지정당 없음"}),
    ("ideology", {"진보", "중도", "보수"}),
    ("approval", {"긍정", "부정"}),
    ("gender", {"남성", "여성", "남자", "여자"}),
    ("age", {"18~29세", "20대", "30대", "40대", "50대", "60대", "70세 이상", "60세 이상"}),
]


def tag_rows(rows: list[dict]) -> list[dict]:
    out, prev = [], "region"
    for row in rows:
        label = row["label"]
        group = "total" if label == "전체" else next((g for g, names in GROUPS if label in names), None)
        if group is None:
            group = prev if label in ("모름", "기타", "모름/무응답") else "region"
        prev = group if group != "total" else prev
        out.append({**row, "group": group})
    return out


def round_label(files: list[dict], rec: dict) -> str:
    for f in files:
        m = re.search(r"\((\d{2})년\s*(\d+)차\)", f["name"])
        if m:
            return f"{m.group(1)}년 {m.group(2)}차"
    return ""


def parse_result_pdf(blob: bytes) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        tmp.write(blob)
        tmp.flush()
        pages = pdf_pages(Path(tmp.name))
    out = {}
    approval = find_table(pages, APPROVAL_TITLE)
    if approval:
        cols = approval["columns"]
        pos = next((i for i, c in enumerate(cols) if "긍정" in c), None)
        neg = next((i for i, c in enumerate(cols) if "부정" in c), None)
        dk = max((i for i, c in enumerate(cols) if "모름" in c), default=None)
        if pos is not None and neg is not None:
            out["approval"] = {"columns": cols, "pos": pos, "neg": neg, "dk": dk, "rows": tag_rows(approval["rows"])}
    cand = find_table(pages, CANDIDATE_TITLE)
    if cand and len(cand["columns"]) >= 3 and all(cand["columns"]):
        out["candidates"] = {"columns": cand["columns"], "rows": tag_rows(cand["rows"])}
    return out


def run_series(state: dict, pages: int, limit: int) -> None:
    for spec in SERIES:
        path = f"series/{spec['id']}.json"
        data = load(path, {"schema": 1, "rounds": []})
        rounds = {r["ntt"]: r for r in data["rounds"]}
        done = state.setdefault("series_done", {}).setdefault(spec["id"], {})
        found = []
        for page in range(1, pages + 1):
            try:
                rows = list_registry(page, {"searchCnd": "2", "searchWrd": spec["client"]})
            except RuntimeError as exc:
                log("series list stopped:", exc)
                break
            if not rows:
                break
            # 같은 의뢰자의 지역 조사(예: 지방선거 선거구 조사)는 전국 정례조사와 섞지 않는다.
            found += [r for r in rows if spec["agency"] in r["agency"] and r["area"] == "전국" and str(r["ntt"]) not in done]
            if all(str(r["ntt"]) in done for r in rows if spec["agency"] in r["agency"]) and page > 1:
                break
        fetched = 0
        for row in found:
            if fetched >= limit:
                break
            try:
                rec = parse_detail(fetch(REG_VIEW.format(ntt=row["ntt"])), row["ntt"])
            except RuntimeError as exc:
                log("series detail skipped:", exc)
                continue
            result = next((f for f in rec["files"] if f["kind"] == "result" and f["name"].lower().endswith(".pdf")), None)
            if not result:
                reg_day = date.fromisoformat(row["registered"]) if re.match(r"\d{4}-\d{2}-\d{2}$", row["registered"]) else date.today()
                if (date.today() - reg_day).days > 10:
                    done[str(row["ntt"])] = "no-result"
                continue
            fetched += 1
            try:
                blob = fetch(result["url"], binary=True, timeout=120)
            except RuntimeError as exc:
                log("series file skipped:", exc)
                continue
            parsed = parse_result_pdf(blob) if blob.startswith(b"%PDF") else {}
            if not parsed:
                done[str(row["ntt"])] = "unparsed"
                log("series: nothing readable in", result["name"])
                continue
            rounds[row["ntt"]] = {"ntt": row["ntt"], "reg": rec["reg"], "round": round_label(rec["files"], rec), "region": rec["region"],
                                  "dates": rec["dates"], "published": rec["published"], "n": rec["n"],
                                  "methods": rec["methods"], "contact": rec["contact"], "response": rec["response"],
                                  "moe": rec["moe"], "agency": rec["agency"], "client": rec["client"],
                                  "url": rec["url"], "report": {"name": result["name"], "url": result["url"]}, **parsed}
            done[str(row["ntt"])] = date.today().isoformat()
        for r in rounds.values():
            r["round"] = round_label([r["report"]], r) or r.get("round", "")
        out = sorted((r for r in rounds.values() if str(r.get("region", "전국")).startswith("전국")),
                     key=lambda r: (r.get("dates") or [""])[-1])
        save(path, {"schema": 1, "id": spec["id"], "name": spec["name"], "client": spec["client"], "agency": spec["agency"],
                    "source": {"name": "중앙선거여론조사심의위원회 여론조사결과 등록현황(결과분석 자료)",
                               "url": REG_LIST + "?menuNo=200467&searchCnd=2&searchWrd=" + quote(spec["client"])},
                    "updated": now_kst(), "count": len(out), "rounds": out})
        log(f"series {spec['id']}: {len(out)} rounds, {fetched} reports read")


# ── Gallup Korea: presidents by quarter + weekly headline ────────────────────────

PRES_ROW = re.compile(r"^\s*(\d{2})대\s+(\S+)\s+긍정\s+(.+)$")
NEG_ROW = re.compile(r"^\s*(\d{4})-(\d{4})\s+부정\s+(.+)$")


def parse_presidents(text: str) -> list[dict]:
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if "역대 대통령 직무 수행 평가" in l), None)
    if start is None:
        return []
    out = []
    for i in range(start, min(start + 60, len(lines) - 1)):
        m = PRES_ROW.match(lines[i])
        n = NEG_ROW.match(lines[i + 1])
        if not (m and n):
            continue
        pos = [None if v == "-" else int(v) for v in m.group(3).split()]
        neg = [None if v == "-" else int(v) for v in n.group(3).split()]
        if len(pos) != len(neg) or len(pos) > 20:
            continue
        out.append({"term": int(m.group(1)), "name": m.group(2), "years": [int(n.group(1)), int(n.group(2))],
                    "quarters": [{"year": q // 4 + 1, "q": q % 4 + 1, "pos": p, "neg": g} for q, (p, g) in enumerate(zip(pos, neg))]})
    return out


def run_gallup(state: dict) -> None:
    data = load("presidents.json", {"schema": 1, "presidents": [], "weekly": []})
    try:
        listing = fetch(GALLUP + "report.asp", encoding="cp949", timeout=90)
    except RuntimeError as exc:
        log("gallup list stopped:", exc)
        return
    reports = []
    for t in re.finditer(r"(?:seqNo=|fn_viewContents\(')(\d+)[^>]*>\s*데일리 오피니언 제(\d+)호\s*\((\d{4})년 (\d+)월 (\d)주\)", listing):
        if int(t.group(1)) not in [r[0] for r in reports]:
            reports.append((int(t.group(1)), int(t.group(2)), f"{t.group(3)}년 {t.group(4)}월 {t.group(5)}주"))
    if not reports:
        log("gallup: no daily opinion on the list page")
        return
    weekly = {w["issue"]: w for w in data.get("weekly", [])}
    latest_pdf = None
    for seq, issue, label in sorted(reports, reverse=True):
        if issue in weekly and latest_pdf:
            continue
        try:
            page = fetch(f"{GALLUP}reportContent.asp?seqNo={seq}", encoding="cp949", timeout=90)
        except RuntimeError as exc:
            log("gallup report skipped:", exc)
            continue
        text = flat(page)
        m = re.search(r"직무 평가\]\s*'잘하고 있다'\s*(\d+)%,\s*'잘못하고 있다'\s*(\d+)%", text)
        period = re.search(r"조사기간\s*:\s*(\d{4})년\s*(\d+)월\s*(\d+)\s*~\s*(?:(\d+)월\s*)?(\d+)일", text)
        if m:
            end_month = period.group(4) or period.group(2) if period else None
            weekly[issue] = {"issue": issue, "label": label, "pos": int(m.group(1)), "neg": int(m.group(2)),
                             "dates": [f"{period.group(1)}-{int(period.group(2)):02d}-{int(period.group(3)):02d}",
                                       f"{period.group(1)}-{int(end_month):02d}-{int(period.group(5)):02d}"] if period else [],
                             "url": f"{GALLUP}reportContent.asp?seqNo={seq}"}
        pdf = re.search(r'href="(https?://www\.gallup\.co\.kr/dir/GallupKoreaDaily/[^"]+\.pdf)"', page)
        if pdf and not latest_pdf:
            latest_pdf = (pdf.group(1), issue, label, seq)
    presidents = data.get("presidents", [])
    basis = data.get("basis")
    if latest_pdf and state.get("gallup_pdf") != latest_pdf[0]:
        try:
            blob = fetch(latest_pdf[0].replace("(", "%28").replace(")", "%29"), binary=True, timeout=120)
            with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
                tmp.write(blob)
                tmp.flush()
                parsed = parse_presidents(pdf_text(Path(tmp.name)))
            if len(parsed) >= 5:
                presidents = parsed
                basis = {"issue": latest_pdf[1], "label": latest_pdf[2], "pdf": latest_pdf[0],
                         "url": f"{GALLUP}reportContent.asp?seqNo={latest_pdf[3]}"}
                state["gallup_pdf"] = latest_pdf[0]
            else:
                log("gallup: quarterly table not found in", latest_pdf[0])
        except RuntimeError as exc:
            log("gallup pdf skipped:", exc)
    save("presidents.json", {
        "schema": 1, "updated": now_kst(), "basis": basis, "presidents": presidents,
        "weekly": sorted(weekly.values(), key=lambda w: w["issue"]),
        "source": {"name": "한국갤럽 데일리 오피니언 — 역대 대통령 직무 수행 평가", "url": GALLUP + "report.asp"},
        "notes": ["질문: 요즘 ○○○ 대통령이 대통령으로서의 직무를 잘 수행하고 있다고 보십니까, 잘못 수행하고 있다고 보십니까?(2점 척도, 재질문 1회)",
                  "1988~2011년은 분기 내 여러 조사 결과의 중위수, 2012년 이후는 데일리 오피니언 매주 조사의 분기별 평균(한국갤럽 기준).",
                  "재임 연차별 1분기: 13~18대(2월 취임) 1~3월, 19·20대(5월 취임) 4~6월, 21대(6월 취임) 7~9월.",
                  "'-'(조사 없음)과 탄핵·직무 정지 이후 분기는 비워 둔다."]})


# ── National Assembly (NewsBoard politicians branch) ─────────────────────────────

def run_assembly(state: dict, refresh_days: int) -> None:
    try:
        index = json.loads(fetch(NEWS_RAW + "index.json", timeout=120))
    except (RuntimeError, ValueError) as exc:
        log("assembly index stopped:", exc)
        return
    current = [m for m in (index.get("current") if isinstance(index.get("current"), list) else index.get("people") or [])
               if isinstance(m, dict) and m.get("current")]
    if not current:
        current = [m for m in index.get("people", []) if m.get("current")]
    data = load("assembly.json", {"schema": 1, "members": []})
    old = {m["id"]: m for m in data.get("members", [])}
    checked = state.setdefault("assembly_checked", {})
    cutoff = (date.today() - timedelta(days=refresh_days)).isoformat()
    members = []
    for row in sorted(current, key=lambda r: r["id"]):
        mid = row["id"]
        rec = old.get(mid)
        if rec is None or checked.get(mid, "") < cutoff:
            try:
                person = json.loads(fetch(NEWS_RAW + f"people/{mid}.json", timeout=60))
                rec = member_row(row, person)
                checked[mid] = date.today().isoformat()
            except (RuntimeError, ValueError) as exc:
                log("assembly member kept from last run:", mid, exc)
                rec = rec or member_row(row, {})
        members.append(rec)
    save("assembly.json", {"schema": 1, "updated": now_kst(), "age": 22, "count": len(members), "members": members,
                           "source": {"name": "열린국회정보 국회의원·의안·본회의 표결 API, 국회공보 재산공개 (렛츠뉴스 뉴스보드 정리본)",
                                      "url": ASSEMBLY_SRC, "mirror": "https://github.com/pyw31337/news/tree/politicians"},
                           "policy": "재산은 본인 신고 총액·연도만 공개(policy/tiers.json limited). 가족별 내역·범죄 기록은 공개하지 않는다."})
    log(f"assembly: {len(members)} current members")


def member_row(row: dict, person: dict) -> dict:
    bills = person.get("bills") or {}
    votes = person.get("votes") or {}
    v22 = (votes.get("summary") or {}).get("22") or {}
    dissent = [d for d in votes.get("dissent") or [] if str(d.get("age")) == "22"]
    assets = [{"year": a.get("year"), "date": a.get("date"), "total": a.get("total"), "kind": a.get("kind"), "url": a.get("url")}
              for a in (person.get("assets") or {}).get("records") or [] if isinstance(a.get("total"), (int, float))]
    recent = sorted(bills.get("recent") or [], key=lambda b: b.get("date") or "", reverse=True)[:5]
    return {
        "id": row["id"], "name": row.get("name"), "hanja": row.get("hanja"), "party": row.get("party"),
        "district": row.get("district"), "reelect": row.get("reelect"), "ages": row.get("ages") or [],
        "birth_year": (row.get("birth") or "")[:4] or None, "photo": row.get("photo"), "photo_local": row.get("photo_local"),
        "committees": person.get("committees"), "switches": row.get("switches") or 0,
        "bills": {"lead": bills.get("lead_count", row.get("lead")), "co": bills.get("co_count", row.get("co")),
                  "passed": bills.get("passed", row.get("passed")), "by_result": bills.get("by_result") or {},
                  "recent": [{k: b.get(k) for k in ("name", "date", "result", "url")} for b in recent]},
        "votes": {"22": {k: v22.get(k, 0) for k in ("찬성", "반대", "기권", "불참")}, "count": votes.get("count"),
                  "dissent": len(dissent), "dissent_recent": [{k: d.get(k) for k in ("name", "date", "vote", "id")} for d in dissent[:3]]},
        "assets": assets[-8:],
        "news": row.get("news"),
        "source": f"https://open.assembly.go.kr/portal/assm/search/memberSchPage.do",
    }



# ── 여러 조사기관: 결과분석 PDF에서 국정 평가·차기 적합도를 읽는다 ───────────────────
# 등록현황(registry.json)의 전국 조사마다 결과분석 PDF를 한 번 받아, 기관 형식과 무관한 교차표 읽기
# (poll_pdf.find_tables)로 '전체' 행을 찾는다. 열 이름으로 긍정/부정 합계를 고르고, 합이 맞지 않으면 버린다.
ORGS = [
    ("한국갤럽", r"갤럽"), ("리얼미터", r"리얼미터"), ("여론조사꽃", r"여론조사꽃"),
    ("코리아정보리서치", r"코리아정보리서치"), ("미디어토마토", r"미디어토마토|뉴스토마토"),
    ("KSOI", r"케이에스오아이|한국사회여론연구소|KSOI"), ("조원씨앤아이", r"조원씨앤아이"),
    ("여론조사공정", r"여론조사공정"), ("비전코리아", r"비전코리아|올리서치"), ("한길리서치", r"한길리서치"),
    ("에브리리서치", r"에브리리서치"), ("리서치뷰", r"리서치뷰"), ("리서치웰", r"리서치웰"),
    ("에이스리서치", r"에이스리서치"), ("에스티아이", r"에스티아이"), ("피앰아이", r"피앰아이|PMI"),
    ("KOPRA", r"KOPRA"), ("모노리서치", r"모노커뮤니케이션즈|모노리서치"),
    ("한국리서치", r"한국리서치"), ("엠브레인퍼블릭", r"엠브레인"), ("코리아리서치", r"코리아리서치인"), ("입소스", r"입소스"),
    ("케이스탯리서치", r"케이스탯"),
]
NBS_MEMBERS = ("한국리서치", "엠브레인", "코리아리서치", "케이스탯")


def weekly_org(p: dict, prev_org: str) -> str:
    """주간 표의 기관명. 한 기관이 그 주에 조사를 둘 이상 냈으면 PDF에서 기관 칸이 합쳐져 원문이 날짜로 시작한다 — 앞 행 기관을 잇는다."""
    raw = (p.get("raw") or "").strip()
    org = org_of(p.get("agency") or "", p.get("client") or "", raw)
    if org:
        return org
    if re.match(r"^\d", raw) or not raw:
        return prev_org
    if re.match(r"^[A-Z]{2,5}\s", raw) and prev_org:  # 기관 칸이 합쳐지고 의뢰자(JTBC 등)만 남은 행
        return prev_org
    return re.sub(r"^\(주\)|^㈜|^주식회사\s*", "", raw.split()[0])


def org_of(*texts: str) -> str:
    """조사기관 문자열(등록현황·주간 표 원문·파일명)을 짧은 기관명으로. 4사 공동 전국지표조사는 'NBS'."""
    text = " ".join(t for t in texts if t)
    if "NBS" in text or sum(1 for m in NBS_MEMBERS if m in text) >= 2:
        return "NBS"
    for name, pat in ORGS:
        if re.search(pat, text):
            return name
    return ""


APPROVAL_ANY = re.compile(r"(국정|직무)\s*(운영|수행)|(국정|직무)\s*(평가|지지도|지지율)|대통령\s*(직무|국정)")
APPROVAL_SKIP = re.compile(r"이유|분야|전망|기대|잘한\s*점|잘못한\s*점|영향|표본|신뢰구간|오차|추이|그림|도표|방향|과제|목차|[·.]{6,}")
CAND_ANY = re.compile(r"(차기|다음).{0,12}(대통령|대선|대권)|대선\s*(후보|주자)\s*(적합|선호|지지)|대권\s*(주자|후보)|대통령\s*(후보|감)\s*(적합|선호|지지)")
CAND_SKIP = re.compile(r"이유|그림|추이|도표|양자|가상\s*대결|대결|[·.]{6,}")
POS_KEYS = ("긍정", "①+②", "(1)+(2)", "1+2", "T2", "잘함")
NEG_KEYS = ("부정", "③+④", "(3)+(4)", "3+4", "B2", "잘못함", "못함")
NOT_A_NAME = re.compile(r"없[음다]|모름|모르|기타|그\s*외|이외|부동층|무응답|다른|계$|합계|적합후보")


def _pick(cols: list[str], keys, avoid=()) -> int | None:
    for i, c in enumerate(cols):
        c2 = c.replace(" ", "")
        if any(k in c2 for k in keys) and not any(a in c2 for a in avoid):
            return i
    return None


def approval_from(table: dict) -> dict | None:
    cols = table["columns"]
    total = table["rows"][0]["values"]
    pos = _pick(cols, POS_KEYS, ("부정",))
    neg = _pick(cols, NEG_KEYS, ("긍정",))
    if pos is None or neg is None:  # 한국갤럽형: '잘하고 있다' / '잘못하고 있다' 두 칸이 곧 합계
        pos = next((i for i, c in enumerate(cols) if re.search(r"잘하고있다$", c.replace(" ", "")) and not re.search(r"매우|아주|다소|대체로|편|①|②", c)), None)
        neg = next((i for i, c in enumerate(cols) if re.search(r"잘못하고있다$", c.replace(" ", "")) and not re.search(r"매우|아주|다소|대체로|편|③|④", c)), None)
    if pos is None or neg is None or pos == neg:
        return None
    p, n = total[pos], total[neg]
    if p is None or n is None or not (84 <= p + n <= 100.6):
        return None  # 모름이 16%를 넘으면 국정 평가가 아니라 기대·전망 같은 다른 문항일 가능성이 크다
    dk_i = max((i for i, c in enumerate(cols) if re.search(r"모름|모르겠|유보|무응답", c) and i not in (pos, neg)), default=None)
    dk = total[dk_i] if dk_i is not None else None
    if dk is None or dk > 30 or abs(p + n + dk - 100) > 1.6:
        dk = round(max(0.0, 100 - p - n), 1)
    seg = {}
    for row in table["rows"][1:]:
        lab = row["label"].replace(" ", "")
        key = ("중도층" if re.search(r"^(성향별|이념성향|이념)?중도(층|적)?$", lab) else
               "무당층" if re.search(r"무당|지지정당없|^없음(/모름)?(/무응답)?$", lab) else "")
        if key and key not in seg and row["values"][pos] is not None and row["values"][neg] is not None:
            seg[key] = [row["values"][pos], row["values"][neg]]
    return {"pos": p, "neg": n, "dk": dk, "seg": seg, "q": re.sub(r"\s+", " ", table.get("title", ""))[:90]}


def _clean_name(col: str, known: set[str]) -> str:
    c = re.sub(r"[①-⑳%\s()\[\]?:.,*★·\-]|단위", "", col)
    for size in (4, 3, 2):
        if len(c) >= size and c[-size:] in known:
            return c[-size:]
    m = re.search(r"([가-힣]{2,3})$", c)
    return m.group(1) if m else ""


def candidates_from(table: dict, known: set[str]) -> list[dict] | None:
    total = table["rows"][0]["values"]
    out = []
    for col, v in zip(table["columns"], total):
        if v is None or NOT_A_NAME.search(col.replace(" ", "")[-8:]):
            continue
        name = _clean_name(col, known)
        if name and name in known:
            out.append({"name": name, "v": v})
    if len(out) < 3 or sum(x["v"] for x in out) > 100.5:
        return None
    return sorted(out, key=lambda x: -x["v"])


def parse_org_pdf(blob: bytes, known: set[str]) -> dict:
    from poll_pdf import find_tables  # noqa: E402 — 같은 모듈, 지연 import 로 테스트에서 바꿔 끼우기 쉽게
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        tmp.write(blob)
        tmp.flush()
        pages = pdf_pages(Path(tmp.name))
    out = {}
    for table in find_tables(pages, APPROVAL_ANY, APPROVAL_SKIP):
        a = approval_from(table)
        if a:
            out["approval"] = a
            break
    for table in find_tables(pages, CAND_ANY, CAND_SKIP):
        c = candidates_from(table, known)
        if c:
            out["candidates"] = c
            out["candidates_q"] = re.sub(r"\s+", " ", table.get("title", ""))[:90]
            break
    return out


def known_names() -> set[str]:
    names = set(EXTRA_NAMES)
    for m in load("assembly.json", {"members": []}).get("members", []):
        names.add(m["name"])
    for p in load("presidents.json", {"presidents": []}).get("presidents", []):
        names.add(p["name"])
    return names


# 국회의원이 아닌 주요 대선 주자(지자체장·전직 등). 이름이 여기 또는 현직 의원 명단에 있어야 후보 열로 인정한다.
EXTRA_NAMES = ["오세훈", "한동훈", "조국", "김부겸", "김동연", "홍준표", "유승민", "안철수", "원희룡", "이낙연", "김문수",
               "이진숙", "김두관", "강훈식", "추미애", "송영길", "김경수", "우원식", "박형준", "이준석", "장동혁", "정청래",
               "김민석", "나경원", "조경태", "안철수", "유정복", "박주민", "임종석", "이철우", "김영록", "강기정", "황교안",
               "전한길", "고민정", "조희대", "이언주", "윤희숙", "주호영", "권영세", "김태흠", "박지원", "정원오"]


def run_orgpolls(state: dict, limit: int) -> None:
    registry = load("registry.json", {"polls": []})
    data = load("orgpolls.json", {"schema": 1, "polls": []})
    have = {p["ntt"]: p for p in data["polls"]}
    done = state.setdefault("orgpolls_done", {})
    known = known_names()
    todo = [p for p in registry["polls"] if p.get("area") == "전국" and str(p["ntt"]) not in done
            and str(p.get("region") or "전국").startswith("전국")  # 목록엔 '전국'이어도 호남권 등 권역 조사는 뺀다
            and any(f["kind"] == "result" and f["name"].lower().endswith(".pdf") for f in p.get("files", []))]
    todo.sort(key=lambda p: p["ntt"], reverse=True)
    read = 0
    for p in todo[:limit]:
        f = next(f for f in p["files"] if f["kind"] == "result" and f["name"].lower().endswith(".pdf"))
        try:
            blob = fetch(f["url"], binary=True, timeout=120)
        except RuntimeError as exc:
            log("orgpolls file skipped:", exc)
            continue
        read += 1
        if not blob.startswith(b"%PDF"):
            done[str(p["ntt"])] = "not-pdf"
            continue
        try:
            parsed = parse_org_pdf(blob, known)
        except Exception as exc:  # noqa: BLE001 — 한 파일의 이상한 형식이 전체를 멈추지 않게
            log("orgpolls parse error:", p["ntt"], repr(exc))
            parsed = {}
        done[str(p["ntt"])] = date.today().isoformat() if parsed else "unparsed"
        if not parsed:
            continue
        have[p["ntt"]] = {"ntt": p["ntt"], "reg": p.get("reg"), "org": org_of(p.get("agency", ""), p.get("client", ""), f["name"]),
                          "agency": p.get("agency"), "client": p.get("client"), "dates": p.get("dates"), "n": p.get("n"),
                          "method": p.get("method_short") or "", "moe": p.get("moe"), "response": p.get("response"),
                          "url": p["url"], "report": {"name": f["name"], "url": f["url"]}, **parsed}
    polls = sorted(have.values(), key=lambda r: ((r.get("dates") or [""])[-1], r["ntt"]))
    orgs = sorted({r["org"] for r in polls if r["org"]})
    save("orgpolls.json", {"schema": 1, "source": {"name": "중앙선거여론조사심의위원회 여론조사결과 등록현황(조사기관별 결과분석 자료)",
                                                   "url": REG_LIST + "?menuNo=200467"},
                           "updated": now_kst(), "count": len(polls), "orgs": orgs, "polls": polls})
    status = {}
    for v in done.values():
        k = v if v in ("unparsed", "not-pdf") else "parsed"
        status[k] = status.get(k, 0) + 1
    log(f"orgpolls: {len(polls)} polls from {len(orgs)} orgs, {read} reports read, status {status}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="registry,weekly,series,gallup,assembly,orgpolls")
    ap.add_argument("--backfill", action="store_true", help="과거 글까지 깊게 받는다(처음 한 번)")
    ap.add_argument("--registry-pages", type=int, default=None)
    ap.add_argument("--weekly-limit", type=int, default=None)
    ap.add_argument("--series-limit", type=int, default=None)
    ap.add_argument("--orgpolls-limit", type=int, default=None)
    ap.add_argument("--assembly-refresh-days", type=int, default=7)
    ap.add_argument("--retry-failed", action="store_true", help="읽지 못해 건너뛴 PDF를 다시 시도(파서를 고친 뒤)")
    args = ap.parse_args()
    only = set(args.only.split(","))
    OUT.mkdir(parents=True, exist_ok=True)
    state = load("state.json", {"schema": 1})
    if args.retry_failed:
        state.pop("weekly_failed", None)
        done = state.get("orgpolls_done", {})
        for key in [k for k, v in done.items() if v == "unparsed"]:
            del done[key]
        for done in state.get("series_done", {}).values():
            for key in [k for k, v in done.items() if v == "unparsed"]:
                del done[key]
    registry = load("registry.json", {"polls": []})
    steps = [
        ("registry", lambda: run_registry(state, args.registry_pages or (30 if args.backfill else 5), args.backfill)),
        ("weekly", lambda: run_weekly(state, 20 if args.backfill else 2, args.weekly_limit or (200 if args.backfill else 10),
                                      load("registry.json", {"polls": []}), args.backfill)),
        ("series", lambda: run_series(state, 16 if args.backfill else 2, args.series_limit or (60 if args.backfill else 6))),
        ("gallup", lambda: run_gallup(state)),
        ("assembly", lambda: run_assembly(state, args.assembly_refresh_days)),
        ("orgpolls", lambda: run_orgpolls(state, args.orgpolls_limit or (400 if args.backfill else 40))),
    ]
    failures = 0
    for name, step in steps:
        if name not in only:
            continue
        try:
            step()
        except Exception as exc:  # noqa: BLE001 — one source failing must not stop the others (RULE #79)
            failures += 1
            log(f"{name} failed:", repr(exc))
    state["updated"] = now_kst()
    save("state.json", state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
