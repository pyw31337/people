#!/usr/bin/env python3
"""렛츠피플 원장 메타 인덱스 및 256-버킷 이름 해석 샤드 발행기.

규격: pyw31337/all docs/ledger-link-contract.md §3.1, ledger-registry.json
- ledger/index.json                       (schema: lets.ledger_index.v1)
- ledger/name-shards/org/{00..ff}.json    (기관·기업·단체 256-버킷)
- ledger/name-shards/case/{00..ff}.json   (인물 연관 사건 256-버킷)
- person 샤드는 기존 data/search/exact/{00..ff}.json 을 그대로 유지하고 index.json 에 연결한다.

해시 규칙 (lets-entity.js v1 및 build_public_site.exact_bucket 과 100% 동일):
  NFKC 정규화 → 소문자 → 앞뒤 공백 제거 → 연속 공백 1칸 정리
  h = (h * 31 + codePoint) % 256 → 2자리 소문자 16진수(00~ff)
"""
from __future__ import annotations

import collections
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
BUCKETS = 256
SITE_BASE_URL = "https://pyw31337.github.io/people/"
SHARD_RULE = "NFKC -> lowercase -> collapse whitespace; h = (h * 31 + codePoint) % 256; 2-digit lowercase hex"
_SPACE_RE = re.compile(r"\s+")
_PAREN_RE = re.compile(r"\(([^()]{1,30})\)")


def search_text(value: str | None) -> str:
    """lets-entity.js searchText() 와 동일한 정규화."""
    text = unicodedata.normalize("NFKC", str(value or "")).lower().strip()
    return _SPACE_RE.sub(" ", text) if text else ""


def shard_of(value: str | None) -> str:
    """lets-entity.js shardOf() 와 동일한 256-버킷 해시 (00~ff)."""
    text = search_text(value)
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) % BUCKETS
    return f"{h:02x}"


def _emit(output: Path, rel_path: str, payload) -> None:
    target = output / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _org_names(org: dict) -> list[str]:
    raw = [org.get("name") or ""]
    for alias in org.get("aliases") or []:
        if isinstance(alias, str):
            raw.append(alias)
    dart = org.get("dart") or {}
    if isinstance(dart, dict):
        if dart.get("corp_name"):
            raw.append(dart["corp_name"])
    seen: list[str] = []
    seen_set: set[str] = set()
    for item in raw:
        key = search_text(item)
        if key and key not in seen_set:
            seen_set.add(key)
            seen.append(key)
    return seen


def build_org_shards(orgs: list[dict]) -> tuple[list[dict[str, list[dict]]], int]:
    """org 목록으로 256-버킷 이름 해석 샤드를 만든다."""
    tables: list[dict[str, list[dict]]] = [collections.defaultdict(list) for _ in range(BUCKETS)]
    seen_by_key: dict[str, set[str]] = collections.defaultdict(set)
    for org in orgs:
        oid = str(org.get("id") or "").strip()
        name = str(org.get("name") or "").strip()
        if not oid or not name:
            continue
        type_kr = str(org.get("type_kr") or "").strip()
        org_type = str(org.get("type") or "").strip()
        aliases = [a for a in (org.get("aliases") or []) if isinstance(a, str) and a.strip() and a.strip() != name]
        record: dict = {
            "id": oid,
            "name": name,
            "label": name,
            "hint": type_kr,
            "description": type_kr,
            "role": org_type,
        }
        if aliases:
            record["aliases"] = aliases[:8]
        dart = org.get("dart") or {}
        if isinstance(dart, dict):
            if dart.get("corp_code"):
                record["corp_code"] = str(dart["corp_code"])
            if dart.get("stock_code"):
                record["stock_code"] = str(dart["stock_code"])
        elif org.get("stock_code"):
            record["stock_code"] = str(org["stock_code"])

        for key in _org_names(org):
            if oid in seen_by_key[key]:
                continue
            seen_by_key[key].add(oid)
            tables[int(shard_of(key), 16)][key].append(record)

    finalized = [dict(sorted(t.items())) for t in tables]
    return finalized, len(seen_by_key)


def _case_names(issue: dict) -> list[str]:
    title = str(issue.get("title") or "").strip()
    slug = str(issue.get("id") or "").strip()
    raw = [title, slug]
    for alias in issue.get("aliases") or []:
        if isinstance(alias, str):
            raw.append(alias)
    # 괄호 병기(예: "n번방(박사방) 사건")는 괄호 제거·괄호 안 이름도 안전하게 색인
    if title and "(" in title and ")" in title:
        stripped = _SPACE_RE.sub(" ", _PAREN_RE.sub("", title)).strip()
        if stripped:
            raw.append(stripped)
        for inner in _PAREN_RE.findall(title):
            inner_clean = inner.strip()
            if len(inner_clean) >= 2:
                raw.append(inner_clean)
    seen: list[str] = []
    seen_set: set[str] = set()
    for item in raw:
        key = search_text(item)
        if key and key not in seen_set:
            seen_set.add(key)
            seen.append(key)
    return seen


