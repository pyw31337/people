#!/usr/bin/env python3
"""비공개 원장 커버리지 확대 2차 유닛.

1차(collect_private_coverage)가 최근 대수(20대 이상)·동명이인 아닌 의원만
조회해 남긴 미조사분을, 역대 전 대수 의원으로 넓혀 조회한다.
동명이인은 대수(임기 연도 구간)·지역구·정당·생년 식별자로 구분하고,
식별자가 유일하게 맞는 행만 채택한다. 맞지 않으면 기록을 만들지 않고
조사 상태(조사완료/기록 없음/미조사)만 정확히 남긴다.
체납·범죄는 공식 공개 명단/확정 판결 출처 행만 검증해 싣고,
공식 출처 도달 여부를 건수로 기록한다(개인별 없음으로 단정하지 않는다).
"""
import concurrent.futures, json, os, re, sys, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_private_coverage as base

TERM_START = {1:1948,2:1950,3:1954,4:1958,5:1960,6:1963,7:1967,8:1971,9:1973,10:1979,11:1981,12:1985,13:1988}

def term_window(age):
    start = TERM_START.get(age, 1988 + (age - 13) * 4)
    return start, start + 4

def fetch_rows(name):
    url = base.JAESAN + "/api/search?q=" + urllib.parse.quote(name)
    try:
        payload = json.loads(base.fetch(url))
    except Exception:
        return None
    return [r for r in payload.get("results") or [] if isinstance(r, dict)
            and r.get("name") == name and "국회의원" in str(r.get("position") or "")]

def member_ages(m):
    ages = [int(a) for a in m.get("ages") or [] if str(a).isdigit()]
    for t in m.get("terms") or []:
        if isinstance(t, (list, tuple)) and t and str(t[0]).isdigit():
            ages.append(int(t[0]))
    return sorted(set(ages))

def score(m, row):
    text = " ".join(str(row.get(k) or "") for k in ("position","belong","career1","career2"))
    ages = member_ages(m)
    first, last = row.get("open_year_first"), row.get("open_year_last")
    overlap = False
    if str(first).isdigit() and str(last).isdigit():
        overlap = any(int(first) <= term_window(a)[1] and int(last) >= term_window(a)[0] for a in ages)
    s = 3 if overlap else 0
    if any(f"제{a}대" in text for a in ages):
        s += 4
    districts = {str(m.get("district") or "")}
    parties = {str(m.get("party") or "")}
    for t in m.get("terms") or []:
        if isinstance(t, (list, tuple)) and len(t) >= 3:
            parties.add(str(t[1] or "")); districts.add(str(t[2] or ""))
    for d in districts:
        for tok in re.split(r"[\s·,()]", d):
            tok = tok.rstrip("갑을병정")
            if len(tok) >= 2 and tok in text:
                s += 2; break
    if any(p and len(p) >= 2 and p in text for p in parties):
        s += 1
    birth = str(m.get("birth_year") or "")
    if birth and birth in text:
        s += 2
    return s, overlap

def decide(m, rows):
    if rows is None:
        return [], "error"
    if not rows:
        return [], "none"
    scored = sorted(((score(m, r), r) for r in rows), key=lambda x: -x[0][0])
    (top, overlap), row = scored[0]
    second = scored[1][0][0] if len(scored) > 1 else -1
    if top >= 3 and top > second:
        amount = base.format_manwon(row.get("price_total_last"))
        if not amount or not row.get("peopleId"):
            return [], "none"
        years = "~".join(str(row.get(k)) for k in ("open_year_first","open_year_last") if row.get(k))
        item = {"rel":"본인", "year":str(row.get("open_year_last") or ""),
                "assets":["신고 총액 " + amount,
                          str(row.get("position") or "국회의원") + " · " + str(row.get("belong") or ""),
                          "재산공개 " + years] if years else ["신고 총액 " + amount, "국회의원 재산공개"],
                "url": base.JAESAN + "/people/" + str(row.get("uniqueId") or row["peopleId"]),
                "official_url": base.GWANBO}
        return [item], "found"
    if not overlap and all(not score(m, r)[1] for r in rows):
        return [], "none"
    return [], "ambiguous"

