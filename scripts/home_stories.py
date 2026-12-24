#!/usr/bin/env python3
"""메인 화면 「접점 이야기」 자료(data/home.json).

사람을 나열하지 않고 관계를 싣는다. 최근 28일 보도에 오른 인물(hero_wall)에서 출발해 원장에 실제로 있는
접점(작품·팀·직위·기관·가족·경력)만 고르며, 문장에 쓰는 숫자는 모두 여기서 센 값이다(RULE #75).
조건에 맞는 접점이 없는 날에는 그 이야기를 비운다. 꾸며 채우지 않는다.
이야기 종류마다 후보를 여럿 싣고(POOL), 화면이 날짜와 접속마다 다른 것을 고른다.
"""
import collections
import itertools
import json
import re
import urllib.parse
import urllib.request
from datetime import date

# 사람의 불행·수사를 다룬 제목은 관계 이야기의 근거로 쓰지 않는다.
GRIM = re.compile(r"별세|사망|숨진|숨져|추모|빈소|성폭|성추|제자|징역|구속|혐의|이혼|외도|불륜|루머|마약|고발|고소|특검|탄핵|내란|기소|구형|재판|"
                  r"소환|의혹|논란|손절|빚|비자금|위반|체포|압수|극단|폭행|사기|피의|항소|유죄|실형|살해|음주|스타병|야윈|참담|박탈감|사퇴|월권|작심|코미디|분노|추도|비판|저격")
POOL = {"film": 8, "news": 10, "seat": 8, "overlap": 10, "pair": 10, "tree": 8}   # 종류마다 싣는 후보 수
WEBS = 14
LARGE_MIN = 700      # 큰 자리에 쓸 원본 사진의 최소 너비(px)
KIN = {"father": "아버지", "mother": "어머니", "child": "자녀", "sibling": "형제자매", "spouse": "배우자"}
KIND_TITLE = {"team": "같은 팀", "office": "같은 자리", "award": "같은 상", "dept": "같은 학과", "cohort": "입학 동기",
              "training": "같은 연수원", "org": "같은 기관", "member": "같은 단체"}
HANGUL = re.compile(r"[가-힣]")


def tidy(label):
    """'대한민국의 외교부 장관' → '외교부 장관'. 묶음 주소에는 원래 이름을 쓴다."""
    if label in ("대한민국 대통령", "대한민국 국회의원", "대한민국의 대법관"):
        return re.sub(r"^대한민국의? ", "", label)
    label = re.sub(r" 대한민국 국회의원$", " 국회의원", label)
    return re.sub(r"^대한민국의?\s+(?=\S+ ?\S*(?:장관|총리|대법관|총장|대법원장|청장|처장|위원장))", "", label)


def base_photo(url):
    url = str(url or "")
    return re.sub(r"\?width=\d+$", "", url) if url.startswith("https://commons.wikimedia.org/wiki/Special:FilePath/") else ""