def build_case_shards(issues: list[dict]) -> tuple[list[dict[str, list[dict]]], int]:
    """사건(issues.json) 목록으로 256-버킷 이름 해석 샤드를 만든다."""
    tables: list[dict[str, list[dict]]] = [collections.defaultdict(list) for _ in range(BUCKETS)]
    seen_by_key: dict[str, set[str]] = collections.defaultdict(set)
    for issue in issues:
        cid = str(issue.get("id") or "").strip()
        title = str(issue.get("title") or "").strip()
        if not cid or not title:
            continue
        kind = str(issue.get("kind") or "").strip()
        status = str(issue.get("status") or "").strip()
        desc = " · ".join(x for x in (kind, status) if x)
        record: dict = {
            "id": cid,
            "name": title,
            "label": title,
            "hint": kind,
            "description": desc,
            "role": status,
        }
        aliases = [a for a in (issue.get("aliases") or []) if isinstance(a, str) and a.strip() and a.strip() != title]
        if aliases:
            record["aliases"] = aliases[:8]

        for key in _case_names(issue):
            if cid in seen_by_key[key]:
                continue
            seen_by_key[key].add(cid)
            tables[int(shard_of(key), 16)][key].append(record)

    finalized = [dict(sorted(t.items())) for t in tables]
    return finalized, len(seen_by_key)


def _count_person_exact_keys(output: Path) -> int:
    exact_dir = output / "data" / "search" / "exact"
    if not exact_dir.exists():
        return 0
    total = 0
    for i in range(BUCKETS):
        p = exact_dir / f"{i:02x}.json"
        if p.exists():
            total += len(json.loads(p.read_text(encoding="utf-8")))
    return total


def publish_ledger(output: Path, *, person_count: int, now: datetime | None = None) -> dict:
    """output 디렉터리에 org/case 256-버킷 샤드와 ledger/index.json 을 발행한다."""
    # 1. org 원장 로드 (index.json + 개별 상세에서 aliases/dart 포함)
    orgs_dir = output / "data" / "orgs"
    org_index_path = orgs_dir / "index.json"
    orgs: list[dict] = []
    if org_index_path.exists():
        org_index = json.loads(org_index_path.read_text(encoding="utf-8"))
        for row in org_index.get("orgs") or []:
            detail_path = orgs_dir / f"{row['id']}.json"
            if detail_path.exists():
                orgs.append(json.loads(detail_path.read_text(encoding="utf-8")))
            else:
                orgs.append(row)

    org_tables, org_keys = build_org_shards(orgs)
    for num, table in enumerate(org_tables):
        _emit(output, f"ledger/name-shards/org/{num:02x}.json", table)

    # 2. case 원장 로드 (data/crime/issues.json — case.html?id={id} 캐노니컬 대상)
    issues_path = output / "data" / "crime" / "issues.json"
    issues: list[dict] = []
    if issues_path.exists():
        issues = json.loads(issues_path.read_text(encoding="utf-8")).get("issues") or []

    case_tables, case_keys = build_case_shards(issues)
    for num, table in enumerate(case_tables):
        _emit(output, f"ledger/name-shards/case/{num:02x}.json", table)

    # 3. person exact 샤드 키 수 실측
    person_keys = _count_person_exact_keys(output)

    updated_at = (now or datetime.now(KST)).astimezone(KST).isoformat(timespec="seconds")
    index_payload = {
        "schema": "lets.ledger_index.v1",
        "owner": "people",
        "updated_at": updated_at,
        "base_url": SITE_BASE_URL,
        "shard_rule": SHARD_RULE,
        "kinds": {
            "person": {
                "count": person_count,
                "keys": person_keys,
                "shard_template": "data/search/exact/{shard}.json",
                "buckets": BUCKETS,
                "format": "people_exact_v1",
                "id_pattern": "^(?:wd-Q[1-9]\\d*|p-[0-9a-f]{12}|elite-[0-9a-f]{12}|dart-[0-9a-f]{10}|na-[A-Z0-9]+|hr-[A-Z0-9]+|exec-[a-z0-9-]+|med-[a-z0-9_-]+|med_[0-9]+)$",
                "redirects": "data/profile-aliases/{shard}.json",
                "landing_url": "person.html?id={id}",
                "fallback_url": "people.html?q={name}",
            },
            "org": {
                "count": len(orgs),
                "keys": org_keys,
                "shard_template": "ledger/name-shards/org/{shard}.json",
                "buckets": BUCKETS,
                "format": "lets_name_shard_v1",
                "id_pattern": "^org-[0-9a-f]{12}$",
                "redirects": "data/orgs/redirects.json",
                "landing_url": "org.html?id={id}",
                "fallback_url": "orgs.html?q={name}",
            },
            "case": {
                "count": len(issues),
                "keys": case_keys,
                "shard_template": "ledger/name-shards/case/{shard}.json",
                "buckets": BUCKETS,
                "format": "lets_name_shard_v1",
                "id_pattern": "^[a-z0-9][a-z0-9-]*$",
                "landing_url": "case.html?id={id}",
                "fallback_url": "crime.html",
            },
        },
    }
    _emit(output, "ledger/index.json", index_payload)
    return {
        "person": person_count,
        "person_keys": person_keys,
        "org": len(orgs),
        "org_keys": org_keys,
        "case": len(issues),
        "case_keys": case_keys,
    }
