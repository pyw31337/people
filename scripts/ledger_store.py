"""공식 원장 수집기가 함께 쓰는 저장·증분 도구(KMDb·KCI·알리오).

data/<이름>/<버킷>.json {"schema":1,"people":{pid:rec}} + state.json {"checked":{pid:날짜}}
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def bucket(pid: str) -> str:
    return f"{sum(map(ord, pid)) % 64:02x}"


def profiles(categories: set[str] | None = None, min_sitelinks: int = 0):
    for path in sorted((DATA / "profiles").glob("*.json")):
        for pid, p in json.loads(path.read_text(encoding="utf-8"))["profiles"].items():
            if categories and p.get("category_kr") not in categories:
                continue
            if (p.get("sitelinks") or 0) >= min_sitelinks:
                yield pid, p


def load_state(out: Path) -> dict:
    path = out / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1, "checked": {}}


def due(order: dict, checked: dict, limit: int, recheck_days: int, today: date | None = None) -> list[str]:
    cutoff = ((today or date.today()) - timedelta(days=recheck_days)).isoformat()
    stale = [p for p in order if checked.get(p, "") < cutoff]
    stale.sort(key=lambda p: (bool(checked.get(p)), checked.get(p, ""), -order[p], p))
    return stale[:limit]


def save(out: Path, found: dict, state: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    touched: dict[str, dict] = {}
    for pid in found:
        path = out / f"{bucket(pid)}.json"
        touched.setdefault(bucket(pid), json.loads(path.read_text(encoding="utf-8"))["people"] if path.exists() else {})
    for pid, rec in found.items():
        if rec:
            touched[bucket(pid)][pid] = rec
        else:
            touched[bucket(pid)].pop(pid, None)
    for key, people in touched.items():
        (out / f"{key}.json").write_text(json.dumps({"schema": 1, "people": dict(sorted(people.items()))},
                                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    state["checked"] = dict(sorted(state["checked"].items()))
    (out / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def norm(text: str) -> str:
    """제목·기관 비교용: 공백·기호·대소문자를 걷어 낸 한글/영문/숫자만."""
    import re
    return re.sub(r"[^0-9a-z가-힣]", "", (text or "").lower())
