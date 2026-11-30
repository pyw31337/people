"""Validate profile referential integrity and the public output boundary."""
import json
import sys
from pathlib import Path

from build_public_site import bucket, is_private


def verify(root):
    def read(path):
        return json.loads((root / path).read_text(encoding="utf-8"))

    def check(condition, message):
        if not condition:
            raise ValueError(message)

    profiles = {}
    for path in (root / "data/profiles").glob("*.json"):
        for key, profile in read(path.relative_to(root))["profiles"].items():
            check(key not in profiles and bucket(key) == path.stem and key == profile["id"], f"Misplaced or duplicate ID: {key}")
            check("photo_url" not in profile or not any(host in profile["photo_url"] for host in ("placehold.co", "unsplash.com")), f"Unverified photo: {key}")
            check(not ({"assets", "tax", "tax_delinquency", "crime", "criminal_record"} & profile.keys()), f"Sensitive unverified fields: {key}")
            check(not is_private(key, profile), f"Private-tier profile published: {key}")
            profiles[key] = profile
    meta = read("data/site.json")
    indexed = set()
    for pid, name, category, *_ in read("data/search.json"):
        check(pid not in indexed and pid in profiles, f"Missing or duplicate detail link: {pid}")
        check(profiles[pid]["name"] == name and profiles[pid]["category"] == category, f"Inconsistent search row: {pid}")
        indexed.add(pid)
    check(len(indexed) == len(profiles) == meta["counts"]["profiles"], "Published count differs from the search index")
    aliases = read("data/profile-aliases.json")
    for legacy, pid in aliases.items():
        check(pid in profiles and legacy not in profiles, f"Invalid legacy ID redirect: {legacy}")
    for row in meta["featured"]:
        photo = row.get("photo_url", "")
        valid_photo = photo.startswith("https://") or (photo and (root / photo).is_file())
        check(row["id"] in profiles and valid_photo, f"Featured item unavailable: {row['id']}")
    clusters = read("data/people_clusters.json")
    for group in ("alumni_clusters", "regional_clusters"):
        for cluster in clusters[group]:
            for member in cluster["members"]:
                check(member["id"] in profiles, f"Invalid related profile: {member['id']}")
    work_paths = set()
    for work in meta["works"]:
        path = "data/works/" + work["id"] + ".json"
        work_paths.add(path)
        for row in read(path)["credits"]:
            check(any(w["id"] == work["id"] for w in profiles[row["id"]]["works"]), f"Credit mismatch: {row['id']}")
    check(len(work_paths) == meta["counts"]["works"], "Published work count mismatch")
    public = {str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()}
    expected = {"index.html", "person.html", "manifest.webmanifest", "sitemap.xml", "assets/people.svg",
                "assets/curie.webp", "assets/einstein.webp", "assets/shakespeare.webp",
                "css/lets-design-system.css", "css/people.css", "js/people-common.js", "js/people-atlas.js", "js/people-home.js",
                "js/people-search.js", "js/people-profile.js", "data/site.json", "data/search.json",
                "data/profile-aliases.json", "data/observability/latest.json", "data/people_clusters.json",
                "data/trending_people.json"}
    expected.update(f"data/profiles/{i:02x}.json" for i in range(64))
    expected.update(work_paths)
    feed = read("data/feed/people.public.v1.json")
    check(feed["contract"] == "people.public.v1" and feed["count"] == len(feed["people"]), "Invalid NewsBoard feed")
    for row in feed["people"]:
        check(row["id"] in profiles and "birth_date" not in row and "death_date" not in row, f"Invalid feed row: {row['id']}")
    if "private_api" in meta:
        check(meta["private_api"].startswith("https://"), "Private API must use HTTPS")
    expected.add("data/feed/people.public.v1.json")
    check(public == expected, f"Unexpected publication files: {public ^ expected}")
    print(f"Verified {len(indexed):,} search links, {len(aliases)} aliases and the public file list")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
