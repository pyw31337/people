#!/usr/bin/env python3
"""학력 줄의 학제 표시(js/people-nbp.js SCHOOL_LEVEL)가 학교를 잘못 분류하지 않는지 검사한다.

  python3 tests/test_school_level.py
"""
import json
import re
import subprocess
from pathlib import Path

CASES = {
    "Academy of the Federal Security Service of the Russian Federation": "", "Zhukovsky Air Force Engineering Academy": "",
    "United States Merchant Marine Academy": "", "Phillips Exeter Academy": "",
    "Wendell Phillips Academy High School": "고등학교", "The Manchester Grammar School": "고등학교", "Lycée Carnot": "고등학교",
    "Harvard Law School": "대학원", "Stanford Graduate School of Business": "대학원", "Undergraduate College": "대학교",
    "서울대학교": "대학교", "중동중학교": "중학교", "서울고등학교": "고등학교",
}
src = (Path(__file__).resolve().parents[1] / "js" / "people-nbp.js").read_text(encoding="utf-8")
code = re.search(r"const SCHOOL_LEVEL = .*?'대학교';", src, re.S)[0]
out = subprocess.run(["node", "-e", code + "\nconsole.log(JSON.stringify(JSON.parse(process.argv[1]).map(SCHOOL_LEVEL)))", json.dumps(list(CASES))],
                     check=True, capture_output=True, text=True)
got = dict(zip(CASES, json.loads(out.stdout)))
assert got == CASES, {k: (v, CASES[k]) for k, v in got.items() if v != CASES[k]}
print("OK school level", len(CASES))
