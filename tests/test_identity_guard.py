#!/usr/bin/env python3
"""동명이인 오탐 교차검증(scripts/identity_guard.py)과 스포트라이트 적용을 검사한다.

  python3 tests/test_identity_guard.py

2026-12-05 세종 중학교 흉기살인 피의자 `김건학(35)`이 가수 `이도`(본명 김건학, 1997년생)로
노출된 사고를 고정 사례로 잡고, 정상 연결이 막히지 않는지도 함께 본다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import identity_guard as G  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


SINGER = {
    "id": "wd-Q60529282", "name": "이도", "aliases": [], "birth_date": "1997-07-26",
    "description": "South Korean singer and dancer", "occupations": ["가수", "래퍼", "무용가"],
    "category": "culture", "sitelinks": 1, "name_unique": True,
}
SINGER_WIKI = {
    "title": "이도 (가수)",
    "desc": "이도(본명: 김건학, 1997년 7월 26일 ~ )은 대한민국의 가수다.",
    "extract": "이도(본명: 김건학, 1997년 7월 26일 ~ )은 대한민국의 가수다. 보이 그룹 원어스의 일원이다.",
    "url": "https://ko.wikipedia.org/wiki/이도_(가수)",
}
MURDER = [
    "세종시 중학교 흉기살인 피의자, 35세 김건학… 경찰 신상공개",
    "‘2명 사상’ 세종 흉기난동범 35살 김건학…경찰, 신상 공개",
    "세종 중학교 흉기 살해범은 35세 김건학…경찰 신상공개",
]

# 1) 사고 사례: 이름(김건학)이 예명(이도)의 본명과 같고, 기사의 나이가 프로필과 다르다.
verdict = G.assess("김건학", SINGER_WIKI, MURDER, SINGER)
check(verdict["decision"] == "hold", "가수 이도(본명 김건학) ↔ 35세 살인 피의자 김건학 = 보류")
check(any("출생연도 충돌" in reason for reason in verdict["reasons"]), "충돌 사유에 출생연도 차이를 적는다")
check(any("명예" in reason for reason in verdict["reasons"]), "명예 관련 기사임을 사유에 남긴다")

# 2) 가수 본인의 실제 기사는 계속 붙는다.
ok = G.assess("이도", SINGER_WIKI, ["원어스 이도, 새 앨범 발표…“오래 준비한 곡”"], SINGER)
check(ok["decision"] == "link", "가수 이도 본인 기사는 그대로 연결")

# 3) 범죄 기사라도 이름·직업·나이가 맞으면 명백한 공인은 연결한다.
POLITICIAN = {
    "id": "wd-Q1", "name": "김철수", "aliases": [], "birth_date": "1965-03-01",
    "description": "대한민국의 국회의원", "occupations": ["정치인", "국회의원"],
    "category": "politics", "sitelinks": 60, "name_unique": True,
}
ok = G.assess("김철수", {"title": "김철수", "desc": "대한민국의 국회의원"},
              ["김철수 의원, 횡령 혐의로 기소…만 61세"], POLITICIAN)
check(ok["decision"] == "link", "이름·직업·나이가 맞는 공인의 범죄 기사는 연결")

# 4) 흔한 이름 + 범죄 기사 + 단서 없음 → 보류
COMMON = {**SINGER, "name": "이도", "name_unique": False}
bad = G.assess("이도", SINGER_WIKI, ["이도, 흉기 난동 혐의로 체포"], COMMON)
check(bad["decision"] == "hold", "흔한 이름의 범죄 기사는 식별 신호가 없으면 보류")

# 5) 범죄와 무관해도 나이가 어긋나면 잇지 않는다.
bad = G.assess("이도", SINGER_WIKI, ["70세 이도, 노래 인생 50년"], SINGER)
check(bad["decision"] == "hold", "범죄 기사가 아니어도 나이가 어긋나면 보류")

# 6) 직업 표현만 다른 경우는 막지 않는다 — 제목의 직업어는 다른 사람에게 붙기도 한다.
ok = G.assess("이도", SINGER_WIKI, ["이도, 기자회견서 입장 밝혀"], SINGER)
check(ok["decision"] == "link", "직업 표현이 달라도 범죄와 무관하면 연결")

# 6-1) 이름 뒤에 붙은 숫자는 다른 사람(사위·딸)의 나이일 수 있으므로 생년 근거로 쓰지 않는다.
ok = G.assess("젠슨 황", {"title": "젠슨 황", "desc": "미국의 기업인"},
              ["젠슨 황 35세 사위 초고속 승진"], {"id": "wd-Q2", "name": "젠슨 황", "aliases": [],
                                                "birth_date": "1963", "description": "미국의 기업인",
                                                "occupations": ["CEO"], "category": "business",
                                                "sitelinks": 40, "name_unique": True})
check(ok["decision"] == "link", "이름 뒤 숫자를 다른 사람 나이로 오해하지 않는다")

# 7) 사람이 원문으로 확인한 건은 그 판단을 따른다(확인 원장).
old = G.CONFIRMATIONS
try:
    import json as _json
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "confirm.json"
        path.write_text(_json.dumps({"pairs": [{"person_id": "wd-Q60529282", "name": "김건학",
                                               "reason": "원문 확인: 동일 인물"}]}), encoding="utf-8")
        G.CONFIRMATIONS = path
        ok = G.assess("김건학", SINGER_WIKI, MURDER, SINGER)
        check(ok["decision"] == "link", "사람이 확정한 연결은 보류하지 않는다")
finally:
    G.CONFIRMATIONS = old

# 8) 보류 원장 기록
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    old = G.HOLDS
    G.HOLDS = Path(tmp) / "holds.json"
    try:
        G.record_hold("김건학", SINGER, {**verdict, "evidence": MURDER[:1]}, source="test")
        import json as _json
        ledger = _json.loads(G.HOLDS.read_text(encoding="utf-8"))
        row = ledger["holds"]["wd-Q60529282|김건학"]
        check(row["person"] == "이도" and row["reasons"], "보류한 연결을 사유와 함께 원장에 남긴다")
    finally:
        G.HOLDS = old

print(("FAILED %d" % fails) if fails else "all identity guard checks passed")
raise SystemExit(1 if fails else 0)
