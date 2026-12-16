#!/usr/bin/env python3
"""긴 글 자르기 규칙: 문장 중간에서 끊지 않는다."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from textclip import clip, is_midcut

fail = 0
def check(ok, msg):
    global fail
    if not ok:
        fail += 1; print("FAIL", msg)

t = "윤석열은 국회를 폐쇄하고 병력을 동원했다. 이후 국회가 계엄 해제 요구 결의안을 통과시키면서 계엄령을 해제하였고 논란이 있었다"
check(clip(t, 200) == t, "한도 안이면 그대로")
check(clip(t, 40) == "윤석열은 국회를 폐쇄하고 병력을 동원했다.", "문장 끝에서 자른다")
long = "가나다 " * 60
check(clip(long, 50).endswith("…") and not clip(long, 50).endswith("가나…"[:0] + "나다 …"), "문장 끝이 없으면 띄어쓰기에서 자르고 말줄임표")
check(len(clip(long, 50)) <= 51, "한도를 넘지 않는다")
check(is_midcut("가" * 160, 160) and not is_midcut("가" * 159 + ".", 160), "중간 절단 감지")
print("OK textclip" if not fail else f"실패 {fail}건"); sys.exit(1 if fail else 0)
