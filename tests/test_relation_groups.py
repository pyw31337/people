#!/usr/bin/env python3
"""Career-centred relation group regression tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402


def check(condition, message):
    print(("  ok  " if condition else "  FAIL ") + message)
    if not condition:
        raise SystemExit(1)


person = {
    "id": "wd-Q1", "name": "공개 인물", "affiliations": [{"org": "한빛방송"}],
    "positions": [{"role": "PD", "start": 2001}],
    "member_of": ["한국방송프로듀서연합회"],
    "family_school_links": [{"family_id": "wd-Q2", "school": "한빛초등학교",
                             "source_url": "https://school.example/public-record"}],
    "career": {"paths": ["PD→방송사 임원"], "firms": [{"name": "한빛"}]},
}
labels = B.group_labels(person)
check(["org", "한빛방송"] in labels, "기관 소속 그룹")
check(["role", "PD"] in labels, "동일 역할 그룹")
check(["member", "한국방송프로듀서연합회"] in labels, "단체 회원 그룹")
check(["career_path", "PD→방송사 임원"] in labels, "경력 이동 경로 그룹")
check(["org", "법무법인 한빛"] in labels, "로펌 소속 그룹")
check(["parent_school", "한빛초등학교"] in labels, "공개 근거가 있는 자녀 학교 그룹")

profiles = {
    "wd-Q1": person,
    "wd-Q2": {"id": "wd-Q2", "name": "다른 인물", "affiliations": [{"org": "한빛방송"}],
              "positions": [{"role": "PD", "start": 2002}],
              "career": {"paths": ["PD→방송사 임원"], "firms": [{"name": "한빛"}]}},
}
groups = B.apply_groups(profiles)
check({row["group"] for row in groups["org"]} >= {"한빛방송", "법무법인 한빛"}, "기관별 관계 인덱스")
check(any(row["group"] == "PD" and row["count"] == 2 for row in groups["role"]), "역할별 관계 인덱스")
check(any(row["group"] == "PD→방송사 임원" and row["count"] == 2 for row in groups["career_path"]), "경력 경로별 관계 인덱스")
print("\n실패 0 건")
