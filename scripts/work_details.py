"""작품 페이지에 실을 내용을 원장에서 모은다(build_public_site.py 가 부른다).

- 사실 보충: KOBIS 값이 있으면 그대로 두고, 빈 칸만 위키데이터(같은 KOBIS 코드로 확인된 항목)와 KMDb(같은 사람의 같은 제목)로 채운다.
- people: 감독 → 배우 → 제작진 순. 사진이 있는 사람이 앞에 온다.
- together: 이 작품의 사람 둘 이상이 다시 만난 다른 작품. director: 감독의 다른 작품.
- news: 참여 인물의 보도 가운데 작품 제목이 따옴표 안에 정확히 적힌 기사만.
수를 지어내지 않는다. 없으면 그 칸을 비운다.
"""
from __future__ import annotations

import collections
import gzip
import json
import re
from urllib.parse import quote

HANGUL = re.compile(r"[가-힣]")
OPEN, CLOSE = "‘'“\"《〈<「『[", "’'”\"》〉>」』]"
CREW = (("writers", "각본"), ("camera", "촬영"), ("music", "음악"), ("editors", "편집"), ("producers", "제작"))
ABOUT = (("companies", "제작사"), ("distributors", "배급"), ("platforms", "공개"), ("based_on", "원작"), ("locations", "촬영지"))
FACT_SOURCE = "위키데이터"
# 위키데이터에 한국어 이름표가 없는 상. 여기 없으면 원래 이름 그대로 싣는다.
AWARDS = {
    "Grand Bell Award for Best Film": "대종상 최우수작품상", "Blue Dragon Film Award for Best New Actress": "청룡영화상 신인여우상",
    "European Film Award for Best Non-European Film": "유럽영화상 비유럽영화상", "Asia Pacific Screen Award for Best Feature Film": "아시아 태평양 스크린 어워드 작품상",
    "Asian Film Award for Best Actress": "아시아 필름 어워드 여우주연상", "BAFTA Award for Best Sound": "영국 아카데미 음향상",
    "Critics' Choice Movie Award for Best Director": "크리틱스 초이스 감독상", "Broadcast Film Critics Association Award for Best Foreign Language Film": "크리틱스 초이스 외국어영화상",
    "Actor Award for Outstanding Performance by a Cast in a Motion Picture": "미국 배우조합상 영화부문 캐스팅상", "AACTA International Award for Best Film": "호주 아카데미 국제 작품상",
    "Golden Globe Award for Best Actor – Motion Picture Drama": "골든 글로브 드라마 부문 남우주연상", "Golden Globe Award for Best Motion Picture – Drama": "골든 글로브 드라마 부문 작품상",
    "Silver Bear Grand Jury Prize": "베를린 국제영화제 은곰상 심사위원대상", "Crystal Bear": "베를린 국제영화제 수정곰상", "Golden Leopard": "로카르노 영화제 황금표범상",
    "Silver George for Best Director": "모스크바 국제영화제 감독상", "Tiger Award": "로테르담 국제영화제 타이거상", "IFFR audience award": "로테르담 국제영화제 관객상",
    "Sitges Film Festival Best Actress award": "시체스 영화제 여우주연상", "Sitges Film Festival Best Director award": "시체스 영화제 감독상",
    "Sitges Film Festival Best Feature-Length Film award": "시체스 영화제 작품상", "Sitges Film Festival Best cinematography": "시체스 영화제 촬영상",
    "Sitges Film Festival best special effects award": "시체스 영화제 특수효과상", "Annecy Cristal for a Feature Film": "안시 국제애니메이션영화제 장편 대상",
    "Hugo Award for Best Dramatic Presentation, Long Form": "휴고상 장편 드라마틱 프레젠테이션", "Saturn Award for Best Science Fiction Film": "새턴상 SF영화상",
}
NOT_AWARDS = {"International Submission to the Academy Awards", "Bratislava International Film Festival"}      # 출품·행사 이름


def rank_of(role):
    return 0 if "감독" in role and "조감독" not in role else 1 if "배우" in role else 2


def tidy_role(role):
    parts = [p.replace("시나리오(각본)", "각본").strip() for p in (role or "").split("·")]
    return " · ".join(dict.fromkeys(p for p in parts if p))


