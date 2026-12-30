#!/usr/bin/env python3
"""메뉴 화면의 첫머리 자료(data/menus.json).

화면마다 사람과 관계를 먼저 보여 준다. 인물은 분야마다 지금 보도에 오른 사람, 관계는 끈의 종류마다 실제로 이어진 두 사람,
작품은 함께 만든 사람들, 기업은 그곳을 거친 얼굴, 지분은 주식을 가진 가족, 정치는 역대 대통령과 의원끼리의 접점이다.
숫자는 모두 공개 산출물에서 센 값이고(RULE #75), 이름만 같은 사람을 잇지 않는다(CLAUDE.md 7항).
"""
import collections
import re

import home_stories as H

NEWS = "https://pyw31337.github.io/news/"
TIES = ("family", "work", "team", "office", "cohort", "member", "award", "dept")
TIE_TITLE = {"family": "가족", "work": "함께한 작품", "team": "같은 팀", "office": "같은 자리", "cohort": "입학 동기", "member": "같은 단체",
             "award": "같은 상", "dept": "같은 학과"}


def people(desk, facets):
    rows = []
    for row in sorted(facets["categories"], key=lambda r: -r["count"]):
        ids = [x for x in desk.scan if desk.p[x].get("category") == row["code"] and not desk.p[x].get("death_date")]
        ids = [x for x in ids if desk.role(x) and not H.GRIM.search((desk.hot.get(x) or {}).get("why") or "")][:12]
        if len(ids) >= 4:
            rows.append({"name": row["code"], "label": row["kr"], "count": row["count"],
                         "people": [{**desk.card(x), "quote": desk.quote(x)} for x in ids]})
    return {"fields": rows}


def relations(desk, today):
    out = []
    for kind in TIES:
        pairs, used = [], set()
        def add(a, b, label, link=None, count=0):
            if a not in used and b not in used and len(pairs) < 5:
                used.update((a, b))
                pairs.append({"people": [desk.card(a), desk.card(b)], "label": label, **({"link": link} if link else {}), **({"count": count} if count else {})})
        scan = [x for x in desk.scan[:1500] if desk.korean(x) and not H.GRIM.search((desk.hot.get(x) or {}).get("why") or "")]
        if kind == "family":
            for pid in scan:
                for k in ("father", "mother", "sibling"):
                    for other in desk.kin(pid, k):
                        if desk.photo(other):
                            add(pid, other, f"{desk.name(other)}, {desk.name(pid)}의 {H.KIN[k]}")
        elif kind == "work":
            for pid in scan:
                rows = [r for r in desk.p[pid].get("collaborators") or [] if r.get("id") in desk.p and desk.photo(r["id"]) and r.get("count", 0) >= 3]
                for r in rows[:1]:
                    add(pid, r["id"], f"{', '.join(r['titles'][:2])} 등 {r['count']}편" if r["count"] > 2 else ", ".join(r["titles"]))
        else:
            for pid in scan:
                for key in desk.of[pid]:
                    if key[0] != kind or not H.HANGUL.search(key[1]) or not 2 <= desk.groups[key]["count"] <= 500:
                        continue
                    ids = {m["id"] for m in desk.groups[key]["members"]}
                    other = next((x for x in scan if x != pid and x in ids and x not in used), None)
                    if other and not any(p["label"] == H.tidy(key[1]) for p in pairs):
                        add(pid, other, H.tidy(key[1]), {"kind": key[0], "group": key[1]}, desk.groups[key]["count"])
                        break
        if pairs:
            out.append({"kind": kind, "title": TIE_TITLE[kind], "total": today["relations"]["by_type"].get(kind, 0), "pairs": pairs})
    return {"ties": out}


