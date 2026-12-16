#!/usr/bin/env python3
"""공식 원장 기록 → 렛츠피플 프로필 연결(신뢰도 점수 포함).

원칙: 이름만으로는 잇지 않는다. 생년(또는 생년월일)·소속·직책·학력·한자 같은 독립 근거를 점수로 더해, 가장 높은 후보가
기준점 이상이고 두 번째 후보와 분명히 차이 날 때만 연결한다. 그 밖의 경우(동명이인 동점, 근거 부족)는 연결하지 않고
검토 목록(review)에 이유와 함께 남긴다. 연결 결과에는 점수(score)와 근거(basis)를 함께 둔다.

빌드(build_public_site.py)가 병합이 끝난 프로필 사전으로 link_all 을 부르고, 결과를 각 화면 자료에 붙인다.
"""
from __future__ import annotations

import collections
import re

LINK_MIN = 60          # 이 점수 이상이어야 연결
MARGIN = 20            # 1위와 2위 점수 차이가 이보다 작으면 동명이인으로 보고 보류
SPACE = re.compile(r"\s+")
COMPANY_SUFFIX = re.compile(r"(주식회사|\(주\)|㈜|\s)")

POLITICS_WORDS = ("국회의원", "정치인", "의원", "정치가", "장관", "국무")
BUSINESS_WORDS = ("기업인", "경영인", "사업가", "회장", "대표", "CEO", "이사", "사장", "부회장", "임원", "은행인", "경영자")
CATEGORY_HINT = {"politics": ("politics", "public"), "business": ("business",), "legal": ("legal", "politics"),
                 "official": ("politics", "public", "legal")}


def norm(name: str) -> str:
    return SPACE.sub("", name or "")


def company_key(name: str) -> str:
    return COMPANY_SUFFIX.sub("", name or "")


def profile_text(profile: dict) -> str:
    parts = [profile.get("description") or "", profile.get("primary_org") or "", profile.get("primary_role") or ""]
    for key in ("occupations", "positions", "affiliations", "member_of", "agencies", "educations"):
        value = profile.get(key) or []
        if isinstance(value, list):
            parts.extend(v if isinstance(v, str) else " ".join(str(x) for x in (v.values() if isinstance(v, dict) else v)) for v in value)
    for row in profile.get("career_timeline") or []:
        if isinstance(row, dict):
            parts.append(str(row.get("label") or row.get("title") or ""))
    return " ".join(parts)


class Index:
    def __init__(self, profiles: dict):
        self.profiles = profiles
        self.by_name = collections.defaultdict(list)
        for pid, profile in profiles.items():
            self.by_name[norm(profile.get("name"))].append(pid)
            for alias in profile.get("aliases") or []:
                if isinstance(alias, str) and re.search("[가-힣]", alias) and norm(alias) != norm(profile.get("name")):
                    self.by_name[norm(alias)].append(pid)
        self._text = {}

    def text(self, pid: str) -> str:
        if pid not in self._text:
            self._text[pid] = profile_text(self.profiles[pid])
        return self._text[pid]


def score(index: Index, pid: str, rec: dict) -> tuple[int, list[str]]:
    """rec: name, birth_date(YYYY-MM-DD), birth_year, orgs[], words[], kind, education_text."""
    profile = index.profiles[pid]
    pts, basis = 0, []
    birth = (profile.get("birth_date") or "")
    year = birth[:4] if re.fullmatch(r"\d{4}", birth[:4] or "") else ""
    if rec.get("birth_year") and year:
        if rec["birth_year"] != year:
            return -100, ["생년 다름"]
        pts += 45
        basis.append("생년")
        if rec.get("birth_date") and len(birth) >= 10 and rec["birth_date"] == birth[:10]:
            pts += 30
            basis.append("생년월일")
    text = index.text(pid)
    for org in rec.get("orgs") or []:
        key = company_key(org)
        if len(key) >= 2 and key in company_key(text):
            pts += 25
            basis.append("소속:" + org)
            break
    desc = (profile.get("description") or "") + " " + (profile.get("primary_role") or "")
    for term in rec.get("terms") or ():
        if re.search(rf"제?{term}대\s*(국회|국회의원|의원)", desc):
            pts += 35
            basis.append(f"{term}대 의원")
            break
    for title in rec.get("titles") or ():
        if len(title) >= 3 and title in text:
            pts += 35
            basis.append("직책:" + title)
            break
    words = rec.get("words") or ()
    if words and any(w in text for w in words):
        pts += 10
        basis.append("직업")
    edu = rec.get("education_text") or ""
    if edu:
        for school in profile.get("educations") or []:
            if isinstance(school, str) and len(school) >= 4 and school in edu:
                pts += 15
                basis.append("학력:" + school)
                break
    hint = CATEGORY_HINT.get(rec.get("kind") or "")
    if hint and profile.get("category") in hint:
        pts += 5
        basis.append("분야")
    if pid.startswith("wd-Q"):
        pts += 2
    return pts, basis


