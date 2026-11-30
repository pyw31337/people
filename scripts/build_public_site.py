"""Build the public GitHub Pages artifact from an explicit list of inputs."""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CATEGORIES = {
    "politics": "정치·행정", "business": "기업·경제", "culture": "문화·예술",
    "science": "과학·연구", "legal": "법조·사법", "medical": "의료·보건",
    "sports": "스포츠", "public": "사회·공공",
}
CATEGORY_MAP = {
    "political": "politics", "politics_policy": "politics", "corporate": "business",
    "broadcasters_mcs": "culture", "showrunners_pds": "culture",
    "writers_screenplay": "culture", "science_nobel": "science", "academic": "science",
    "medical_professionals": "medical",
}
TEXT_FIELDS = ("name", "source", "description", "birth_date", "death_date", "country",
               "primary_org", "primary_role", "observed_at")
LIST_FIELDS = ("educations", "birth_places", "awards", "occupations")
COMMONS = {"commons.wikimedia.org", "upload.wikimedia.org", "thumb.wikimedia.org"}
POLICY = json.loads((ROOT / "policy" / "tiers.json").read_text(encoding="utf-8"))
PRIVATE_SOURCES = set(POLICY["private_sources"])
PRIVATE_ID_PREFIXES = tuple(POLICY["private_id_prefixes"])


