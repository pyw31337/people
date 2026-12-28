#!/usr/bin/env python3
"""데이터 검증 P0 감사: 원장 샤드의 중복·코드명·헤더명·미래 생년을 센다."""
import collections, glob, json, re
from datetime import date

CODE = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9]{6,12}$")
QID = re.compile(r"^(?:wd:)?(Q\d+)$")
IDENT = re.compile(r"^[A-Za-z]{2,6}:\S+$")
HEADER = {"성명","이름","직위","직책","소속","기관","부서","정당","지역구","생년월일","출생","사망","학력","경력","비고","번호","연번","구분","분야","종목","단체","회사","학교","전공","자격","수상","작품","역할","직업","국적","성별","주소","연락처","홈페이지","출처","기준일","명단","목록","합계","소계","총계","name","Name","NAME"}
rows = {}
for path in sorted(glob.glob("data/profiles/*.json")):
    rows.update(json.load(open(path, encoding="utf-8"))["profiles"])
print("TOTAL", len(rows))
print("ID_PREFIX", collections.Counter(re.split(r"[-_]", k)[0] for k in rows).most_common(20))
print("SOURCE", collections.Counter(str(v.get("source") or "") for v in rows.values()).most_common(25))
fields = collections.Counter()
for v in rows.values():
    fields.update(k for k, val in v.items() if val not in (None, "", [], {}))
print("FIELDS", fields.most_common(60))

def canon(pid, v):
    if pid.startswith("wd-Q"):
        return pid[3:]
    for key in ("wikidata_id","qid","source_name","canonical_id","wikidata"):
        m = QID.match(str(v.get(key) or "").strip())
        if m:
            return m.group(1)
    for key in ("source_url","wikidata_url","url"):
        m = re.search(r"wikidata\.org/wiki/(Q\d+)", str(v.get(key) or ""))
        if m:
            return m.group(1)
    return ""

def excess(groups):
    dup = {k: v for k, v in groups.items() if len(v) > 1}
    return len(dup), sum(len(v) - 1 for v in dup.values()), dup

for label, keyfn in [
    ("CANONICAL_QID", lambda pid, v: canon(pid, v)),
    ("NAME_BIRTH", lambda pid, v: (str(v.get("name") or "").strip(), str(v.get("birth_date") or "")[:4]) if v.get("name") and v.get("birth_date") else None),
    ("NAME_DESC", lambda pid, v: (str(v.get("name") or "").strip(), str(v.get("description") or "").strip()) if v.get("name") and v.get("description") else None),
    ("NAME_ONLY", lambda pid, v: str(v.get("name") or "").strip() or None),
    ("NAME_BIRTH_OR_DESC", lambda pid, v: (str(v.get("name") or "").strip(), str(v.get("birth_date") or "")[:4] or str(v.get("description") or "").strip()) if v.get("name") and (v.get("birth_date") or v.get("description")) else None),
]:
    groups = collections.defaultdict(list)
    for pid, v in rows.items():
        k = keyfn(pid, v)
        if k:
            groups[k].append(pid)
    ng, ex, dup = excess(groups)
    print(label, "groups", ng, "excess", ex, "pct", round(100 * ex / len(rows), 2))
    for k, ids in list(dup.items())[:5]:
        print("  EX", k, ids[:6], [(rows[i].get("name"), rows[i].get("source"), rows[i].get("birth_date")) for i in ids[:3]])

# canonical 중복의 형태: 어떤 id 접두 조합인가
cg = collections.defaultdict(list)
for pid, v in rows.items():
    c = canon(pid, v)
    if c:
        cg[c].append(pid)
combo = collections.Counter()
for ids in cg.values():
    if len(ids) > 1:
        combo[tuple(sorted(re.split(r"[-_]", i)[0] for i in ids))] += len(ids) - 1
print("CANONICAL_COMBO_EXCESS", combo.most_common(20))
print("ROWS_WITH_CANONICAL", sum(1 for pid, v in rows.items() if canon(pid, v)))
print("NONWD_WITH_CANONICAL", sum(1 for pid, v in rows.items() if canon(pid, v) and not pid.startswith("wd-")))

for label, pat in [("CODE_NAME", CODE), ("QID_NAME", QID), ("IDENT_NAME", IDENT)]:
    hit = [(pid, v) for pid, v in rows.items() if pat.match(str(v.get("name") or "").strip())]
    print(label, len(hit), collections.Counter(str(v.get("source") or "") for _, v in hit).most_common(15))
    print("  EX", [(pid, v.get("name"), v.get("source")) for pid, v in hit[:8]])

head = [(pid, v) for pid, v in rows.items() if str(v.get("name") or "").strip() in HEADER]
print("HEADER_NAME", len(head), collections.Counter(str(v.get("name")) for _, v in head).most_common())
print("  EX", [(pid, v.get("name"), v.get("source"), v.get("description")) for pid, v in head[:20]])
susp = collections.Counter(str(v.get("name") or "").strip() for v in rows.values() if re.search(r"(명단|목록|헤더|header|성명|직위)$", str(v.get("name") or "").strip(), re.I))
print("HEADER_SUSPECT", susp.most_common(30))

year_now = date.today().year
future = [(pid, v) for pid, v in rows.items() if re.match(r"\d{4}", str(v.get("birth_date") or "")) and int(str(v["birth_date"])[:4]) > year_now]
print("FUTURE_BIRTH", len(future), collections.Counter(str(v.get("birth_date"))[:4] for _, v in future).most_common())
print("  SRC", collections.Counter(str(v.get("source") or "") for _, v in future).most_common())
print("  EX", [(pid, v.get("name"), v.get("birth_date"), v.get("death_date"), v.get("source"), v.get("description")) for pid, v in future[:20]])
for field in ("death_date",):
    fut = [(pid, v) for pid, v in rows.items() if re.match(r"\d{4}", str(v.get(field) or "")) and int(str(v[field])[:4]) > year_now]
    print("FUTURE_" + field.upper(), len(fut), [(pid, v.get("name"), v.get(field)) for pid, v in fut[:10]])
bad = [(pid, v) for pid, v in rows.items() if v.get("birth_date") and v.get("death_date") and str(v["death_date"])[:4] < str(v["birth_date"])[:4]]
print("DEATH_BEFORE_BIRTH", len(bad))
