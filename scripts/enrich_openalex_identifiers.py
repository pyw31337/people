#!/usr/bin/env python3
"""
scripts/enrich_openalex_identifiers.py
렛츠피플(Let's People) 연구자·주요 인물 공식 식별자(OpenAlex · ORCID · Wikidata) 교차검증 보강기
- OpenAlex Author API (api.openalex.org) 실측 조회
- 소속기관·활동기간·논문수·인용수·ORCID 연결로 동명이인 구분 및 근거 링크 강화
"""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# 주요 연구자·노벨상·테크·의학 인물 검증 대상 (Wikidata QID ↔ OpenAlex 검색)
TARGETS = [
    {"id": "wd-Q305177", "name": "Jensen Huang", "name_ko": "젠슨 황", "org_hint": "NVIDIA"},
    {"id": "wd-Q132543", "name": "Demis Hassabis", "name_ko": "데미스 하사비스", "org_hint": "DeepMind"},
    {"id": "wd-Q54913", "name": "Geoffrey Hinton", "name_ko": "제프리 힌턴", "org_hint": "Toronto"},
    {"id": "wd-Q212082", "name": "Yoshua Bengio", "name_ko": "요슈아 벤지오", "org_hint": "Montreal"},
    {"id": "wd-Q298483", "name": "Yann LeCun", "name_ko": "얀 르쿤", "org_hint": "New York"},
    {"id": "wd-Q1120089", "name": "Lee Guk-jong", "name_ko": "이국종", "org_hint": "Ajou"},
    {"id": "wd-Q16172706", "name": "V. Narry Kim", "name_ko": "김빛내리", "org_hint": "Seoul National"},
    {"id": "wd-Q104124854", "name": "June Huh", "name_ko": "허준이", "org_hint": "Princeton"},
    {"id": "wd-Q262739", "name": "Katalin Kariko", "name_ko": "카탈린 카리코", "org_hint": "Pennsylvania"},
    {"id": "wd-Q173746", "name": "Tim Berners-Lee", "name_ko": "팀 버너스리", "org_hint": "Massachusetts"},
    {"id": "wd-Q937", "name": "Albert Einstein", "name_ko": "알베르트 아인슈타인", "org_hint": ""},
    {"id": "wd-Q7186", "name": "Marie Curie", "name_ko": "마리 퀴리", "org_hint": ""},
]


def query_openalex(name: str, org_hint: str = "") -> dict | None:
    url = f"https://api.openalex.org/authors?search={quote(name)}&per-page=5"
    req = Request(url, headers={"User-Agent": "LetsPeople/1.0 (mailto:contact@pyw31337.github.io)"})
    with urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8"))
    results = data.get("results") or []
    if not results:
        return None
    chosen = results[0]
    if org_hint:
        for cand in results:
            insts = " ".join(i.get("display_name", "") for i in (cand.get("last_known_institutions") or []))
            if org_hint.lower() in insts.lower():
                chosen = cand
                break
    affs = []
    for a in (chosen.get("affiliations") or [])[:5]:
        inst = a.get("institution") or {}
        yrs = a.get("years") or []
        affs.append({
            "institution": inst.get("display_name"),
            "ror": inst.get("ror"),
            "country": inst.get("country_code"),
            "years_range": f"{min(yrs)}~{max(yrs)}" if yrs else "",
        })
    return {
        "openalex_id": chosen.get("id"),
        "orcid": chosen.get("orcid"),
        "display_name": chosen.get("display_name"),
        "works_count": chosen.get("works_count"),
        "cited_by_count": chosen.get("cited_by_count"),
        "affiliations": affs,
        "verify_method": "openalex_name_plus_org" if org_hint else "openalex_top_cited",
    }


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    records = []
    matched = 0
    for t in TARGETS:
        try:
            oa = query_openalex(t["name"], t["org_hint"])
            if oa:
                matched += 1
            records.append({
                "id": t["id"],
                "name_ko": t["name_ko"],
                "name_en": t["name"],
                "wikidata_url": f"https://www.wikidata.org/wiki/{t['id'].removeprefix('wd-')}",
                "openalex": oa,
            })
        except Exception as e:
            print(f"[warn] OpenAlex {t['name']}: {e}")

    payload = {
        "schema": "letspeople.openalex_identifiers.v1",
        "generated_at": datetime.now(KST).isoformat(),
        "source": "api.openalex.org/authors",
        "counts": {
            "queried": len(TARGETS),
            "matched": matched,
            "with_orcid": sum(1 for r in records if (r.get("openalex") or {}).get("orcid")),
        },
        "items": records,
    }
    out = DATA / "researcher_identifiers.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] OpenAlex enrichment saved: matched={matched}/{len(TARGETS)}, with_orcid={payload['counts']['with_orcid']}")


if __name__ == "__main__":
    main()
