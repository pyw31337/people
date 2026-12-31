#!/usr/bin/env python3
"""보수적 중복 인물 ID 탐지·병합기.

동일 인물이 서로 다른 ID(예: 고은 wd-Q494036 vs p-9a02d8194c79)로 중복 등록된
고신뢰 쌍만 canonical ID로 병합하고, 옛 ID는 data/profile-redirects.json 에
retired → canonical 매핑으로 남긴다. 모호한 동명이인 후보는 병합하지 않고
리뷰 파일(docs/duplicate-people-review.json)로 분리한다.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import data_validation as dv  # noqa: E402
from compact_people_shards import merge_row  # noqa: E402

DATA = ROOT / "data"
GENERIC_DESCS = {
    "공인 인물",
    "대한민국의 정치인",
    "대한민국의 배우",
    "대한민국의 가수",
    "대한민국의 기업인",
    "대한민국의 기업가",
    "대한민국의 법조인",
    "대한민국의 학자",
    "대한민국의 교수",
    "대한민국의 언론인",
    "대한민국의 운동선수",
    "대한민국의 축구 선수",
    "대한민국의 야구 선수",
    "대한민국의 군인",
    "대한민국의 공무원",
    "대한민국의 작가",
    "대한민국의 의사",
    "대한민국의 목사",
    "대한민국의 변호사",
    "대한민국의 영화 배우",
    "대한민국의 텔레비전 배우",
}

# validate_public_site.py 의 KNOWN_NAMESAKES 는 절대 병합하지 않는다.
PROTECTED_NAMESAKES = {
    "wd-Q12584904", "wd-Q20444820",
    "wd-Q12609218", "wd-Q16176430",
    "wd-Q16177525", "wd-Q21825343",
}


def clean_desc(value: str | None) -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s*\|\s*:?\s*$", "", text).strip()
    return text


def year4(value: str | None) -> str:
    m = re.match(r"^(\d{4})", str(value or "").strip())
    return m.group(1) if m else ""


def org_of(row: dict) -> str:
    return str(row.get("primary_org") or "").strip()


def detect_duplicates(rows: dict[str, dict], *, keep: set[str], protected: set[str]) -> tuple[dict[str, str], list[dict]]:
    """고신뢰 중복 병합 맵(retired -> canonical)과 모호 후보 리스트를 반환한다."""
    by_name: dict[str, list[str]] = collections.defaultdict(list)
    for pid, row in rows.items():
        if pid in protected or pid in PROTECTED_NAMESAKES:
            continue
        name = str(row.get("name") or "").strip()
        if name:
            by_name[name].append(pid)

    merges: dict[str, str] = {}
    ambiguous: list[dict] = []

    for name, pids in sorted(by_name.items()):
        if len(pids) < 2:
            continue
        wd_ids = sorted(i for i in pids if i.startswith("wd-Q"))
        non_wd = sorted(i for i in pids if not i.startswith("wd-Q"))

        # 1) 비-wd 행끼리: 이름 + 정제된 설명 + 생년(있으면 동일) + primary_org(있으면 동일) 완전 일치
        grouped: dict[tuple[str, str, str], list[str]] = collections.defaultdict(list)
        for pid in non_wd:
            d = clean_desc(rows[pid].get("description"))
            y = year4(rows[pid].get("birth_date"))
            o = org_of(rows[pid])
            if d:
                grouped[(d, y, o)].append(pid)

        surviving_non_wd: list[str] = []
        merged_local: set[str] = set()
        for (_d, _y, _o), grp in grouped.items():
            if len(grp) < 2:
                continue
            grp.sort(key=lambda i: (i not in keep, -dv.filled_fields(rows[i]), i))
            canon = grp[0]
            for old in grp[1:]:
                if old not in keep:
                    merges[old] = canon
                    merged_local.add(old)

        for pid in non_wd:
            if pid not in merged_local:
                surviving_non_wd.append(pid)

        # 2) 단일 wd-Q 와 비-wd 행: 생년·소속 충돌 없고, 비-일반 설명이 일치하거나 포함 관계일 때만 병합
        if len(wd_ids) == 1:
            w = wd_ids[0]
            wd_desc = clean_desc(rows[w].get("description"))
            wd_yr = year4(rows[w].get("birth_date"))
            wd_org = org_of(rows[w])
            for pid in surviving_non_wd:
                if pid in keep:
                    continue
                nd = clean_desc(rows[pid].get("description"))
                ny = year4(rows[pid].get("birth_date"))
                no = org_of(rows[pid])
                if wd_yr and ny and wd_yr != ny:
                    ambiguous.append({
                        "name": name, "ids": [w, pid], "reason": "birth_year_conflict",
                        "details": [f"{w}:{wd_yr}:{wd_desc[:40]}", f"{pid}:{ny}:{nd[:40]}"]
                    })
                    continue
                if wd_org and no and wd_org != no:
                    ambiguous.append({
                        "name": name, "ids": [w, pid], "reason": "org_conflict",
                        "details": [f"{w}:{wd_org}", f"{pid}:{no}"]
                    })
                    continue
                strong_desc = (
                    bool(wd_desc and nd)
                    and len(wd_desc) >= 5 and len(nd) >= 5
                    and wd_desc not in GENERIC_DESCS and nd not in GENERIC_DESCS
                    and (wd_desc == nd or wd_desc in nd or nd in wd_desc)
                )
                same_year_and_desc = bool(wd_yr and ny and wd_yr == ny and wd_desc and nd and (wd_desc == nd or wd_desc in nd or nd in wd_desc))
                if strong_desc or same_year_and_desc:
                    merges[pid] = w
                else:
                    ambiguous.append({
                        "name": name, "ids": [w, pid], "reason": "insufficient_evidence",
                        "details": [f"{w}:{wd_yr}:{wd_desc[:40]}", f"{pid}:{ny}:{nd[:40]}"]
                    })
        elif len(wd_ids) > 1 or len(surviving_non_wd) > 1:
            ambiguous.append({
                "name": name,
                "ids": (wd_ids + surviving_non_wd)[:6],
                "reason": "multiple_wd_or_distinct_non_wd",
                "details": [f"{i}:{year4(rows[i].get('birth_date'))}:{clean_desc(rows[i].get('description'))[:35]}"
                            for i in (wd_ids + surviving_non_wd)[:4]]
            })

    # 체인 해소: A -> B -> C 이면 A -> C 로 당김
    for old in list(merges):
        target = merges[old]
        seen = {old}
        while target in merges and target not in seen:
            seen.add(target)
            target = merges[target]
        merges[old] = target

    return merges, ambiguous


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="실제로 data/profiles 와 profile-redirects.json 에 반영")
    parser.add_argument("--review-out", default="docs/duplicate-people-review.json", help="모호 후보 리뷰 파일 경로")
    args = parser.parse_args()

    policy = json.loads((ROOT / "policy/tiers.json").read_text(encoding="utf-8"))
    editorial = set(json.loads((DATA / "editorial_people.json").read_text(encoding="utf-8")))
    shards, rows = {}, {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        shards[path] = payload
        rows.update(payload["profiles"])

    protected = {
        pid for pid, row in rows.items()
        if row.get("source") in policy["private_sources"]
        or row.get("category") in policy["private_categories"]
        or pid.startswith(tuple(policy["private_id_prefixes"]))
    }

    merges, ambiguous = detect_duplicates(rows, keep=editorial, protected=protected)
    wd_merges = [(o, t) for o, t in merges.items() if t.startswith("wd-Q")]
    non_wd_merges = [(o, t) for o, t in merges.items() if not t.startswith("wd-Q")]
    print(f"Detected high-confidence merges: {len(merges):,} (to wd-Q: {len(wd_merges):,}, non-wd: {len(non_wd_merges):,}); ambiguous groups: {len(ambiguous):,}")

    review_path = ROOT / args.review_out
    review_path.parent.mkdir(parents=True, exist_ok=True)
    review_payload = {
        "schema": 1,
        "about": "보수적 중복 탐지기에서 자동 병합하지 않고 검토 대상으로 남긴 동명이인·모호 후보 요약",
        "counts": {
            "high_confidence_merged": len(merges),
            "merged_into_wd_q": len(wd_merges),
            "merged_non_wd": len(non_wd_merges),
            "ambiguous_groups": len(ambiguous),
        },
        "sample_wd_merges": [
            {"name": rows[t].get("name"), "retired": o, "canonical": t}
            for o, t in sorted(wd_merges, key=lambda pair: (rows[pair[1]].get("name") or "", pair[0]))[:100]
        ],
        "ambiguous_sample": ambiguous[:300],
    }
    review_path.write_text(json.dumps(review_payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    if not args.apply:
        return

    for old, target in merges.items():
        merge_row(rows[target], rows[old])

    removed = set(merges)
    for path, payload in shards.items():
        payload["profiles"] = {pid: row for pid, row in sorted(payload["profiles"].items()) if pid not in removed}
        if "count" in payload:
            payload["count"] = len(payload["profiles"])
        path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    redirects_path = DATA / "profile-redirects.json"
    redirects = json.loads(redirects_path.read_text(encoding="utf-8")) if redirects_path.exists() else {}
    redirects.update(merges)
    for legacy, target in list(redirects.items()):
        seen = set()
        while target in redirects and target not in seen:
            seen.add(target)
            target = redirects[target]
        if target in rows and target not in removed and (legacy not in rows or legacy in removed):
            redirects[legacy] = target
        else:
            redirects.pop(legacy, None)
    redirects_path.write_text(json.dumps(dict(sorted(redirects.items())), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Applied {len(merges):,} merges; profile-redirects.json now has {len(redirects):,} entries")


if __name__ == "__main__":
    main()
