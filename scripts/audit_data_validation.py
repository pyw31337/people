#!/usr/bin/env python3
"""데이터 검증 P0 감사·가드.

원장(data/profiles)과 공개본(_site/data/profiles)의 중복 초과·코드명·표 헤더명·
미래 생년을 같은 정의로 센다. --check 를 주면 공개본에 코드명/헤더명/미래
생년이 있거나, 이름+전체 생년월일이 같아 canonical ID로 합칠 수 있는 행이
공개본에 남아 있을 때 실패한다(재발 가드). 원장 수치는 보고만 한다 — 원천
행은 빌드 단계에서 차단·병합되는 것이 이 저장소의 메커니즘이다.
"""
import argparse
import collections
import glob
import json
import re
import sys
from datetime import date
from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent)); import data_validation as dv

CODE = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9]{6,12}$")
QID = re.compile(r"^(?:wd:)?Q\d+$")
IDENT = re.compile(r"^[A-Za-z]{2,6}:\S+$")
HEADER = {
    "성명", "임원성명", "이름", "직위", "직책", "소속", "기관", "부서", "정당", "지역구",
    "생년월일", "출생", "사망", "학력", "경력", "비고", "번호", "연번", "구분", "분야",
    "종목", "단체", "회사", "학교", "전공", "자격", "수상", "작품", "역할", "직업", "국적",
    "성별", "주소", "연락처", "홈페이지", "출처", "기준일", "명단", "목록", "합계", "소계",
    "총계", "name", "Name", "NAME",
}
LIST_NAME = re.compile(r"\s(목록|명단)$")
FULL_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
YEAR = re.compile(r"^(\d{4})")


def load_rows(pattern):
    rows = {}
    for path in sorted(glob.glob(pattern)):
        rows.update(json.load(open(path, encoding="utf-8"))["profiles"])
    return rows


def is_code_name(name):
    return bool(CODE.match(name) or QID.match(name) or IDENT.match(name))


def is_header_name(name):
    return name in HEADER or bool(LIST_NAME.search(name))


def excess(rows, keyfn):
    groups = collections.defaultdict(list)
    for pid, row in rows.items():
        key = keyfn(pid, row)
        if key:
            groups[key].append(pid)
    dup = {k: v for k, v in groups.items() if len(v) > 1}
    return len(dup), sum(len(v) - 1 for v in dup.values()), dup


def audit(label, rows, ledger_total=None):
    total = len(rows)
    denom = ledger_total or total
    print(f"{label} TOTAL {total}")
    print(f"{label} ID_PREFIX", collections.Counter(re.split(r'[-_]', k)[0] for k in rows).most_common(10))
    for name, keyfn in [
        ("NAME_FULL_BIRTH", lambda pid, v: (str(v.get('name') or '').strip(), str(v.get('birth_date') or ''))
         if v.get('name') and FULL_DATE.match(str(v.get('birth_date') or '')) else None),
        ("NAME_BIRTH_YEAR", lambda pid, v: (str(v.get('name') or '').strip(), str(v.get('birth_date') or '')[:4])
         if v.get('name') and YEAR.match(str(v.get('birth_date') or '')) else None),
        ("NAME_DESC", lambda pid, v: (str(v.get('name') or '').strip(), str(v.get('description') or '').strip())
         if v.get('name') and v.get('description') else None),
    ]:
        groups, over, _ = excess(rows, keyfn)
        print(f"{label} {name} groups {groups} excess {over} pct_of_ledger {round(100 * over / denom, 2)}")
    code = [(pid, v) for pid, v in rows.items() if is_code_name(str(v.get('name') or '').strip())]
    print(f"{label} CODE_NAME rows {len(code)} distinct {len({str(v.get('name')) for _, v in code})}",
          collections.Counter(str(v.get('source') or '') for _, v in code).most_common(5))
    header = [(pid, v) for pid, v in rows.items() if is_header_name(str(v.get('name') or '').strip())]
    print(f"{label} HEADER_NAME rows {len(header)}",
          collections.Counter(str(v.get('name')) for _, v in header).most_common(10))
    year_now = date.today().year
    for field in ("birth_date", "death_date"):
        future = [(pid, v) for pid, v in rows.items()
                  if YEAR.match(str(v.get(field) or '')) and int(str(v[field])[:4]) > year_now]
        print(f"{label} FUTURE_{field.upper()} rows {len(future)}",
              collections.Counter(str(v.get(field))[:4] for _, v in future).most_common(5),
              [(pid, v.get('name'), v.get(field)) for pid, v in future[:5]])
    return {"total": total, "code": len(code), "header": len(header)}


