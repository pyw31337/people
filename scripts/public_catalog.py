"""Join source records to people and works using verified institutional IDs."""
from collections import defaultdict
import re
import unicodedata

WORK_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
IMDB = re.compile(r"tt[0-9]+")


def work_title_key(title):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", str(title or "")).lower())


def dedupe_work_rows(rows):
    """같은 제목이 연도 있는 행과 연도 없는 행으로 함께 있으면 연도 있는 행만 남긴다.

    KOBIS 코드가 다른 중복 작품 레코드가 한 인물 화면에 두 번 뜨지 않게 한다(연도 있는 항목 우선).
    rows: [year, title, role, url] 목록.
    """
    dated = {work_title_key(row[1]) for row in rows if len(row) > 1 and row[0] and work_title_key(row[1])}
    out, seen = [], set()
    for row in rows:
        key = work_title_key(row[1]) if len(row) > 1 else ""
        if not key:
            out.append(row)
            continue
        if not row[0] and key in dated:
            continue
        composite = (key, row[0] or "")
        if composite in seen:
            continue
        seen.add(composite)
        out.append(row)
    return out


def work_priority(work):
    """대표작부터 film-archive를 채우도록 하는 우선순위 — 렛츠피플 인물로 확인된 참여자(credits)가 많고
    전체 참여 기록(credits + credited_names)이 두터울수록 앞서며, 같은 규모면 최근 연도를 우선한다."""
    linked = len(work.get("credits") or [])
    people = linked + len(work.get("credited_names") or [])
    year = work.get("year") or 0
    return linked * 1000 + min(people, 5000) * 3 + min(max(year - 1900, 0), 200)


def work_catalog_rows(works):
    """data/works/catalog.json — 기존 키(id·title·title_en·year·type·detail_url)는 그대로 두고
    credits_count·people_count·priority를 더해 우선순위 순으로 정렬한다(기존 소비 코드 하위 호환)."""
    rows = []
    for work in works:
        row = {key: work[key] for key in ("id", "title", "title_en", "year", "type", "detail_url") if key in work}
        credits = len(work.get("credits") or [])
        row["credits_count"] = credits
        row["people_count"] = credits + len(work.get("credited_names") or [])
        row["priority"] = work_priority(work)
        rows.append(row)
    rows.sort(key=lambda row: (-row["priority"], -(row.get("year") or 0), row["title"]))
    return rows


