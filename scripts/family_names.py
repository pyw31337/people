"""가족 이름 정규화.

인포박스 배우자 칸 '김유진 (2016년 결혼, 2018년 이혼)'을 괄호를 제거하기 전에
쉼표로 나누면 '김유진 (2016년 결혼'과 '2018년 이혼)' 두 행이 생긴다.
괄호 묶음을 먼저 제거하고, 결혼/이혼 이벤트 조각은 이름으로 만들지 않는다.
"""
from __future__ import annotations

import re

FAMILY_EVENT_ONLY = re.compile(
    r"^\(?\s*(?:\d{4}\s*년?\s*)?(결혼|이혼|재혼|사별|별거|사망)\s*\)?$"
    r"|^\d{4}\s*년\s*(결혼|이혼|재혼|사별|별거|사망)\b.*\)?$")


def _clean(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _strip_parentheticals(text: str) -> str:
    while True:
        stripped = re.sub(r"\s*\([^()]*\)", "", text).strip()
        if stripped == text:
            return text
        text = stripped


def family_name(value) -> str:
    """가족 이름 한 개만 남긴다. 이벤트 조각은 이름이 아니므로 빈 값.

    '김유진 (2016년 결혼' -> '김유진', '2018년 이혼)' -> '' (없는 이름을 만들지 않는다).
    """
    text = _strip_parentheticals(_clean(value))
    text = text.split("(", 1)[0].strip(" ,;/)")
    if not text or FAMILY_EVENT_ONLY.match(text) or re.match(r"^\d{4}\s*년", text):
        return ""
    if not re.search(r"[가-힣A-Za-z]", text):
        return ""
    return text[:40]


def split_family_names(value) -> list:
    """인포박스 가족 칸을 이름 목록으로 나눈다. 괄호를 먼저 제거해 괄호 안
    쉼표에서 쪼개지 않는다: '김유진 (2016년 결혼, 2018년 이혼)' -> ['김유진']."""
    text = re.sub(r"\([^)]*$", "", _strip_parentheticals(_clean(value)))
    names = []
    for part in re.split(r"[,;/]", text):
        name = family_name(part)
        if 1 < len(name) <= 40 and name not in names:
            names.append(name)
    return names