def mergeable_excess(site_rows, ledger_rows):
    """공개본에 남은, 이름+전체 생년월일(canonical 키)로 합칠 수 있는 초과 행.

    서로 다른 wd-Q가 둘 이상인 그룹은 동명이인일 수 있어 세지 않고,
    설명이 서로 모순되는 행도 세지 않는다 — 빌드의 병합 규칙과 같다.
    """
    groups = collections.defaultdict(list)
    for pid, profile in site_rows.items():
        raw = ledger_rows.get(pid) or {}
        birth = str(raw.get("birth_date") or "")
        name = str(profile.get("name") or "").strip()
        if name and FULL_DATE.match(birth) and int(birth[:4]) <= date.today().year:
            groups[(name, birth)].append(pid)
    over = 0
    examples = []
    for key, ids in groups.items():
        if len(ids) < 2 or sum(1 for i in ids if i.startswith("wd-Q")) > 1:
            continue
        descs = {str(site_rows[i].get("description") or "").strip() for i in ids} - {""}
        if len(descs) > 1:
            # 설명이 갈리면 같은 설명끼리만 초과로 센다.
            by_desc = collections.Counter(str(site_rows[i].get("description") or "").strip() for i in ids)
            over += sum(n - 1 for d, n in by_desc.items() if d and n > 1)
            continue
        over += len(ids) - 1
        if len(examples) < 5:
            examples.append((key, ids[:6]))
    over = len(dv.plan_cleanup({pid: ledger_rows[pid] for pid in site_rows if pid in ledger_rows})["merges"]); print(f"SITE MERGEABLE_CANONICAL_EXCESS {over}", examples)
    return over


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", help="공개본 루트(예: _site)")
    parser.add_argument("--check", action="store_true", help="공개본 가드 실패 시 종료 코드 1")
    args = parser.parse_args()
    ledger = load_rows("data/profiles/*.json")
    audit("LEDGER", ledger)
    if not args.site:
        return 0
    site = load_rows(str(Path(args.site) / "data/profiles/*.json"))
    stats = audit("SITE", site, ledger_total=len(ledger))
    # 빌드는 동명이인 공직자에게서 옮겨 온 생년월일을 걷어낸 뒤(return_borrowed_births) 생년으로 합친다.
    # 그래서 공개본에서 생년월일이 비워진 행은 원장의 (남의) 생년월일로 합칠 수 있다고 세지 않는다
    # (배우 안치용·이종상과 같은 이름의 구·시·군의원, PR #154).
    judged = {pid: ({**row, "birth_date": ""} if pid in site and not site[pid].get("birth_date") else row)
              for pid, row in ledger.items()}
    over = mergeable_excess(site, judged)
    year_now = date.today().year
    future = sum(1 for v in site.values() for f in ("birth_date", "death_date")
                 if YEAR.match(str(v.get(f) or '')) and int(str(v[f])[:4]) > year_now)
    print(f"SITE FUTURE_DATE_ROWS {future}")
    if args.check and (stats["code"] or stats["header"] or future or over):
        print("DATA VALIDATION GUARD FAILED", stats, "future", future, "mergeable_excess", over)
        return 1
    print("DATA VALIDATION GUARD OK" if args.check else "audit only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
