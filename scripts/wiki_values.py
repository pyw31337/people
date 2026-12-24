"""위키백과 정보상자의 예약값 — 편집자가 칸에 적지만 사실이 아닌 지시어.

‘작가 정보’·‘예술가 정보’·‘철학자 정보’ 같은 틀은 `출생지 = 값찾기`라고 적으면 그 칸을 위키데이터에서 읽어 화면에
채운다(`{{#ifeq:{{{출생지|}}}|값찾기|{{#invoke:Wikidata|…}}}}`). 원문을 읽는 수집기에는 지시어만 보여서
출생지·학력·수상·배우자가 모두 ‘값찾기’인 프로필이 410건 공개됐다(2026-12-24).

칸 전체가 지시어일 때만 버린다. ‘쌀 제값찾기 운동’처럼 글 속에 들어 있는 말은 건드리지 않는다.
"""
from __future__ import annotations

import re

RESERVED = ("값찾기",)
# 주석이 칸 경계에서 잘리면 ‘값찾기 -->’, ‘값찾기 <!-- 데이터 미탑재 …’로 남는다.
_RESERVED = re.compile(r"\s*(?:" + "|".join(map(re.escape, RESERVED)) + r")\s*(?:-->|<!--.*)?\s*", re.S | re.I)


def is_reserved(value) -> bool:
    """값 전체가 정보상자 예약값인가."""
    return isinstance(value, str) and bool(_RESERVED.fullmatch(value))


def known_info(info) -> dict:
    """정보상자 칸 가운데 예약값이 아닌 것만. 이미 저장된 옛 기록을 읽을 때 쓴다."""
    return {key: value for key, value in (info or {}).items() if not is_reserved(value)}
