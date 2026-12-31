#!/usr/bin/env python3
"""`data/orgs/candidates.json`만 빠르게 만든다 — 전체 사이트 빌드 없이 조직 문서 수집 대상을 준비한다.

인물 프로필·위키데이터 사실·위키백과 인포박스에서 조직 이름을 모아 `scripts/orgs.py`와 같은
이름 정리·분류 규칙으로 후보를 만든다. (최종 공개 원장은 build_public_site.py가 다시 만든다.)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import orgs  # noqa: E402
from wiki_values import known_info  # noqa: E402


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    names: dict[str, int] = {}

    def add(name):
        cleaned = orgs.clean_name(name if isinstance(name, str) else "")
        if orgs.usable(cleaned):
            names[cleaned] = names.get(cleaned, 0) + 1

    for path in sorted((DATA / "profiles").glob("*.json")):
        for person in load(path)["profiles"].values():
            add(person.get("primary_org"))
    for path in sorted((DATA / "facts").glob("[0-9a-f][0-9a-f].json")):
        for rec in load(path).get("people", {}).values():
            for row in rec.get("emp", []) or []:
                add(row[0])
            for row in rec.get("pos", []) or []:
                if len(row) > 3:
                    add(row[3])
            for row in rec.get("team", []) or []:
                add(row[0])
            for row in rec.get("mem", []) or []:
                add(row[0])
    for path in sorted((DATA / "wikipedia").glob("[0-9a-f][0-9a-f].json")):
        for rec in load(path).get("people", {}).values():
            info = known_info(rec.get("i"))
            for key in ("org", "former_org", "label"):
                for part in re.split(r"[,;/]", info.get(key) or ""):
                    add(re.sub(r"\([^()]{0,20}\)", "", part))
    dart_path = DATA / "evidence" / "dart_corp_codes.json"
    dart = {orgs.clean_name(c["name"]) for c in load(dart_path).get("corps", []) if c.get("name")} if dart_path.exists() else set()
    rows = [{"id": orgs.org_id(name), "name": name, "type": orgs.classify(name, dart), "count": count}
            for name, count in names.items()]
    rows.sort(key=lambda row: (-row["count"], row["name"]))
    (DATA / "orgs").mkdir(parents=True, exist_ok=True)
    (DATA / "orgs" / "candidates.json").write_text(
        json.dumps({"schema": 1, "orgs": rows}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"조직 후보 {len(rows):,}곳 → data/orgs/candidates.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
