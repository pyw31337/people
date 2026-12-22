#!/usr/bin/env python3
"""사람이 확인한 중복 병합·필드 바로잡기(data/identity_merges.json,
data/identity_corrections.json)와 빌드 적용 함수를 검사한다.

  python3 tests/test_identity_corrections.py

고정 사례:
  * 조희대 이중 등록 — elite-fa32c6e34c2e(얇은 원장 행) -> wd-Q18733656(제17대 대법원장).
    이름만으로는 합치지 않으므로, 같은 이름의 다른 인물(예: 이재명 5건)은
    이 테스트의 대상이 아니다.
  * 래퍼 조희철 wd-Q112021557에 섞인 정치인 조희철 wd-Q19162064의 사실
    (출생연도 1928, 소속 평화민주당)을 지우고, 정치인 기록은 그대로 둔다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_public_site as B  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


merges = json.loads((ROOT / "data/identity_merges.json").read_text(encoding="utf-8"))
corrections = json.loads((ROOT / "data/identity_corrections.json").read_text(encoding="utf-8"))

# 1) 병합 원장: 옛 ID는 정식 QID가 아니고, 목표는 정식 QID이며, 사유·근거·확인일이 있다.
for legacy, fix in merges.get("merges", {}).items():
    check(not B.CANONICAL_QID.fullmatch(legacy), f"merge source is a legacy id: {legacy}")
    check(bool(B.CANONICAL_QID.fullmatch(fix.get("target") or "")), f"merge target is a wd-Q id: {legacy}")
    check(bool(fix.get("reason")) and bool(fix.get("evidence")) and bool(fix.get("checked")),
          f"merge entry carries reason, evidence and a check date: {legacy}")
check("elite-fa32c6e34c2e" in merges.get("merges", {}), "Cho Hee-dae duplicate is in the merge ledger")
check(merges["merges"]["elite-fa32c6e34c2e"]["target"] == "wd-Q18733656",
      "Cho Hee-dae duplicate points at the Chief Justice record")

# 2) 바로잡기 원장: QID 단위이며, 이름·ID 필드는 지우지 않는다.
for pid, fix in corrections.get("corrections", {}).items():
    check(bool(B.CANONICAL_QID.fullmatch(pid)), f"correction is keyed by a wd-Q id: {pid}")
    check(not ({"id", "name"} & set(fix.get("drop") or [])), f"correction never drops id/name: {pid}")
    check(bool(fix.get("reason")) and bool(fix.get("evidence")) and bool(fix.get("checked")),
          f"correction entry carries reason, evidence and a check date: {pid}")
check(corrections["corrections"]["wd-Q112021557"]["drop"] == ["birth_date", "primary_org"],
      "Rapper Cho Hee-cheol drops the politician's birth year and party")

# 3) 빌드 적용: 가짜 프로필로 합치기·바로잡기가 이름이 아닌 QID로만 동작하는지 본다.
chief = {"id": "wd-Q18733656", "name": "조희대", "category": "legal", "description": "대한민국 제17대 대법원장",
         "birth_date": "1957", "birth_places": ["경주시", "경상북도"], "primary_org": "대법원",
         "educations": ["서울대학교 법학전문대학원"], "info_level": "full"}
thin = {"id": "elite-fa32c6e34c2e", "name": "조희대", "category": "legal",
        "description": "대한민국 대법원 대한민국 대법원장", "primary_org": "대한민국 대법원",
        "birth_places": ["경상북도"], "occupations": ["대한민국 대법원장"], "info_level": "thin"}
rapper = {"id": "wd-Q112021557", "name": "조희철", "category": "culture", "description": "대한민국의 가수",
          "birth_date": "1928", "primary_org": "평화민주당", "occupations": ["가수"], "info_level": "basic"}
politician = {"id": "wd-Q19162064", "name": "조희철", "category": "politics", "description": "대한민국의 정치인",
              "birth_date": "1928", "primary_org": "평화민주당", "occupations": ["정치인"], "info_level": "basic"}
other_namesake = {"id": "wd-Q99999999", "name": "조희대", "category": "culture", "description": "대한민국의 가수",
                  "info_level": "thin"}
lawmaker = {"id": "wd-Q97199944", "name": "김기덕", "category": "politics", "description": "대한민국의 정치인",
            "birth_date": "1954", "primary_org": "더불어민주당", "occupations": ["정치인"], "info_level": "basic"}
lawmaker_thin = {"id": "p-9bc7632f720d", "name": "김기덕", "category": "politics",
                 "primary_org": "더불어민주당", "primary_role": "서울특별시 마포구제4선거구 시·도의원",
                 "occupations": ["서울특별시 마포구제4선거구 시·도의원"], "info_level": "basic"}
director = {"id": "wd-Q212990", "name": "김기덕", "category": "culture", "description": "대한민국의 영화 감독",
            "birth_date": "1960", "occupations": ["영화 감독"], "info_level": "full"}
actress = {"id": "wd-Q16799651", "name": "손하윤", "category": "culture", "description": "대한민국 여배우", "birth_date": "1989",
           "primary_org": "씽크론 아케더미", "wiki": {"s": "손하윤(2007년 10월 27일 ~ )은 대한민국의 테니스 선수이다."}, "info_level": "basic"}
archer = {"id": "wd-Q22958790", "name": "최용희", "category": "sports", "description": "대한민국의 양궁 선수", "birth_date": "1984",
          "occupations": ["알파인 스키 선수"], "wiki": {"s": "최용희(1971년 6월 25일~)는 대한민국의 알파인 스키 선수"}, "info_level": "basic"}
profiles = {p["id"]: dict(p) for p in (actress, archer, chief, thin, rapper, politician, other_namesake,
                                       lawmaker, lawmaker_thin, director)}
aliases = {}
B.apply_identity_merges(profiles, aliases, {}, {})
check("elite-fa32c6e34c2e" not in profiles, "Duplicate elite row is removed")
check(aliases.get("elite-fa32c6e34c2e") == "wd-Q18733656", "Old link redirects to the Chief Justice record")
check(profiles["wd-Q18733656"]["birth_date"] == "1957", "Canonical birth year is untouched by the merge")
check("경상북도" in profiles["wd-Q18733656"]["birth_places"], "Canonical keeps its birth places")
check("wd-Q99999999" in profiles, "A different namesake with the same name is NOT merged")
check("p-9bc7632f720d" not in profiles and aliases.get("p-9bc7632f720d") == "wd-Q97199944",
      "Politician Kim Ki-duk's duplicate redirects to his own record")
check(profiles["wd-Q97199944"]["birth_date"] == "1954", "Politician Kim Ki-duk keeps his birth year")
check(profiles["wd-Q212990"] == director, "Film director Kim Ki-duk is untouched by the merge")

fixed, stripped = B.apply_identity_corrections(profiles)
check("wd-Q112021557:birth_date" in fixed and "wd-Q112021557:primary_org" in fixed,
      "Rapper record loses the politician's birth year and party")
check(profiles["wd-Q112021557"].get("birth_date") is None and profiles["wd-Q112021557"].get("primary_org") is None,
      "Rapper record no longer carries 1928 / 평화민주당")
check(profiles["wd-Q19162064"]["birth_date"] == "1928"
      and profiles["wd-Q19162064"]["primary_org"] == "평화민주당",
      "Politician record is untouched")
check(profiles["wd-Q112021557"]["info_level"] == "basic", "Rapper stays a basic (identified) profile")

check(not {"wiki", "primary_org"} & set(profiles["wd-Q16799651"]) and profiles["wd-Q16799651"]["birth_date"] == "1989",
      "Actress Son Ha-yoon loses the tennis player's article and club, keeps her birth year")
check(not {"wiki", "occupations"} & set(profiles["wd-Q22958790"]) and profiles["wd-Q22958790"]["birth_date"] == "1984",
      "Archer Choi Yong-hee loses the skier's article and job, keeps his birth year")

# 4) 문화 프로필에 정당 소속이 붙으면 빌드가 지운다(같은 오염의 다른 가수).
singer = {"id": "wd-Q12345678", "name": "박윤수", "category": "culture", "description": "대한민국의 가수",
          "primary_org": "국민의힘", "occupations": ["가수"], "info_level": "basic"}
profiles[singer["id"]] = singer
_, stripped = B.apply_identity_corrections(profiles)
check(any("wd-Q12345678" in s for s in stripped), "Another singer's party org is stripped")
check(profiles["wd-Q12345678"].get("primary_org") is None, "Stripped singer keeps no party org")

print(("FAILED %d" % fails) if fails else "all identity correction checks passed")
raise SystemExit(1 if fails else 0)
