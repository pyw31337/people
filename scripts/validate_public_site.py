"""Validate profile referential integrity and the public output boundary."""
import gzip
import json
import re
import sys
from pathlib import Path
from collections import Counter
from xml.etree import ElementTree

# (이름, 출생연도)가 같아도 서로 다른 인물 — 다시 합쳐지면 배포를 멈춘다.
KNOWN_NAMESAKES = [("wd-Q28699707", "wd-Q20444960"),  # 김민재: 축구 선수 / 배우
                    ("wd-Q19162064", "wd-Q112021557")]  # 조희철: 정치인(1928–2014) / 래퍼
from build_public_site import CANONICAL_QID, EXACT_BUCKETS, PARTY_ORGS, PROFILE_SHARDS, SITE_URL, bucket, exact_bucket, external, is_private, profile_shard, search_text

import data_validation as dv; import home_stories
from build_trending_people import names_person  # noqa: E402
import identity_events as identity
from person_history import valid_date
from wiki_values import RESERVED, is_reserved

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

QID_NAME = re.compile(r"^(?:wd:)?Q\d+$")


def verify(root):
    def read(path):
        return json.loads((root / path).read_text(encoding="utf-8"))

    def check(condition, message):
        if not condition:
            raise ValueError(message)

    profiles = {}
    for path in (root / "data/profiles").glob("*.json"):
        for key, profile in read(path.relative_to(root))["profiles"].items():
            check(key not in profiles and profile_shard(key) == path.stem and key == profile["id"], f"Misplaced or duplicate ID: {key}")
            check("photo_url" not in profile or not any(host in profile["photo_url"] for host in ("placehold.co", "unsplash.com")), f"Unverified photo: {key}")
            check(not ({"assets", "tax", "tax_delinquency", "crime", "criminal_record"} & profile.keys()), f"Sensitive unverified fields: {key}")
            check(not is_private(key, profile), f"Private-tier profile published: {key}")
            check(bool(profile.get("name")) and not dv.is_blocked_name(profile["name"]), f"Code/header name published: {key} {profile.get(chr(39)+chr(39))}"); check(all(not profile.get(f) or dv.valid_date(profile[f]) for f in ("birth_date", "death_date")), f"Future/invalid date published: {key}")
            # 정당은 가수의 소속사가 될 수 없다 — 동명이인 정치인의 사실이
            # 문화 프로필에 섞인 흔적(래퍼 조희철 wd-Q112021557에 붙었던
            # 정치인 조희철의 1928년생·평화민주당)이면 빌드가 막았어야 한다.
            check(not (profile.get("category") == "culture" and (profile.get("primary_org") or "") in PARTY_ORGS),
                  f"Party name on a culture profile: {key}")
            if key == "wd-Q112021557":
                check(profile.get("birth_date") is None and profile.get("primary_org") is None,
                      "Rapper Cho Hee-cheol still carries the politician's facts")
            for place in profile.get("birth_places", []):
                check(not re.search(r"(병원|Hospital|대학교|고등학교|출생)", place), f"Invalid birth place: {key} {place}")
                check(not re.fullmatch(r"\d{4}(?:[-./]\d{1,2}(?:[-./]\d{1,2})?)?", place), f"Birth date left in a place field: {key} {place}")
            # A source that never had an event title wrote "1967-09-13: None": it must
            # never reach a public field.
            for field in ("description", "primary_role", "primary_org"):
                check("None" not in (profile.get(field) or ""), f"'None' string published: {key} {field}")
            if profile.get("birth_date"):
                check(re.fullmatch(r"\d{4}", profile["birth_date"]), f"Birth year is the public limit: {key}")
            for field in ("field_evidence", "activities"):
                for entry in profile.get(field, []):
                    check(external(entry.get("url")) and entry.get("publisher"), f"Invalid evidence: {key}")
            check(profile.get("info_level") in {"full", "basic", "thin"}, f"Missing info level: {key}")
            for row in profile.get("positions", []):
                check(bool(row.get("role")) and all(isinstance(row.get(k, 0), int) for k in ("start", "end")),
                      f"Invalid position: {key}")
            for row in profile.get("party", []) + profile.get("affiliations", []) + profile.get("teams", []):
                check(bool(row.get("name") or row.get("org")), f"Invalid dated affiliation: {key}")
            if "assembly" in profile:
                row = profile["assembly"]
                check(isinstance(row.get("id"), str) and all(isinstance(a, int) for a in row.get("ages", [])),
                      f"Invalid assembly record: {key}")
                if "homepage" in row:
                    check(external(row["homepage"]) == row["homepage"], f"Invalid assembly homepage: {key}")
            if "newsboard" in profile:
                check(key.startswith("wd-Q") and isinstance(profile["newsboard"].get("n"), int), f"Invalid NewsBoard summary: {key}")
            if "website" in profile:
                check(external(profile["website"]) == profile["website"], f"Invalid website: {key}")
            profiles[key] = profile

    # 이름이 같은 의원·단체장의 생일과 정당이 옮겨 온 항목(2026-12-22 이용호·윤일영·장혁): 원장에서 다시 찾아 공개본에 남았는지 본다.
    source = {}
    for path in sorted((DATA_DIR / "profiles").glob("*.json")):
        source.update(json.loads(path.read_text(encoding="utf-8"))["profiles"])
    for pid, row in identity.find_borrowed(source, DATA_DIR).items():
        person, owner = profiles.get(pid), row["owner"] or {}
        if not person:
            continue
        wrong = identity.day(source[pid].get("birth_date"))[:4]
        if row["birth"] != source[pid].get("birth_date"):
            check(person.get("birth_date") != wrong, f"Birth year of a namesake official published: {pid}")
        check(not person.get("primary_org") or person["primary_org"] not in (owner.get("parties") or ()),
              f"Party of a namesake official published: {pid}")

    # 한 글이 동명이인 여럿을 소개하는데 남의 소개까지 실렸는지 본다(괴산군의원 이양재에게 서지학자 이양재의 소개).
    for pid, person in profiles.items():
        if CANONICAL_QID.fullmatch(pid) and (summary := (person.get("wiki") or {}).get("s")):
            own = identity.own_article(person["name"], person.get("birth_date"), {"s": summary})
            check(own.get("s") == summary, f"Article introduces a namesake: {pid}")

    # 위키데이터와 위키백과의 출생연도를 대조해 바로잡은 값이 공개본에 그대로 나갔는지 본다. 비운 값은 TMDB 생일로 채워질 수 있다.
    for pid, fix in json.loads((DATA_DIR / "birth_corrections.json").read_text(encoding="utf-8"))["people"].items():
        if pid in profiles and source.get(pid, {}).get("birth_date") == fix["from"]:
            year = profiles[pid].get("birth_date", "")
            check(year == fix["birth"] if fix["birth"] else year != identity.day(fix["from"])[:4], f"Birth correction not applied: {pid}")

    # 동명이인 이력(2026-12-22 영화감독 김기덕에게 지방의원 당선 이력): 공개되는 모든 당선 이력을 명부 생년과 다시 대조한다.
    roster = identity.load_roster()
    check(bool(roster), "Local election roster is missing: namesake events cannot be checked")
    for folder, rows_of in (("data/bioev", lambda value: value), ("data/nbp/x", lambda value: value.get("ev") or [])):
        for path in sorted((root / folder).glob("*.json.gz")):
            for key, value in json.loads(gzip.decompress(path.read_bytes())).items():
                pid = key.replace("wd:", "wd-", 1)
                for row in rows_of(value):
                    if (win := identity.ASSEMBLY_WIN.match(str(row[1]))) and str(row[5]).startswith("열린국회정보"):
                        check(str(row[0])[:4] == str(identity.general_election(int(win[1]))), f"Wrong election year: {key} {row[0]} {row[1]}")
                    if identity.ROSTER in str(row[5]):
                        person = profiles.get(pid) or {}
                        if not pid.startswith("wd-"):   # 옛 항목은 생년이 믿을 수 없어 설명의 직책으로 대조한다
                            check(identity.winner_ok({"id": pid, **person}, row[1], roster),
                                  f"Election win of a namesake published: {pid} {row[1]}")
                            continue
                        births = roster.get(identity.base_name(person.get("name")), {}).get(row[1], [])
                        check(bool(person.get("birth_date")) and person["birth_date"] in {birth[:4] for birth in births},
                              f"Election win of a namesake published: {pid} {row[1]}")

    for key, profile in profiles.items():
        for row in profile.get("relatives", []):
            check(bool(row.get("name")) and row.get("kind") in {"father", "mother", "spouse", "sibling", "child"},
                  f"Invalid relative: {key}")
            if "id" in row:
                check(row["id"] in profiles and row["id"] != key, f"Relative link does not resolve: {key} -> {row['id']}")
    meta = read("data/site.json")
    for name, counts in meta.get("institutional_sources", {}).items():
        check(0 <= counts["published"] <= counts["matched"] <= counts["collected"]
              and counts["dated_records"] >= 0, f"Invalid institution totals: {name}")
    shards = read("data/search/meta.json")
    indexed = set()
    listed = 0
    for shard in shards["shards"]:
        rows = read(f"data/search/{shard['key']}.json")
        check(len(rows) == shard["count"], f"Shard count mismatch: {shard['key']}")
        for row in rows:
            pid, name, category = row[0], row[1], row[2]
            check(pid not in indexed and pid in profiles, f"Missing or duplicate detail link: {pid}")
            check(profiles[pid]["name"] == name and profiles[pid]["category"] == category, f"Inconsistent search row: {pid}")
            check(len(row) == 16, f"Search row shape: {pid}")
            indexed.add(pid)
            listed += 1
    check(len(indexed) == len(profiles) == meta["counts"]["profiles"] == shards["total"] == listed,
          "Published count differs from the search index")

    facets = read("data/facets.json")
    check(facets["total"] == len(profiles), "Facet total differs from the profile count")
    check(sum(item["count"] for item in facets["categories"]) == len(profiles), "Category counts do not add up")
    check(facets["photos"] == sum(1 for p in profiles.values() if p.get("photo_url")), "Photo count mismatch")

    browse = read("data/browse.json")
    check(0 < len(browse) <= 600, "Browse list size")
    for row in browse:
        check(row["id"] in profiles and row["name"] == profiles[row["id"]]["name"], f"Invalid browse row: {row['id']}")

    aliases = {}
    for number in range(64):
        shard_key = f"{number:02x}"
        path = f"data/profile-aliases/{shard_key}.json"
        check((root / path).is_file(), f"Missing alias shard: {path}")
        for legacy, pid in read(path).items():
            check(bucket(legacy) == shard_key, f"Misplaced alias: {legacy}")
            check(not CANONICAL_QID.fullmatch(legacy) and pid in profiles and legacy not in profiles,
                  f"Invalid legacy ID redirect: {legacy}")
            check(legacy not in aliases, f"Duplicate alias across shards: {legacy}")
            aliases[legacy] = pid
    # Namesakes once merged by name + birth year; each must keep its own profile and address.
    for group in KNOWN_NAMESAKES:
        check(all(pid in profiles and pid not in aliases for pid in group), f"Namesakes merged: {group}")
    # 확인된 중복(조희대)은 하나로 합쳐지고 옛 ID는 별칭으로만 남는다.
    check("elite-fa32c6e34c2e" not in profiles and aliases.get("elite-fa32c6e34c2e") == "wd-Q18733656",
          "Cho Hee-dae duplicate not merged: elite-fa32c6e34c2e -> wd-Q18733656")
    for row in meta["featured"]:
        photo = row.get("photo_url", "")
        valid_photo = photo.startswith("https://") or (photo and (root / photo).is_file())
        check(row["id"] in profiles and valid_photo, f"Featured item unavailable: {row['id']}")
    for row in meta["picks"]:
        check(row["id"] in profiles, f"Pick unavailable: {row['id']}")
    clusters = read("data/people_clusters.json")
    for group in ("alumni_clusters", "regional_clusters"):
        for cluster in clusters[group]:
            for member in cluster["members"]:
                check(member["id"] in profiles, f"Invalid related profile: {member['id']}")
    for rows in read("data/people_groups.json")["kinds"].values():
        for row in rows:
            check(row["count"] >= 2 and all(member["id"] in profiles for member in row["members"]),
                  f"Invalid group: {row['group']}")
    work_paths = {"data/works/catalog.json"}
    work_urls = {SITE_URL + "work.html"}
    catalog = read("data/works/catalog.json")
    catalog_ids = {work["id"] for work in catalog}
    check(len(catalog_ids) == len(catalog) and {work["id"] for work in meta["works"]} <= catalog_ids,
          "Work catalog does not match the site")
    casts = {wid: {c["id"] for c in read(f"data/works/{wid}.json")["credits"]} for wid in catalog_ids}
    for work in catalog:
        path = "data/works/" + work["id"] + ".json"
        work_paths.add(path)
        work_file = read(path)
        relative = f"work/{work['id']}/"
        destination = SITE_URL + relative
        work_urls.add(destination)
        work_paths.add(relative + "index.html")
        work_html = (root / relative / "index.html").read_text(encoding="utf-8")
        check(work_file["id"] == work["id"] and work_file["detail_url"] == relative
              and f'data-work-id="{work["id"]}"' in work_html
              and f'rel="canonical" href="{destination}"' in work_html, f"Invalid detail page: {work['id']}")
        if kobis_code := work_file.get("identifiers", {}).get("kobis"):
            expected_source = f"https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieDtl.do?code={kobis_code}"
            urls = {work_file["source_url"], *(ref["url"] for ref in work_file.get("references", []))}
            check(expected_source in urls, f"Invalid KOBIS detail link: {work['id']}")
        for row in work_file["credits"]:
            check(row["id"] in profiles, f"Work credit without profile: {row['id']}")
            check(any(w["id"] == work["id"] for w in profiles[row["id"]].get("works", [])), f"Credit mismatch: {row['id']}")
        # 작품 페이지의 관계 표와 보도는 원장과 다시 대조한다
        if table := work_file.get("together"):
            check(len(table["rows"]) <= table["total"], f"Work relation total mismatch: {work['id']}")
            for row in table["rows"]:
                check(sum(row["with"]) > 1 and row["with"] == [p["id"] in casts[row["id"]] for p in table["people"]],
                      f"Work relation table mismatch: {work['id']} {row['id']}")
        for row in work_file.get("others", []):
            check(all(row["id"] in casts[item["id"]] for item in row["works"]), f"Work filmography mismatch: {work['id']}")
        for row in work_file.get("news", []):
            check(work_file["title"] in row["title"] and row["url"].startswith("https://"), f"Work news does not name the work: {work['id']}")
        for row in [ref for group in work_file.get("crew", []) for ref in group["people"]]:
            check("id" not in row or row["id"] in profiles, f"Work crew without profile: {work['id']}")
    check(len(catalog) == meta["counts"]["works"], "Published work count mismatch")
    for pid, profile in profiles.items():
        credits = [work["id"] for work in profile.get("works", [])]
        check(len(credits) == len(set(credits)) and set(credits) <= catalog_ids, f"Broken or duplicate filmography entry: {pid}")


    public = {str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()}
    expected = {"index.html", "404.html", "person.html", "work.html", "people.html", "orgs.html", "org.html", "relations.html", "capital.html", "taste.html", "me.html", "politics.html", "affiliations.html", "js/people-politics.js", "crime.html", "js/people-crime.js", "case.html", "js/people-case.js", "css/people-crime.css", "explore.html", "js/people-explore.js", "js/people-weave.js", "js/people-stories.js", "js/people-lead.js", "js/people-hero-wall.js", "js/people-film.js", "js/people-chronicle.js", "css/people-explore.css", "css/people-home-v3.css", "css/people-menus.css", "data/home.json", "data/menus.json", "data/explore.json",
                "js/people-orgs.js", "js/people-org.js", "js/people-work.js", "js/people-taste.js", "js/mobile-320-p1p2.js", "js/people-today.js", "js/people-relations.js", "js/people-capital.js", "js/people-news.js", "js/people-nbp.js",
                "assets/nbp/tokens.css", "assets/nbp/components.css", "assets/nbp/icons.js", "assets/nbp/lib.js", "assets/nbp/person.js",
                "manifest.webmanifest", "sw.js", "search-index.json", "sitemap.xml", "assets/people.svg",
                "assets/favicon.ico", "assets/favicon.svg", "assets/favicon-16.png", "assets/favicon-32.png",
                "assets/favicon-48.png", "assets/favicon-64.png", "assets/apple-touch-icon-180.png",
                "assets/icon-192.png", "assets/icon-512.png", "assets/maskable-512.png", "assets/og-1200x630.png",
                "favicon.ico", "favicon.svg", "apple-touch-icon-180.png",
                "assets/curie.webp", "assets/einstein.webp", "assets/shakespeare.webp",
                "css/lets-design-system.css", "css/people.css", "css/mobile-320-p1p2.css", "js/people-common.js", "js/people-atlas.js",
                "js/people-format.js", "js/people-home.js", "js/people-search.js", "js/people-profile.js",
                "css/people-mnav.css", "js/people-mnav.js", "js/people-me-ext.js",
                "data/site.json", "data/facets.json", "data/browse.json", "data/taste_pool.json", "data/search/meta.json",
                "data/observability/latest.json", "data/people_clusters.json", "data/people_groups.json",
                "admin/index.html", "admin/admin.css", "admin/admin.js",
                "data/admin/status.json", "data/admin/history.json", "data/admin/linkage.json"}
    expected.update(f"data/profile-aliases/{i:02x}.json" for i in range(64))
    expected.update(f"data/p/x/{i:03d}.json" for i in range(256))
    status = read("data/admin/status.json")
    check(status["schema"] == "people_admin_status_v1" and status["totals"]["profiles"] == len(profiles),
          "Admin status disagrees with the published profiles")
    check(sum(status["info_levels"].values()) == len(profiles), "Admin info levels do not add up")
    check(all(i["severity"] in {"high", "medium", "low"} for i in status["issues"]), "Invalid admin issue severity")
    # 허브가 읽는 kpis/datasets/checks는 같은 실측이어야 한다(0으로 보이면 안 된다).
    kpis = {kpi["id"]: kpi["value"] for kpi in status.get("kpis", [])}
    check(kpis.get("profiles") == len(profiles) and kpis.get("with_photo") == facets["photos"],
          "Admin status KPIs disagree with the published profiles")
    check(bool(status.get("datasets")) and all(d["count"] >= 0 for d in status["datasets"]),
          "Admin status datasets are empty")
    check(bool(status.get("checks")) and all(c["status"] in {"ok", "warn", "fail"} for c in status["checks"]),
          "Admin status checks are empty")
    hub = read("data/status.json")
    check(hub["schema"] == "people_status_v1" and hub["kpis"] == status["kpis"]
          and hub["datasets"] == status["datasets"] and hub["checks"] == status["checks"],
          "Hub status file disagrees with the admin status file")
    expected.add("data/status.json")
    admin_html = (root / "admin" / "index.html").read_text(encoding="utf-8")
    check('name="robots" content="noindex' in admin_html, "Admin page must not be indexable")
    check(all(p.get("date") for p in read("data/admin/history.json")["points"]), "Invalid admin history")
    expected.update(f"data/profiles/{i:03x}.json" for i in range(PROFILE_SHARDS))
    expected.update(f"data/search/{shard['key']}.json" for shard in shards["shards"])
    for kind, buckets in shards["routes"].items():
        check(kind in {"name", "detail"}, f"Unexpected search route type: {kind}")
        for part in buckets:
            path = f"data/search/routes/{kind}-{part}.json"
            expected.add(path)
            check(all(0 < bits < (1 << len(shards["shards"])) for bits in read(path).values()), f"Invalid route mask: {path}")
    exact_people = set()
    for number in range(EXACT_BUCKETS):
        key = f"{number:02x}"
        path = f"data/search/exact/{key}.json"
        expected.add(path)
        for name, rows in read(path).items():
            check(exact_bucket(name) == key, f"Misplaced exact name key: {name}")
            for row in rows:
                check(row[0] in profiles and name in {search_text(value) for value in [row[1], *row[3]]},
                      f"Invalid exact name result: {row[0]}")
                exact_people.add(row[0])
    check(exact_people == indexed, "Exact index and profile index differ")
    canonical_urls = {SITE_URL, *work_urls, *(SITE_URL + name for name in ("people.html", "orgs.html", "relations.html", "capital.html", "taste.html", "politics.html", "crime.html", "explore.html", "case.html", "affiliations.html"))}
    for pid, profile in profiles.items():
        if not profile.get("static_profile"):
            continue
        path = f"person/{pid}/index.html"
        expected.add(path)
        url = SITE_URL + f"person/{pid}/"
        canonical_urls.add(url)
        html = (root / path).read_text()
        check(f'rel="canonical" href="{url}"' in html and f'data-profile-id="{pid}"' in html,
              f"Invalid static profile: {pid}")
    sitemap = ElementTree.parse(root / "sitemap.xml")
    check({entry.text for entry in sitemap.findall(".//{*}loc")} == canonical_urls, "Sitemap and profile URLs differ")
    if "data/observability/catalog-quality.json" in public:
        expected.add("data/observability/catalog-quality.json")
    expected.add("data/updates.json")
    for pid, entries in read("data/updates.json").items():
        check(pid in profiles and bool(entries) and all(external(entry["url"]) for entry in entries),
              f"Invalid public update: {pid}")
    history_counts, history_kinds, history_categories = Counter(), Counter(), Counter()
    for pid, profile in profiles.items():
        summary = profile.get("history")
        if not summary:
            continue
        path = f"data/history/{pid}.json"
        expected.add(path)
        payload = read(path)
        records = payload["records"]
        check(pid == payload["id"] and len(records) == summary["count"] > 0, f"Invalid timeline count: {pid}")
        counts, urls = Counter(), set()
        for row in records:
            check(row["kind"] in {"career", "works", "activity", "report", "quote", "research", "speech"}
                  and valid_date(row["date"]) and row["title"], f"Invalid timeline record: {pid}")
            check(row["sources"] and all(external(src.get("url")) and src.get("publisher") for src in row["sources"]),
                  f"Timeline record without a public source: {pid}")
            check(not row.get("work_id") or SITE_URL + f"work/{row['work_id']}/" in work_urls, f"Broken timeline work link: {pid}")
            check(row["kind"] != "quote" or row.get("quote"), f"Unattributed quote: {pid}")
            urls.update(src["url"] for src in row["sources"])
            counts.update([row["kind"]])
        multiple = sum(row["source_domains"] > 1 for row in records)
        cross_checked = sum(bool(row.get("cross_checked")) for row in records)
        check(all(not row.get("cross_checked") or row["source_domains"] >= 2 for row in records), f"Invalid cross-check: {pid}")
        check(dict(counts) == summary["kinds"] and len(urls) == summary["source_count"]
              and multiple == summary["multiple_domains"] and cross_checked == summary["cross_checked"], f"Invalid timeline summary: {pid}")
        history_counts.update({"people": 1, "records": len(records), "multiple_domains": multiple, "cross_checked": cross_checked})
        history_categories.update([profile["category"]])
        history_kinds.update(counts)
    check(meta["history"] == {**history_counts, "by_kind": dict(history_kinds), "by_category": dict(history_categories)}, "Invalid site timeline totals")
    expected.update(work_paths)
    feed = read("data/feed/people.public.v1.json")
    check(feed["contract"] == "people.public.v1" and feed["count"] == len(feed["people"]), "Invalid NewsBoard feed")
    for row in feed["people"]:
        check(row["id"] in profiles and "birth_date" not in row and "death_date" not in row, f"Invalid feed row: {row['id']}")
    if "private_api" in meta:
        check(meta["private_api"].startswith("https://"), "Private API must use HTTPS")
    expected.add("data/feed/people.public.v1.json")

    # Home spotlight band: every card must name a real, living entry from today's
    # headlines, and every count must come from counted headlines (never a made-up
    # score). The file is optional because a build that cannot reach the newsboard
    # and has no snapshot yet simply omits the band.
    if "data/spotlight.json" in public:
        band = read("data/spotlight.json")
        check(band.get("schema") == 1, "Invalid spotlight schema")
        news = band.get("news") or {}
        check(news.get("data_url", "").startswith("https://") and news.get("url", "").startswith("https://"),
              "Spotlight must cite its news source")
        check(bool(band.get("leads")), "Spotlight has no lead cards")
        seen = 0
        for field in band.get("fields") or []:
            for card in field.get("people") or []:
                seen += 1
                check(bool(card.get("name")) and bool(card.get("why")), f"Spotlight card without a name or reason: {card.get('name')}")
                check(bool(card.get("why_url")), f"Spotlight card without a source article: {card.get('name')}")
                check(not card.get("profile_id") or card["profile_id"] in profiles,
                      f"Spotlight links to an unpublished profile: {card['profile_id']}")
                check(int(card.get("headlines") or 0) >= 1, f"Spotlight card with no counted headline: {card.get('name')}")
                check(card.get("category") == field.get("code"), f"Spotlight card filed under the wrong field: {card.get('name')}")
        for card in band["leads"]:
            check(not card.get("profile_id") or card["profile_id"] in profiles,
                  f"Spotlight lead links to an unpublished profile: {card['profile_id']}")
            check(int(card.get("headlines") or 0) >= 1, f"Spotlight lead with no counted headline: {card.get('name')}")
        check(seen >= len(band["leads"]), "Spotlight fields are shorter than its lead row")
        check(int(band.get("people") or 0) >= seen, "Spotlight people count is smaller than what it lists")
        expected.add("data/spotlight.json")

    if "data/hero_wall.json" in public:
        wall = read("data/hero_wall.json")
        check(wall.get("schema") == 1 and bool(wall.get("measured_at")), "Hero wall has no measurement time")
        check(all(str(p.get("photo_url", "")).startswith("https://") and str(p.get("id", "")).startswith("wd-") for p in wall.get("people", [])),
              "Hero wall rows need an https photo and a wd- id")
        for row in wall.get("people", []):
            check(names_person(row.get("why", ""), row), f"Hero wall headline does not name the person: {row['name']}")
        expected.add("data/hero_wall.json")

    # 메인 접점 이야기: 등장하는 사람은 모두 공개 프로필이어야 하고 개수는 원장 묶음과 같아야 한다(RULE #75).
    home = read("data/home.json")
    kinds = read("data/people_groups.json")["kinds"]
    sizes = {(kind, row["group"]): row["count"] for kind, rows in kinds.items() for row in rows}
    check(home["schema"] == 2 and bool(home["stories"]), "Home has no relation stories")
    for card in home_stories.cards_in(home):
        check(card["id"] in profiles and bool(card["name"]), f"Home names an unpublished profile: {card['id']}")
        check(not card["photo"] or card["photo"].startswith("https://commons.wikimedia.org/"), f"Home photo is not from Commons: {card['id']}")
    # 메뉴 화면 첫머리: 공개 프로필만, 사진은 위키미디어 공용이나 국회 사진만, 사람 수는 원장 그대로
    menus = read("data/menus.json")
    check(menus["schema"] == 1 and all(menus.get(k) for k in ("people", "relations", "works", "orgs", "capital", "politics", "explore")), "A menu page has no lead data")
    for card in home_stories.cards_in(menus):
        check(card["id"] in profiles and bool(card["name"]), f"A menu page names an unpublished profile: {card['id']}")
        check(not card["photo"] or card["photo"].startswith(("https://commons.wikimedia.org/", "https://pyw31337.github.io/news/data/pol/")), f"Unexpected menu photo: {card['id']}")
    for kind in menus["explore"]["kinds"]:
        for row in kind["groups"]:
            check(sizes.get((row["kind"], row["group"])) == row["count"], f"Menu count is not the ledger count: {row['group']}")
    for profile in profiles.values():      # 후보 등록 자료가 그 사람 것인지 다시 대조한다
        if profile.get("elections"):
            check(identity.candidate_ok(profile, profile["elections"]), f"Candidacy of someone else: {profile['id']} {profile['name']}")
    for tale in home["stories"]:
        for row in [*tale.get("groups", []), *(r for r in tale.get("common", []) if r.get("group"))]:
            check(sizes.get((row["kind"], row["group"])) == row["count"], f"Home count is not the ledger count: {row['group']}")
        if tale["kind"] == "seat":
            check(tale["more"] + len(tale["people"]) == sizes.get(("office", tale["link"]["group"])), "Home seat count mismatch")
        if tale["kind"] == "film":
            for row in tale["rows"]:
                cast = {c["id"] for c in read(f"data/works/{row['id']}.json")["credits"]}
                check(row["with"] == [p["id"] in cast for p in tale["people"]], f"Home film credits mismatch: {row['title']}")

    # Home 「오늘의 화제 인물」: counted 뉴스보드 archive mentions (RULE #75). Every
    # number must trace back to the series it was counted from.
    if "data/trending_people.json" in public:
        trend = read("data/trending_people.json")
        check(trend.get("schema") == 1 and bool(trend.get("measured_at")), "Trending band has no measurement time")
        src = trend.get("source") or {}
        check(src.get("url", "").startswith("https://") and src.get("archive_index", "").startswith("https://"),
              "Trending band must cite the newsboard archive")
        check(int(src.get("days_counted") or 0) >= 7, "Trending band counted fewer than 7 archive days")
        dates = trend.get("dates") or []
        people = trend.get("people") or []
        check(bool(people) and bool(dates), "Trending band is empty")
        top = max((p["articles_7d"] for p in people), default=0)
        for p in people:
            check(p["id"] in profiles and p["name"] == profiles[p["id"]]["name"], f"Trending row is not a published profile: {p['id']}")
            series = p.get("sparkline") or []
            check(len(series) == len(dates), f"Trending sparkline does not match its dates: {p['name']}")
            recent = sum(v for v in series[-7:] if v is not None)
            check(recent == p["articles_7d"] >= 1, f"Trending 7-day count is not the sum of its series: {p['name']}")
            check(p["trend_score"] == round(p["articles_7d"] / top * 100), f"Trending score is not derived from counts: {p['name']}")
            check(bool(p.get("why")) and p.get("why_url", "").startswith("https://"), f"Trending row without a source article: {p['name']}")
        expected.add("data/trending_people.json")

    # 4-menu portal data: today's summary and the DART capital view.
    today = read("data/today.json")
    check(today["schema"] == 1 and today["counts"]["profiles"] == len(profiles), "Today summary total mismatch")
    check(today["counts"]["photos"] == facets["photos"], "Today photo count mismatch")
    check(today["relations"]["nodes"] >= today["relations"]["people"] > 0, "Relation summary is inconsistent")
    for kind in ("schools", "regions"):
        check(bool(today["stems"][kind]), f"Today has no {kind} stems")
        for stem in today["stems"][kind]:
            check(bool(stem["name"]) and stem["count"] >= len(stem["members"]) > 0, f"Invalid stem: {stem.get('name')}")
            for member in stem["members"]:
                check(member["id"] in profiles and member["name"] == profiles[member["id"]]["name"],
                      f"Stem member is not a published profile: {member['id']}")
    capital = read("data/capital.json")
    check(capital["schema"] >= 1 and capital["companies"], "Capital report is empty")
    check(capital["totals"]["records"] == sum(company["records"] for company in capital["companies"]),
          "Capital totals do not add up")
    check(capital["totals"]["companies"] == len(capital["companies"]), "Capital company count mismatch")
    check(capital["totals"]["linked_people"] == len({row["id"] for row in capital["linked"]}),
          "Capital linked people mismatch")
    for row in capital["linked"]:
        check(row["id"] in profiles and row["source_url"].startswith("https://"), f"Invalid capital link: {row.get('id')}")
    holdings = capital.get("holdings") or {}
    if holdings.get("companies"):
        for company in holdings["companies"]:
            check(bool(company["name"]) and company["holders"] >= len(company["top"]) > 0,
                  f"Invalid holding company: {company.get('name')}")
            for holder in company["top"]:
                check(bool(holder["name"]) and holder["shares"] >= 0 and holder["rate"] >= 0,
                      f"Invalid holder row: {holder.get('name')}")
                check(bool(holder.get("receipt")) and holder["receipt"].isdigit(),
                      f"Holding row has no DART receipt: {holder.get('name')}")
                if holder.get("id"):
                    check(holder["id"] in profiles, f"Holding profile is not published: {holder['id']}")
    for company in capital["companies"]:
        check(bool(company["name"]) and company["records"] >= 1 and company["people"], f"Invalid capital company: {company.get('name')}")
        for person in company["people"]:
            check(not person.get("id") or person["id"] in profiles, f"Capital roster links an unpublished profile: {person.get('id')}")
    check(capital["totals"]["records"] == today["capital"]["records"], "Capital totals disagree between pages")

    # 이력(전관·로펌) 보고서: 공개 프로필과 같은 ID만, 근거 주소가 있는 사람만.
    careers = read("data/careers.json")
    check(careers["schema"] == 1 and careers["people"], "Career report is empty")
    career_profiles = [profile for profile in profiles.values() if profile.get("career")]
    check(careers["totals"]["people"] == len(career_profiles), "Career total does not match profiles")
    check(len(careers["people"]) <= careers["totals"]["people"], "Career list is longer than its total")
    check(careers["totals"]["firms"] == len(careers["firms"]), "Career firm count mismatch")
    check(careers["totals"]["firm_linked"] == sum(firm["count"] for firm in careers["firms"]),
          "Career firm links do not add up")
    for row in careers["people"]:
        check(row["id"] in profiles and external(row["source"]), f"Invalid career link: {row.get('id')}")
    for firm in careers["firms"]:
        check(bool(firm["name"]) and firm["count"] >= len(firm["people"]) > 0, f"Invalid firm: {firm.get('name')}")
        for person in firm["people"]:
            check(person["id"] in profiles and external(person["source"]), f"Firm links an unpublished profile: {person.get('id')}")
    for profile in career_profiles:
        for firm in profile["career"].get("firms") or []:
            check(bool(firm.get("name")) and external(profile["career"].get("source")),
                  f"Career firm without a source: {profile['id']}")
    expected.update({"data/today.json", "data/capital.json", "data/capital_summary.json", "data/careers.json"})

    # 정치·여론: 공개 파일은 원문 주소를 갖고, 비율은 0~100, 프로필 연결은 공개 프로필만 가리킨다.
    if (root / "data" / "politics" / "links.json").exists():
        links = read("data/politics/links.json")
        expected.add("data/politics/links.json")
        check(all(pid in profiles for pid in links["members"].values()), "Politics member link to an unpublished profile")
        check(all(pid in profiles for pid in links["names"].values()), "Politics name link to an unpublished profile")
        for name in ("registry", "weekly", "presidents", "assembly", "orgpolls"):
            if (root / "data" / "politics" / f"{name}.json").exists():
                expected.add(f"data/politics/{name}.json")
        pct = lambda v: v is None or (isinstance(v, (int, float)) and 0 <= v <= 100)
        if "data/politics/registry.json" in expected:
            for poll in read("data/politics/registry.json")["polls"]:
                check(poll["url"].startswith("https://www.nesdc.go.kr/"), f"Poll without an NESDC link: {poll.get('ntt')}")
        if "data/politics/weekly.json" in expected:
            for week in read("data/politics/weekly.json")["weeks"]:
                check(week["url"].startswith("https://www.nesdc.go.kr/"), "Weekly poll summary without a source")
                for poll in week["polls"]:
                    check(len(poll["values"]) == len(week["parties"]) and all(map(pct, poll["values"])),
                          f"Invalid party support row: {poll.get('reg')}")
        if "data/politics/orgpolls.json" in expected:
            for poll in read("data/politics/orgpolls.json")["polls"]:
                check(poll["url"].startswith("https://www.nesdc.go.kr/") and poll["report"]["url"].startswith("https://www.nesdc.go.kr/"),
                      f"Org poll without an NESDC source: {poll.get('ntt')}")
                a = poll.get("approval")
                if a:
                    check(pct(a["pos"]) and pct(a["neg"]) and 84 <= a["pos"] + a["neg"] <= 100.6, f"Invalid org approval: {poll.get('ntt')}")
                for c in poll.get("candidates") or []:
                    check(pct(c["v"]), f"Invalid org candidate value: {poll.get('ntt')}")
        if "data/politics/presidents.json" in expected:
            pres = read("data/politics/presidents.json")
            for p in pres["presidents"]:
                check(len(p["quarters"]) <= 20 and all(pct(q["pos"]) and pct(q["neg"]) for q in p["quarters"]),
                      f"Invalid presidential approval row: {p.get('name')}")
        for item in links["series"]:
            expected.add(item["file"])
            for rnd in read(item["file"])["rounds"]:
                check(rnd["url"].startswith("https://www.nesdc.go.kr/"), f"Poll round without a source: {rnd.get('ntt')}")
                for table in (rnd.get("approval"), rnd.get("candidates")):
                    if table:
                        check(table["rows"][0]["label"] == "전체", "Poll table without a total row")
                        check(all(pct(v) for row in table["rows"] for v in row["values"]), "Poll value out of range")

    # 사건 기록: 공개 파일에는 판결이 확정된 사건만 있고, 모든 사건에 출처가 있으며, 피의자 신상공개 원장은 배포되지 않는다.
    check(not (root / "data" / "crime_disclosures.json").exists(), "Private crime disclosures must not be published")
    if (root / "data" / "crime" / "cases.json").exists():
        expected.add("data/crime/cases.json")
        crime = read("data/crime/cases.json")
        for case in crime["cases"]:
            verdict = case.get("verdict") or {}
            check(verdict.get("status") == "확정" and bool(verdict.get("sentence")), f"Unconfirmed crime case in public data: {case.get('id')}")
            check(external(verdict.get("source", {}).get("url")) and all(external(s.get("url")) for s in case.get("sources", [])),
                  f"Crime case without a source: {case.get('id')}")
            check(bool(case.get("summary")) and len(case["summary"]) <= 240, f"Crime case summary missing or too long: {case.get('id')}")
            check(all(p.get("pid") in profiles for p in case.get("people", []) if p.get("pid")), f"Crime case linked to an unpublished profile: {case.get('id')}")
            check(not any(k in case for k in ("photo", "mugshot", "address", "victims")), f"Crime case carries a private field: {case.get('id')}")

    if (root / "data" / "crime" / "issues.json").exists():
        expected.add("data/crime/issues.json")
        for issue in read("data/crime/issues.json")["issues"]:
            check(bool(issue.get("title")) and bool(issue.get("summary")) and bool(issue.get("figures")), f"Incomplete crime issue: {issue.get('id')}")
            check(bool(issue.get("sources")) or bool(issue.get("outlets")), f"Crime issue without a source: {issue.get('id')}")
            check(all(external(x.get("url")) for x in issue.get("sources", [])), f"Crime issue with a bad source: {issue.get('id')}")
            for off in issue.get("officials", []):
                check(off.get("role") in ("검사", "판사", "변호인", "로펌", "담당") and external((off.get("source") or {}).get("url")),
                      f"Crime official without a role or source: {issue.get('id')}")
            for fig in issue["figures"]:
                final = any("확정" in (st.get("result") or "") for st in fig.get("stages", []))
                check(not fig.get("name") or final, f"Named person without a final verdict: {issue.get('id')}")
                check(not any(k in fig for k in ("victim", "photo", "address")), f"Crime issue carries a private field: {issue.get('id')}")
            law_refs = issue.get("law_refs") or {}
            for st in law_refs.get("statutes") or []:
                check(bool(re.fullmatch(r"\d{6}", str(st.get("id") or ""))) and bool(st.get("name")),
                      f"Invalid law statute ref on issue {issue.get('id')}: {st}")
            for pr in law_refs.get("precedents") or []:
                check(str(pr.get("t") or "") in ("prec", "detc", "expc", "decc")
                      and bool(re.fullmatch(r"\d+", str(pr.get("id") or "")))
                      and bool(re.fullmatch(r"\d{4}", str(pr.get("y") or ""))),
                      f"Invalid law precedent ref on issue {issue.get('id')}: {pr}")

    # 기업·단체 원장: 색인의 모든 조직에 상세 파일이 있고, 소속 인물은 공개 프로필 ID만 가리킨다.
    org_index = read("data/orgs/index.json")
    check(org_index["schema"] == 1 and org_index["total"] == len(org_index["orgs"]), "Invalid org index")
    expected.add("data/orgs/index.json")
    expected.add("data/orgs/hits.json")
    expected.add("data/orgs/logos.json")
    expected.add("data/orgs/redirects.json")
    org_logo_files = {path for path in public if path.startswith("assets/org-logos/")}
    check(all(re.fullmatch(r"assets/org-logos/[0-9a-f]{12}\.(webp|svg)", path) for path in org_logo_files),
          "Unexpected org logo files")
    expected.update(org_logo_files)
    collected_logos = read("data/orgs/logos.json").get("logos") or {}
    hits = read("data/orgs/hits.json")
    check(len(hits["orgs"]) == org_index["total"], "Org search index and directory differ")
    index_ids = {row["id"] for row in org_index["orgs"]}
    check(all(row[0] in index_ids for row in hits["orgs"]), "Org search row points to an unknown org")
    seen_orgs = set()
    for row in org_index["orgs"]:
        path = f"data/orgs/{row['id']}.json"
        expected.add(path)
        org = read(path)
        check(org["id"] == row["id"] and org["name"] == row["name"], f"Org index/detail mismatch: {row['id']}")
        # DART 상장법인 씨앗 조직은 소속 인물 없이 종목코드로만 선다 — 나머지 조직은 인물이 있어야 한다.
        listed = org.get("type") == "company" and bool(org.get("stock_code")) and bool((org.get("dart") or {}).get("stock_code"))
        # OpenDART 기업개황으로 확인한 비상장 보험사 씨앗도 소속 인물 없이 설 수 있다(data/orgs/insurer_seeds.json).
        listed = listed or (org.get("seed") == "insurer" and bool(re.fullmatch(r"\d{8}", str((org.get("dart") or {}).get("corp_code") or ""))))
        check(row["id"] not in seen_orgs and (row["count"] >= 1 or listed), f"Duplicate or empty org: {row['id']}")
        seen_orgs.add(row["id"])
        check(org["member_count"] >= len(org["members"]) and (len(org["members"]) > 0 or listed),
              f"Org has no members: {row['id']}")
        for member in org["members"]:
            check(member["id"] in profiles, f"Org member is not published: {row['id']} -> {member.get('id')}")
        # 조직 로고는 수집해 저장한 파일이거나 위키백과 문서 그림이어야 한다(빈 파일·없는 파일 0건).
        logo = org.get("logo") or ""
        if logo.startswith("assets/org-logos/"):
            check(logo in public, f"Org logo file is missing: {row['id']} -> {logo}")
        check((collected_logos.get(row["id"]) or "") == logo or not logo or logo.startswith("http"),
              f"Org index logo disagrees with detail: {row['id']}")

    # 뉴스보드 인물 묶음의 자체 사본(scripts/collect_newsboard_bundle.py): 조각 번호 규칙을 지킨 파일만 허용한다.
    nbp = {path for path in public if path.startswith("data/nbp/")}
    check(all(path == "data/nbp/meta.json" or re.fullmatch(r"data/nbp/x/\d{3}\.json\.gz", path) for path in nbp),
          "Unexpected files under data/nbp")
    expected.update(nbp)
    comments = {path for path in public if path.startswith("data/comments/")}
    check(all(path == "data/comments/index.json" or re.fullmatch(r"data/comments/wd-Q\d+\.json", path) for path in comments),
          "Unexpected files under data/comments")
    expected.update(comments)
    portraits = {path for path in public if path.startswith("data/portrait_archive/")}
    check(all(re.fullmatch(r"data/portrait_archive/wd-Q\d+\.json", path) for path in portraits), "Unexpected files under data/portrait_archive")
    expected.update(portraits)
    newshist = {path for path in public if path.startswith("data/news_history/")}
    check(all(re.fullmatch(r"data/news_history/wd-Q\d+\.json", path) for path in newshist), "Unexpected files under data/news_history")
    expected.update(newshist)
    bioev = {path for path in public if path.startswith("data/bioev/")}
    check(all(re.fullmatch(r"data/bioev/\d{2}\.json\.gz", path) for path in bioev), "Unexpected files under data/bioev")
    expected.update(bioev)
    # 관계 인물 사진 색인(256조각)과 공식 국회의원 사진(build_public_site.photo_lookup)
    photo_index = {path for path in public if path.startswith("data/ph/") or path.startswith("data/photos/politicians/")}
    check(all(re.fullmatch(r"data/ph/\d{3}\.json", path) or re.fullmatch(r"data/photos/politicians/[0-9A-Z]+\.webp", path)
              for path in photo_index), "Unexpected files under data/ph or data/photos")
    check({f"data/ph/{i:03d}.json" for i in range(256)} <= photo_index, "Photo index shards missing")
    expected.update(photo_index)

    # 서비스 간 원장 메타 인덱스 + org/case 256-버킷 이름 해석 샤드
    ledger_index = read("ledger/index.json")
    expected.add("ledger/index.json")
    check(ledger_index.get("schema") == "lets.ledger_index.v1" and ledger_index.get("owner") == "people",
          "Invalid ledger/index.json header")
    kinds = ledger_index.get("kinds") or {}
    check(set(kinds) >= {"person", "org", "case"}, "Missing kinds in ledger/index.json")
    check(kinds["person"]["count"] == len(profiles) and kinds["person"]["buckets"] == 256,
          "Ledger person count mismatch")
    person_id_pat = re.compile(kinds["person"]["id_pattern"])
    for pid in profiles:
        check(bool(person_id_pat.fullmatch(pid)), f"Published person ID violates ledger id_pattern: {pid}")
    org_redirects = read("data/orgs/redirects.json")
    check(isinstance(org_redirects, dict), "Invalid org redirects")
    for retired_oid, target_oid in org_redirects.items():
        check(retired_oid not in index_ids and target_oid in index_ids, f"Invalid org redirect: {retired_oid} -> {target_oid}")
    check(kinds["org"]["count"] == org_index["total"] and kinds["org"]["buckets"] == 256,
          "Ledger org count mismatch")
    issue_ids = {row["id"] for row in read("data/crime/issues.json").get("issues", [])} if (root / "data" / "crime" / "issues.json").exists() else set()
    check(kinds["case"]["count"] == len(issue_ids) and kinds["case"]["buckets"] == 256,
          "Ledger case count mismatch")
    for kind_name, valid_ids, id_pat in (
        ("org", index_ids, r"^org-[0-9a-f]{12}$"),
        ("case", issue_ids, r"^[a-z0-9][a-z0-9-]*$"),
    ):
        for number in range(256):
            shard_hex = f"{number:02x}"
            rel = f"ledger/name-shards/{kind_name}/{shard_hex}.json"
            expected.add(rel)
            table = read(rel)
            check(isinstance(table, dict), f"Shard is not a JSON object: {rel}")
            for key, rows in table.items():
                check(exact_bucket(key) == shard_hex, f"Ledger shard key in wrong bucket: {rel} {key}")
                check(isinstance(rows, list) and len(rows) >= 1, f"Empty shard entry: {rel} {key}")
                for rec in rows:
                    check(bool(re.fullmatch(id_pat, str(rec.get("id") or ""))) and rec["id"] in valid_ids,
                          f"Ledger shard points to unknown {kind_name}: {rel} {rec}")

    # 정보상자 예약값(‘값찾기’, scripts/wiki_values.py)은 사실이 아니다: 프로필·필터 목록·색인·조직 등 공개 JSON 어디에도 값으로 나오면 안 된다.
    def reserved(value):
        if isinstance(value, dict):
            return any(is_reserved(key) or reserved(item) for key, item in value.items())
        return any(map(reserved, value)) if isinstance(value, list) else is_reserved(value)

    for path in sorted(root.rglob("*.json")):
        text = path.read_text(encoding="utf-8")
        check(not any(word in text for word in RESERVED) or not reserved(json.loads(text)),
              f"Infobox placeholder published as a value: {path.relative_to(root)}")

    check(public == expected, f"Unexpected publication files: {public ^ expected}")
    print(f"Verified {len(indexed):,} search links in {len(shards['shards'])} shards, {len(aliases):,} aliases "
          f"and the public file list")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
