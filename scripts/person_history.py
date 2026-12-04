"""Build sourced public timelines without joining people by name."""
from collections import Counter
from datetime import date
import re
from urllib.parse import urlsplit

KINDS = {
    "positions": "career", "primary_role": "career", "primary_org": "career", "teams": "career",
    "occupations": "career", "educations": "career", "degrees": "career",
    "awards": "works", "notable_works": "works",
}
VERIFY_METHODS = {"wikidata_orcid", "wikidata_openalex"}


def evidence_key(entry):
    return tuple(entry.get(key) for key in ("field", "value", "url", "start_date", "end_date", "point_date"))


def valid_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value):
        return False
    try:
        date.fromisoformat((value + "-01-01")[:10])
    except ValueError:
        return False
    return True


def source(site, entry):
    return {"publisher": str(entry.get("publisher", "")).strip(), "url": site,
            "kind": entry.get("kind", "secondary")}


def timeline(profile, reports, curated, researcher, external, speeches=()):
    records = {}
    urls = set()

    def add(key, title, kind, day, sources, **details):
        if not title or not valid_date(day):
            return
        clean = {}
        for entry in sources:
            if (url := external(entry.get("url"))) and entry.get("publisher"):
                clean[url] = source(url, entry)
        if not clean:
            return
        row = records.setdefault(key, {"kind": kind, "date": day, "title": title, **details, "sources": {}})
        row["sources"].update(clean)
        urls.update(clean)

    replacements = {tuple(row["statement"]): index for index, row in enumerate(curated) if row.get("statement")}
    supporting = {}
    for entry in profile.get("field_evidence", []):
        field = entry.get("field")
        if field not in KINDS:
            continue
        value = entry.get("value")
        start, end, point = (entry.get(key) for key in ("start_date", "end_date", "point_date"))
        dates = {key: stamp for key, stamp in (("start", start), ("end", end), ("point", point)) if valid_date(stamp)}
        if dates.get("end", "9999") < dates.get("start", ""):
            continue
        day = dates.get("start") or dates.get("end") or dates.get("point")
        if (field, entry.get("value_qid"), day) in replacements:
            index = replacements[(field, entry.get("value_qid"), day)]
            supporting.setdefault(index, []).append(entry)
            continue
        add(("statement", field, entry.get("value_qid") or value, start, end, point),
            value, KINDS[field], day, [entry], field=field, **dates)

    for work in profile.get("works", []):
        release = work.get("release_date")
        stamp = release if valid_date(release) else str(work["year"])
        sources = [{"url": work["source_url"], "publisher": work["source"], "kind": "institution"}]
        if proof := work.get("confirmed_source"):
            sources.append({"url": proof["url"], "publisher": proof["title"], "kind": "institution"})
        if release and work.get("release_source_url"):
            sources.append({"url": work["release_source_url"], "publisher": "KOBIS 국내 개봉 기록", "kind": "institution"})
        add(("work", work["id"]), work["title"], "works", stamp, sources,
            detail=work["role"], work_id=work["id"], date_role="domestic_release" if stamp == release else None)

    for activity in profile.get("activities", []):
        add(("activity", activity.get("record_id") or activity["url"]), activity["title"], "activity",
            activity.get("date"), [{**activity, "kind": "institution"}], detail=activity.get("role"))

    editorial_urls = set()
    for index, row in enumerate(curated):
        if row.get("kind") not in {"activity", "career", "quote", "works"}:
            raise ValueError(f"Invalid curated history kind for {profile['id']}")
        title = row["title"]
        identity = title.replace(" 공동 수상", " 수상") if title.startswith("노벨 ") else title
        add(("curated", row["kind"], row["date"], identity, row.get("detail") if not title.startswith("노벨 ") else ""),
            title, row["kind"], row["date"], [*supporting.get(index, []), *row["sources"]],
            detail=row.get("detail"), quote=row.get("quote"), primary_quote=bool(row.get("quote")),
            cross_checked=bool(row.get("cross_checked")))
        if row["kind"] == "quote":
            editorial_urls.update(entry["url"] for entry in row["sources"])

    for row in speeches:
        url = row["sources"][0]["url"]
        if url not in editorial_urls:
            add(("speech", url), row["title"], "speech", row["date"], row["sources"],
                detail="연설문 등록일 기준")

    for row in reports:
        if row.get("kind") in {"report", "quote"}:
            add(("news", row["kind"], row["date"], row.get("quote") or row["title"]), row["title"],
                row["kind"], row["date"], row["sources"], quote=row.get("quote"), date_role=row.get("date_role"))

    author = (researcher or {}).get("openalex") or {}
    if author.get("verify_method") in VERIFY_METHODS and external(author.get("openalex_id")):
        for row in author.get("publications", []):
            if row["url"].startswith("https://doi.org/10."):
                add(("research", row["url"]), row["title"], "research", row["date"],
                    [{"url": row["url"], "publisher": "DOI 논문 원문"}, {"url": author["openalex_id"], "publisher": "OpenAlex 저자"}])

    rows = sorted(records.values(), key=lambda row: (row["date"], row["title"]), reverse=True)
    for row in rows:
        row["sources"] = list(row["sources"].values())
        row["source_domains"] = len({
            urlsplit(entry["url"]).hostname.removeprefix("www.") for entry in row["sources"]
            if urlsplit(entry["url"]).hostname not in {"news.google.com", "doi.org"}
        })
        if row.get("cross_checked") and row["source_domains"] < 2:
            raise ValueError("Cross-checked history record needs two source domains")
    return rows, {"count": len(rows), "kinds": dict(Counter(row["kind"] for row in rows)), "source_count": len(urls),
                  "multiple_domains": sum(row["source_domains"] > 1 for row in rows),
                  "cross_checked": sum(bool(row.get("cross_checked")) for row in rows)}
