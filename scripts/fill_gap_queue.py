#!/usr/bin/env python3
"""렛츠피플 일일 갭 큐(미해결 인물·기관) 자동 보강기.

규격: pyw31337/all docs/ledger-link-contract.md §5
- 입력: https://raw.githubusercontent.com/pyw31337/lets/main/data/gap-queue/by-owner/people.json
  (파일이 아직 없거나(404) 비어 있으면 오류 없이 정상 종료(exit 0)한다.)
- 우선순위:
  1) 뉴스(news)에서 온 기업·기관(org)
  2) 뮤직(music)에서 온 작사가·작곡가(person)
  3) 그 외 항목은 빈도(count) 내림차순, 최근 관측일(last_seen) 내림차순
- 공식 원천:
  - Wikidata (키 불필요): 인물(P31=Q5) · 기관/기업(P31)
  - 열린국회정보 (ASSEMBLY_KEY, 없으면 로컬 data/official/assembly.json만 참조 후 API 건너뜀)
  - OpenDART (OPENDART_API_KEY 또는 DART_API_KEY, 없으면 로컬 data/evidence/dart_corp_codes.json만 참조 후 API 건너뜀)
- 보수적 동명이인·동명기관 가드:
  - 후보가 2건 이상이거나 맥락과 맞지 않으면 절대 자동 병합하지 않고 review_queue.json 으로 보낸다.
  - 키 값은 절대 로그·출력·파일에 남기지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ledger_publish as lp  # noqa: E402
import orgs as orgs_mod  # noqa: E402

KST = timezone(timedelta(hours=9))
DEFAULT_QUEUE_URL = "https://raw.githubusercontent.com/pyw31337/lets/main/data/gap-queue/by-owner/people.json"
UA = "LetsPeopleGapFiller/1.0 (https://pyw31337.github.io/people/)"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
ASSEMBLY_API = "https://open.assembly.go.kr/portal/openapi/ALLNAMEMBER"
DART_COMPANY_API = "https://opendart.fss.or.kr/api/company.json"

DATA = ROOT / "data"
OUT_DIR = DATA / "gap_queue"
RESOLVED_PATH = OUT_DIR / "resolved.json"
REVIEW_PATH = OUT_DIR / "review_queue.json"

# Wikidata P31(instance of) 값 중 기관·기업으로 인정하는 대표 QID
ORG_INSTANCE_QIDS = {
    "Q43229",    # organization
    "Q4830453",  # business
    "Q783794",   # company
    "Q891723",   # public company
    "Q6881511",  # enterprise
    "Q163740",   # nonprofit organization
    "Q327333",   # government agency
    "Q7278",     # political party
    "Q3918",     # university
    "Q18127",    # record label
    "Q15265344", # broadcaster
    "Q1616075",  # television station
    "Q613142",   # law firm
    "Q22687",    # bank
    "Q15911314", # association
}

MUSIC_KEYWORDS = (
    "작곡", "작사", "음악", "가수", "프로듀서", "편곡", "뮤지션", "싱어송라이터", "밴드", "래퍼", "지휘자", "연주자",
    "composer", "lyricist", "songwriter", "musician", "singer", "record producer", "arranger",
)
NEWS_ORG_KEYWORDS = (
    "기업", "회사", "주식회사", "법인", "그룹", "은행", "증권", "보험", "공사", "공단", "기관", "협회", "재단", "정당", "방송", "언론",
    "company", "corporation", "enterprise", "business", "bank", "organization", "agency", "conglomerate",
)
POLITICS_KEYWORDS = (
    "정치인", "국회의원", "의원", "장관", "시장", "지사", "대통령", "정당", "politician", "member of the national assembly",
)


def _now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def _http_get_json(url: str, timeout: int = 20) -> tuple[int, dict | list | None]:
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(15_000_000).decode("utf-8")
            return resp.status, json.loads(raw)
    except HTTPError as err:
        return err.code, None
    except (URLError, TimeoutError, json.JSONDecodeError, OSError):
        return 0, None


def priority_key(item: dict) -> tuple[int, int, str, str]:
    """우선순위: (1) news의 org, (2) music의 person, (3) count 내림차순, last_seen 내림차순."""
    kind = str(item.get("entity_kind") or item.get("kind") or "").strip().lower()
    src = str(item.get("source_service") or item.get("source") or "").strip().lower()
    if kind == "org" and src == "news":
        tier = 0
    elif kind == "person" and src == "music":
        tier = 1
    elif kind == "org":
        tier = 2
    else:
        tier = 3
    count = int(item.get("count") or 0)
    last_seen = str(item.get("last_seen") or "")
    name = str(item.get("name") or "")
    # last_seen 내림차순을 위해 문자열 반전 대신 음수 날짜 정수 변환
    date_num = int(re.sub(r"\D", "", last_seen[:10]) or "0")
    return (tier, -count, f"{99999999 - date_num:08d}", name)


def load_queue(queue_url: str | None, queue_file: Path | None) -> tuple[str, list[dict]]:
    """갭 큐 로드. 404 또는 비어 있으면 ('missing'|'empty', []) 를 돌려준다."""
    if queue_file is not None:
        if not queue_file.exists():
            return "missing", []
        payload = json.loads(queue_file.read_text(encoding="utf-8"))
    else:
        status, payload = _http_get_json(queue_url or DEFAULT_QUEUE_URL)
        if status == 404:
            return "missing", []
        if status != 200 or not isinstance(payload, dict):
            return f"fetch_error_{status}", []

    items = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(items, list) or not items:
        return "empty", []
    # people 소유 항목만 필터 (owner 미지정이면 포함)
    filtered = [
        it for it in items
        if isinstance(it, dict)
        and str(it.get("name") or "").strip()
        and (not it.get("owner") or str(it.get("owner")).strip() == "people")
    ]
    if not filtered:
        return "empty", []
    return "ok", filtered


def _load_local_dart_index() -> dict[str, list[dict]]:
    """data/evidence/dart_corp_codes.json 을 정규화 회사명 → 목록으로 색인."""
    path = DATA / "evidence" / "dart_corp_codes.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    corps = raw.get("corps") if isinstance(raw, dict) else raw
    if isinstance(corps, dict):
        corps = list(corps.values())
    index: dict[str, list[dict]] = {}
    for row in corps or []:
        if not isinstance(row, dict):
            continue
        cname = str(row.get("corp_name") or row.get("name") or "").strip()
        ccode = str(row.get("corp_code") or "").strip()
        if not cname or not ccode:
            continue
        for variant in {cname, orgs_mod.clean_name(cname)}:
            key = lp.search_text(variant)
            if key:
                index.setdefault(key, []).append({
                    "corp_code": ccode,
                    "corp_name": cname,
                    "stock_code": str(row.get("stock_code") or "").strip(),
                })
    return index


def _load_local_org_candidates() -> dict[str, list[dict]]:
    """data/orgs/candidates.json (기존 원장 조직 목록) 을 정규화 이름으로 색인."""
    path = DATA / "orgs" / "candidates.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    index: dict[str, list[dict]] = {}
    for row in raw.get("orgs") or []:
        oid = str(row.get("id") or "").strip()
        name = str(row.get("name") or "").strip()
        if not oid or not name:
            continue
        key = lp.search_text(name)
        if key:
            index.setdefault(key, []).append({"id": oid, "name": name, "type": row.get("type", "")})
    return index


def _load_local_assembly() -> dict[str, list[dict]]:
    """data/official/assembly.json 의 역대/현직 의원을 이름별로 색인."""
    path = DATA / "official" / "assembly.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    index: dict[str, list[dict]] = {}
    for bucket in ("members_22", "members_all"):
        for row in raw.get(bucket) or []:
            if not isinstance(row, dict):
                continue
            name = str(row.get("HG_NM") or row.get("NAAS_NM") or "").strip()
            code = str(row.get("MONA_CD") or row.get("NAAS_CD") or "").strip()
            if not name or not code:
                continue
            key = lp.search_text(name)
            entry = {
                "code": code,
                "name": name,
                "birth": str(row.get("BTH_DATE") or row.get("BIRDY_DT") or "").strip(),
                "party": str(row.get("POLY_NM") or row.get("PLPT_NM") or "").strip(),
                "units": str(row.get("UNITS") or row.get("GTELT_ERACO") or "").strip(),
            }
            existing = index.setdefault(key, [])
            if not any(e["code"] == code for e in existing):
                existing.append(entry)
    return index


def _search_wikidata(name: str, entity_kind: str, context: str) -> tuple[str, list[dict]]:
    """Wikidata wbsearchentities + wbgetentities 로 후보를 찾고 보수적으로 판정한다.

    반환: (status, candidates)
      status ∈ {"resolved", "ambiguous", "not_found", "error"}
    """
    params = urlencode({
        "action": "wbsearchentities",
        "search": name,
        "language": "ko",
        "uselang": "ko",
        "limit": 8,
        "format": "json",
    })
    status, data = _http_get_json(f"{WIKIDATA_API}?{params}")
    if status != 200 or not isinstance(data, dict):
        return "error", []
    hits = data.get("search") or []
    if not hits:
        return "not_found", []

    qids = [h["id"] for h in hits if isinstance(h, dict) and str(h.get("id", "")).startswith("Q")]
    if not qids:
        return "not_found", []

    get_params = urlencode({
        "action": "wbgetentities",
        "ids": "|".join(qids),
        "props": "labels|aliases|descriptions|claims",
        "languages": "ko|en",
        "format": "json",
    })
    g_status, g_data = _http_get_json(f"{WIKIDATA_API}?{get_params}")
    if g_status != 200 or not isinstance(g_data, dict):
        return "error", []
    entities = g_data.get("entities") or {}

    target_key = lp.search_text(name)
    ctx_lower = (context or "").lower()
    wants_music = any(k in ctx_lower for k in ("작곡", "작사", "음악", "music", "곡", "노래", "앨범"))
    wants_politics = any(k in ctx_lower for k in ("의원", "정치", "국회", "정당", "장관", "시장"))

    matched: list[dict] = []
    for qid in qids:
        ent = entities.get(qid) or {}
        claims = ent.get("claims") or {}
        p31_ids = {
            c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
            for c in claims.get("P31") or []
            if isinstance(c, dict)
        }
        if entity_kind == "person" and "Q5" not in p31_ids:
            continue
        if entity_kind == "org" and ("Q5" in p31_ids or not (p31_ids & ORG_INSTANCE_QIDS)):
            continue

        ko_label = (ent.get("labels", {}).get("ko") or {}).get("value", "")
        en_label = (ent.get("labels", {}).get("en") or {}).get("value", "")
        ko_aliases = [a.get("value", "") for a in ent.get("aliases", {}).get("ko") or []]
        all_names = {lp.search_text(x) for x in [ko_label, en_label, *ko_aliases] if x}
        if target_key not in all_names:
            continue

        ko_desc = (ent.get("descriptions", {}).get("ko") or {}).get("value", "")
        en_desc = (ent.get("descriptions", {}).get("en") or {}).get("value", "")
        desc_combo = f"{ko_desc} {en_desc}".lower()

        score = 50
        if lp.search_text(ko_label) == target_key:
            score += 20
        if entity_kind == "person" and wants_music and any(k in desc_combo for k in MUSIC_KEYWORDS):
            score += 25
        elif entity_kind == "person" and wants_politics and any(k in desc_combo for k in POLITICS_KEYWORDS):
            score += 25
        elif entity_kind == "org" and any(k in desc_combo for k in NEWS_ORG_KEYWORDS):
            score += 20

        matched.append({
            "qid": qid,
            "canonical_id": f"wd-{qid}" if entity_kind == "person" else orgs_mod.org_id(ko_label or name),
            "label": ko_label or en_label or name,
            "description": ko_desc or en_desc,
            "source": "wikidata",
            "score": score,
        })

    if not matched:
        return "not_found", []
    if len(matched) == 1:
        return "resolved", matched
    # 다중 후보: 점수가 압도적으로 하나만 높은 경우(>=25점 차)가 아니면 무조건 ambiguous(수동 검토)
    matched.sort(key=lambda c: -c["score"])
    if matched[0]["score"] >= 85 and (matched[0]["score"] - matched[1]["score"]) >= 25:
        return "resolved", [matched[0]]
    return "ambiguous", matched


def _lookup_dart_org(name: str, local_dart: dict[str, list[dict]], dart_key: str) -> tuple[str, list[dict]]:
    """DART 법인 목록(로컬) + 선택적 OpenDART company.json 조회."""
    key = lp.search_text(orgs_mod.clean_name(name)) or lp.search_text(name)
    cands = local_dart.get(key) or local_dart.get(lp.search_text(name)) or []
    if not cands:
        return "not_found", []
    # 상장사 우선이지만 동명 법인이 여러 개면 모호(ambiguous)로 보냄
    unique_codes = {c["corp_code"]: c for c in cands}
    if len(unique_codes) > 1:
        listed = [c for c in unique_codes.values() if c.get("stock_code")]
        if len(listed) != 1:
            return "ambiguous", [
                {
                    "canonical_id": orgs_mod.org_id(c["corp_name"]),
                    "corp_code": c["corp_code"],
                    "stock_code": c.get("stock_code", ""),
                    "label": c["corp_name"],
                    "source": "dart_local",
                }
                for c in unique_codes.values()
            ]
        picked = listed[0]
    else:
        picked = next(iter(unique_codes.values()))

    rec = {
        "canonical_id": orgs_mod.org_id(picked["corp_name"]),
        "corp_code": picked["corp_code"],
        "stock_code": picked.get("stock_code", ""),
        "label": picked["corp_name"],
        "source": "dart_local",
    }
    if dart_key:
        qs = urlencode({"crtfc_key": dart_key, "corp_code": picked["corp_code"]})
        status, data = _http_get_json(f"{DART_COMPANY_API}?{qs}")
        if status == 200 and isinstance(data, dict) and data.get("status") == "000":
            rec["source"] = "opendart_api"
            if data.get("ceo_nm"):
                rec["ceo"] = str(data["ceo_nm"]).strip()
            if data.get("hm_url"):
                rec["homepage"] = str(data["hm_url"]).strip()
            if data.get("induty_code"):
                rec["induty_code"] = str(data["induty_code"]).strip()
    return "resolved", [rec]


def _lookup_assembly_person(name: str, local_assembly: dict[str, list[dict]], assembly_key: str) -> tuple[str, list[dict]]:
    """열린국회정보 로컬 원장 + 선택적 ALLNAMEMBER API 조회."""
    key = lp.search_text(name)
    cands = list(local_assembly.get(key) or [])
    if not cands and assembly_key:
        qs = urlencode({"KEY": assembly_key, "Type": "json", "pIndex": 1, "pSize": 10, "NAAS_NM": name})
        status, data = _http_get_json(f"{ASSEMBLY_API}?{qs}")
        if status == 200 and isinstance(data, dict):
            blocks = data.get("ALLNAMEMBER") or []
            if len(blocks) >= 2 and isinstance(blocks[1], dict):
                for row in blocks[1].get("row") or []:
                    if lp.search_text(row.get("NAAS_NM")) == key:
                        cands.append({
                            "code": str(row.get("NAAS_CD") or "").strip(),
                            "name": str(row.get("NAAS_NM") or "").strip(),
                            "birth": str(row.get("BIRDY_DT") or "").strip(),
                            "party": str(row.get("PLPT_NM") or "").strip(),
                            "units": str(row.get("GTELT_ERACO") or "").strip(),
                        })
    if not cands:
        return "not_found", []
    if len(cands) == 1:
        c = cands[0]
        return "resolved", [{
            "assembly_code": c["code"],
            "label": c["name"],
            "birth": c.get("birth", ""),
            "party": c.get("party", ""),
            "units": c.get("units", ""),
            "source": "assembly",
        }]
    return "ambiguous", [
        {"assembly_code": c["code"], "label": c["name"], "birth": c.get("birth", ""), "party": c.get("party", ""), "source": "assembly"}
        for c in cands
    ]


def process_items(
    items: list[dict],
    *,
    max_items: int = 100,
    time_budget_sec: int = 1200,
    offline: bool = False,
) -> tuple[dict, dict]:
    """갭 큐 항목을 우선순위대로 처리해 (resolved_payload, review_payload)를 반환한다."""
    started = time.monotonic()
    assembly_key = os.environ.get("ASSEMBLY_KEY", "").strip()
    dart_key = (os.environ.get("OPENDART_API_KEY") or os.environ.get("DART_API_KEY") or "").strip()

    skipped_sources: list[str] = []
    if not assembly_key:
        skipped_sources.append("assembly_api (ASSEMBLY_KEY not set)")
    if not dart_key:
        skipped_sources.append("opendart_api (OPENDART_API_KEY/DART_API_KEY not set)")

    local_orgs = _load_local_org_candidates()
    local_dart = _load_local_dart_index()
    local_assembly = _load_local_assembly()

    ordered = sorted(items, key=priority_key)[:max_items]
    resolved_rows: list[dict] = []
    review_rows: list[dict] = []
    unresolved_rows: list[dict] = []
    stopped_by_budget = False

    for item in ordered:
        if (time.monotonic() - started) >= time_budget_sec:
            stopped_by_budget = True
            break
        name = str(item.get("name") or "").strip()
        kind = str(item.get("entity_kind") or item.get("kind") or "person").strip().lower()
        src = str(item.get("source_service") or item.get("source") or "").strip().lower()
        ctx = " ".join(str(item.get(k) or "") for k in ("context_snippet", "context_url", "source_service"))
        base_meta = {
            "name": name,
            "entity_kind": kind,
            "source_service": src,
            "count": int(item.get("count") or 0),
            "last_seen": str(item.get("last_seen") or ""),
        }

        if kind == "org":
            # 1) 이미 원장에 있는 조직인지 확인
            existing = local_orgs.get(lp.search_text(name)) or local_orgs.get(lp.search_text(orgs_mod.clean_name(name))) or []
            if len(existing) == 1:
                resolved_rows.append({**base_meta, "status": "already_in_ledger", "canonical_id": existing[0]["id"], "label": existing[0]["name"], "source": "people_org_ledger"})
                continue
            if len(existing) > 1:
                review_rows.append({**base_meta, "status": "ambiguous", "reason": "multiple_existing_orgs", "candidates": existing})
                continue
            # 2) DART 조회 (로컬 + API)
            d_status, d_cands = _lookup_dart_org(name, local_dart, "" if offline else dart_key)
            if d_status == "resolved":
                resolved_rows.append({**base_meta, "status": "resolved", **d_cands[0]})
                continue
            if d_status == "ambiguous":
                review_rows.append({**base_meta, "status": "ambiguous", "reason": "multiple_dart_corps", "candidates": d_cands})
                continue
            # 3) Wikidata 조회
            if not offline:
                w_status, w_cands = _search_wikidata(name, "org", ctx)
                if w_status == "resolved":
                    resolved_rows.append({**base_meta, "status": "resolved", **w_cands[0]})
                    continue
                if w_status == "ambiguous":
                    review_rows.append({**base_meta, "status": "ambiguous", "reason": "multiple_wikidata_orgs", "candidates": w_cands})
                    continue
            unresolved_rows.append({**base_meta, "status": "unresolved"})
        else:
            # person: Wikidata 우선, 정치 맥락·국회의원은 열린국회정보 보조
            a_status, a_cands = _lookup_assembly_person(name, local_assembly, "" if offline else assembly_key)
            if not offline:
                w_status, w_cands = _search_wikidata(name, "person", ctx)
                if w_status == "resolved":
                    row = {**base_meta, "status": "resolved", **w_cands[0]}
                    if a_status == "resolved":
                        row["assembly_code"] = a_cands[0]["assembly_code"]
                    resolved_rows.append(row)
                    continue
                if w_status == "ambiguous":
                    review_rows.append({**base_meta, "status": "ambiguous", "reason": "multiple_wikidata_people", "candidates": w_cands})
                    continue
            if a_status == "resolved":
                resolved_rows.append({**base_meta, "status": "resolved_official_only", **a_cands[0]})
                continue
            if a_status == "ambiguous":
                review_rows.append({**base_meta, "status": "ambiguous", "reason": "multiple_assembly_members", "candidates": a_cands})
                continue
            unresolved_rows.append({**base_meta, "status": "unresolved"})

    now = _now_kst()
    resolved_payload = {
        "schema": "lets.gap_resolution.v1",
        "owner": "people",
        "updated_at": now,
        "skipped_sources": skipped_sources,
        "stopped_by_budget": stopped_by_budget,
        "stats": {
            "input_total": len(items),
            "processed": len(resolved_rows) + len(review_rows) + len(unresolved_rows),
            "resolved": len(resolved_rows),
            "ambiguous": len(review_rows),
            "unresolved": len(unresolved_rows),
        },
        "resolved": resolved_rows,
        "unresolved": unresolved_rows,
    }
    review_payload = {
        "schema": "lets.gap_review.v1",
        "owner": "people",
        "updated_at": now,
        "count": len(review_rows),
        "items": review_rows,
    }
    return resolved_payload, review_payload


def main() -> int:
    parser = argparse.ArgumentParser(description="렛츠피플 일일 갭 큐 자동 보강기")
    parser.add_argument("--queue-url", default=DEFAULT_QUEUE_URL)
    parser.add_argument("--queue-file", type=Path, default=None)
    parser.add_argument("--max-items", type=int, default=100)
    parser.add_argument("--time-budget", type=int, default=1200)
    parser.add_argument("--offline", action="store_true", help="외부 API 호출 없이 로컬 원장만 조회")
    parser.add_argument("--dry-run", action="store_true", help="결과 파일을 저장하지 않고 요약만 출력")
    args = parser.parse_args()

    state, items = load_queue(args.queue_url, args.queue_file)
    if state in ("missing", "empty"):
        print(f"gap-queue: {state} — 처리할 항목이 없어 건너뜁니다.", flush=True)
        return 0
    if state != "ok":
        print(f"gap-queue: {state} — 큐를 읽지 못해 이번 실행을 건너뜁니다.", flush=True)
        return 0

    resolved_payload, review_payload = process_items(
        items, max_items=args.max_items, time_budget_sec=args.time_budget, offline=args.offline
    )
    stats = resolved_payload["stats"]
    print(
        f"gap-queue: processed={stats['processed']}/{stats['input_total']} "
        f"resolved={stats['resolved']} ambiguous={stats['ambiguous']} unresolved={stats['unresolved']}",
        flush=True,
    )
    if resolved_payload["skipped_sources"]:
        print("gap-queue: skipped sources:", ", ".join(resolved_payload["skipped_sources"]), flush=True)

    if not args.dry_run:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        RESOLVED_PATH.write_text(json.dumps(resolved_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        REVIEW_PATH.write_text(json.dumps(review_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
