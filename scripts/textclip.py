"""긴 글을 자를 때 문장 중간에서 끊지 않는다(렛츠 공통 규칙).

limit 안이면 그대로 둔다. 넘으면 limit 앞쪽에서 가장 가까운 문장 끝(다. / . ! ?)에서 자르고,
문장 끝이 너무 앞이면(limit의 40% 미만) 마지막 띄어쓰기에서 자르고 '…'를 붙인다.
"""
from __future__ import annotations
import re

_END = re.compile(r"(?<=[가-힣)”’\"」』a-zA-Z0-9][.!?])(?=\s|$)")


def clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    head = text[:limit]
    ends = [m.end() for m in _END.finditer(head)]
    if ends and ends[-1] >= limit * 0.4:
        return head[: ends[-1]].strip()
    cut = head.rsplit(" ", 1)[0] if " " in head else head
    return cut.rstrip(" ,;:·(") + "…"


def is_midcut(text: str, limit: int) -> bool:
    """limit 근처에서 문장 끝 없이 끊긴 흔적(과거 text[:limit] 절단)."""
    text = (text or "").strip()
    return len(text) >= limit - 1 and not text.endswith((".", "다", "…", ")", "”", "\"", "」"))
