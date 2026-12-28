"""데이터 검증 P0의 공통 정의 — 원장 압축·빌드·감사·배포 검사가 같은 규칙을 쓴다.

- 코드명: 난독화 코드(3C23171A)·식별자(pol:NTX2814J)·맨 QID가 이름인 행.
  출처가 wikidata여도 이름이 될 수 없다.
- 표 헤더명: 표의 열 제목(구분·이름·직위·임원성명…)이나 목록 문서 제목이
  사람으로 들어간 행.
- 미래 날짜: 올해보다 뒤의 생년·사망 연도는 원천 오류다. 추정으로 고치지
  않고(2037을 1937로 만들지 않는다) 값을 비운다.
- canonical 중복: 이름과 전체 생년월일이 같은 행은 같은 사람으로 보고
  canonical ID(편집 항목 > wd-Q > 가장 풍부한 행)로 합친다. 서로 다른
  wd-Q가 둘 이상이면 동명이인일 수 있어 합치지 않는다.
"""
import collections
import re
from datetime import date

CODE_NAME = re.compile(r"^(?=.*\d)(?=.*[A-Z])[A-Z0-9]{6,12}$")
QID_NAME = re.compile(r"^(?:wd:)?Q\d+$")
IDENTIFIER_NAME = re.compile(r"^[A-Za-z]{2,6}:\S+$")
HEADER_NAMES = {
    "성명", "임원성명", "이름", "직위", "직책", "소속", "기관", "부서", "정당", "지역구",
    "생년월일", "출생", "사망", "학력", "경력", "비고", "번호", "연번", "구분", "분야",
    "종목", "단체", "회사", "학교", "전공", "자격", "수상", "작품", "역할", "직업", "국적",
    "성별", "주소", "연락처", "홈페이지", "출처", "기준일", "명단", "목록", "합계", "소계",
    "총계", "name", "Name", "NAME",
}
LIST_NAME = re.compile(r"\s(목록|명단)$")
FULL_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_VALUE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")


def clean(value):
    return str(value or "").strip()


def is_code_name(name):
    name = clean(name)
    return bool(CODE_NAME.match(name) or QID_NAME.match(name) or IDENTIFIER_NAME.match(name))


def is_header_name(name):
    name = clean(name)
    return name in HEADER_NAMES or bool(LIST_NAME.search(name))


def is_blocked_name(name):
    return is_code_name(name) or is_header_name(name)


def date_year(value):
    match = DATE_VALUE.match(clean(value))
    return int(match.group(1)) if match else None


def valid_date(value, today=None):
    """형식이 맞고 미래가 아닌 날짜만 남긴다. 월·일 범위도 검사한다."""
    text = clean(value)
    match = DATE_VALUE.match(text)
    if not match:
        return ""
    year = int(match.group(1))
    if year > (today or date.today()).year:
        return ""
    if match.group(2) and not 0 <= int(match.group(2)) <= 12:  # 00월은 연도만 아는 위키데이터 표기
        return ""
    if match.group(3) and not 0 <= int(match.group(3)) <= 31:
        return ""
    return text


def filled_fields(row):
    return sum(1 for value in row.values() if value not in (None, "", [], {}))


def plan_cleanup(rows, keep=(), protected=(), today=None):
    """원장 행 dict(id -> row)의 정리 계획을 만든다. 행을 직접 바꾸지 않는다.

    반환: {"merges": {옛 id: canonical id}, "blocked": [삭제할 id],
           "date_fixes": {id: [비울 날짜 필드]}, "residual": 합치지 않은 초과 행 수}
    keep: 삭제·병합 대상에서 제외하고 canonical 후보로 우선하는 id(편집 항목).
    protected: 건드리지 않는 id(비공개 등급 행 등).
    """
    keep, protected = set(keep), set(protected)
    today = today or date.today()
    merges, blocked, date_fixes = {}, [], {}
    for pid, row in rows.items():
        if pid in protected:
            continue
        fields = [f for f in ("birth_date", "death_date")
                  if (date_year(row.get(f)) or 0) > today.year]  # 미래 날짜만 비운다; 다른 형식은 원천 표기를 보존
        if fields:
            date_fixes[pid] = fields
    # 코드명·헤더명: 생년월일과 설명이 정확히 같은 정상 행이 하나면 그쪽으로
    # 합쳐 값을 잃지 않고, 없으면 차단(삭제)한다.
    twins = collections.defaultdict(list)
    for pid, row in rows.items():
        if pid in protected or is_blocked_name(row.get("name")):
            continue
        birth, desc = clean(row.get("birth_date")), clean(row.get("description"))
        if FULL_DATE.match(birth) and desc:
            twins[(birth, desc)].append(pid)
    for pid, row in rows.items():
        if pid in protected or pid in keep or not is_blocked_name(row.get("name")):
            continue
        candidates = twins.get((clean(row.get("birth_date")), clean(row.get("description"))), [])
        if len(candidates) == 1 or len([c for c in candidates if c.startswith("wd-Q") or c in keep]) == 1:  #         if len(candidates) == 1:
            merges[pid] = candidates[0] if len(candidates) == 1 else [c for c in candidates if c.startswith("wd-Q") or c in keep][0]
        else:
            blocked.append(pid)
    # canonical 중복: 이름 + 전체 생년월일.
    groups = collections.defaultdict(list)
    for pid, row in rows.items():
        if pid in protected or pid in merges or pid in blocked:
            continue
        name, birth = clean(row.get("name")), clean(row.get("birth_date"))
        if name and not is_blocked_name(name) and FULL_DATE.match(birth) and valid_date(birth, today):
            groups[(name, birth)].append(pid)
    residual = 0
    for ids in groups.values():
        if len(ids) < 2:
            continue
        if sum(1 for pid in ids if pid.startswith("wd-Q")) > 1:
            residual += len(ids) - 1  # 동명이인 가능 — 합치지 않는다
            continue
        by_desc = collections.defaultdict(list)
        for pid in ids:
            by_desc[clean(rows[pid].get("description"))].append(pid)
        described = [group for desc, group in by_desc.items() if desc]
        if len(described) <= 1:
            subgroups = [ids]
        else:
            # 설명이 갈리면 같은 설명끼리만 합치고, 설명 없는 행은 남긴다.
            subgroups = [group for group in described if len(group) > 1]
            residual += len(ids) - sum(len(group) for group in subgroups)
        for subgroup in subgroups:
            if len(subgroup) < 2:
                continue
            target = sorted(subgroup, key=lambda pid: (pid not in keep,
                                                        not pid.startswith("wd-Q"),
                                                        -filled_fields(rows[pid]), pid))[0]
            for pid in subgroup:
                if pid != target and pid not in keep and not (target.startswith("wd-Q") and not pid.startswith("wd-Q") and clean(rows[pid].get("description")) != clean(rows[target].get("description")) and re.search(r"(의원|시장|군수|구청장|도지사|국회의원|정치인)", clean(rows[pid].get("description")))):  # 설명이 다른 레거시 행은 동명이인 위키데이터 항목에 합치지 않는다
                    merges[pid] = target
    return {"merges": merges, "blocked": blocked, "date_fixes": date_fixes, "residual": residual}