def load_bundles(root):
    """뉴스보드 인물 묶음(data/nbp) → {프로필 id: [(날짜, 제목, 주소, 언론사)]}"""
    out = {}
    for path in sorted((root / "nbp" / "x").glob("*.json.gz")):
        for key, bundle in json.loads(gzip.decompress(path.read_bytes())).items():
            rows = [r for r in (bundle.get("ar") or {}).get("last") or [] if isinstance(r, list) and len(r) >= 4]
            if rows and key.startswith("wd:"):
                out["wd-" + key[3:]] = [(str(r[0])[:10], str(r[1]), str(r[2]), str(r[3])) for r in rows]
    return out


def quoted(title):
    return re.compile("[" + re.escape(OPEN) + r"]\s*" + re.escape(title) + r"\s*[" + re.escape(CLOSE) + "]")


def news(work, bundles):
    pattern, seen, out = quoted(work["title"]), set(), []
    for credit in work["credits"]:
        for date, title, url, press in bundles.get(credit["id"], ()):
            key = re.sub(r"\W+", "", title)
            if key in seen or not url.startswith("https://") or not pattern.search(title):
                continue
            seen.add(key)
            out.append({"date": date, "title": title, "url": url, "press": press})
    return sorted(out, key=lambda r: r["date"], reverse=True)[:8]


def fill(work, fact, labels, profiles):
    """빈 칸만 채운다. 어디서 왔는지 filled 에 남긴다."""
    filled = {}
    names = lambda key: [labels[q] for q in fact.get(key, []) if q in labels]  # noqa: E731
    release = fact.get("korea_release") or fact.get("first_release") or ""
    for key, value in (("genres", [re.sub(r"\s*영화$", "", n) or n for n in names("genres") if HANGUL.search(n)][:4]),
                       ("countries", [n for n in names("countries") if HANGUL.search(n)]),
                       ("runtime", str(fact.get("runtime") or "")), ("title_en", fact.get("title_en", ""))):
        if value and not work.get(key):
            work[key] = value
            filled[key] = FACT_SOURCE
    if not work.get("release_date") and len(release) == 10:
        work["release_date"], filled["release_date"] = release, FACT_SOURCE
        work["release_label"] = "국내 공개일" if fact.get("korea_release") else "첫 공개일"
    if not work.get("year"):
        years = collections.Counter(row["year"] for c in work["credits"] for row in profiles[c["id"]].get("kmdb_films") or []
                                    if row.get("title") == work["title"] and isinstance(row.get("year"), int))
        if len(years) == 1:
            work["year"], filled["year"] = next(iter(years)), "KMDb"
        elif (fact.get("first_release") or "")[:4].isdigit():
            work["year"], filled["year"] = int(fact["first_release"][:4]), FACT_SOURCE
    if filled:
        work["filled"] = filled


def person_ref(qid, labels, profiles, aliases):
    pid = aliases.get("wd-" + qid, "wd-" + qid)
    if pid in profiles:
        return {"id": pid, "name": profiles[pid]["name"]}
    return {"name": labels[qid]} if qid in labels else None


def honours(fact, labels, profiles, aliases):
    """같은 상은 한 줄로. 받은 상이 먼저, 후보가 뒤."""
    rows = {}
    for key, won in (("awards", True), ("nominations", False)):
        for row in fact.get(key, []):
            name = labels.get(row["award"])
            name = AWARDS.get(name, name)
            if not name or name in NOT_AWARDS or (name, True) in rows:
                continue
            entry = rows.setdefault((name, won), {"award": name, "won": won, "year": row.get("year", ""), "who": []})
            for qid in row["who"]:
                ref = person_ref(qid, labels, profiles, aliases)
                if ref and ref not in entry["who"]:
                    entry["who"].append(ref)
    return list(rows.values())[:24]


