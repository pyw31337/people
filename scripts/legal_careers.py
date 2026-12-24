#!/usr/bin/env python3
"""판·검사·관료 출신의 이동 경로(전관예우)를 위키백과·위키데이터 기록에서 구조화한다.

왜: `지분` 화면은 "판·검사 경력 540명"이라는 한 줄만 보여 주고, 그 사람이 어느 로펌으로
갔는지·어느 기수인지·어느 기업 사외이사인지는 어디에도 없었다. 프로필 원장에는 이미
위키백과 문서 주소(1,482명)와 위키데이터 경력(P39·P108)이 있으므로, 그 기록에서
경력 이동을 읽어 관계·분류의 축으로 쓴다.

원칙
  * 문장에 적힌 사실만 옮긴다. 로펌 이름이 문장에 있어도 "법무법인 X"·"X 변호사"처럼
    소속을 말하는 표현이 함께 있을 때만 소속으로 센다(맨 이름만으로는 세지 않는다).
  * 모든 항목에 근거 문장과 출처 문서 주소를 붙인다. 근거가 없으면 비운다.
  * 같은 이름의 다른 사람을 합치지 않는다 — 프로필 ID 하나가 곧 한 사람이다.

저장: data/careers/<버킷>.json {"schema":1,"people":{"<pid>":{...}}}
      data/careers/state.json {"checked":{"<pid>":"YYYY-MM-DD"}}
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from textclip import clip

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "careers"

# ── 로펌 ─────────────────────────────────────────────────────────────────────
# 이름만으로는 동음어(태평양 전쟁·세종시·바른 말)와 구별되지 않으므로, 소속을 말하는
# 표현이 함께 있는 문장만 인정한다.
FIRM_ALIASES = {
    "김앤장": ["김앤장", "김·앤·장", "김＆장", "Kim & Chang", "Kim&Chang"],
    "태평양": ["태평양"],
    "광장": ["광장"],
    "세종": ["세종"],
    "율촌": ["율촌"],
    "화우": ["화우"],
    "바른": ["바른"],
    "지평": ["지평"],
    "대륙아주": ["대륙아주"],
    "로고스": ["로고스"],
    "동인": ["동인"],
    "한결": ["한결"],
    "원앤파트너스": ["원앤파트너스"],
    "인": ["인"],
}
FIRM_MAJOR = ["김앤장", "태평양", "광장", "세종", "율촌", "화우", "바른", "지평", "대륙아주"]

FIRM_PREFIX = r"법무법인(?:\(유\)|\(유한\)|\(주\)|\s*유한)?\s*"
FIRM_SUFFIX = r"\s*(?:법무법인|법률사무소|로펌|파트너변호사|대표변호사|고문변호사|구성원변호사)"
JOIN_WORDS = r"(?:입사|합류|이직|근무|재직|옮|자리|스카우트|개업|설립|창립|대표|고문|파트너)"

FIRM_ROLE_WORDS = [
    ("대표변호사", r"대표\s*변호사|대표변호사|대표\s*파트너|매니징\s*파트너|대표"),
    ("고문변호사", r"고문\s*변호사|고문변호사|고문"),
    ("파트너", r"파트너"),
    ("구성원변호사", r"구성원\s*변호사|구성원변호사|소속\s*변호사|변호사"),
]

# ── 원직 ─────────────────────────────────────────────────────────────────────
ORIGINS = [
    ("judge", "판사", r"(?:부장|고등|지방|가정|행정|특허|회생)판사|대법관|헌법재판관|"
                      r"판사(?:로|를|직|생활|경력|임용|재직|퇴직|출신|\s*$)|법관(?:으로|로|직|생활|임용|재직|퇴직|출신)"),
    ("prosecutor", "검사", r"검사장|검찰총장|고검장|지검장|차장검사|부장검사|검찰관|"
                            r"검사(?:로|를|직|생활|경력|임용|재직|퇴직|출신|\s*$)(?!들)"),
    ("military", "군법무관", r"군검사|군법무관|군판사"),
    ("law_officer", "법무부·공수처", r"법무부\s*(?:장관|차관|법무관|검사|대변인|인권국장|기획조정실장)|"
                                   r"공수처\s*(?:장|차장|수사관|검사)|고위공직자범죄수사처\s*(?:장|차장|수사관)"),
    ("official", "관료", r"(?:기획재정부|금융위원회|금융감독원|공정거래위원회|국세청|관세청|국토교통부|"
                           r"산업통상자원부|과학기술정보통신부|행정안전부|외교부|통일부|보건복지부|"
                           r"고용노동부|환경부|농림축산식품부|해양수산부|중소벤처기업부|방위사업청|"
                           r"조달청|통계청|특허청|국방부)\s*"
                           r"(?:장관|차관|실장|국장|과장|사무관|주무관|공무원|위원장|원장)"),
    ("politician", "정계", r"국회의원|시·도지사|광역시장|도지사|시장|군수|구청장"),
]

# 가족·수사 대상이 주어인 줄은 그 사람의 경력이 아니다.
KINSHIP = re.compile(r"장인|장모|시부|시모|처남|처형|아내|부인|배우자|남편|아들|딸|형제|자매|아버지|어머니|사위|며느리|손자")
INVESTIGATION = re.compile(r"구속|수사|기소|재판에|선고|혐의|의혹|비판|평가|논란")
# 남의 직위를 나열한 줄(인사청문회·후보 명단)은 본인 경력이 아니다.
THIRD_PARTY = re.compile(r"인사청문|후보자|판사들|법관들|검사들|임명동의|해임을\s*(?:청원|요구|촉구)")
# '신체검사를 받지'처럼 사람이 아니라 검진·시험을 뜻하는 '검사'는 직업이 아니다.
NOT_PROSECUTOR = re.compile(r"(?:신체|징병|병역|유전자|혈액|건강|음주|약물|정밀|조직|체력|적성|인성|심리|안전|품질|위생|코로나|PCR|항원|DNA)\s*검사")

PUBLIC_OFFICE = [
    ("검찰총장", r"검찰총장"),
    ("법무부 장관", r"법무부\s*(?:제?\s*\d+대\s*)?장관(?!상)"),
    ("법무부 차관", r"법무부\s*(?:제?\s*\d+대\s*)?차관"),
    ("공수처장", r"고위공직자범죄수사처장|공수처장"),
    ("경찰청장", r"경찰청장"),
    ("국세청장", r"국세청장"),
    ("공정거래위원회 위원장", r"공정거래위원회\s*(?:위원장|위원)"),
    ("금융위원회 위원장", r"금융위원회\s*(?:위원장|부위원장|상임위원)"),
    ("금융감독원장", r"금융감독원(?:장|부원장)"),
    ("국회의원", r"국회의원"),
]

COHORT_PATTERNS = [
    ("사법연수원", r"사법연수원\s*(?:제\s*)?(\d{1,3})\s*기"),
    ("사법연수원", r"연수원\s*(?:제\s*)?(\d{1,3})\s*기"),
    ("사법시험", r"사법시험\s*(?:제\s*)?(\d{1,3})\s*회"),
    ("변호사시험", r"변호사시험\s*(?:제\s*)?(\d{1,2})\s*회"),
    ("로스쿨", r"(\d{1,2})\s*기\s*로스쿨|로스쿨\s*(\d{1,2})\s*기"),
]

CORP_ROLES = [("사외이사", r"사외\s*이사|사외이사"), ("감사", r"감사역|감사(?![관원])")]

CAREER_HINT = re.compile(
    r"판사|법관|검사|검찰|법무부|공수처|변호사|법무법인|로펌|사외이사|감사|국회의원|장관|차관|"
    r"경찰|연수원|사법시험|변호사시험|교수|연구관|위원장|본부장|실장|국장|과장|청장|원장")


def clean_markup(text: str) -> str:
    """위키텍스트를 사람이 읽는 문장으로. 틀·각주·링크 껍데기를 걷어낸다."""
    text = re.sub(r"<ref[^>]*?/>", "", text)
    text = re.sub(r"<ref.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for _ in range(3):                      # 중첩 틀
        text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s*([^\]]*)\]", r"\1", text)
    text = text.replace("'''", "").replace("''", "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("~", "–")
    return re.sub(r"[ \t]+", " ", text).strip()


def career_lines(wikitext: str) -> list[str]:
    """경력 목록 줄과 본문 문장. 불릿 한 줄이 곧 한 경력인 문서가 대부분이다."""
    lines = []
    for raw in wikitext.splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped[0] in "*#":
            body = clean_markup(stripped.lstrip("*#").strip())
            if body and CAREER_HINT.search(body):
                lines.append(body)
        elif stripped.startswith("|") and "=" in stripped:
            body = clean_markup(stripped.lstrip("|").split("=", 1)[1].strip())
            if body and CAREER_HINT.search(body) and len(body) < 220:
                lines.append(body)
        elif not stripped.startswith(("{", "}", "|", "!", "=", "[")) and CAREER_HINT.search(stripped):
            for sentence in re.split(r"(?<=다\.)\s+|(?<=\.)\s+|\n", clean_markup(stripped)):
                sentence = sentence.strip()
                if sentence and CAREER_HINT.search(sentence):
                    lines.append(clip(sentence, 300))
    seen, out = set(), []
    for line in lines:
        key = line[:120]
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
    return out


PARTICLE = re.compile(r"(?:에서|으로|부터|까지|에게|에는|에도|에|의|은|는|이|가|을|를|과|와|도|만)$")


def snippet(line: str, token: str, width: int = 55) -> str:
    """근거는 문장 전체가 아니라 그 이름이 나온 자리 주변만 남긴다."""
    index = line.find(token) if token else -1
    if index < 0:
        return clip(line, 170)
    start = max(0, index - width)
    end = min(len(line), index + len(token) + width)
    return ("…" if start else "") + line[start:end].strip() + ("…" if end < len(line) else "")


def _role_in(line: str) -> str:
    for word, pattern in FIRM_ROLE_WORDS:
        if re.search(pattern, line):
            return word
    return "변호사"


def firms_in(line: str) -> list[tuple[str, str]]:
    """(로펌 이름, 소속 표지) — 소속을 말하는 표현이 함께 있는 줄만."""
    found = []
    for name, aliases in FIRM_ALIASES.items():
        if name == "인":
            continue                        # '법무법인 인'은 아래 일반형에서 잡는다
        for alias in aliases:
            alt = re.escape(alias)
            patterns = [
                rf"{FIRM_PREFIX}{alt}(?![가-힣])",
                rf"{alt}{FIRM_SUFFIX}",
                rf"{alt}\s*(?:에|으로)\s*{JOIN_WORDS}",
                rf"{alt}에서\s*(?:변호사|근무|재직|일)",
                rf"{alt}\s*(?:소속|출신)",
            ]
            if any(re.search(p, line) for p in patterns):
                found.append((name, _role_in(line)))
                break
    # 위 목록에 없는 법무법인도 이름을 그대로 남긴다(상호가 곧 사실).
    for match in re.finditer(r"법무법인(?:\(유\)|\(유한\))?\s*([가-힣A-Za-z][가-힣A-Za-z0-9]{0,9})", line):
        name = match.group(1).strip()
        for _ in range(3):                  # '율촌에서는' → '율촌에서' → '율촌'
            stripped = PARTICLE.sub("", name)
            if stripped == name:
                break
            name = stripped
        if name and name not in ("소속", "변호사", "대표", "구성원", "법인", "및", "과", "에서", "유한", "유",
                               "대표변호사", "구성원변호사", "소속변호사", "고문변호사", "파트너", "전문위원") \
                and not name.endswith(("변호사", "법인", "사무소")) \
                and not any(name == row[0] for row in found):
            found.append((name, _role_in(line)))
    return found


def cohort_in(text: str):
    for kind, pattern in COHORT_PATTERNS:
        match = re.search(pattern, text)
        if match:
            value = next((group for group in match.groups() if group), "")
            if value:
                return {"kind": kind, "n": int(value), "evidence": match.group(0)[:80]}
    return None


def origins_in(lines: list[str]) -> list[dict]:
    """원직 — 경력 줄에서 처음 확인된 자리와 그 줄의 연도."""
    out: list[dict] = []
    for key, label, pattern in ORIGINS:
        for line in lines:
            if KINSHIP.search(line) or INVESTIGATION.search(line) or THIRD_PARTY.search(line):
                continue
            match = re.search(pattern, NOT_PROSECUTOR.sub("", line) if key == "prosecutor" else line)
            if match:
                out.append({"key": key, "label": label, "evidence": snippet(line, match.group(0)),
                            "year": year_of(line)})
                break
    return out


def paths_of(firms, origins, corporate, office) -> list[str]:
    """이동 경로: 가장 먼저 시작한 원직 → 로펌/기업/정계."""
    judicial = [row for row in origins if row["key"] in ("judge", "prosecutor", "military", "law_officer")]
    primary = sorted(judicial, key=lambda row: row.get("year") or "9999")[0] if judicial else None
    paths = []
    if firms and primary:
        paths.append({"judge": "판사→로펌", "prosecutor": "검사→로펌", "military": "군법무관→로펌",
                      "law_officer": "법무부→로펌"}[primary["key"]])
    if corporate and primary:
        paths.append("법조→사외이사")
    if corporate and any(row["key"] == "official" for row in origins):
        paths.append("관료→사외이사")
    if any(row["label"] == "국회의원" for row in office) and judicial:
        paths.append("법조→정계")
    return paths


def recheck(record: dict) -> dict:
    """예전 규칙으로 모아 둔 기록을 지금 규칙으로 다시 거른다. 근거 문장이 본인의 직업을 말하지 않는 줄은 빼고 경로를 다시 읽는다."""
    def holds(row):
        text = row.get("evidence") or ""
        if THIRD_PARTY.search(text) and row["key"] in ("prosecutor", "law_officer"):
            return False
        if row["key"] != "prosecutor" or not NOT_PROSECUTOR.search(text):
            return True
        return bool(re.search(dict((k, p) for k, _, p in ORIGINS)["prosecutor"], NOT_PROSECUTOR.sub("", text)))
    origins = [row for row in record.get("origins") or [] if holds(row)]
    office = [row for row in record.get("public_office") or []
              if not re.search(r"법무부\s*장관상", row.get("evidence") or "") or row["label"] != "법무부 장관"]
    if len(origins) == len(record.get("origins") or []) and len(office) == len(record.get("public_office") or []):
        return record
    return {**record, "origins": origins, "public_office": office,
            "paths": paths_of(record.get("firms"), origins, record.get("corporate"), office)}


def public_office_in(lines: list[str]) -> list[dict]:
    out = []
    for label, pattern in PUBLIC_OFFICE:
        for line in lines:
            match = re.search(pattern, line)
            if match:
                out.append({"label": label, "evidence": snippet(line, match.group(0)), "year": year_of(line)})
                break
    return out


COMPANY_STOP = {"현재", "전", "현", "등", "및", "대표", "이", "그", "이사", "사외", "상임", "선임", "취임",
                 "위원", "회장", "사장", "부회장", "대표이사", "감사", "사외이사", "기업", "회사", "계열"}


def corporate_in(lines: list[str], companies: set[str]) -> list[dict]:
    """기업 이름 바로 옆에 역할이 적힌 사외이사·감사만. 이름 없는 '감사'는 감사(感謝)와 구별되지 않는다."""
    out: list[dict] = []
    for line in lines:
        company = next((name for name in companies if name and len(name) >= 2 and name in line), "")
        if not company:
            match = re.search(r"([㈜가-힣A-Za-z0-9&().]+(?:\s+[A-Za-z0-9&().가-힣]+)?)\s*(?:사외\s*이사|사외이사)", line)
            if match:
                candidate = PARTICLE.sub("", match.group(1)).strip()
                candidate = re.sub(r"^(?:\d{4}년|\d{1,2}월|\d{1,2}\.)\s*", "", candidate).strip()
                if candidate not in COMPANY_STOP and len(candidate) >= 2:
                    # "3월 BGF", "에 한솔제지"처럼 앞에 붙은 날짜·조사를 회사 이름에서 걸러 낸다.
                    tokens = [token for token in candidate.split()
                              if not re.fullmatch(r"(?:\d{1,2}(?:월|일|년)?|[에에는부터에서으로로와과의일]|\d{4}년)", token)
                              and not token.endswith(("에는", "부터는", "에서", "으로"))]
                    candidate = " ".join(tokens) or candidate
                    company = candidate
        if not company:
            continue
        if re.match(r"^(?:\d{4}[.\s]|변호사|출신|기업체|대기업|일부|여러)", company) or "사외이사" in company:
            continue
        for role, pattern in CORP_ROLES:
            # 기업 이름 바로 뒤에 역할이 와야 한다("삼성전자 ... 감사" 같은 먼 조합은 버린다).
            if not re.search(re.escape(company) + r"\s*(?:의\s*)?" + pattern, line):
                continue
            if role == "감사" and ("감사원" in line or "감사합니다" in line):
                continue
            existing = next((row for row in out if row["company"] == company
                             or (len(company) >= 2 and (company in row["company"] or row["company"] in company))), None)
            if existing:
                if role not in existing["role"]:
                    existing["role"] += "·" + role
                continue
            out.append({"company": company, "role": role, "evidence": snippet(line, company)})
            break
    return out[:6]


def year_of(line: str) -> str:
    match = re.match(r"(\d{4})", line)
    return match.group(1) if match else ""


def build_record(pid: str, name: str, wikitext: str, source_url: str, companies: set[str] | None = None) -> dict | None:
    """한 사람의 문서 → 경력 이동 기록. 아무 축도 없으면 None."""
    if not wikitext:
        return None
    text = clean_markup(wikitext)
    lines = career_lines(wikitext)
    summary = clip(clean_markup(wikitext.strip().split("\n\n")[0]), 400) if wikitext.strip() else ""
    summary_added = bool(summary and CAREER_HINT.search(summary))
    if summary_added:
        lines = [summary] + lines
    body = "\n".join(lines) if lines else text

    firms: dict[str, dict] = {}
    timeline: list[dict] = []
    for index, line in enumerate(lines):
        if KINSHIP.search(line):
            continue                        # 배우자·장인의 로펌을 본인 경력으로 옮기지 않는다
        matched = firms_in(line)
        for firm, role in matched:
            evidence = snippet(line, firm)
            row = firms.setdefault(firm, {"name": firm, "role": role, "evidence": evidence, "year": year_of(line)})
            if role == "대표변호사" and row["role"] != "대표변호사":
                row.update({"role": role, "evidence": evidence})
        if index > 0 and (matched or re.search(r"판사|법관|검사|검찰|법무부|공수처|장관|차관|국회의원|경찰청장|사외이사|감사", line)):
            item = {"label": clip(line, 300), "kind": "career"}
            year = year_of(line)
            if year:
                item["year"] = year
            timeline.append(item)
    # 이름만 있고 소속 표현이 없는 로펌은 세지 않는다.
    firms = {name_: row for name_, row in firms.items() if name_}
    origins = origins_in(lines)
    cohort = cohort_in(body) or cohort_in(text[:4000])
    office = public_office_in(lines)
    corporate = corporate_in(lines, companies or set())

    if not (firms or origins or cohort or office or corporate):
        return None

    paths = paths_of(firms, origins, corporate, office)

    confidence = "high" if firms and any(row.get("year") for row in firms.values()) else ("high" if cohort or office else "medium")
    record = {
        "id": pid,
        "name": name,
        "source": source_url,
        "checked_at": date.today().isoformat(),
        "origins": origins,
        "firms": sorted(firms.values(), key=lambda row: (row["name"] not in FIRM_MAJOR, row["name"])),
        "cohort": cohort,
        "public_office": office,
        "corporate": corporate,
        "paths": paths,
        "timeline": timeline[:24],
        "confidence": confidence,
    }
    return record


def bucket(pid: str) -> str:
    return hashlib.sha1(pid.encode("utf-8")).hexdigest()[:2]


def load_companies() -> set[str]:
    """DART 공시에 오른 기업 이름 — 사외이사 줄에서 기업을 확인하는 데만 쓴다."""
    path = DATA / "evidence" / "people_catalog.json"
    if not path.exists():
        return set()
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    return {row["company"] for entry in (snapshot.get("dart") or {}).values()
            for row in entry.get("rows", []) if row.get("company")}


def load_careers() -> dict[str, dict]:
    people = {}
    for path in sorted(OUT.glob("[0-9a-f][0-9a-f].json")) if OUT.is_dir() else []:
        try:
            people.update(json.loads(path.read_text(encoding="utf-8")).get("people", {}))
        except (ValueError, OSError):
            continue                        # 중단으로 잘린 샤드는 다음 실행이 다시 쓴다
    return {pid: recheck(record) for pid, record in people.items()}


def write_careers(records: dict[str, dict]) -> int:
    import os

    OUT.mkdir(parents=True, exist_ok=True)
    shards: dict[str, dict] = {}
    for pid, record in records.items():
        shards.setdefault(bucket(pid), {"schema": 1, "people": {}})["people"][pid] = record
    for key, shard in shards.items():
        target = OUT / f"{key}.json"
        temp = OUT / f".{key}.tmp"
        temp.write_text(json.dumps(shard, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(temp, target)
    return len(records)
