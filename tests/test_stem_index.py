#!/usr/bin/env python3
"""stem_index — 홈 「줄기」 목록에 같은 이름(동명이인)이 두 번 서지 않는지 확인한다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402


def check(condition, message):
    print(("  ok  " if condition else "  FAIL ") + message)
    if not condition:
        raise SystemExit(1)


profiles = {
    "wd-Q1": {"id": "wd-Q1", "name": "황인범", "photo_url": "https://img/1.jpg"},
    "wd-Q2": {"id": "wd-Q2", "name": "김민석", "photo_url": ""},
    "wd-Q3": {"id": "wd-Q3", "name": "김민석", "photo_url": "https://img/3.jpg"},
    "wd-Q4": {"id": "wd-Q4", "name": "김기현", "photo_url": ""},
    "wd-Q5": {"id": "wd-Q5", "name": "이수진", "photo_url": ""},
    "wd-Q6": {"id": "wd-Q6", "name": "이재명", "photo_url": ""},
}
clusters = [{
    "cluster": "대전광역시", "count": 260,
    "members": [{"id": pid, "name": profiles[pid]["name"]} for pid in ("wd-Q1", "wd-Q2", "wd-Q3", "wd-Q4", "wd-Q5", "wd-Q6")],
}]

rows = B.stem_index(clusters, profiles)
members = rows[0]["members"]
names = [m["name"] for m in members]

check(len(names) == len(set(names)), "이름이 겹치지 않는다")
check(names[:4] == ["황인범", "김민석", "김기현", "이수진"], "겹친 이름은 하나만, 뒤 사람이 자리를 채운다")
check([m["id"] for m in members if m["name"] == "김민석"] == ["wd-Q3"], "같은 이름은 사진이 있는 쪽을 남긴다")
check(len(members) == 5, "member_limit 5")
print("stem_index: all checks passed")
