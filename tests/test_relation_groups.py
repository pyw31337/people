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
    "id": "wd-Q1", "name": "공개 인물", "description": "사법연수원 출신",
    "affiliations": [{"org": "한빛방송", "start": 2001, "end": 2008}],
    "positions": [{"role": "PD", "start": 2001, "end": 2008}],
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
check(B.group_member_note(person, "org", "한빛방송") == "2001–2008", "기관 재직 기간 메모")
check(B.group_member_note(person, "role", "PD") == "2001–2008", "직무 수행 기간 메모")
check(B.group_member_note(person, "training", "사법연수원") == "선후배 포함", "연수원 전체는 선후배 관계")
check(B.group_member_note(person, "cohort", "서울대학교 법학과 2001년 입학") == "동기", "정확한 기수·입학연도는 동기 관계")

profiles = {
    "wd-Q1": person,
    "wd-Q2": {"id": "wd-Q2", "name": "다른 인물", "description": "사법연수원 출신",
              "affiliations": [{"org": "한빛방송", "start": 2002, "end": 2009}],
              "positions": [{"role": "PD", "start": 2002}],
              "career": {"paths": ["PD→방송사 임원"], "firms": [{"name": "한빛"}]}},
}
groups = B.apply_groups(profiles)
check({row["group"] for row in groups["org"]} >= {"한빛방송", "법무법인 한빛"}, "기관별 관계 인덱스")
check(any(row["group"] == "PD" and row["count"] == 2 for row in groups["role"]), "역할별 관계 인덱스")
check(any(row["group"] == "PD→방송사 임원" and row["count"] == 2 for row in groups["career_path"]), "경력 경로별 관계 인덱스")
org_row = next(row for row in groups["org"] if row["group"] == "한빛방송")
check(org_row["members"][0]["note"] == "2001–2008", "관계 인덱스에 재직 기간 메모 저장")
check(org_row.get("relation", "") == "" and org_row["period_coverage"] == 2 and org_row["overlap_pairs"] == 1,
      "기관별 명시 기간의 동시 재직 쌍 계산")
training_row = next(row for row in groups["training"] if row["group"] == "사법연수원")
check(training_row["relation"] == "선후배 포함", "연수원 전체 그룹 관계 메타데이터")
print("\n실패 0 건")