def catalog_works(editorial, snapshot, bridge, profiles, aliases, external):
    works = {row["id"]: row for row in editorial}
    if len(works) != len(editorial):
        raise ValueError("Duplicate editorial work")
    source_ids = {}
    films = dict(snapshot.get("films", {}))
    for person in snapshot.get("people", {}).values():
        for code, title in person.get("titles", {}).items():
            if re.fullmatch(r"[0-9]{8}", code) and title:
                films.setdefault(code, {"id": "kobis-" + code, "title": title, "type": "영화", "year": None,
                                        "source": "영화진흥위원회 KOBIS", "source_url":
                                        f"https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieDtl.do?code={code}"})
    for code, row in films.items():
        mapping = bridge["works"].get(code, {})
        wid = mapping.get("id", row["id"])
        if not WORK_ID.fullmatch(wid):
            raise ValueError(f"Invalid work ID: {wid}")
        source_ids[code] = wid
        old = works.get(wid)
        row = {**row, "source_url": f"https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieDtl.do?code={code}"}
        fields = {k: v for k, v in row.items() if k not in {"checked", "id", "credits", "credited_names"} and v}
        works[wid] = {**fields, **(old or {}), "id": wid, "credits": (old or {}).get("credits", []),
                      "credited_names": row.get("credited_names", [])}
        work = works[wid]
        work["release_date"] = row.get("release_date", "")
        if work["release_date"]:
            work["release_source_url"] = row["source_url"]
        work["identifiers"] = {"kobis": code}
        refs = work.setdefault("references", [])
        if row["source_url"] != work["source_url"]:
            refs.append({"title": row["source"], "url": row["source_url"]})
        linked = snapshot.get("external_ids", {}).get(code, {})
        if re.fullmatch(r"Q[1-9][0-9]*", linked.get("wikidata", "")):
            work["identifiers"]["wikidata"] = linked["wikidata"]
            refs.append({"title": "위키데이터 작품 식별자", "url": f"https://www.wikidata.org/wiki/{linked['wikidata']}"})
        imdb = mapping.get("imdb") or linked.get("imdb", "")
        if IMDB.fullmatch(imdb):
            work["identifiers"]["imdb"] = imdb
            refs.append({"title": "IMDb 작품 페이지", "url": f"https://www.imdb.com/title/{imdb}/"})

    for code, row in snapshot.get("people", {}).items():
        match = bridge["people"].get(code)
        if not match or row.get("unresolved") or row["name"] != match["name"]:
            continue
        pid = aliases.get(match["id"], match["id"])
        if pid not in profiles:
            continue
        person = profiles[pid]
        if not any(ref["url"] == row["url"] for ref in person.get("references", [])):
            person.setdefault("references", []).append({"title": "KOBIS 영화인 기록", "url": row["url"]})
        if re.fullmatch(r"nm[0-9]+", match.get("imdb", "")):
            url = f"https://www.imdb.com/name/{match['imdb']}/"
            if not any(ref["url"] == url for ref in person["references"]):
                person["references"].append({"title": "IMDb 인물 페이지", "url": url})
        for movie in dict.fromkeys([*row["credits"], *row.get("titles", {})]):
            if not (wid := source_ids.get(movie)):
                continue
            roles = row["credits"].get(movie, [])
            credit = {"id": pid, "name": person["name"], "role": " · ".join(roles) or "작품 참여",
                      "source_url": row["url"], "source": "영화진흥위원회 KOBIS"}
            proof = bridge.get("credit_evidence", {}).get(movie, {}).get(pid)
            if proof and any(proof["role"] in role for role in roles) and external(proof["url"]):
                credit["confirmed_source"] = {key: proof[key] for key in ("title", "url")}
            works[wid]["credits"].append(credit)

    for wid, work in works.items():
        if not WORK_ID.fullmatch(wid) or not external(work.get("source_url")):
            raise ValueError(f"Invalid work: {wid}")
        seen = {}
        for credit in work["credits"]:
            pid = aliases.get(credit["id"], credit["id"])
            if pid not in profiles:
                continue
            if pid in seen:
                current = seen[pid]
                current["role"] = " · ".join(dict.fromkeys((current["role"] + " · " + credit["role"]).split(" · ")))
                if credit.get("confirmed_source"):
                    current["confirmed_source"] = credit["confirmed_source"]
                    current["source_url"] = credit["source_url"]
                    current["source"] = credit["source"]
            else:
                seen[pid] = {**credit, "id": pid, "photo": profiles[pid].get("photo_url", "")}
        work["credits"] = list(seen.values())
        published_names = {row["name"] for row in seen.values()}
        unique_names = {(row["name"], row["role"]): row for row in work.get("credited_names", [])
                        if row["name"] not in published_names}
        work["credited_names"] = list(unique_names.values())
        work["detail_url"] = f"work/{wid}/"
        for credit in work["credits"]:
            profiles[credit["id"]].setdefault("works", []).append({
                "id": wid, "title": work["title"], "role": credit["role"], "year": work.get("year"), "release_date": work.get("release_date", ""),
                "source": credit.get("source", work["source"]), "source_url": credit.get("source_url", work["source_url"]),
                "release_source_url": work.get("release_source_url", ""),
                **({"confirmed_source": credit["confirmed_source"]} if "confirmed_source" in credit else {})})
    for person in profiles.values():
        if person.get("works"):
            person["works"].sort(key=lambda row: (-(row.get("year") or 0), row["title"]))
    return list(works.values())


def verified_dart_rows(snapshot, bridge):
    for identity, report in snapshot.get("dart", {}).items():
        corp_code, _, _ = identity.split(":")
        for row in report["rows"]:
            match = bridge.get("executives", {}).get(corp_code + ":" + row["name"])
            if (match and row["company"] == match["company"] and row["role"] == match["role"]
                    and row["basis_date"] and row["basis_date"] >= match["from"]):
                yield match, row


def dart_history(snapshot, bridge, profiles):
    history = defaultdict(list)
    for match, row in verified_dart_rows(snapshot, bridge):
        if match["id"] not in profiles:
            continue
        history[match["id"]].append({
            "title": " · ".join((row["company"], row["role"])), "kind": "career", "date": row["basis_date"],
            "detail": "공시 결산기준일의 직책", "sources": [row["source"],
                {"url": match["url"], "publisher": row["company"] + " 이사회", "kind": "institution"}]})
    return history