def resolve(index: Index, rec: dict, min_score: int = LINK_MIN) -> dict:
    """하나의 기록을 프로필 하나에 잇는다. {"id", "score", "basis"} 또는 {"review": 이유, "candidates": [...]}"""
    candidates = list(dict.fromkeys(index.by_name.get(norm(rec.get("name")), [])))
    if not candidates:
        return {"review": "no_profile"}
    scored = sorted(((score(index, pid, rec), pid) for pid in candidates), key=lambda item: -item[0][0])
    (best, basis), pid = scored[0]
    rivals = scored[1:]
    if "생년" in basis:
        # 생년이 확인된 1위에 맞서는 후보는 생년도 같은 사람뿐이다. 생년이 비어 있는 옛 수입 기록(p-·elite-)은
        # 같은 사람의 중복일 가능성이 높아 경쟁 후보로 세지 않는다(빌드의 중복 흡수 규칙이 따로 정리한다).
        rivals = [item for item in rivals if "생년" in item[0][1]]
    second = rivals[0][0][0] if rivals else -100
    top = [{"id": p, "score": s[0]} for s, p in scored[:4]]
    if best < min_score:
        return {"review": "low_confidence", "candidates": top}
    if best - second < MARGIN:
        return {"review": "ambiguous", "candidates": top}
    return {"id": pid, "score": best, "basis": basis}


def all_mismatch(result: dict) -> bool:
    """검토 후보가 모두 생년이 다른 사람뿐(=같은 사람이 아님이 확인됨)인지."""
    return result.get("review") == "no_profile" or (
        result.get("review") == "low_confidence" and all(c["score"] <= -100 for c in result.get("candidates", [])))


def tally(results: dict) -> dict:
    out = collections.Counter()
    for result in results.values():
        out["linked" if "id" in result else result.get("review", "unknown")] += 1
    out["total"] = len(results)
    return dict(out)


# ── 원천별 기록 → 매칭 입력 ────────────────────────────────────────────────

def load_official(data_dir) -> dict:
    """data/official/*.json (scripts/collect_linkage_sources.py 산출). 없으면 빈 사전."""
    import json
    from pathlib import Path
    out = {}
    folder = Path(data_dir) / "official"
    for name in ("assembly", "nec_winners", "dart_people"):
        path = folder / f"{name}.json"
        if path.exists():
            out[name] = json.loads(path.read_text(encoding="utf-8"))
    return out


def official_rows(official: dict, name: str) -> list:
    return ((official.get("assembly") or {}).get("sets", {}).get(name) or {}).get("rows") or []


def official_source(official: dict, name: str) -> str:
    return ((official.get("assembly") or {}).get("sets", {}).get(name) or {}).get("source") or ""


def member_record(roster_row: dict | None, member: dict) -> dict:
    """역대 의원 1명 → 매칭 입력. 공식 인적사항(생년월일·당적·대수)이 있으면 그것을, 없으면 수집 원장 값을 쓴다."""
    roster_row = roster_row or {}
    birth = roster_row.get("BIRDY_DT") or ""
    year = birth[:4] if re.fullmatch(r"\d{4}", birth[:4]) and birth[:4] != "0000" else (member.get("birth_year") or "")
    terms = [int(x) for x in re.findall(r"제(\d+)대", roster_row.get("GTELT_ERACO") or "")] or list(member.get("ages") or [])
    orgs = [x.strip() for x in re.split(r"[/,]", roster_row.get("PLPT_NM") or "") if x.strip()]
    if member.get("party"):
        orgs.append(member["party"])
    return {"name": member.get("name") or roster_row.get("NAAS_NM"), "birth_year": year, "terms": terms,
            "orgs": list(dict.fromkeys(orgs)), "words": POLITICS_WORDS, "kind": "politics"}


def _period(text: str) -> tuple[str, str]:
    parts = [p.strip().replace(".", "-") for p in (text or "").split("~")]
    start = parts[0] if parts and parts[0] else ""
    end = parts[1] if len(parts) > 1 else ""
    return start, end