def works(desk, works_list):
    """많은 사람이 이어진 작품과, 여러 편을 함께한 두 사람."""
    rows = []
    for work in works_list:
        cast = [c for c in work.get("credits") or [] if c["id"] in desk.p and desk.photo(c["id"])]
        cast = list({c["id"]: c for c in cast}.values())
        if len(cast) >= 4 and work.get("year"):
            order = {x: i for i, x in enumerate(desk.famous([c["id"] for c in cast]))}
            cast.sort(key=lambda c: ("감독" not in str(c.get("role")), order[c["id"]]))
            rows.append((work, cast))
    rows.sort(key=lambda r: (-r[0]["year"], -len(r[1]), r[0]["id"]))
    now = [r for r in rows if r[0]["year"] >= desk.now - 1][:6]
    past = sorted((r for r in rows if r not in now), key=lambda r: (-len(r[1]), r[0]["id"]))[:12]
    show = lambda r: {"id": r[0]["id"], "title": r[0]["title"], "year": r[0]["year"], "total": len(r[0].get("credits") or []),
                      "people": [{**desk.card(c["id"]), "role": str(c.get("role") or "").split("·")[0].strip() or desk.role(c["id"]), "facts": []} for c in r[1][:4]]}
    pairs, used = [], set()
    ranked = sorted(((r["count"], pid, r) for pid in desk.scan[:2500] for r in desk.p[pid].get("collaborators") or []
                     if r.get("id") in desk.p and desk.photo(r["id"]) and r.get("count", 0) >= 3), key=lambda x: (-x[0], x[1]))
    for count, pid, r in ranked:
        if pid not in used and r["id"] not in used and len(pairs) < 9:
            used.update((pid, r["id"]))
            pairs.append({"people": [desk.card(pid), desk.card(r["id"])], "count": count, "titles": r["titles"][:3]})
    return {"now": [show(r) for r in now], "past": [show(r) for r in past], "pairs": pairs}


def orgs(desk, index):
    """그곳을 거친 얼굴. 조직 문서의 인원과 이름을 그대로 쓴다."""
    out, used = [], set()
    for org in index["orgs"]:
        if org["type"] == "party" or re.search(r"선거구|U-\d", org["name"]) or len(out) >= 14:
            continue
        ids = [x for x in desk.famous([m["id"] for m in org["members"] if m["id"] in desk.p]) if desk.photo(x) and desk.korean(x) and x not in used][:5]
        if len(ids) < 5 or sum(o["type"] == org["type"] for o in out) >= 3:
            continue
        used.update(ids)
        out.append({"id": org["id"], "name": org["name"], "type": org["type"], "type_kr": org["type_kr"], "count": org["count"],
                    "logo": org.get("logo") or "", "people": [desk.card(x) for x in ids]})
    return {"orgs": out}


def owner(desk, names, row, company):
    """공시의 보유자가 이 프로필인가: 이름이 같고, 프로필의 직함·소속·소개에 그 회사나 그룹 이름이 있을 때만."""
    stem = re.match(r"[A-Z]{2,}|[가-힣]{2}", company)
    if not stem:
        return ""
    found = []
    for pid in names.get(row["name"], ()):
        p = desk.p[pid]
        text = " ".join(map(str, [p.get("primary_org"), p.get("description"), (p.get("wiki") or {}).get("s"),
                                  *(r.get("role") for r in p.get("positions") or [] if isinstance(r, dict))]))
        if stem.group(0) in text and p.get("category") == "business":
            found.append(pid)
    found = [x for x in found if x.startswith("wd-")] or found      # 공시에서 만든 임시 프로필보다 본 프로필
    return found[0] if len(found) == 1 else ""


def capital(desk, data):
    names = collections.defaultdict(list)
    for pid, person in desk.p.items():
        names[person.get("name")].append(pid)
    held = collections.defaultdict(list)
    for company in data["holdings"]["companies"]:
        for row in company["top"]:
            if row.get("value") and (pid := row.get("id") or owner(desk, names, row, company["name"])) and pid in desk.p:
                held[pid].append({"company": company["name"], "rate": row["rate"], "value": row["value"], "basis": row["basis"]})
    total = {pid: sum(r["value"] for r in rows) for pid, rows in held.items()}
    order = sorted(total, key=lambda x: (-total[x], x))
    def show(pid):
        card = desk.card(pid)
        if not re.search(r"기업|사업|경영|회장|이사|대표|국회의원", card["role"]):      # 옛 활동이 앞에 적힌 사람은 비운다
            card["role"] = ""
        return {**card, "value": total[pid], "holdings": sorted(held[pid], key=lambda r: -r["value"])[:4]}

    families, seen = [], set()
    for pid in order:
        if pid in seen:
            continue
        kin = [(x, k) for k in ("father", "mother", "sibling", "child") for x in desk.kin(pid, k) if x in total and x not in seen]
        if kin:
            seen.update([pid, *(x for x, _ in kin)])
            families.append({"people": [show(pid), *({**show(x), "note": f"{desk.name(pid)}의 {H.KIN[k]}"} for x, k in kin[:3])]})
    return {"owners": [show(x) for x in order if desk.photo(x)][:8], "families": families[:4], "matched": len(total)}