def is_private(person_id, row):
    """Rows whose very existence is private-tier never reach the public build."""
    return (row.get("source") in PRIVATE_SOURCES or row.get("category") in POLICY["private_categories"]
            or person_id.startswith(PRIVATE_ID_PREFIXES))


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def emit(root: Path, name: str, data):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def clean(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def bucket(person_id: str) -> str:
    return f"{sum(map(ord, person_id)) % 64:02x}"


def external(url, hosts=None):
    if not isinstance(url, str):
        return ""
    parsed = urlsplit(url)
    return url if parsed.scheme == "https" and parsed.hostname and (hosts is None or parsed.hostname in hosts) else ""


def rows_from_db():
    with sqlite3.connect(f"file:{DATA / 'people_master.db'}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute("SELECT * FROM people WHERE id LIKE 'wd-Q%' AND source LIKE 'wikidata_%'"):
            profile = dict(row)
            for key in LIST_FIELDS:
                profile[key] = json.loads(profile.pop(key + "_json") or "[]")
            profile["family"] = json.loads(profile.pop("family_json") or "{}")
            profile["observed_at"] = profile.pop("updated_at") or ""
            yield profile


def project(person_id, raw):
    category = CATEGORY_MAP.get(raw.get("category"), raw.get("category"))
    p = {"id": person_id, "category": category if category in CATEGORIES else "public"}
    p["category_kr"] = CATEGORIES[p["category"]]
    p.update((key, value) for key in TEXT_FIELDS if (value := clean(raw.get(key))))
    wikidata = person_id.startswith("wd-Q") and p.get("source", "").startswith("wikidata")
    if not wikidata:
        # Legacy imports often use default country and biography snippets as structured facts.
        p.pop("country", None)
        p.pop("birth_date", None)
        p.pop("death_date", None)
    if " | " in p.get("description", ""):
        p["description"] = p["description"].split(" | ", 1)[0]
    for key in ("wikipedia_url", "wikiquote_url"):
        family = "wikipedia.org" if key == "wikipedia_url" else "wikiquote.org"
        url = external(raw.get(key))
        if url and urlsplit(url).hostname.endswith("." + family):
            p[key] = url
    if wikidata:
        p["source_url"] = "https://www.wikidata.org/wiki/" + person_id.removeprefix("wd-")
        if photo := external(raw.get("photo_url"), COMMONS):
            p["photo_url"] = photo
        if raw.get("source") == "wikidata_sparql" and (total := raw.get("sitelinks")):
            p["sitelinks"] = total
    elif p.get("source") == "wikipedia_medical" and p.get("wikipedia_url"):
        p["source_url"] = p["wikipedia_url"]
    for key in LIST_FIELDS:
        if items := raw.get(key):
            if isinstance(items, list):
                p[key] = list(dict.fromkeys(x for i in items if (x := clean(i)) and x not in {"None", "미상"}))
    if wikidata and isinstance(family := raw.get("family"), dict):
        p["family"] = {key: [item for i in family[key] if (item := clean(i))]
                       for key in ("father", "mother", "spouse")
                       if isinstance(family.get(key), list)}
    return p


FEED_FIELDS = ("name", "category", "category_kr", "description", "country", "primary_org", "primary_role",
               "educations", "birth_places", "awards", "occupations", "wikipedia_url", "photo_url", "sitelinks")


def newsboard_feed(profiles, commit):
    """Public-tier contract shared with NewsBoard (people.public.v1).

    Only Wikidata-backed profiles; birth dates go out as years (limited tier),
    family names only as Wikidata records them for public figures.
    """
    people = []
    for pid, p in sorted(profiles.items()):
        if not pid.startswith("wd-Q") or not p.get("source", "").startswith("wikidata"):
            continue
        row = {"id": pid, "qid": pid[3:]}
        row.update((k, p[k]) for k in FEED_FIELDS if p.get(k))
        if p.get("birth_date"):
            row["birth_year"] = p["birth_date"][:4]
        if p.get("death_date"):
            row["death_year"] = p["death_date"][:4]
        if p.get("family"):
            row["family"] = p["family"]
        people.append(row)
    return {"contract": "people.public.v1", "commit": commit, "count": len(people),
            "tiers": ["open", "limited"], "people": people}


def build(output, commit):
    editorial = load(DATA / "editorial_people.json")
    aliases = {}
    for person_id, item in editorial.items():
        for legacy in item.get("legacy_ids", []):
            if legacy in aliases or legacy in editorial:
                raise ValueError(f"Duplicate alias: {legacy}")
            aliases[legacy] = person_id

    raw_profiles = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for person_id, profile in load(path)["profiles"].items():
            if bucket(person_id) != path.stem or person_id in raw_profiles:
                raise ValueError(f"Invalid input shard entry: {person_id}")
            raw_profiles[person_id] = profile
    existing_shard_count = len(raw_profiles)
    for profile in rows_from_db():
        person_id = profile["id"]
        if person_id not in raw_profiles or profile.get("source") != "wikidata_sparql":
            raw_profiles[person_id] = {**raw_profiles.get(person_id, {}), **profile}
    for person_id, item in editorial.items():
        raw_profiles[person_id] = {**raw_profiles.get(person_id, {}), **item}
        raw_profiles[person_id].setdefault("source", "wikidata_editorial")
    withheld = sum(1 for key, row in raw_profiles.items() if is_private(key, row))
    profiles = {key: project(key, row) for key, row in raw_profiles.items()
                if key not in aliases and clean(row.get("name")) and not is_private(key, row)}

    for person_id, item in editorial.items():
        profile = profiles[person_id]
        profile["aliases"] = item.get("aliases", [])
        profile["source_url"] = "https://www.wikidata.org/wiki/" + person_id.removeprefix("wd-")
        for key in ("photo_url", "photo_credit", "references"):
            if key in item:
                profile[key] = item[key]
        # Prefer the curated Wikidata description to legacy job/org classifications.
        profile.pop("primary_role", None)
        profile.pop("primary_org", None)

    works = load(DATA / "editorial_works.json")
    if len({work["id"] for work in works}) != len(works):
        raise ValueError("Duplicate work ID")
    for work in works:
        if not external(work.get("source_url")):
            raise ValueError(f"Missing work source: {work['id']}")
        work_id = work["id"]
        emit(output, f"data/works/{work_id}.json", work)
        for credit in work["credits"]:
            profiles[credit["id"]].setdefault("works", []).append(
                {"id": work_id, "title": work["title"], "role": credit["role"]})

    for name in ("index.html", "person.html", "manifest.webmanifest"):
        shutil.copyfile(ROOT / name, output / name)
    (output / "css").mkdir(exist_ok=True)
    for name in ("lets-design-system.css", "people.css"):
        shutil.copyfile(ROOT / "css" / name, output / "css" / name)
    (output / "js").mkdir(exist_ok=True)
    for name in ("people-common.js", "people-atlas.js", "people-home.js", "people-search.js", "people-profile.js"):
        shutil.copyfile(ROOT / "js" / name, output / "js" / name)
    (output / "assets").mkdir(exist_ok=True)
    for name in ("people.svg", "curie.webp", "einstein.webp", "shakespeare.webp"):
        shutil.copyfile(ROOT / "assets" / name, output / "assets" / name)

    grouped = collections.defaultdict(dict)
    search = []
    for person_id, p in sorted(profiles.items()):
        grouped[bucket(person_id)][person_id] = p
        context = " ".join(dict.fromkeys(v for v in (
            p.get("primary_org"), p.get("primary_role"), *p.get("educations", []),
            *p.get("birth_places", []), p.get("country"), p.get("description")) if v))
        rank = min(500, p.get("sitelinks", 0)) + (1000 if person_id in editorial else 0)
        search.append([person_id, p["name"], p["category"], p.get("aliases") or [], context, rank])
    for shard, rows in sorted(grouped.items()):
        emit(output, f"data/profiles/{shard}.json", {"profiles": rows})
    emit(output, "data/search.json", search)
    emit(output, "data/profile-aliases.json", aliases)
    clusters = load(DATA / "people_clusters.json")
    public_clusters = {key: clusters[key] for key in ("generated_at", "alumni_clusters_total", "regional_clusters_total")}
    public_clusters["total_people"] = len(profiles)
    for key in ("alumni_clusters", "regional_clusters"):
        public_clusters[key] = []
        for cluster in clusters[key]:
            linked = {}
            for member in cluster["members"]:
                person_id = aliases.get(member["id"], member["id"])
                if person := profiles.get(person_id):
                    linked[person_id] = {"id": person_id, "name": person["name"]}
            public_clusters[key].append({"cluster": cluster["cluster"], "count": cluster["count"],
                                         "members": list(linked.values())})
    emit(output, "data/people_clusters.json", public_clusters)
    observed = load(DATA / "observability" / "latest.json")
    checked = load(DATA / "collection_health_pulse.json")
    trending = load(DATA / "trending_people.json") if (DATA / "trending_people.json").exists() else []
    emit(output, "data/trending_people.json", trending)
    meta = {
        "schema": 1, "commit": commit, "observed_at": observed.get("observed_at") or checked["last_checked_kst"],
        "counts": {"profiles": len(profiles), "legacy_shard_records": existing_shard_count,
                   "source_records": checked["total_people_indexed"], "works": len(works)},
        "categories": CATEGORIES,
        "featured": [profiles[pid] for pid, entry in editorial.items() if entry.get("featured")],
        "trending": trending,
        "works": [{"id": w["id"], "title": w["title"], "year": w["year"]} for w in works],
    }
    private_api = external(os.environ.get("PEOPLE_PRIVATE_API", "").rstrip("/"))
    if private_api:
        meta["private_api"] = private_api
    emit(output, "data/site.json", meta)
    emit(output, "data/feed/people.public.v1.json", newsboard_feed(profiles, commit))
    publication = {**observed, "commit": commit}
    publication["counts"] = {**observed["counts"], "public_profiles": len(profiles), "public_works": len(works)}
    publication["stages"] = {**observed.get("stages", {}), "publish": {"status": "artifact_built", "artifact": True}}
    publication["stages"]["quality"] = {"status": "recorded", "detail": "See publication validation in GitHub Actions"}
    emit(output, "data/observability/latest.json", publication)
    (output / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        '<url><loc>https://pyw31337.github.io/people/</loc></url>\n' +
        "".join(f'<url><loc>https://pyw31337.github.io/people/person.html?id={p["id"]}</loc></url>\n'
                for p in meta["featured"]) + "</urlset>\n", encoding="utf-8")
    print(f"{len(profiles):,} searchable profiles, {len(aliases)} redirects, {len(works)} sourced works, "
          f"{withheld} private-tier rows withheld")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="_site", type=Path)
    parser.add_argument("--commit", default=os.environ.get("GITHUB_SHA"))
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT or output.is_relative_to(DATA) or output in ROOT.parents:
        parser.error("Choose a separate output directory")
    if output.exists() and any(output.iterdir()):
        parser.error("The output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    commit = args.commit or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not re.fullmatch(r"[a-f0-9]{7,64}", commit):
        parser.error("Expected a Git commit hash")
    build(output, commit)


if __name__ == "__main__":
    main()