def sanitize_profile_dates(profiles, today=None):
    """공개 프로필의 미래·형식 오류 생년/사망 날짜를 비운다(추정 금지)."""
    cleared = 0
    for profile in profiles.values():
        for field in ("birth_date", "death_date"):
            if profile.get(field) and not valid_date(profile[field], today):
                profile.pop(field, None)
                cleared += 1
        birth, death = date_year(profile.get("birth_date")), date_year(profile.get("death_date"))
        if birth and death and death < birth:
            profile.pop("death_date", None)
            cleared += 1
    return cleared


def merge_canonical_duplicates(profiles, raw_profiles, editorial, official_history=None):
    """빌드 단계 canonical 병합: 원장의 전체 생년월일로 같은 사람을 합친다.

    원장 압축 뒤에도 다른 원천(국회·공식 명부)에서 새로 생긴 중복이 남을 수
    있어, 공개 직전에도 같은 규칙(plan_cleanup)으로 한 번 더 합친다.
    """
    rows = {}
    for pid, profile in profiles.items():
        raw = raw_profiles.get(pid) or {}
        rows[pid] = {"name": profile.get("name"), "description": profile.get("description"),
                     "birth_date": raw.get("birth_date") or profile.get("birth_date"),
                     "death_date": raw.get("death_date") or profile.get("death_date")}
    plan = plan_cleanup(rows, keep=set(editorial))
    redirects = {}
    for pid, target in plan["merges"].items():
        if pid not in profiles or target not in profiles:
            continue
        base, other = profiles[target], profiles.pop(pid)
        for key, value in other.items():
            if key in ("id", "name", "category", "category_kr") or value in (None, "", [], {}):
                continue
            if isinstance(value, list):
                seen = {str(item) for item in base.get(key) or []}
                merged = [*(base.get(key) or []), *[item for item in value if str(item) not in seen]]
                base[key] = merged[:8] if key in ("educations", "birth_places", "awards", "occupations", "aliases") else merged
            elif key == "family" and isinstance(value, dict):
                family = dict(base.get("family") or {})
                for relation, names in value.items():
                    if isinstance(names, list):
                        family[relation] = list(dict.fromkeys([*(family.get(relation) or []), *names]))
                if family:
                    base["family"] = family
            elif not base.get(key):
                base[key] = value
        if official_history is not None and pid in official_history:
            official_history[target].extend(official_history.pop(pid))
        redirects[pid] = target
    return redirects


def cleanup_db_rows(conn, rows, merge_twin, update_row, dry_run=False, keep=(), protected=()):
    """compact_people_db용: 수집 때마다 같은 규칙으로 DB 원장을 정리한다.

    반환값은 옛 ID -> canonical ID 리다이렉트다. rows도 제자리에서 갱신한다.
    """
    plan = plan_cleanup(rows, keep=keep, protected=protected)
    for pid, fields in plan["date_fixes"].items():
        for field in fields:
            rows[pid][field] = None
        if not dry_run:
            update_row(conn, rows[pid])
    for pid, target in plan["merges"].items():
        merged, changed = merge_twin(rows[target], rows[pid])
        rows[target] = merged
        if not dry_run:
            if changed:
                update_row(conn, merged)
            conn.execute("DELETE FROM people WHERE id = ?", (pid,))
        rows.pop(pid, None)
    for pid in plan["blocked"]:
        if not dry_run:
            conn.execute("DELETE FROM people WHERE id = ?", (pid,))
        rows.pop(pid, None)
    print(f"data validation cleanup: canonical merges {len(plan['merges']):,}; "
          f"code/header blocked {len(plan['blocked']):,}; "
          f"future/invalid dates cleared {sum(len(v) for v in plan['date_fixes'].values()):,}; "
          f"residual namesake excess {plan['residual']:,}", flush=True)
    return plan["merges"]
