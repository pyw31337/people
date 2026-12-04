#!/usr/bin/env python3
"""Collect structured public person records from institutions."""
import argparse
import csv
import hashlib
import io
import json
import re
import time
from collections import defaultdict
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from collect_statement_evidence import DATA, get, snak_text, targets
from person_history import valid_date

UA = "LetsPeopleInstitutional/1.0 (https://pyw31337.github.io/people/)"
GOV = "https://www.data.go.kr"
UK = "https://members-api.parliament.uk/api/Members/Search"
NOBEL = "https://api.nobelprize.org/2.1/laureates"
CANADA = "https://www.ourcommons.ca/Members/en/search/xml"
WDQS = "https://query.wikidata.org/sparql"
VAULT = Path("/Volumes/My Passport for Mac/LETS_DATA_VAULT/backups/people-source-collections")
NOBEL_SUBJECTS = {"Physics": "물리학", "Chemistry": "화학", "Literature": "문학",
                  "Peace": "평화", "Physiology or Medicine": "생리의학", "Economic Sciences": "경제학"}


def request(url, params=None, accept="*/*"):
    query = "?" + urlencode(params) if params else ""
    req = Request(url + query, headers={"User-Agent": UA, "Accept": accept})
    with urlopen(req, timeout=30) as response:
        data = response.read(20_000_001)
    if len(data) > 20_000_000:
        raise ValueError("Source response exceeds limit")
    return data


def json_get(url, params=None):
    return json.loads(request(url, params, "application/json"))


def archive(name, data, enabled):
    if not enabled:
        return
    if not VAULT.parent.is_dir():
        raise RuntimeError("The external data vault is unavailable")
    digest = hashlib.sha256(data).hexdigest()
    directory = VAULT / name
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / digest
    if not target.exists():
        temp = target.with_suffix(".tmp")
        temp.write_bytes(data)
        temp.replace(target)


def crosswalk(prop, identifiers=()):
    values = "VALUES ?id { " + " ".join(json.dumps(key) for key in identifiers) + " }" if identifiers else ""
    optional = "OPTIONAL { ?person rdfs:label ?ko. FILTER(LANG(?ko) = 'ko') }"
    query = f"SELECT ?person ?id ?ko WHERE {{ {values} ?person wdt:{prop} ?id; wdt:P31 wd:Q5. {optional} }}"
    rows = json.loads(request(WDQS, {"query": query}, "application/sparql-results+json"))["results"]["bindings"]
    candidates = defaultdict(dict)
    for row in rows:
        pid = row["person"]["value"].rsplit("/", 1)[-1]
        candidates[row["id"]["value"]][pid] = row.get("ko", {}).get("value", "")
    return {key: next(iter(values.items())) for key, values in candidates.items() if len(values) == 1}


def source(publisher, url):
    return {"publisher": publisher, "url": url, "kind": "institution"}


def event(kind, date, title, reference, **extra):
    return {"kind": kind, "date": date, "title": title, "sources": [reference], **extra}


def person(name, reference, records=(), match=None, category="public", **extra):
    row = {"name": name, "reference": reference, "records": list(records), "category": category, **extra}
    if match:
        qid, label = match
        if re.fullmatch(r"Q[1-9][0-9]*", qid):
            row.update(pid="wd-" + qid, name_ko=label)
    return row