def assembly_extras(official: dict) -> dict:
    """국회 의원 코드 → 위원회 경력·겸직·국외활동·SNS·22대 총선 득표(공식 공개 자료).

    겸직·국외활동 자료에는 의원 코드가 없어 이름으로 찾는다. 그 대(代)의 의원 가운데 같은 이름이 정확히 1명일 때만 붙인다."""
    roster = official_rows(official, "members_all")
    by_term_name = collections.defaultdict(list)
    for row in roster:
        for term in re.findall(r"제(\d+)대", row.get("GTELT_ERACO") or ""):
            by_term_name[(int(term), norm(row.get("NAAS_NM")))].append(row["NAAS_CD"])
    extras = collections.defaultdict(dict)

    def code_for(term, name):
        codes = by_term_name.get((term, norm(name)), [])
        return codes[0] if len(codes) == 1 else None

    for row in official_rows(official, "committee_careers"):
        start, end = _period(row.get("FRTO_DATE"))
        extras[row["MONA_CD"]].setdefault("committee_careers", []).append(
            {"title": row.get("PROFILE_SJ", ""), "start": start, "end": end})
    for row in official_rows(official, "concurrent_posts"):
        term = int(re.sub(r"\D", "", row.get("ORD_NUM") or "0") or 0)
        code = code_for(term, row.get("PN"))
        if code:
            extras[code].setdefault("concurrent_posts", []).append(
                {"org": row.get("CCOF_INST_NM", ""), "position": row.get("PSIT_NM", ""), "date": row.get("OPB_DAY", ""),
                 "decision": row.get("CCOF_PSB_YN_CD", "")})
    for row in official_rows(official, "overseas_trips"):
        term = int(re.sub(r"\D", "", row.get("UNIT_NM") or "0") or 0)
        for name in re.split(r"[,·ㆍ\s]+", row.get("PN") or ""):
            code = code_for(term, name) if name else None
            if code:
                extras[code].setdefault("overseas_trips", []).append(
                    {"term": term, "period": row.get("SCH_DYS", ""), "destination": row.get("DSTN_NM", ""),
                     "purpose": (row.get("PURP_RSON") or "")[:160], "funded_by": row.get("EXPNS_SUPPT_INST_NM", ""),
                     "report": row.get("REPORT_YN", "")})
    for row in official_rows(official, "sns"):
        links = {k: row[f] for k, f in (("x", "T_URL"), ("facebook", "F_URL"), ("youtube", "Y_URL"), ("blog", "B_URL"))
                 if isinstance(row.get(f), str) and row[f].startswith("https://")}
        if links:
            extras[row["MONA_CD"]]["sns"] = links
    current = {(norm(r.get("HG_NM")), (r.get("BTH_DATE") or "").replace("-", "")): r["MONA_CD"]
               for r in official_rows(official, "members_22")}
    for row in (official.get("nec_winners") or {}).get("winners") or []:
        code = current.get((norm(row.get("name")), row.get("birthday") or ""))
        if not code:
            continue
        result = {"election": "제22대 국회의원선거", "date": "2024-04-10",
                  "kind": "지역구" if str(row.get("sgTypecode")) == "2" else "비례대표",
                  "district": " ".join(x for x in (row.get("sdName"), row.get("sggName")) if x) if str(row.get("sgTypecode")) == "2" else "",
                  "party": row.get("jdName", "")}
        if row.get("dugsu"):
            result["votes"] = int(row["dugsu"])
        if row.get("dugyul"):
            result["share"] = float(row["dugyul"])
        extras[code]["election_22"] = result
    for code, rows in extras.items():
        if rows.get("committee_careers"):
            rows["committee_careers"].sort(key=lambda r: r["start"], reverse=True)
    return dict(extras)


def nec_member_map(official: dict) -> dict:
    """선관위 22대 당선인(huboid) → 국회 의원 코드 (이름 + 생년월일이 같은 현직 의원)."""
    current = {(norm(r.get("HG_NM")), (r.get("BTH_DATE") or "").replace("-", "")): r["MONA_CD"]
               for r in official_rows(official, "members_22")}
    return {row["huboid"]: current.get((norm(row.get("name")), row.get("birthday") or ""))
            for row in (official.get("nec_winners") or {}).get("winners") or []}


HEARING_LEGAL = ("대법", "헌법재판", "법원")


def hearing_titles(grade: str) -> list[str]:
    """'부총리 겸 교육부장관' → ['부총리 겸 교육부장관', '교육부장관', '교육부 장관', '교육부']."""
    grade = (grade or "").strip()
    out = [grade]
    last = grade.split(" 겸 ")[-1].strip()
    out.append(last)
    m = re.match(r"(.+?)(장관|장|위원장|원장|처장|청장|총장|소장|대법관|재판관|총리)$", last)
    if m:
        out.append(m.group(1) + " " + m.group(2))
        if len(m.group(1)) >= 3:
            out.append(m.group(1))
    return [t for t in dict.fromkeys(out) if t]


def hearing_record(row: dict) -> dict:
    grade = row.get("APPOINT_GRADE") or ""
    legal = any(word in grade for word in HEARING_LEGAL)
    return {"name": row.get("APPOINT_NAME"), "titles": hearing_titles(grade),
            "words": ("법관", "판사", "법조인", "변호사", "검사") if legal else POLITICS_WORDS + ("관료", "공무원", "행정가", "교수"),
            "kind": "legal" if legal else "official"}


def dart_record(row: dict) -> dict:
    return {"name": row["name"], "birth_year": row.get("birth_year") or "", "orgs": [row.get("company") or ""],
            "words": BUSINESS_WORDS, "education_text": row.get("career") or "", "kind": "business"}


def dart_accept(result: dict) -> bool:
    """DART 임원은 생년 외에 회사(소속) 일치, 또는 기업인 직업·분야가 함께 확인될 때만 잇는다."""
    basis = result.get("basis") or []
    return "생년" in basis and (any(b.startswith("소속:") for b in basis) or ("직업" in basis and "분야" in basis))