def enrich(works, profiles, aliases, facts, bundles):
    known, labels = facts.get("works", {}), facts.get("labels", {})
    by_id = {w["id"]: w for w in works}
    for work in works:
        for credit in work["credits"]:
            credit["role"] = credit["role"] or "작품 참여"
        fact = known.get(work.get("identifiers", {}).get("kobis", ""), {})
        fill(work, fact, labels, profiles)
        if fact:
            ids, refs = work.setdefault("identifiers", {}), work.setdefault("references", [])
            ids.setdefault("wikidata", fact["qid"])
            for key in ("imdb", "tmdb"):
                if fact.get(key):
                    ids.setdefault(key, fact[key])
            for title, url in (("위키데이터 작품 식별자", f"https://www.wikidata.org/wiki/{ids['wikidata']}"),
                               ("IMDb 작품 페이지", f"https://www.imdb.com/title/{ids['imdb']}/" if ids.get("imdb") else "")):
                if url and not any(r["url"] == url for r in refs):
                    refs.append({"title": title, "url": url})
            if fact.get("intro"):
                work["intro"] = {"text": fact["intro"], "url": "https://ko.wikipedia.org/wiki/" + quote(fact["wiki_title"].replace(" ", "_"))}
            crew = []
            for key, label in CREW:
                people = [ref for q in fact.get(key, []) if (ref := person_ref(q, labels, profiles, aliases))]
                if people:
                    crew.append({"label": label, "people": people})
            about = [{"label": label, "values": values} for key, label in ABOUT
                     if (values := [labels[q] for q in fact.get(key, []) if q in labels])]
            for key, value in (("crew", crew), ("about", about), ("honours", honours(fact, labels, profiles, aliases))):
                if value:
                    work[key] = value
    # 채운 연도를 인물 쪽 작품 목록에도 맞춘다
    for person in profiles.values():
        rows = person.get("works") or []
        for row in rows:
            work = by_id.get(row["id"])
            if work and not row.get("year") and work.get("year"):
                row["year"] = work["year"]
        rows.sort(key=lambda row: (-(row.get("year") or 0), row["title"]))

    of = collections.defaultdict(dict)                       # 사람 → {작품: 역할}
    for work in works:
        for credit in work["credits"]:
            of[credit["id"]][work["id"]] = credit["role"]
    order = lambda wid: (-(by_id[wid].get("year") or 0), by_id[wid]["title"], wid)  # noqa: E731
    brief = lambda wid: {"id": wid, "title": by_id[wid]["title"], **({"year": by_id[wid]["year"]} if by_id[wid].get("year") else {})}  # noqa: E731
    for work in works:
        for credit in work["credits"]:
            credit["works"] = len(of[credit["id"]])
            born = str(profiles[credit["id"]].get("birth_date") or "")[:4]
            if born.isdigit():
                credit["born"] = int(born)
        work["credits"].sort(key=lambda c: (rank_of(c["role"]), not c.get("photo"), -c["works"], c["name"]))
        ids = [c["id"] for c in work["credits"]]
        met = collections.defaultdict(set)
        for pid in ids:
            for wid in of[pid]:
                if wid != work["id"]:
                    met[wid].add(pid)
        shared = {wid: who for wid, who in met.items() if len(who) > 1}
        if shared:
            often = collections.Counter(pid for who in shared.values() for pid in who)
            cols = sorted(often, key=lambda pid: (-often[pid], ids.index(pid)))[:4]
            rows = [wid for wid in shared if len(shared[wid] & set(cols)) > 1]
            rows.sort(key=lambda wid: (-len(shared[wid] & set(cols)), *order(wid)))
            work["together"] = {"people": [{"id": pid, "name": profiles[pid]["name"]} for pid in cols], "total": len(rows),
                                "rows": [{**brief(wid), "with": [pid in shared[wid] for pid in cols]}
                                         for wid in sorted(rows[:8], key=order)]}
        shown = {row["id"] for row in work.get("together", {}).get("rows", [])}
        others = []
        for credit in work["credits"][:6]:
            rest = sorted((wid for wid in of[credit["id"]] if wid != work["id"] and wid not in shown), key=order)
            if rest:
                others.append({"id": credit["id"], "name": credit["name"], "role": tidy_role(credit["role"]), "total": len(of[credit["id"]]) - 1,
                               "works": [{**brief(wid), "role": tidy_role(of[credit["id"]][wid])} for wid in rest[:5]]})
        if others:
            work["others"] = others[:4]
        if rows := news(work, bundles):
            work["news"] = rows
    return works
