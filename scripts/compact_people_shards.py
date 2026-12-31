#!/usr/bin/env python3
"""커밋된 프로필 샤드에 데이터 검증 P0 정리를 적용한다.

규칙은 scripts/data_validation.py 하나를 쓴다: canonical 중복(이름+전체
생년월일)은 canonical ID로 합치고 옛 ID는 profile-redirects.json에 남기며,
코드명·표 헤더명 행은 쌍둥이가 있으면 합치고 없으면 차단하고, 미래
생년·사망 날짜는 추정 없이 비운다. 비공개 등급 행과 편집 항목은 건드리지
않는다. DB 쪽 같은 정리는 compact_people_db.py가 수집 때마다 수행한다.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import data_validation as dv  # noqa: E402

DATA = ROOT / "data"
LIST_FIELDS = ("educations", "birth_places", "awards", "occupations", "aliases")


def merge_row(base, extra):
    """canonical 행의 빈 값만 중복 행으로 채운다. 이름·출처·분야는 바꾸지 않는다."""
    for key, value in extra.items():
        if key in ("id", "name", "source", "category") or value in (None, "", [], {}):
            continue
        if key in LIST_FIELDS and isinstance(value, list):
            merged = list(dict.fromkeys([*(base.get(key) or []), *value]))[:8]
            if merged:
                base[key] = merged
        elif key == "family" and isinstance(value, dict):
            family = dict(base.get("family") or {})
            for relation, names in value.items():
                if isinstance(names, list):
                    family[relation] = list(dict.fromkeys([*(family.get(relation) or []), *names]))
            if family:
                base["family"] = family
        elif key in ("birth_date", "death_date"):
            if not base.get(key) and dv.valid_date(value):
                base[key] = value
        elif not base.get(key):
            base[key] = value
    return base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    policy = json.loads((ROOT / "policy/tiers.json").read_text(encoding="utf-8"))
    editorial = json.loads((DATA / "editorial_people.json").read_text(encoding="utf-8"))
    shards, rows = {}, {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        shards[path] = payload
        rows.update(payload["profiles"])
    protected = {pid for pid, row in rows.items()
                 if row.get("source") in policy["private_sources"]
                 or row.get("category") in policy["private_categories"]
                 or pid.startswith(tuple(policy["private_id_prefixes"]))}
    plan = dv.plan_cleanup(rows, keep=set(editorial), protected=protected)
    merges, blocked, date_fixes = plan["merges"], plan["blocked"], plan["date_fixes"]
    print(f"rows {len(rows):,} -> {len(rows) - len(merges) - len(blocked):,}; "
          f"canonical merges {len(merges):,}; code/header blocked {len(blocked):,}; "
          f"future/invalid dates cleared {sum(len(v) for v in date_fixes.values()):,} "
          f"on {len(date_fixes):,} rows; residual namesake excess {plan['residual']:,}")
    if args.dry_run:
        return
    for pid, fields in date_fixes.items():
        for field in fields:
            rows[pid].pop(field, None)
    for pid, target in merges.items():
        merge_row(rows[target], rows[pid])
    removed = set(merges) | set(blocked)
    for path, payload in shards.items():
        payload["profiles"] = {pid: row for pid, row in sorted(payload["profiles"].items())
                                if pid not in removed}
        if "count" in payload:
            payload["count"] = len(payload["profiles"])
        path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                        encoding="utf-8")
    redirects_path = DATA / "profile-redirects.json"
    redirects = json.loads(redirects_path.read_text(encoding="utf-8")) if redirects_path.exists() else {}
    redirects.update(merges)
    # 이미 합쳐진 옛 ID를 가리키는 리다이렉트는 canonical ID로 당긴다.
    for legacy, target in list(redirects.items()):
        seen = set()
        while target in redirects and target not in seen:
            seen.add(target)
            target = redirects[target]
        if target in rows and target not in removed and (legacy not in rows or legacy in removed):
            redirects[legacy] = target
        else:
            redirects.pop(legacy, None)
    redirects_path.write_text(json.dumps(dict(sorted(redirects.items())), ensure_ascii=False, separators=(",", ":")) + "\n",
                              encoding="utf-8")
    print(f"redirects now {len(redirects):,}")


if __name__ == "__main__":
    main()
