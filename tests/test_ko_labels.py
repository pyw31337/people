#!/usr/bin/env python3
"""ko_labels — 위키데이터 영문 설명을 한국어로 옮기는 규칙 회귀 테스트.

원칙: 사전에 있는 말만 옮기고, 모르는 말이 하나라도 있으면 원문 그대로 둔다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ko_labels as K  # noqa: E402


def check(got, want, message):
    print(("  ok  " if got == want else "  FAIL ") + f"{message}: {got!r}")
    if got != want:
        raise SystemExit(1)


check(K.description("South Korean politician"), "대한민국의 정치인", "국적+직업")
check(K.description("South Korean singer"), "대한민국의 가수", "국적+직업(가수)")
check(K.description("South Korean lawyer and politician"), "대한민국의 변호사·정치인", "직업 둘(and)")
check(K.description("South Korean lawyer and judge"), "대한민국의 변호사·판사", "직업 둘(변호사·판사)")
check(K.description("South Korean actor and singer"), "대한민국의 배우·가수", "직업 둘(배우·가수)")
check(K.description("South Korean singer, actor"), "대한민국의 가수·배우", "직업 둘(쉼표)")
check(K.description("American actress (born 1987)"), "미국의 배우 (1987년생)", "출생 연도 괄호")
check(K.description("South Korean politician (1981-)"), "대한민국의 정치인 (1981–)", "활동 연도 괄호")
check(K.description("South Korean judoka (1997-)"), "대한민국의 유도 선수 (1997–)", "직업+연도 괄호")
check(K.description("researcher (ORCID 0000-0002-8078-1155)"), "연구자", "ORCID 괄호는 뺀다")
check(K.description("male curler"), "컬링 선수", "male 한정어")
check(K.description("Olympic wrestler"), "레슬링 선수", "Olympic 한정어")
check(K.description("South Korean association football player"), "대한민국의 축구 선수", "긴 직업 이름")
check(K.description("lawyer"), "변호사", "직업 하나")
# 모르는 말·국적이 섞이면 원문 그대로 (추측 번역 금지)
check(K.description("South Korean quantum basketweaver"), "South Korean quantum basketweaver", "모르는 직업은 원문")
check(K.description("Brazilian pediatrician (1934-2010)"), "Brazilian pediatrician (1934-2010)", "모르는 국적은 원문")
check(K.description("Korean-American actor"), "Korean-American actor", "이중 국적은 원문")
check(K.description("South Korean lawyer and quantum basketweaver"), "South Korean lawyer and quantum basketweaver", "일부만 알면 원문")
check(K.description(""), "", "빈 문자열")
print("ko_labels: all checks passed")