def commons_sizes(urls, timeout=12):
    """위키미디어 공용 API에서 원본 크기를 읽는다. 실패하면 빈 값 — 크기를 모르는 사진은 큰 자리에 쓰지 않는다."""
    names = {}
    for url in urls:
        name = urllib.parse.unquote(url.rsplit("/", 1)[-1]).replace("_", " ")
        names[name[:1].upper() + name[1:]] = url
    out, titles = {}, list(names)
    for i in range(0, len(titles), 50):
        body = urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo", "iiprop": "size",
                                       "redirects": 1, "titles": "|".join("File:" + t for t in titles[i:i + 50])}).encode()
        request = urllib.request.Request("https://commons.wikimedia.org/w/api.php", data=body, headers={"User-Agent": "people-site-build/1"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                query = json.load(response).get("query", {})
        except (OSError, ValueError):
            continue
        moved = {row["to"]: row["from"] for row in query.get("redirects", [])}
        for page in query.get("pages", []):
            info = (page.get("imageinfo") or [{}])[0]
            title = moved.get(page["title"], page["title"]).split(":", 1)[-1]
            if info.get("width") and title in names:
                out[names[title]] = [info["width"], info["height"]]
    return out


class Desk:
    def __init__(self, profiles, group_index, works, rank, wall):
        self.p, self.rank = profiles, rank
        self.works = {w["id"]: w for w in works}
        self.groups = {(kind, row["group"]): row for kind, rows in group_index.items() for row in rows}
        self.of = collections.defaultdict(list)
        for key, row in self.groups.items():
            if "목록" in key[1] or key[1] == "무궁화대훈장":      # 사람이 맡은 자리가 아닌 위키 문서 이름, 대통령마다 받는 훈장
                continue
            for member in row["members"]:
                self.of[member["id"]].append(key)
        self.hot = {row["id"]: row for row in (wall or {}).get("people", []) if row["id"] in profiles and self.photo(row["id"])}
        self.order = {pid: i for i, pid in enumerate(sorted(self.hot, key=lambda x: -self.hot[x]["articles_28d"]))}
        # 보도에 오른 인물이 먼저, 그 뒤로 많이 알려진 국내 인물
        wide = [x for x in sorted(rank, key=rank.get)[:6000] if x in profiles and x not in self.order and self.photo(x) and self.korean(x)]
        self.scan = [*self.order, *wide]
        self.used, self.seats, self.seen = set(), set(), set()
        self.now = int(str((wall or {}).get("measured_at") or "0000")[:4]) or date.today().year

    # ── 한 사람 ──
    def photo(self, pid):
        return base_photo(self.p[pid].get("photo_url"))

    def name(self, pid):
        return re.sub(r"\s*\([^)]*\)$", "", self.p[pid]["name"])

    def korean(self, pid):
        text = (self.p[pid].get("description") or "") + " " + " ".join(self.p[pid].get("nationalities") or [])
        return bool(HANGUL.search(self.name(pid)) and re.search(r"한국|대한민국", text) and not re.search(r"북한|조선민주주의", text))

    def year(self, pid):
        found = re.match(r"\d{4}", str(self.p[pid].get("birth_date") or ""))
        return found.group(0) if found else ""

    def role(self, pid):
        person = self.p[pid]
        jobs = [x.strip() for x in [*re.split(r"[,·]", person.get("primary_role") or ""), *(person.get("occupations") or [])] if HANGUL.search(x)]
        jobs = [{"영화 배우": "배우", "텔레비전 배우": "배우", "영화 감독": "영화감독"}.get(x, x) for x in (re.sub(r"^대한민국의 ", "", x) for x in jobs)]
        first = next(iter(jobs), "")
        if (person.get("assembly") or {}).get("current"):
            return "국회의원"
        if first in ("디스크 자키", "모델", "성우", "무용가", "사진가"):   # 곁들인 활동이 앞에 적힌 사람은 본업을 쓴다
            first = next((x for x in jobs if x in ("배우", "가수", "방송인", "코미디언")), first)
        serving = any(isinstance(r, dict) and not r.get("end") and r.get("start") and re.search(r"국회의원$|장관$|총리$|대통령$", r.get("role") or "")
                      for r in person.get("positions") or [])
        if serving or person.get("category") in ("politics", "legal", "public"):
            rows = [r for r in person.get("positions") or [] if isinstance(r, dict) and HANGUL.match(r.get("role") or "") and r.get("start")]
            # '도지사'처럼 어디인지 빠진 직위는 싣지 않는다
            rows = [r for r in rows if len(r["role"]) <= 24 and (" " in r["role"] or len(r["role"]) > 5) and "선거구" not in r["role"]]
            if rows:
                last = max(rows, key=lambda r: (not r.get("end"), r["start"]))
                # 임기 4년의 단체장은 끝난 해가 원장에 없어도 4년이 지났으면 전직이다
                gone = self.now - int(last["start"])
                past = last.get("end") or gone >= 4 and re.search(r"시장$|지사$|군수$|구청장$", last["role"]) or gone >= 3 and re.search(r"장관|총리|총장|위원장$", last["role"])
                return ("전 " if past else "") + tidy(last["role"])
        return first

    def card(self, pid, note=""):
        person = self.p[pid]
        birth, death = self.year(pid), re.match(r"\d{4}", str(person.get("death_date") or ""))
        facts = [f"{birth}–{death.group(0)}" if birth and death else f"{birth}년생" if birth else ""]
        return {"id": pid, "name": self.name(pid), "role": self.role(pid), "facts": [x for x in facts if x], "note": note,
                "photo": self.photo(pid)}

    def famous(self, ids):
        return sorted(set(ids), key=lambda x: (x not in self.order, self.order.get(x, 0), self.rank.get(x, 10**9), x))

    def free(self, ids):
        return not self.used & set(ids)

    def pool(self, make, limit):
        """같은 종류의 이야기 후보. 후보끼리는 사람이 겹치지 않는다."""
        self.used, out = set(), []
        while len(out) < limit and (story := make()):
            out.append(story)
        return out

    def when(self, role, start, end):
        """끝난 해가 원장에 없는 옛 장관은 지금도 재임 중인 것처럼 보이지 않게 시작한 해만 적는다."""
        if end:
            return str(start) if int(end) == int(start) else f"{start}–{end}"
        return str(start) if re.search(r"장관|총리|총장", role) and self.now - int(start) >= 3 else f"{start}–"

    def terms(self, pid):
        """거쳐 온 자리와 재임 기간. 바로 이어진 임기만 하나로 합치고, 떨어진 임기는 따로 적는다."""
        spans = {}
        for r in self.p[pid].get("positions") or []:
            role = r.get("role") or "" if isinstance(r, dict) else ""
            if HANGUL.match(role) and r.get("start") and (" " in role or len(role) > 5) and "선거구" not in role and "목록" not in role:
                spans.setdefault(tidy(role), []).append([int(r["start"]), int(r["end"]) if r.get("end") else None])
        rows = []
        for role, parts in spans.items():
            joined = []
            for start, end in sorted(parts, key=lambda x: x[0]):
                if end is not None and end < start:
                    end = start
                if joined and joined[-1][1] is not None and start - joined[-1][1] <= 1:
                    joined[-1][1] = end if end is None else max(end, joined[-1][1])
                elif not joined or joined[-1][0] != start:
                    joined.append([start, end])
            text = [self.when(role, a, b) for a, b in reversed(joined)]
            rows.append((joined[-1][0], role, ", ".join(text[:3])))
        return [(role, when) for _, role, when in sorted(rows, key=lambda x: -x[0])]

    def resume(self, pid):
        """사람마다 한 줄: 거쳐 온 자리, 아니면 대표 작품, 아니면 소속과 학교."""
        person, spans = self.p[pid], self.terms(pid)
        if spans and person.get("category") != "culture":
            return " · ".join(f"{role} {when}" for role, when in spans[:3])
        titles = list(dict.fromkeys(w["title"] for w in person.get("notable_works") or [] if w.get("title") and HANGUL.search(w["title"])))
        if titles:
            return "작품 " + ", ".join(titles[:3])
        schools = [x for x in person.get("educations") or [] if isinstance(x, str) and re.search("[가-힣](?:학교|대학)", x) and "검정고시" not in x]
        rows = [x for x in (person.get("primary_org"), schools[-1] if schools else "") if x and HANGUL.search(x)]
        return " · ".join(dict.fromkeys(rows))

    def common(self, ids, skip=(), limit=4):
        """둘 이상이 함께 속한 묶음과 학교. 사람 수는 원장 값."""
        rows = []
        held = collections.defaultdict(list)
        for pid in ids:
            for key in self.of[pid]:
                if key[0] in KIND_TITLE and key not in skip and HANGUL.search(key[1]):
                    held[key].append(pid)
        for (kind, label), who in held.items():
            if len(who) > 1:
                rows.append({"title": KIND_TITLE[kind], "label": tidy(label), "kind": kind, "group": label, "count": self.groups[(kind, label)]["count"],
                             "who": [self.name(x) for x in who]})
        rows.sort(key=lambda r: (-len(r["who"]), r["count"]))
        seen = {re.sub(r"\s", "", r["label"]) for r in rows}
        schools = collections.defaultdict(list)
        for pid in ids:
            for school in {re.match(r"\S*(?:학교|대학원|대학)|", str(x)).group(0) for x in self.p[pid].get("educations") or []} - {""}:
                schools[school].append(pid)
        rows += [{"title": "같은 학교", "label": school, "who": [self.name(x) for x in who]} for school, who in schools.items()
                 if len(who) > 1 and not any(school in x for x in seen)]
        return rows[:limit]

    def others(self, pid, shown):
        """카드에 싣지 못한 가족. 사진이 있는 공개 프로필만. 배우자는 지금도 그런지 원장이 말해 주지 않아 싣지 않는다."""
        rows = [(x, KIN[kind]) for kind in ("father", "mother", "sibling", "child") for x in self.kin(pid, kind)
                if x not in shown and self.photo(x) and (kind != "child" or "1900" < self.year(x) <= "2004")]
        return [{"id": x, "name": self.name(x), "kin": kin} for x, kin in rows[:6]]

    def lives(self, ids):
        return [{"id": x, "name": self.name(x), "text": text} for x in ids if (text := self.resume(x))]

    def take(self, story, ids):
        self.used.update(ids)
        return story

    def headline(self, pid):
        """본인 이름이 제목에 있고 불행·수사 기사가 아닌 것만."""
        why = (self.hot.get(pid) or {}).get("why") or ""
        return why if self.name(pid) in why and not GRIM.search(why) else ""

    def quote(self, pid):
        row, text = self.hot.get(pid) or {}, self.headline(pid)
        return {"text": text, "url": row.get("why_url") or ""} if text else None

    # ── 함께한 작품 ──
    def film(self):
        cast = {wid: [c["id"] for c in w.get("credits") or [] if c["id"] in self.p] for wid, w in self.works.items()}
        mine = collections.defaultdict(set)
        for wid, ids in cast.items():
            for pid in ids:
                mine[pid].add(wid)
        best = None
        for a in self.scan[:600]:
            if a in self.used or not mine[a] or not self.korean(a):
                continue
            count = collections.Counter(x for wid in mine[a] for x in set(cast[wid]) if x != a and x not in self.used and self.photo(x))
            near = sorted((x for x, n in count.items() if n >= 2), key=lambda x: (x not in self.hot, -count[x], x))[:14]
            for b, c in itertools.combinations(near, 2):
                trio = mine[a] & mine[b] & mine[c]
                pairs = {w for w in mine[a] | mine[b] | mine[c] if sum(w in mine[x] for x in (a, b, c)) >= 2}
                if len(trio) < 2 or len(pairs) < 4:
                    continue
                hot = (b in self.hot) + (c in self.hot)
                named = sum(self.name(x) in self.headline(a) for x in (b, c))
                score = (named + hot, bool(self.headline(a)), min(len(trio), 4), len(pairs), -self.order.get(a, 999))
                if best is None or score > best[0]:
                    best = (score, (a, b, c), trio, pairs)
        if not best:
            return None
        _, ids, trio, pairs = best
        # 작품이 가장 적은 사람(대개 감독)이 표의 첫 칸
        ids = sorted(ids, key=lambda x: (not re.search("감독", self.role(x)), self.order.get(x, 999)))
        rows = sorted(pairs, key=lambda w: (w not in trio, -(self.works[w].get("year") or 0), w))[:6]
        rows.sort(key=lambda w: (self.works[w].get("year") or 9999, w))
        titles = [self.works[w]["title"] for w in sorted(trio, key=lambda w: (self.works[w].get("year") or 9999, w))]
        lead = next((x for x in ids if self.headline(x)), ids[0])
        return self.take({"kind": "film", "type": "함께한 작품", "title": [" · ".join(map(self.name, ids)) + ",", f"{len(trio)}편을 함께한 세 사람"],
                          "text": f"셋이 모두 참여한 작품은 {', '.join(titles[:3])}" + (f" 등 {len(titles)}편입니다." if len(titles) > 3 else "입니다."),
                          "quote": self.quote(lead), "people": [self.card(x) for x in ids],
                          "rows": [{"id": w, "title": self.works[w]["title"], "year": self.works[w].get("year") or None,
                                    "with": [x in cast[w] for x in ids]} for w in rows],
                          "total": len(pairs), "source": "영화진흥위원회 KOBIS"}, ids)

    # ── 한 제목에 함께 이름이 오른 사람들 ──
    def news(self):
        clusters = {}
        for pid in self.order:
            text = self.headline(pid)
            named = [x for x in self.order if len(self.name(x)) >= 3 and self.name(x) in text] if text else []
            if len(named) >= 2:
                clusters.setdefault(frozenset(named), (pid, named, text))
        ready = []
        for ids, (pid, named, text) in clusters.items():
            if not self.free(ids):
                continue
            named = sorted(named, key=lambda x: text.index(self.name(x)))[:3]
            common = [k for k in self.of[named[0]] if k[0] in KIND_TITLE and all(k in self.of[x] for x in named[1:]) and HANGUL.search(k[1])
                      and (k[0] == "team" or self.groups[k]["count"] <= 120)]
            common.sort(key=lambda k: (k[0] != "team", "국가대표팀" not in k[1], "U-" in k[1], self.groups[k]["count"]))
            names = " · ".join(map(self.name, named))
            story = {"kind": "news", "people": [self.card(x) for x in named], "quote": self.quote(pid),
                     "counts": [{"id": x, "name": self.name(x), "count": self.hot[x]["articles_28d"]} for x in named],
                     "heads": [{"name": self.name(x), **q} for x in named if (q := self.quote(x)) and q["text"] != text],
                     "lives": self.lives(named)}
            if common:
                kind, label = common[0]
                line = "대표팀에서 만난 사이" if kind == "team" and "국가대표팀" in label else f"{KIND_TITLE[kind]}에서 만난 사이" if kind == "team" else tidy(label)
                story.update(type=f"{KIND_TITLE[kind]}, 같은 뉴스", title=[names + ",", line],
                             common=self.common(named, {common[0]}, 3),
                             link={"kind": kind, "group": label, "label": f"{label} {self.groups[common[0]]['count']:,}명"})
            else:
                # 접점이 없는 이름끼리는 동명이인일 수 있다. 분야가 모두 같을 때만 잇는다.
                if len({self.p[x].get("category") for x in named}) > 1:
                    continue
                story.update(type="같은 기사", title=[names + ",", "한 기사에 함께 오르다"], common=self.common(named, (), 3))
            ready.append((story, named))
        ready.sort(key=lambda row: ("link" not in row[0], -len(row[1])))
        out = []
        for story, named in ready:
            if self.free(named) and len(out) < POOL["news"]:
                out.append(self.take(story, named))
        return out

    # ── 같은 자리 ──
    def seat(self):
        best = None
        for (kind, label), row in self.groups.items():
            if kind != "office" or not 8 <= row["count"] <= 90 or not re.search(r"장관|총리|대법관|총재|대사$|시장$|지사$", label) or "대한민국" not in label:
                continue
            held = {}
            for member in row["members"]:
                pid = member["id"]
                if pid not in self.p or pid in self.used or not self.photo(pid):
                    continue
                terms = [r for r in self.p[pid].get("positions") or [] if isinstance(r, dict) and r.get("role") == label and r.get("start") and r.get("end") != r["start"]]
                if terms:
                    held[pid] = terms[0]
            hot = [x for x in held if x in self.hot]
            if len(held) >= 3 and (kind, label) not in self.seats:
                score = (min(len(hot), 3), len(held))
                if best is None or score > best[0]:
                    best = (score, label, row["count"], held)
        if not best:
            return None
        _, label, count, held = best
        self.seats.add(("office", label))
        ids = sorted(self.famous(held)[:4], key=lambda x: held[x]["start"])
        note = lambda r: self.when(label, r["start"], r.get("end"))
        return self.take({"kind": "seat", "type": "같은 자리", "title": [tidy(label) + ",", "누가 거쳐 갔나"],
                          "people": [self.card(x, note(held[x])) for x in ids], "more": count - len(ids),
                          "link": {"kind": "office", "group": label, "label": f"{count}명 모두 보기"}}, ids)

    # ── 가족 ──
    def kin(self, pid, kind):
        rows = [r.get("id") for r in self.p[pid].get("relatives") or [] if isinstance(r, dict) and r.get("kind") == kind]
        return [x for x in dict.fromkeys(rows) if x in self.p and x != pid]

    def tree(self):
        best = None
        for pid in self.scan:
            parents = (self.kin(pid, "father")[:1] + self.kin(pid, "mother")[:1])
            kids = [x for x in dict.fromkeys([pid, *self.kin(pid, "sibling")]) if (self.photo(x) or self.p[x].get("description")) and self.year(x) <= "2004"]
            if len(parents) < 2 or len(kids) < 2 or not self.free([*parents, *kids]):
                continue
            kids.sort(key=lambda x: (x != pid, not self.photo(x), bool(self.p[x].get("death_date")), self.rank.get(x, 10**9)))
            kids = kids[:3]
            photos = sum(bool(self.photo(x)) for x in parents + kids)
            if photos >= 3 and (best is None or (photos, len(kids)) > best[0]):
                best = ((photos, len(kids)), pid, parents, kids)
        if not best:
            return None
        _, pid, parents, kids = best
        kids = kids[1:2] + [pid] + kids[2:]
        names = "·".join(map(self.name, parents))
        return self.take({"kind": "tree", "type": "가족", "title": [f"{names}의", "자녀들"], "parents": [self.card(x) for x in parents],
                          "people": [self.card(x) for x in kids], "focus": pid, "quote": self.quote(pid),
                          "lives": self.lives(parents + kids), "common": self.common(parents + kids), "others": self.others(pid, parents + kids)}, parents + kids)

    def kinpair(self):
        for pid in self.scan:
            if pid in self.used or GRIM.search((self.hot.get(pid) or {}).get("why") or ""):
                continue
            for kind in ("father", "mother", "child", "sibling"):
                for other in self.kin(pid, kind):
                    if other in self.used or not self.photo(other) or (kind == "child" and not "1900" < self.year(other) <= "2004"):
                        continue
                    a, b = self.role(pid), self.role(other)
                    same = a.split()[-1:] == b.split()[-1:] and a
                    last = f"대를 이은 {a.split()[-1]}" if same and kind != "sibling" else {"sibling": "한집에서 자란 두 사람", "father": "아버지와 자녀", "mother": "어머니와 자녀"}.get(kind, "부모와 자녀")
                    return self.take({"kind": "pair", "type": "가족", "title": [f"{self.name(pid)}·{self.name(other)},", last],
                                      "people": [self.card(pid), self.card(other, f"{self.name(pid)}의 {KIN[kind]}")], "quote": self.quote(pid),
                                      "lives": self.lives([pid, other]), "common": self.common([pid, other]), "others": self.others(pid, [pid, other])}, [pid, other])
        return None

    # ── 두 번 겹친 이력 ──
    def weight(self, key):
        return key[0] == "office", self.groups[key]["count"]

    def overlap(self):
        best = None
        for pid in self.scan[:900]:
            if pid in self.used or not self.korean(pid):
                continue
            keys = [k for k in self.of[pid] if k[0] in ("office", "org", "member", "award", "dept", "cohort", "training")
                    and self.groups[k]["count"] <= 100 and HANGUL.search(k[1])]
            shared = collections.defaultdict(list)
            for key in keys:
                for member in self.groups[key]["members"]:
                    other = member["id"]
                    if other != pid and other in self.p and other not in self.used and self.photo(other) and self.korean(other):
                        shared[other].append(key)
            for other, rows in shared.items():
                kinds = {k for k, _ in rows}
                if len(kinds) < 2:
                    continue
                if max(rows, key=self.weight) in self.seen:      # 같은 묶음을 되풀이하지 않는다
                    continue
                score = (len(kinds), other in self.hot, -self.rank.get(other, 10**9))
                if best is None or score > best[0]:
                    best = (score, pid, other, rows)
        if not best:
            return None
        _, pid, other, rows = best
        self.seen.add(max(rows, key=self.weight))
        rows = list({k[0]: k for k in sorted(rows, key=lambda k: -self.groups[k]["count"])}.values())[:4]
        rows.sort(key=lambda k: ("office", "org", "training", "dept", "cohort", "member", "award").index(k[0]))
        return self.take({"kind": "overlap", "type": f"{ {2: '두', 3: '세', 4: '네'}[len(rows)] } 번 겹친 이력",
                          "title": [tidy(rows[0][1]) + ",", "그리고 " + tidy(rows[1][1])], "people": [self.card(other), self.card(pid)],
                          "groups": [self.shared_row(key, [other, pid]) for key in rows], "lives": self.lives([other, pid]), "quote": self.quote(pid)}, [pid, other])

    def shared_row(self, key, pair):
        """겹친 묶음 한 줄: 두 사람이 있던 때와, 그 묶음의 다른 얼굴."""
        kind, group = key
        terms = [{"name": self.name(pid), "term": when} for pid in pair for role, when in self.terms(pid) if role == tidy(group)]
        ids = [m["id"] for m in self.groups[key]["members"] if m["id"] in self.p and m["id"] not in pair]
        faces = [x for x in self.famous(ids) if self.photo(x) and self.korean(x)][:4]
        return {"kind": kind, "group": group, "title": KIND_TITLE[kind], "label": tidy(group), "count": self.groups[key]["count"], "terms": terms,
                "faces": [{"id": x, "name": self.name(x), "photo": self.photo(x)} for x in faces]}

    # ── 경력 이동 ──
    def career(self, report):
        totals = report["totals"]
        rows = []
        for path, count in list(totals["by_path"].items())[:4]:
            ids = [r["id"] for r in report["people"] if path in r["paths"] and r["id"] in self.p and self.photo(r["id"])]
            rows.append({"path": path, "count": count, "people": [{"id": x, "name": self.name(x), "photo": self.photo(x)} for x in self.famous(ids)[:4]]})
        return {"kind": "career", "type": "경력 이동", "title": ["판·검사 출신은", "어디로 갔나"], "rows": rows, "total": totals["people"]} if rows else None

    # ── 한 사람에서 이어지는 접점 ──
    def web(self, pid):
        seen, blocks = {pid}, []

        def add(title, rows, link=None):
            rows = [(x, note) for x, note in rows if x not in seen][:4]
            if rows and len(blocks) < 6:
                seen.update(x for x, _ in rows)
                blocks.append({"title": title, "people": [self.card(x, note) for x, note in rows], **({"link": link} if link else {})})
        kin = [(x, KIN[k]) for k in ("father", "mother", "sibling", "child") for x in self.kin(pid, k)
               if k != "child" or "1900" < self.year(x) <= "2004"]
        kin.sort(key=lambda row: not self.photo(row[0]))
        if any(self.photo(x) for x, _ in kin):
            add("가족", kin)
        mates = [r for r in self.p[pid].get("collaborators") or [] if r.get("id") in self.p and self.photo(r["id"])]
        order = {x: i for i, x in enumerate(self.famous([r["id"] for r in mates]))}
        mates.sort(key=lambda r: (not re.search("배우|감독", self.role(r["id"])), order[r["id"]] - 3 * r.get("count", 1)))
        add("함께한 작품", [(r["id"], " · ".join(r.get("titles", [])[:2])) for r in mates])
        rows = [k for k in self.of[pid] if k[0] in KIND_TITLE and HANGUL.search(k[1]) and 2 <= self.groups[k]["count"] <= 600
                and k[1] != "대한민국 국회의원"]
        rows.sort(key=lambda k: (list(KIND_TITLE).index(k[0]), "U-" in k[1], "국가대표팀" not in k[1], -self.groups[k]["count"]))
        kinds = collections.Counter()
        for kind, label in rows:
            if kinds[kind] >= {"team": 3, "office": 2}.get(kind, 1) or len(blocks) >= 6:
                continue
            peers = [x for x in self.famous([m["id"] for m in self.groups[(kind, label)]["members"] if m["id"] in self.p]) if self.photo(x) and x not in seen]
            peers.sort(key=lambda x: not self.korean(x))
            if peers:
                kinds[kind] += 1
                add(f"{KIND_TITLE[kind]} · {tidy(label)}", [(x, "") for x in peers], {"kind": kind, "group": label})
        works = [w for w in self.p[pid].get("works") or [] if w.get("title")]
        lines = [{"title": w["title"], "note": (w.get("role") or "").replace("시나리오(각본)", "각본"), "id": w["id"]}
                 for w in sorted(works, key=lambda w: (-len(str(w.get("role") or "").split("·")), -(w.get("year") or 0)))[:4]]
        title = f"작품 {len(works)}편"
        if not lines:
            lines = [{"title": role, "note": when} for role, when in self.terms(pid)[:4]]
            title = "거쳐 온 자리"
        if len(lines) >= 2:
            blocks = blocks[:5] + [{"title": title, "lines": lines}]
        size = sum(len(b.get("people", [])) for b in blocks)
        ties = [{"kind": k, "group": g, "label": tidy(g), "count": self.groups[(k, g)]["count"]} for k, g in rows
                if not any(b.get("link") == {"kind": k, "group": g} for b in blocks)][:8]
        return {"person": self.card(pid), "blocks": blocks, "size": size, "quote": self.quote(pid), "resume": self.resume(pid), "ties": ties} if len(blocks) >= 3 and size >= 4 else None

    def current(self, pid):
        """최근 보도 제목에 본인 이름이 있고, 살아 있으며, 불행·수사 기사가 아닌 국내 인물."""
        why = self.hot[pid].get("why") or ""
        return self.korean(pid) and self.name(pid) in why and not GRIM.search(why) and not self.p[pid].get("death_date")

    def webs(self, sizes, limit=WEBS):
        out, fields = [], collections.Counter()
        found = [w for pid in self.order if self.current(pid) and (w := self.web(pid))]
        found.sort(key=lambda w: -(w["size"] + 2 * (w["blocks"][0]["title"] == "가족") + 2 * any(b["title"] == "함께한 작품" for b in w["blocks"])))
        for row in found:
            pid = row["person"]["id"]
            field = self.p[pid].get("category")
            if fields[field] >= 5 or (sizes and (sizes.get(self.photo(pid)) or [0])[0] < LARGE_MIN):
                continue
            fields[field] += 1
            out.append(row)
            if len(out) >= limit:
                break
        return out


def cards_in(node):
    if isinstance(node, dict):
        if "photo" in node and "id" in node:
            yield node
        for value in node.values():
            yield from cards_in(value)
    elif isinstance(node, list):
        for value in node:
            yield from cards_in(value)


def build(profiles, group_index, works, rank, wall, careers, today, facets, sizes=None):
    """sizes: 사진 주소 목록 → {주소: [너비, 높이]} 함수. 없으면 크기를 모르는 것으로 두고 큰 자리는 화면이 정한다."""
    desk = Desk(profiles, group_index, works, rank, wall)
    measured = sizes([desk.photo(x) for x in desk.order]) if sizes else {}
    stories = [*desk.pool(desk.film, POOL["film"]), *desk.pool(desk.tree, POOL["tree"])]
    desk.used = set()
    stories += [*desk.news(), *desk.pool(desk.seat, POOL["seat"]), *desk.pool(desk.overlap, POOL["overlap"]), *desk.pool(desk.kinpair, POOL["pair"]),
                desk.career(careers)]
    out = {"schema": 2, "measured_at": (wall or {}).get("measured_at", ""), "window_end": (wall or {}).get("window_end", ""),
           "source": (wall or {}).get("source", ""), "stories": [s for s in stories if s], "webs": desk.webs(measured),
           "kinds": {k: today["relations"]["by_type"].get(k, 0) for k in ("school", "career", "family", "assembly", "work", "team")},
           "find": {"total": len(profiles), "schools": [{"name": r["name"], "count": r["count"]} for r in today["stems"]["schools"][:6]],
                    "fields": sorted(({"name": r["kr"], "count": r["count"]} for r in facets["categories"]), key=lambda r: -r["count"])}}
    cards = list(cards_in(out))
    if sizes:
        measured.update(sizes([u for u in {c["photo"] for c in cards} - {""} if u not in measured]))
    for card in cards:
        if size := measured.get(card["photo"]):
            card["w"], card["h"] = size
    for film in (s for s in out["stories"] if s["kind"] == "film"):
        film["lead"] = max(film["people"], key=lambda c: (c.get("w", 0) >= LARGE_MIN, c["id"] in desk.hot, -desk.order.get(c["id"], 999)))["id"]
    return out
