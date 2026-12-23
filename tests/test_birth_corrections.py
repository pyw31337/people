"""출생연도 바로잡기(data/birth_corrections.json) 검사. 실행: python3 tests/test_birth_corrections.py"""
import contextlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_public_site as B  # noqa: E402


def check(ok, label):
    print("  ok " if ok else "FAIL", label)
    if not ok:
        raise SystemExit(1)


people = json.loads((ROOT / "data" / "birth_corrections.json").read_text(encoding="utf-8"))["people"]
check(all(re.fullmatch(r"wd-Q\d+", pid) for pid in people), "이름이 아니라 QID로만 지정한다")
check(all(row["basis"] and row["source"].startswith("https://") and row["checked"] for row in people.values()), "근거·출처·확인일이 모두 있다")
check(all(re.fullmatch(r"(\d{4})?", row["birth"]) and row["birth"] != row["from"][:4] for row in people.values()), "바로잡은 값은 연도이거나 빈 값이고 옛 값과 다르다")
check(not {"wd-Q165210", "wd-Q24000516", "wd-Q16080572"} & set(people), "국회 공식 생년월일이 있는 의원(김영삼·박찬대·김태년)은 건드리지 않는다")


def apply(raw):
    with contextlib.redirect_stdout(io.StringIO()):
        return B.apply_birth_corrections(raw)


pid, fix = "wd-Q76823543", people["wd-Q76823543"]
raw = {pid: {"name": "황인엽", "birth_date": fix["from"]}, "wd-Q1": {"name": "황인엽", "birth_date": fix["from"]}}
check(apply(raw) == {pid} and raw[pid]["birth_date"] == "1991", "1492년생으로 나오던 배우 황인엽을 1991년으로 바로잡는다")
check(raw["wd-Q1"]["birth_date"] == fix["from"], "이름과 생일이 같아도 다른 QID에는 닿지 않는다")
raw = {pid: {"name": "황인엽", "birth_date": "1991-01-19"}}
check(not apply(raw) and raw[pid]["birth_date"] == "1991-01-19", "원천이 고쳐졌으면 새 값을 덮어쓰지 않는다")
pid, fix = "wd-Q6677521", people["wd-Q6677521"]
raw = {pid: {"name": "김영호", "birth_date": fix["from"], "description": "대한민국의 배우 (1967년~)"}}
apply(raw)
check(raw[pid]["birth_date"] == "1965" and raw[pid]["description"] == "대한민국의 배우", "설명 끝에 남은 틀린 연도도 지운다")
print("all birth correction checks passed")
