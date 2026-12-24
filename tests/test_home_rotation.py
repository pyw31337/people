#!/usr/bin/env python3
"""메인 이야기가 접속·날짜마다 바뀌고, 한 화면에 같은 사람이 두 번 나오지 않는지 본다(js/people-stories.js)."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

node = shutil.which("node")
if not node:
    print("  node 가 없어 건너뜀")
    sys.exit(0)
source = (Path(__file__).resolve().parents[1] / "js" / "people-stories.js").read_text(encoding="utf-8")
part = source[source.index("export function rotate"):source.index("function paintTales")]
script = Path(tempfile.mkdtemp()) / "t.mjs"
script.write_text(part + r"""
const check = (ok, text) => { console.log((ok ? '  ok  ' : '  FAIL ') + text); if (!ok) process.exit(1); };
const rows = [...'가나다라마바사'];
const firsts = rows.map((_, n) => rotate(rows, 20000, n)[0]);
check(new Set(firsts).size === rows.length, '같은 날 일곱 번 열면 일곱 가지가 모두 한 번씩 나온다');
check(rotate(rows, 20000, 0).join('') === rotate(rows, 20000, 0).join(''), '같은 날 같은 차례는 늘 같다');
check(new Set(Array.from({ length: 30 }, (_, d) => rotate(rows, 20000 + d, 0).join(''))).size > 20, '날짜가 바뀌면 차례도 바뀐다');
check([...rotate(rows, 20011, 3)].sort().join('') === [...rows].sort().join(''), '빠지거나 되풀이되는 후보가 없다');
const p = (...ids) => ids.map((id) => ({ id }));
const stories = [{ kind: 'film', people: p(1, 2, 3) }, { kind: 'pair', people: p(1, 9) }, { kind: 'pair', people: p(7, 8) }, { kind: 'tree', people: p(2), parents: p(5) },
  { kind: 'overlap', people: p(7, 4) }, { kind: 'overlap', people: p(10, 11) }, { kind: 'news', people: p(12, 13), link: {} }];
for (let n = 0; n < 8; n++) {
  const ids = Object.values(choose(stories, { day: 20000, n })).filter(Boolean).flatMap(idsOf);
  if (ids.length !== new Set(ids).size) check(false, '같은 사람이 두 번 나왔다');
}
check(true, '여덟 번을 열어도 한 화면에 같은 사람이 두 번 나오지 않는다');
""", encoding="utf-8")
sys.exit(subprocess.run([node, str(script)]).returncode)