OFFICIAL_PROBES = {"tax_nts":"https://www.nts.go.kr/", "tax_local_wetax":"https://www.wetax.go.kr/", "crime_scourt":"https://www.scourt.go.kr/"}

def probe(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0 people-private-coverage"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return 1 if resp.status < 400 else 0
    except Exception:
        return 0

def main():
    limit = int(os.environ.get("PRIVATE_COVERAGE_ASSEMBLY_LIMIT", "10000"))
    records, counts = [], Counter()
    targets = list(dict.fromkeys(base.HIGH_OFFICIALS))
    ids = base.resolve_profile_ids({n for n, _ in targets}); ids.update(base.KNOWN_IDS)
    done = set()
    for name, role in targets:
        items, state = base.asset_items(name, role, detail=True)
        key = "id:" + ids[name] if name in ids else "name:" + name
        if items:
            records.append({"key":key,"kind":"asset","src":base.SRC_LABEL,"items":items})
            counts["high_official_asset_keys"] += 1; counts["high_official_asset_rows"] += len(items)
        if name in done: continue
        done.add(name)
        if state == "found":
            records.append(base.coverage(key,"조사완료","기록 있음",role+" 재산공개 조회")); counts["high_official_surveyed_found"] += 1
        elif state == "none":
            records.append(base.coverage(key,"조사완료","조사했으나 기록 없음",role+" 재산공개 조회")); counts["high_official_surveyed_none"] += 1
        else:
            records.append(base.coverage(key,"미조사",state,role+" 재산공개 조회 보류(동명이인/오류)")); counts["high_official_unsurveyed"] += 1
    members = base.assembly_members()[:max(0, limit)] if limit else base.assembly_members()
    elite = base.elite_asset_names()
    names = sorted({str(m["name"]) for m in members})
    rows_by_name = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(fetch_rows, n): n for n in names}
        for fut in concurrent.futures.as_completed(futs):
            try: rows_by_name[futs[fut]] = fut.result()
            except Exception: rows_by_name[futs[fut]] = None
    counts["assembly_names_queried"] = len(names)
    for m in members:
        key, name = "id:" + str(m["id"]), str(m["name"])
        items, state = decide(m, rows_by_name.get(name))
        ages = member_ages(m)
        note = "국회의원 재산공개 조회(대수·지역구·생년 식별자 대조, " + (",".join(str(a)+"대" for a in ages) or "대수 미상") + ")"
        if items:
            records.append({"key":key,"kind":"asset","src":base.SRC_LABEL,"items":items})
            counts["assembly_asset_keys"] += 1; counts["assembly_asset_rows"] += len(items)
            records.append(base.coverage(key,"조사완료","기록 있음",note)); counts["assembly_surveyed_found"] += 1
        elif name in elite:
            records.append(base.coverage(key,"조사완료","기록 있음","기존 국회의원 재산공개 원장")); counts["assembly_surveyed_found"] += 1; counts["assembly_elite_retained"] += 1
        elif state == "none":
            records.append(base.coverage(key,"조사완료","조사했으나 기록 없음",note)); counts["assembly_surveyed_none"] += 1
        else:
            records.append(base.coverage(key,"미조사",state,note+" 보류(동명이인 식별 불가/오류)")); counts["assembly_unsurveyed"] += 1
            counts["assembly_unsurveyed_" + state] += 1
    counts["assembly_total"] = len(members)
    for label, url in OFFICIAL_PROBES.items():
        counts["official_probe_" + label] = probe(url)
    official = base.official_rows()
    records.extend(official)
    counts["official_tax_crime_keys"] = len(official)
    counts["official_tax_keys"] = sum(1 for r in official if r["kind"] == "tax")
    counts["official_crime_keys"] = sum(1 for r in official if r["kind"] == "crime")
    base.OUT.write_text(json.dumps({"generated_at":base.TODAY,"records":records,"counts":dict(counts)}, ensure_ascii=False), encoding="utf-8")
    print("private coverage2 counts:", json.dumps(dict(counts), ensure_ascii=False, sort_keys=True))
    if counts["assembly_total"] == 0:
        sys.exit("국회의원 프로필을 찾지 못했습니다")

if __name__ == "__main__":
    main()