def nobel(vault, mapping):
    license_url = "https://www.nobelprize.org/about/terms-of-use-for-api-nobelprize-org-and-data-nobelprize-org/"
    people = {}
    query = {"offset": 0, "limit": 200}
    while True:
        payload = request(NOBEL, query, "application/json")
        archive("nobel-json", payload, vault)
        page = json.loads(payload)
        for row in page["laureates"]:
            name = row.get("knownName", {}).get("en")
            if not name:
                continue
            ident = row["id"]
            qid = (row.get("wikidata") or {}).get("id", "")
            ref = source("Nobel Prize Outreach", f"https://api.nobelprize.org/2.1/laureate/{ident}")
            records = []
            category = "science"
            for award in row.get("nobelPrizes", []):
                year = award.get("awardYear")
                subject = NOBEL_SUBJECTS.get(award.get("category", {}).get("en", ""))
                if valid_date(year) and subject:
                    records.append(event("works", year, f"노벨 {subject}상 수상", ref))
                    category = {"문학": "culture", "평화": "public", "경제학": "business", "생리의학": "medical"}.get(subject, "science")
            if records:
                label = mapping.get(ident)
                match = (qid, label[1]) if label and label[0] == qid else None
                people[ident] = person(name, ref, records, match, category, license_url=license_url)
        query["offset"] += len(page["laureates"])
        if query["offset"] >= page["meta"]["count"]:
            return people
        if not page["laureates"]:
            raise ValueError("Unexpected Nobel pagination")
        time.sleep(1)


def uk(vault, _mapping):
    people = {}
    query = {"skip": 0, "take": 20, "IsCurrentMember": "true"}
    while True:
        payload = request(UK, query, "application/json")
        archive("uk-parliament-json", payload, vault)
        page = json.loads(payload)
        for entry in page["items"]:
            row = entry["value"]
            membership = row.get("latestHouseMembership") or {}
            date = (membership.get("membershipStartDate") or "")[:10]
            house = {1: "영국 하원", 2: "영국 상원"}.get(membership.get("house"))
            if not (valid_date(date) and house and row.get("nameDisplayAs")):
                continue
            ident = str(row["id"])
            ref = source("UK Parliament", f"https://members.parliament.uk/member/{ident}/career")
            detail = membership.get("membershipFrom")
            party = (row.get("latestParty") or {}).get("name")
            records = [event("career", date, house + " 의원 임기 시작", ref, detail=detail)]
            end = (membership.get("membershipEndDate") or "")[:10]
            if valid_date(end) and end >= date:
                records.append(event("career", end, house + " 의원 임기 종료", ref, detail=detail))
            people[ident] = person(row["nameDisplayAs"], ref, records, category="politics",
                                   current_party=party, license_url="https://www.parliament.uk/site-information/copyright-parliament/open-parliament-licence/")
        query["skip"] += len(page["items"])
        if query["skip"] >= page["totalResults"]:
            return match_uk(people)
        if not page["items"]:
            raise ValueError("Unexpected UK Parliament pagination")
        time.sleep(0.5)


