#!/usr/bin/env python3
"""기업·단체(조직) 원장 — 인물 프로필의 소속 기록을 조직 단위로 모아 색인한다.

무엇을 하나
* 인물마다 남아 있는 소속 기록(위키데이터 고용주·직위, 위키백과 소속사, 소속 팀·단체,
  음반사, 법무법인, 대표 소속)을 조직 이름으로 묶어 `members`(누가·무슨 역할로·언제부터 언제까지)를 만든다.
* 이름 표기(주식회사/(주)/㈜, 띄어쓰기)를 하나로 맞추고, 회사·소속사·방송사·공공기관·정당·학교·
  스포츠단체·법무법인·단체로 분류한다.
* DART 상장법인 명단(`data/evidence/dart_corp_codes.json`)과 이름이 맞으면 종목코드·고유번호를 붙인다.
  (DART 정보는 '연계'이고, 없는 이력은 만들지 않는다.)
* 종목코드가 렛츠에셋 국내 상장 종목 표(`data/evidence/asset_stock_symbols.json`)에 있으면
  `asset_symbol`(예 `005930.KS`)을 붙인다 — org.html이 렛츠에셋 종목 화면으로 되돌아가는 링크를 만든다.

저장
  data/orgs/candidates.json  {"schema":1,"orgs":[{id,name,type,type_kr,count}]}  ← 위키백과 조직 문서 수집 대상
  data/orgs/index.json       {"schema":1,"updated":…,"orgs":[{id,name,type,type_kr,count,logo,summary}]}
  data/orgs/<id>.json        조직 상세(소속 인물·변천사·DART 연결)

이 모듈은 `scripts/build_public_site.py`가 인물 병합이 끝난 뒤 호출한다.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import re
from pathlib import Path

import sync_asset_symbols as asset_symbols

ORG_STOP = {
    "무소속", "없음", "미상", "기타", "기타 소속", "개인", "프리랜서", "해당 없음", "전국",
    "대한민국", "한국", "대한민국 정부", "정부", "국가", "공익", "시민",
    # 국가·지역 이름은 조직이 아니다(소속 기록의 출생지·국적 칸이 섞여 들어온 경우).
    "미국", "일본", "중국", "영국", "프랑스", "독일", "러시아", "인도", "캐나다", "호주", "오스트레일리아",
    "이탈리아", "스페인", "네덜란드", "스웨덴", "스위스", "벨기에", "오스트리아", "폴란드", "체코",
    "브라질", "멕시코", "아르헨티나", "남아프리카 공화국", "대만", "베트남", "태국", "인도네시아",
    "필리핀", "말레이시아", "싱가포르", "터키", "이스라엘", "이집트", "사우디아라비아",
    "아랍에미리트", "유럽 연합", "유엔", "국제 연합",
}
ORG_STOP_SUFFIX = ("계", "측", "편", "외", "등")
CORP_PREFIX = re.compile(r"^(?:주식회사|유한회사|합자회사|사단법인|재단법인|학교법인|의료법인)\s*")
CORP_MARK = re.compile(r"^(?:\(주\)|㈜|\(유\)|\(사\)|\(재\))\s*")
PARTIES = ("당",)

TYPE_LABELS = {
    "agency": "소속사·제작사", "broadcast": "방송·언론", "company": "기업", "public": "공공·기관",
    "party": "정당", "school": "학교", "sports": "스포츠단체", "law": "법무법인",
    "hospital": "병원", "group": "단체",
}

AGENCY_WORDS = ("엔터테인먼트", "엔터", "매니지먼트", "기획사", "뮤직", "레코드", "아티스트", "스튜디오",
                "프로덕션", "컴퍼니", "미디어", "엔터프라이즈", "아이앤씨", "이엔티")
BROADCAST_WORDS = ("KBS", "MBC", "SBS", "JTBC", "tvN", "MBN", "TV조선", "채널A", "YTN", "OBS", "연합뉴스",
                   "뉴시스", "CBS", "EBS", "TBS", "넷플릭스", "웨이브", "쿠팡플레이")
PUBLIC_WORDS = ("공사", "공단", "공공기관", "위원회", "연구원", "연구소", "재단", "협회", "학회", "은행",
                "의회", "법원", "검찰", "경찰", "소방", "시청", "구청", "도청", "교육청", "대사관", "영사관",
                "보건소", "센터", "기관")
SPORTS_WORDS = ("FC", "구단", "타이거즈", "자이언츠", "이글스", "베어스", "트윈스", "랜더스", "히어로즈",
                "유나이티드", "클럽", "스포츠", "구락부", "KIA", "LG", "두산", "롯데", "한화", "키움", "NC",
                "SSG", "KT", "삼성 라이온즈", "수원", "울산", "전북", "포항", "서울 이랜드", "부산 아이파크")


def clean_name(value: str) -> str:
    text = " ".join((value or "").split())
    text = CORP_PREFIX.sub("", text)
    text = CORP_MARK.sub("", text)
    return text.strip(" ,;·-")


def usable(name: str) -> bool:
    if not name or not (2 <= len(name) <= 50):
        return False
    if name in ORG_STOP:
        return False
    if name.endswith(ORG_STOP_SUFFIX) and len(name) <= 6:
        return False
    if name.endswith("계") and name.startswith("대한민국"):
        return False
    if "/" in name or "·" in name and len(name.split("·")) > 2:
        return False
    if re.fullmatch(r"[0-9\s.\-]+", name):
        return False
    return True


def classify(name: str, dart: set[str]) -> str:
    if name in {"국민의힘", "더불어민주당", "정의당", "국민의당", "진보당"} or name.endswith("당") or name.endswith("정당"):
        return "party"
    if name in dart:
        return "company"
    if name.endswith(("대학교", "대학", "전문대학", "초등학교", "중학교", "고등학교", "고등공민학교")):
        return "school"
    if name.startswith("법무법인") or name.startswith("법률사무소"):
        return "law"
    if any(word in name for word in ("병원", "의원", "의료원")):
        return "hospital"
    if any(word.lower() in name.lower() for word in BROADCAST_WORDS):
        return "broadcast"
    if any(word in name for word in AGENCY_WORDS):
        return "agency"
    if any(word in name for word in SPORTS_WORDS):
        return "sports"
    if any(word in name for word in PUBLIC_WORDS) or name.endswith(("부", "처", "청")):
        return "public"
    if name.endswith(("그룹", "전자", "화학", "건설", "제약", "중공업", "은행", "물산", "증권", "화재", "생명", "카드")):
        return "company"
    return "group"


def org_id(name: str) -> str:
    return "org-" + hashlib.sha1(name.casefold().encode("utf-8")).hexdigest()[:12]


def _row(person, name, role="", start=None, end=None, source="", current=False):
    return {"id": person["id"], "name": person.get("name", ""), "role": role or "",
            "start": start, "end": end, "source": source,
            **({"photo": person["photo_url"]} if person.get("photo_url") else {}),
            **({"current": True} if current else {}),
            "rank": int(person.get("sitelinks") or 0)}


def collect(profiles: dict, dart_names: set[str]) -> tuple[list[dict], dict[str, str]]:
    """인물 프로필들 → 조직 목록(멤버 포함)과 이름→조직 ID 색인."""
    orgs: dict[str, dict] = {}
    links: dict[str, str] = {}

    def add(name, person, role="", start=None, end=None, source="", current=False):
        name = clean_name(name)
        if not usable(name):
            return
        oid = org_id(name)
        links.setdefault(name, oid)
        row = orgs.setdefault(oid, {"id": oid, "name": name, "aliases": [], "members": [], "sources": []})
        if org_id(name) == oid and name != row["name"] and name not in row["aliases"]:
            row["aliases"].append(name)
        row["members"].append(_row(person, name, role, start, end, source, current))
        if (url := person.get("wikipedia_url") or person.get("source_url")) and url not in row["sources"]:
            row["sources"].append(url)

    for person in profiles.values():
        wiki_url = person.get("wikipedia_url") or ""
        for row in person.get("affiliations") or []:
            add(row.get("org"), person, person.get("primary_role", "") if row.get("org") == person.get("primary_org") else "",
                row.get("start"), row.get("end"), "wikidata")
        for row in person.get("positions") or []:
            if row.get("detail"):
                add(row["detail"], person, row.get("role", ""), row.get("start"), row.get("end"), "wikidata")
        for row in person.get("teams") or []:
            add(row.get("name"), person, "선수·지도자", row.get("start"), row.get("end"), "wikidata")
        for row in person.get("member_of") or []:
            add(row if isinstance(row, str) else row.get("name"), person, "회원", None, None, "wikidata")
        for row in person.get("record_labels") or []:
            add(row.get("name"), person, "음반사", row.get("start"), row.get("end"), "wikidata")
        for row in person.get("agencies") or []:
            add(row.get("name"), person, "소속 연예인" if person.get("category") in
                ("showrunners_pds", "culture_arts") else "소속", row.get("start"), row.get("end"),
                "wikipedia" if row.get("source") != "wikidata" else "wikidata", row.get("current", False))
        firm = person.get("career") or {}
        for row in firm.get("firms") or []:
            add("법무법인 " + clean_name(row.get("name", "")), person, row.get("role", "") or "소속 변호사",
                row.get("year"), None, "wikipedia")
        for row in firm.get("corporate") or []:
            add(row.get("company"), person, row.get("role", ""), None, None, "wikipedia")
        if person.get("primary_org"):
            add(person["primary_org"], person, person.get("primary_role", ""), None, None, "wikidata")

    for row in orgs.values():
        row["type"] = classify(row["name"], dart_names)
        row["type_kr"] = TYPE_LABELS[row["type"]]
    return sorted(orgs.values(), key=lambda r: (-len(r["members"]), r["name"])), links


def _year(value) -> int:
    text = str(value or "")
    return int(text[:4]) if text[:4].isdigit() else 0


GENERIC_ROLES = {"소속", "소속 연예인", "회원", "소속 변호사", "선수·지도자"}


def _clean_person_name(name: str) -> str:
    """‘김수안 (Kim Su An)’처럼 원문이 영문을 함께 적은 이름은 한국어 이름만 남긴다."""
    text = re.sub(r"\s*\([^()]{1,40}\)\s*$", "", name or "")
    return text or (name or "")


def prepare(org: dict, limit: int = 160) -> dict:
    """조직 하나를 공개용으로 다듬는다 — 사람 단위로 역할·기간을 합치고 지명도 순 상한."""
    people: dict[str, dict] = {}
    for row in org["members"]:
        pid = row["id"]
        entry = people.get(pid)
        if entry is None:
            entry = people[pid] = {
                "id": pid, "name": _clean_person_name(row.get("name", "")), "roles": [], "start": None,
                "end": None, "current": False, "rank": row.get("rank", 0),
                **({"photo": row["photo"]} if row.get("photo") else {}),
            }
        role = (row.get("role") or "").strip()
        if role and role not in entry["roles"]:
            entry["roles"].append(role)
        start_year = _year(row.get("start"))
        if start_year and (not entry["start"] or start_year < _year(entry["start"])):
            entry["start"] = row["start"]
        end_year = _year(row.get("end"))
        if end_year and end_year > _year(entry.get("end")):
            entry["end"] = row["end"]
        entry["current"] = entry["current"] or bool(row.get("current"))
        entry["rank"] = max(entry["rank"], row.get("rank", 0))
    rows = list(people.values())
    generic = GENERIC_ROLES
    for row in rows:
        # ‘디스크 자키, 영화 배우’처럼 쉼표로 이어진 직업 목록은 조직에서의 역할이 아니다.
        specific = [role for role in row.pop("roles") if role not in generic and "," not in role and "·" not in role]
        row["role"] = " · ".join((specific or ["소속"])[:2])
        if row["current"]:
            row.pop("end", None)
    total = len(rows)
    top = heapq.nlargest(limit, rows, key=lambda r: (r["rank"], -_year(r.get("start")), r["name"]))
    top.sort(key=lambda r: (r["start"] is None, _year(r["start"]), r["name"]))
    for row in top:
        row.pop("rank", None)
    return {"member_count": total, "members": top, "truncated": total > limit}


def write(data_dir: Path, output_dir: Path, profiles: dict, existing_pages: dict, updated: str) -> dict:
    """조직 색인·상세를 쓰고 인물에 `org_links`를 붙인다. 반환값은 빌드 보고용 집계."""
    dart_path = data_dir / "evidence" / "dart_corp_codes.json"
    dart = json.loads(dart_path.read_text(encoding="utf-8")).get("corps", []) if dart_path.exists() else []
    dart_by_name = {clean_name(c.get("name", "")): c for c in dart if c.get("name")}
    orgs, links = collect(profiles, set(dart_by_name))
    # 렛츠에셋 국내 상장 종목 키(005930 → 005930.KS / KOSDAQ → .KQ) — 같은 종목코드일 때만 org → 종목 링크
    symbols = asset_symbols.load(data_dir / "evidence" / "asset_stock_symbols.json")
    asset_links = 0

    index = []
    counts = {}
    for org in orgs:
        page = existing_pages.get(org["id"]) or {}
        detail = prepare(org)
        corp = dart_by_name.get(org["name"])
        record = {
            "schema": 1,
            "id": org["id"],
            "name": org["name"],
            "aliases": [a for a in dict.fromkeys([*org.get("aliases", []), *((page.get("info") or {}).get("former") or [])]) if a and a != org["name"]],
            "type": org["type"],
            "type_kr": org["type_kr"],
            "member_count": detail["member_count"],
            "members": detail["members"],
            "truncated": detail["truncated"],
            "summary": "" if "다음을 가리킨다" in (page.get("summary") or "") else (page.get("summary") or "")[:400],
            "logo": page.get("logo") or "",
            "url": page.get("url") or "",
            "info": {key: value for key, value in (page.get("info") or {}).items()},
            "history": [row for row in (page.get("history") or [])
                        if row.get("text") and not row["text"].startswith("|") and "= " not in row["text"][:18]][:30],
            "events": [row for row in (page.get("events") or [])
                       if row.get("text") and not row["text"].startswith("|") and "= " not in row["text"][:18]][:30],
            "sources": org.get("sources", [])[:3],
            "updated": updated,
            **({"dart": {"corp_code": corp["corp_code"], "stock_code": corp.get("stock_code", "")}}
               if corp else {}),
        }
        if corp:
            record["stock_code"] = corp.get("stock_code", "")
        symbol = symbols.get(record.get("stock_code") or "")
        if symbol:
            record["asset_symbol"] = symbol
            asset_links += 1
        emit = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        (output_dir / "data" / "orgs" / f"{org['id']}.json").parent.mkdir(parents=True, exist_ok=True)
        (output_dir / "data" / "orgs" / f"{org['id']}.json").write_text(emit + "\n", encoding="utf-8")
        index.append({"id": org["id"], "name": org["name"], "type": org["type"], "type_kr": org["type_kr"],
                      "count": detail["member_count"], "logo": record["logo"], "summary": record["summary"][:120],
                      "stock_code": record.get("stock_code", "")})
        counts[org["type"]] = counts.get(org["type"], 0) + 1

    index.sort(key=lambda r: (-r["count"], r["name"]))
    (output_dir / "data" / "orgs").mkdir(parents=True, exist_ok=True)
    (output_dir / "data" / "orgs" / "index.json").write_text(
        json.dumps({"schema": 1, "updated": updated, "total": len(index), "types": counts, "orgs": index},
                   ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (output_dir / "data" / "orgs" / "hits.json").write_text(
        json.dumps({"schema": 1, "orgs": [[row["id"], row["name"], row["type_kr"], row["count"]] for row in index]},
                   ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (data_dir / "orgs").mkdir(parents=True, exist_ok=True)
    (data_dir / "orgs" / "candidates.json").write_text(
        json.dumps({"schema": 1, "orgs": [{"id": o["id"], "name": o["name"], "type": o["type"],
                                           "count": len({m['id'] for m in o['members']})} for o in orgs]},
                   ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    attached = 0
    for person in profiles.values():
        own = {}
        for name in [*(a.get("org") for a in person.get("affiliations") or []),
                     *((p.get("detail") or "") for p in person.get("positions") or []),
                     person.get("primary_org") or "",
                     *((a.get("name") or "") for a in person.get("agencies") or []),
                     *((t.get("name") or "") if isinstance(t, dict) else t for t in person.get("teams") or []),
                     *((m.get("name") or "") if isinstance(m, dict) else m for m in person.get("member_of") or []),
                     *((r.get("name") or "") for r in person.get("record_labels") or [])]:
            if not name:
                continue
            cleaned = clean_name(name)
            if cleaned in links:
                own[name] = links[cleaned]
        if own:
            person["org_links"] = own
            attached += 1
    return {"orgs": len(index), "types": counts, "people_linked": attached,
            "asset_links": asset_links,
            "with_wiki": sum(1 for o in orgs if o["id"] in existing_pages)}


def load_pages(data_dir: Path) -> dict:
    pages = {}
    folder = data_dir / "org_pages"
    if not folder.is_dir():
        return pages
    for path in sorted(folder.glob("*.json")):
        if path.name == "state.json":
            continue
        pages.update(json.loads(path.read_text(encoding="utf-8")).get("orgs", {}))
    return pages