def politics(desk, assembly, presidents):
    label = "대한민국 대통령"
    row = desk.groups.get(("office", label))
    line = []
    for member in (row or {}).get("members", []):
        pid = member["id"]
        terms = [t for t in desk.p[pid].get("positions") or [] if isinstance(t, dict) and t.get("role") == label and t.get("start")] if pid in desk.p else []
        if terms and desk.photo(pid):
            first = min(terms, key=lambda t: t["start"])
            line.append((first["start"], {**desk.card(pid), "note": desk.when(label, first["start"], max(terms, key=lambda t: t["start"]).get("end"))}))
    line.sort(key=lambda x: -x[0])
    seated = {m.get("person_id") or m.get("pid") for m in assembly["members"]} - {None, ""}
    seated |= {pid for pid, p in desk.p.items() if (p.get("assembly") or {}).get("current")}
    face = {}
    for m in assembly["members"]:
        if m.get("photo_local"):
            face[m["id"]] = NEWS + m["photo_local"]
    def seat(pid):
        card, seat_id = desk.card(pid), (desk.p[pid].get("assembly") or {}).get("id")
        return {**card, "photo": card["photo"] or face.get(seat_id, ""), "note": (desk.p[pid].get("assembly") or {}).get("party") or ""}
    ties = []
    for kind in ("dept", "cohort", "training", "org", "member"):
        for (k, group), info in desk.groups.items():
            ids = [m["id"] for m in info["members"] if m["id"] in seated] if k == kind and H.HANGUL.search(group) else []
            if len(ids) >= 3 and "목록" not in group and not (kind == "org" and group.endswith("학교")):
                parties = {(desk.p[x].get("assembly") or {}).get("party") for x in ids} - {None}
                ties.append({"kind": kind, "group": group, "title": H.KIND_TITLE[kind], "label": H.tidy(group), "count": len(ids), "parties": len(parties),
                             "people": [seat(x) for x in desk.famous(ids)[:4]]})
    ties = [t for t in ties if t["parties"] > 1]
    ties.sort(key=lambda t: (-t["count"], t["group"]))
    return {"presidents": [c for _, c in line], "ties": ties[:9]}


def explore(desk, clusters):
    out = []
    for kind in ("team", "office", "org", "cohort", "dept", "member", "award"):
        rows = sorted((r for (k, _), r in desk.groups.items() if k == kind and H.HANGUL.search(r["group"]) and "목록" not in r["group"]
                       and r["group"] not in ("대한민국", "값찾기", "의장")), key=lambda r: -r["count"])
        show, heads = [], set()
        for r in rows[:400]:
            ids = [x for x in desk.famous([m["id"] for m in r["members"] if m["id"] in desk.p]) if desk.photo(x) and desk.korean(x)][:5]
            head = r["group"].split()[0] if kind == "cohort" else re.sub(r" U-\d+| 올림픽", "", r["group"])      # 같은 학교의 여러 해, 연령별 대표팀은 하나만
            if len(ids) >= 3 and len(show) < 6 and head not in heads:
                heads.add(head)
                show.append({"kind": kind, "group": r["group"], "label": H.tidy(r["group"]), "count": r["count"],
                             "people": [{"id": x, "name": desk.name(x), "photo": desk.photo(x)} for x in ids]})
        if show:
            out.append({"kind": kind, "title": H.KIND_TITLE[kind], "groups": show})
    return {"kinds": out}


def build(profiles, group_index, works_list, rank, wall, today, facets, read):
    desk = H.Desk(profiles, group_index, works_list, rank, wall)
    return {"schema": 1, "window_end": (wall or {}).get("window_end", ""), "people": people(desk, facets), "relations": relations(desk, today),
            "works": works(desk, works_list), "orgs": orgs(desk, read("orgs/faces")), "capital": capital(desk, read("capital")),
            "politics": politics(desk, read("politics/assembly"), read("politics/presidents")), "explore": explore(desk, None)}