def match_uk(people):
    previous = DATA / "evidence" / "institution_uk.json"
    if previous.exists():
        known = json.loads(previous.read_text(encoding="utf-8")).get("people", {})
        for ident, row in people.items():
            prior = known.get(ident)
            if prior and prior["name"] == row["name"]:
                row.update(pid=prior["pid"], name_ko=prior["name_ko"])
    matches = defaultdict(set)
    pending = sorted(key for key, row in people.items() if not row.get("pid") and key.isdecimal())
    for start in range(0, len(pending), 40):
        ids = set(pending[start:start + 40])
        query = "haswbstatement:" + "|".join("P10428=" + key for key in sorted(ids))
        try:
            results = json_get("https://www.wikidata.org/w/api.php", {
                "action": "query", "list": "search", "srsearch": query, "srnamespace": 0,
                "srprop": "", "srlimit": 50, "format": "json", "maxlag": 5})
        except HTTPError as error:
            if error.code not in {429, 503}:
                raise
            print(f"영국 의회 식별자 조회 보류: HTTP {error.code}", flush=True)
            break
        if results.get("error") or results.get("continue"):
            print("영국 의회 식별자 조회 응답이 불완전합니다.", flush=True)
            break
        qids = [row["title"] for row in results["query"]["search"]]
        if not qids:
            continue
        time.sleep(0.5)
        entities = get({"action": "wbgetentities", "ids": "|".join(qids), "props": "claims|labels",
                        "languages": "ko"})["entities"]
        for qid in qids:
            entity = entities.get(qid, {})
            claims = entity.get("claims", {})
            external_ids = {snak_text(claim.get("mainsnak", {})) for claim in claims.get("P10428", [])
                            if claim.get("rank") != "deprecated"}
            human = any(claim.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id") == "Q5"
                        for claim in claims.get("P31", []) if claim.get("rank") != "deprecated")
            if human and len(external_ids) == 1 and (ident := next(iter(external_ids))) in ids:
                label = entity.get("labels", {}).get("ko", {}).get("value", "")
                matches[ident].add((qid, label))
        time.sleep(0.7)
        if (start // 40 + 1) % 5 == 0:
            print(f"영국 의회 ID 대조 {start + len(ids):,}/{len(pending):,}건", flush=True)
    for ident, qids in matches.items():
        if len(qids) == 1:
            qid, label = next(iter(qids))
            people[ident].update(pid="wd-" + qid, name_ko=label)
    return people


def reviewed(source):
    return json.loads((DATA / "institutional_identity_overrides.json").read_text(encoding="utf-8"))[source]


def canada(vault, _mapping):
    data = request(CANADA)
    archive("canada-parliament-xml", data, vault)
    people = {}
    known = reviewed("canada")
    for row in ET.fromstring(data).findall("MemberOfParliament"):
        name = " ".join(filter(None, [row.findtext("PersonOfficialFirstName"), row.findtext("PersonOfficialLastName")]))
        ident = row.findtext("PersonId")
        date = (row.findtext("FromDateTime") or "")[:10]
        if not name or not ident or not valid_date(date):
            continue
        ref = source("캐나다 하원", f"https://www.ourcommons.ca/Members/en/{ident}")
        party = row.findtext("CaucusShortName")
        constituency = row.findtext("ConstituencyName")
        records = [event("career", date, "캐나다 하원 의원 임기 시작", ref, detail=constituency)]
        match = known.get(ident) or {}
        confirmed = (match["qid"], match["name_ko"]) if match.get("name") == name and match.get("detail") == constituency else None
        people[ident] = person(name, ref, records, confirmed, category="politics", current_party=party)
    return people


def government_file(dataset, key, vault):
    detail = json_get(GOV + "/tcs/dss/selectFileDataDownload.do", {"publicDataPk": dataset, "publicDataDetailPk": key,
                      "fileDetailSn": 1, "publicDataTyCode": "PR0051"})
    data = request(GOV + "/cmm/cmm/fileDownload.do", {"atchFileId": detail["atchFileId"], "fileDetailSn": 1})
    archive("korea-" + dataset, data, vault)
    return data


def veterans(vault, _mapping):
    data = government_file("15061822", "uddi:331b3b93-0051-4523-b72b-f62aa4603b65", vault)
    people = {}
    known = reviewed("veterans")
    for row in csv.DictReader(io.StringIO(data.decode("cp949"))):
        day, names, subject = (row[k].strip() for k in ("년월", "성명", "인물구분"))
        if not valid_date(day) or not names or subject not in {"독립운동가", "6.25전쟁영웅"}:
            continue
        ref = source("국가보훈부 공개 명단", GOV + "/data/15061822/fileData.do")
        for name in map(str.strip, names.split(",")):
            if name:
                key = hashlib.sha256(f"{day}:{subject}:{name}".encode()).hexdigest()[:20]
                official = reviewed_veteran(known, day, name, subject, row.get("자료 URL", ""))
                if official:
                    direct, match = official
                    records = [event("activity", day, f"이달의 {subject} 선정", direct)]
                    people[key] = person(name, direct, records, match)
                else:
                    people[key] = person(name, ref, [event("activity", day, f"이달의 {subject} 선정", ref)])
    return people


def reviewed_veteran(known, day, name, subject, original_url):
    item = known.get(f"{day}:{name}")
    if not item or subject != "독립운동가":
        return None
    path = "/notice/human/independentDetail.do?bsrlNo=" + item["record"]
    if original_url.removeprefix("http://").removeprefix("https://") != "edu.mpva.go.kr" + path:
        return None
    return source("국가보훈부 나라사랑배움터", "https://edu.mpva.go.kr" + path), (item["qid"], item["name_ko"])


def workbook_rows(data):
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(io.BytesIO(data)) as book:
        get_text = lambda el: "".join(e.text or "" for e in el.iter(ns + "t"))
        strings = [get_text(row) for row in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        with book.open("xl/worksheets/sheet1.xml") as sheet:
            for _, row in ET.iterparse(sheet, events=("end",)):
                if row.tag != ns + "row":
                    continue
                cells = {}
                for cell in row.findall(ns + "c"):
                    key = re.match(r"[A-Z]+", cell.get("r", "")).group()
                    value = cell.findtext(ns + "v", "")
                    cells[key] = strings[int(value)] if cell.get("t") == "s" and value else value
                yield cells
                row.clear()


def library(vault, _mapping):
    data = government_file("15003927", "uddi:02f07734-da79-454f-bd11-d114ad38a7bf", vault)
    rows = iter(workbook_rows(data))
    header = next(rows)
    fields = {re.sub(r"\s+", "", value): key for key, value in header.items()}
    name_col = next((key for label, key in fields.items() if label in {"저자명", "이름", "인명", "성명", "한글명", "저자이름"}), "")
    id_col = next((key for label, key in fields.items() if "전거" in label), "")
    if not name_col or not id_col:
        raise ValueError("Unexpected national library authority columns")
    people = {}
    for row in rows:
        name, ident = row.get(name_col, "").strip(), row.get(id_col, "").strip()
        if not name or not re.fullmatch(r"KAC[0-9A-Za-z]{8,12}", ident):
            continue
        ref = source("국립중앙도서관 저자 전거", "https://lod.nl.go.kr/page/" + ident)
        people[ident] = person(name, ref, category="culture")
    names = {row.get("name", "") for row in targets().values()}
    candidates = [ident for ident, row in people.items() if row["name"] in names]
    print(f"국립중앙도서관 전거 {len(people):,}건 · 기존 이름과 겹치는 전거 후보 {len(candidates):,}건", flush=True)
    for start in range(0, len(candidates), 100):
        for ident, (qid, label) in crosswalk("P5034", candidates[start:start + 100]).items():
            people[ident].update(pid="wd-" + qid, name_ko=label)
        time.sleep(0.5)
    return people


def main():
    options = {"nobel": (nobel, "P8024"), "uk": (uk, None), "canada": (canada, None),
               "veterans": (veterans, None), "library": (library, None)}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=options)
    parser.add_argument("--match-uk-snapshot", action="store_true", help="Cross-check a previously collected UK snapshot")
    parser.add_argument("--vault", action="store_true", help="Archive raw responses on the mounted external vault")
    args = parser.parse_args()
    collector, prop = options[args.source]
    out = DATA / "evidence" / f"institution_{args.source}.json"
    if args.match_uk_snapshot:
        if args.source != "uk":
            parser.error("--match-uk-snapshot applies only to the UK source")
        snapshot = max((VAULT / "uk-normalized").iterdir(), key=lambda path: path.stat().st_mtime)
        records = match_uk(json.loads(snapshot.read_text(encoding="utf-8")))
    else:
        records = collector(args.vault, crosswalk(prop) if prop else {})
    save_snapshot(args.source, records, out, args.vault)


def save_snapshot(name, records, out, vault):
    if not records:
        raise ValueError(f"No valid institutional records: {name}")
    verified = {key: row for key, row in records.items() if row.get("pid")}
    counts = {"collected": len(records), "matched": len(verified),
              "dated_records": sum(len(row["records"]) for row in records.values())}
    serialize = lambda value: (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    archive(name + "-normalized", serialize(records), vault)
    temp = out.with_suffix(".tmp")
    temp.write_bytes(serialize({"collection": counts, "people": verified}))
    temp.replace(out)
    print(f"{name}: 원천 행 {counts['collected']:,} · QID 일치 {counts['matched']:,} · 날짜 있는 기록 {counts['dated_records']:,}", flush=True)


if __name__ == "__main__":
    main()
