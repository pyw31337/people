"""Build `data/trending_people.json` from counted 뉴스보드 archive records.

Every number in the file is counted from the newsboard's daily archive
(`https://pyw31337.github.io/news/data/archive/YYYY-MM-DD.json`); nothing is
typed in by hand and nothing is scaled from a constant (RULE #75):

* a person is matched to an issue cluster when a published Wikidata-backed
  profile's exact Korean Wikipedia title appears in the cluster's title,
  lead, summary or source headlines, or in the entities 뉴스보드 extracted for
  it (same matching as the home spotlight, `update_portal_spotlight.Lookup`);
* the daily value is the sum of the matched clusters' `mentions` — the number
  of articles 뉴스보드 itself grouped into that cluster — each cluster counted
  once per person per day;
* `sparkline` is that daily value for the last WINDOW days, oldest first, with
  `null` on a day the archive has no file for (never a filler zero);
* `change_rate` compares the last 7 days with the 7 days before them;
* `trend_score` is the person's 7-day total as a share of the top person's
  7-day total (0–100), so it is a rescaling of counts, not an opinion.

Each entry carries `measured_at` and `source` so a reader (and 렛츠로's
cross-validation) can trace it back to the archive files that were counted.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_portal_spotlight import (  # noqa: E402
    DESC_FIELD, FIELD_RANK, FIELDS, KST, SPACE, Lookup, field_of_text, http_json, name_mentioned, people_from_dir, tidy,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "trending_people.json"
WALL_OUTPUT = ROOT / "data" / "hero_wall.json"
WALL_SIZE = 160
HOLDINGS = ROOT / "data" / "capital_holdings.json"
ARCHIVE = "https://pyw31337.github.io/news/data/archive/"
ARCHIVE_INDEX = ARCHIVE + "index.json"
NEWS_LABEL = "렛츠뉴스 · 뉴스보드 일별 아카이브"
WINDOW = 28
RECENT = 7
TOP = 12
HANGUL = re.compile(r"[\uac00-\ud7a3]")


def clean(text) -> str:
    return SPACE.sub(" ", str(text or "")).strip()


def cluster_texts(cluster: dict) -> list[str]:
    texts = [clean(cluster.get("title")), clean(cluster.get("lead"))]
    texts += [clean(s) for s in cluster.get("summary") or [] if isinstance(s, str)]
    texts += [clean(s.get("title")) for s in cluster.get("sources") or [] if isinstance(s, dict)]
    return [t for t in texts if t]


def starts_word(text: str, name: str) -> bool:
    """The name occurs where a word starts (「국정운영」 does not name 정운영)."""
    start = text.find(name)
    while start != -1:
        if start == 0 or not HANGUL.match(text[start - 1]):
            return True
        start = text.find(name, start + 1)
    return False


def people_in(cluster: dict, lookup: Lookup) -> list[dict]:
    """Published people this cluster names: the profile's own name, written as a word.

    `lookup.named` resolves a name to the profile whose Korean Wikipedia title is
    exactly that name; the profile's display name must also be that name, so the
    city in 「세종 중학교」 is not credited to 조선 세종 (title 「세종」).
    """
    found: dict[str, dict] = {}
    names: list[str] = []
    for text in cluster_texts(cluster):
        names += [name for name in lookup.names_in(text) if starts_word(text, name)]
    names += [clean(e) for e in cluster.get("entities") or [] if clean(e)]
    for name in names:
        for entry in lookup.named(name):
            if entry["name"] == name:
                found.setdefault(entry["id"], entry)
    return list(found.values())


def field_words(text: str) -> set[str]:
    """제목·본문에 분야를 가리키는 말이 있는 분야들(배우자·시장경제는 직업이 아니다)."""
    value = text.replace("배우자", "").replace("시장경제", "")
    return {code for code, words in DESC_FIELD if any(word in value for word in words)}


def person_field(person: dict) -> str:
    return person["category"] if person["category"] in FIELD_RANK else (
        field_of_text(person["description"] + " " + " ".join(person["occupations"])) or "public")


def person_fields(person: dict) -> set[str]:
    """이 사람의 분야 전부. 사격 선수 출신 국회의원은 스포츠이면서 정치다."""
    return {person_field(person)} | field_words(person["description"] + " " + " ".join(person["occupations"]))


def shared_names(people: list[dict], holdings: Path = HOLDINGS) -> set[str]:
    """다른 사람과 나눠 쓰는 이름. 공개 프로필의 생년과 DART 공시의 임원·주주 이름으로 가린다.

    2026-12-24: 네이버 최수연 대표 기사가 이름이 같은 펜싱 선수의 카드로 홈에 올랐다. 위키백과 문서 제목이
    이름과 같다는 것만으로는 그 사람이라고 할 수 없다. 원장에는 한 사람이 여러 번 들어 있기도 하므로
    생년이 서로 다를 때만 다른 사람으로 센다.
    """
    births: dict[str, set[str]] = collections.defaultdict(set)
    for person in people:
        if name := clean(person.get("name")):
            births[name].add(str(person.get("birth_date") or "")[:4])
    out = {name for name, years in births.items() if len(years - {""}) > 1}
    try:
        companies = json.loads(holdings.read_text(encoding="utf-8")).get("companies") or {}
    except (OSError, ValueError):
        companies = {}
    return out | {clean(row.get("name")) for company in companies.values() for row in company.get("top") or []} & set(births)


CIVIC = {"politics", "legal", "public"}   # 정치·사법 기사는 서로 섞여 쓰인다


def field_vote(cluster: dict, person: dict) -> int:
    """이 기사가 그 사람의 분야를 말하면 1, 다른 분야만 말하면 -1, 분야를 알 수 없으면 0."""
    texts = [clean(cluster.get("title"))] + [t for t in cluster_texts(cluster) if person["name"] in t]
    fields, own = field_words(" ".join(texts)), person_fields(person)
    if own & CIVIC:
        own |= CIVIC
    return 0 if not fields else 1 if fields & own else -1


def drop_namesakes(per_day: dict[str, dict], lookup: Lookup, shared: set[str], log=print) -> None:
    """이름을 나눠 쓰는 사람인데 기간 안 기사가 주로 다른 분야 이야기면, 그 기사들은 다른 사람 것으로 보고 뺀다."""
    votes: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for tally in per_day.values():
        for pid, row in tally.items():
            votes[pid].update(r["vote"] for r in row["rows"])
    for pid, count in votes.items():
        person = lookup.by_id[pid]
        if person["name"] not in shared or count[-1] <= count[1]:
            continue
        log(f"trending: {person['name']}({person['description'][:20]}) — 동명이인으로 보이는 기사 {count[-1]}건 제외")
        for date in list(per_day):
            row = per_day[date].get(pid)
            if not row:
                continue
            row["rows"] = [r for r in row["rows"] if r["vote"] >= 0]
            row["articles"], row["clusters"] = sum(r["articles"] for r in row["rows"]), len(row["rows"])
            if not row["rows"]:
                del per_day[date][pid]


def names_person(title: str, person: dict) -> bool:
    """제목에 이 사람 이름이 낱말로 적혀 있다. 외국인은 성만 적는 관행을 따른다(도널드 트럼프 → 트럼프)."""
    parts = person["name"].split()
    names = [person["name"]] + ([parts[-1]] if len(parts) > 1 and len(parts[-1]) >= 3 else [])
    return any(name_mentioned(title, name) for name in names)


def headline_naming(cluster: dict, person: dict) -> dict | None:
    """이 사람 이름이 적힌 제목과 그 기사 주소. 묶음 대표 제목에 없으면 묶음 안의 기사 제목에서 찾는다."""
    for row in [cluster, *(s for s in cluster.get("sources") or [] if isinstance(s, dict))]:
        if names_person(title := clean(row.get("title")), person):
            return {"title": title, "url": row.get("url") or ""}
    return None


def outlets_of(cluster: dict) -> set[str]:
    presses = {clean(cluster.get("press"))}
    presses |= {clean(s.get("press")) for s in cluster.get("sources") or [] if isinstance(s, dict)}
    return {p for p in presses if p}


def count_day(day: dict, lookup: Lookup) -> dict[str, dict]:
    """person id → {articles, clusters, outlets, rows} for one archive day."""
    tally: dict[str, dict] = {}
    seen: set[tuple[str, str]] = set()
    for kind in ("issues", "more"):
        for cluster in day.get(kind) or []:
            key = str(cluster.get("id") or cluster.get("url") or cluster.get("title"))
            articles = int(cluster.get("mentions") or len(cluster.get("sources") or []) or 1)
            for entry in people_in(cluster, lookup):
                if (entry["id"], key) in seen:
                    continue
                seen.add((entry["id"], key))
                row = tally.setdefault(entry["id"], {"articles": 0, "clusters": 0, "outlets": set(), "rows": []})
                row["articles"] += articles
                row["clusters"] += 1
                row["outlets"] |= outlets_of(cluster)
                row["rows"].append({
                    "title": clean(cluster.get("title")),
                    "url": cluster.get("url") or "",
                    "press": clean(cluster.get("press")),
                    "articles": articles,
                    "vote": field_vote(cluster, entry),
                    "named": headline_naming(cluster, entry),
                    "keywords": [clean(k) for k in cluster.get("keywords") or [] if clean(k)],
                })
    return tally


def fetch_days(dates: list[str], log) -> tuple[dict[str, dict], list[str]]:
    days, missing = {}, []
    for date in dates:
        try:
            days[date] = http_json(ARCHIVE + date + ".json")
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
            log(f"trending: archive {date} unavailable ({error})")
            missing.append(date)
    return days, missing


def change(recent: int, prior: int) -> tuple[str, str]:
    if prior == 0:
        return ("신규", "new") if recent else ("0%", "flat")
    rate = (recent - prior) / prior * 100
    direction = "up" if rate > 0 else "down" if rate < 0 else "flat"
    return f"{rate:+.1f}%", direction


def build(people: list[dict], log=print, wall_out: list | None = None) -> list[dict]:
    lookup = Lookup(people)
    index = http_json(ARCHIVE_INDEX)
    published = sorted({str(d) for d in index if isinstance(d, str)})
    if not published:
        raise ValueError("archive index is empty")
    end = dt.date.fromisoformat(published[-1])
    calendar = [(end - dt.timedelta(days=offset)).isoformat() for offset in range(WINDOW - 1, -1, -1)]
    wanted = [d for d in calendar if d in set(published)]
    days, failed = fetch_days(wanted, log)
    absent = [d for d in calendar if d not in days]
    if not days:
        raise ValueError("no archive day could be read")

    shared = shared_names(people)
    per_day = {date: count_day(day, lookup) for date, day in days.items()}
    drop_namesakes(per_day, lookup, shared, log)
    measured_at = dt.datetime.now(KST).isoformat(timespec="seconds")
    latest_update = max((clean(d.get("updated")) for d in days.values()), default="")
    recent_days = calendar[-RECENT:]
    prior_days = calendar[-2 * RECENT:-RECENT]

    matched = {pid for tally in per_day.values() for pid in tally}
    recent_total = {pid: sum(per_day.get(d, {}).get(pid, {}).get("articles", 0) for d in recent_days) for pid in matched}
    ranked = sorted((pid for pid in recent_total if recent_total[pid] > 0),
                    key=lambda pid: (-recent_total[pid], pid))[:TOP]
    if not ranked:
        return []
    top_total = recent_total[ranked[0]]

    if wall_out is not None:
        # 홈 상단 인물 벽: 최근 28일 보도에 이름이 오른 사람 가운데 사진이 있는 사람. 홈은 이 풀에서 방문마다 무작위로 고른다.
        total = {pid: sum(per_day[d].get(pid, {}).get("articles", 0) for d in per_day) for pid in {p for t in per_day.values() for p in t}}
        for pid in sorted(total, key=lambda p: (-total[p], p)):
            person = lookup.by_id[pid]
            if not person.get("photo_url") or total[pid] <= 0:
                continue
            # 카드에 붙는 제목은 그 사람 이름이 실제로 적힌 가장 최근 것이어야 한다. 하나도 없으면 벽에 올리지 않는다.
            named = [(d, r["named"]) for d in calendar if d in per_day for r in per_day[d].get(pid, {}).get("rows", [])
                     if r["named"]]
            if not named:
                continue
            last, row = named[-1]
            field = person_field(person)
            wall_out.append({"id": pid, "name": person["name"], "role": tidy(person["description"], 40),
                             "category": field, "category_kr": dict(FIELDS).get(field, ""), "photo_url": person["photo_url"],
                             "articles_28d": total[pid], "last_date": last,
                             "why": row["title"], "why_url": row["url"]})
            if len(wall_out) >= WALL_SIZE:
                break

    source = {
        "label": NEWS_LABEL,
        "url": "https://pyw31337.github.io/news/",
        "archive_index": ARCHIVE_INDEX,
        "archive_pattern": ARCHIVE + "YYYY-MM-DD.json",
        "window_start": calendar[0],
        "window_end": calendar[-1],
        "days_counted": sorted(days),
        "days_without_archive": absent,
        "days_fetch_failed": failed,
        "archive_updated_at": latest_update,
        "method": ("일별 아카이브의 이슈 클러스터(issues·more) 중 제목·리드·요약·출처 제목·추출 인물명에 "
                   "인물의 위키백과 표제어가 정확히 나온 클러스터의 기사 수(mentions) 합계. "
                   "trend_score는 최근 7일 합계를 1위 인물 합계 대비 0–100으로 환산, "
                   "change_rate는 최근 7일 대 직전 7일 비교."),
    }

    entries = []
    for rank, pid in enumerate(ranked, 1):
        person = lookup.by_id[pid]
        # same field rule as the home spotlight (Desk.field_for)
        field = person_field(person)
        series = [per_day[d].get(pid, {}).get("articles", 0) if d in per_day else None for d in calendar]
        recent = recent_total[pid]
        prior = sum(per_day.get(d, {}).get(pid, {}).get("articles", 0) for d in prior_days)
        rate, direction = change(recent, prior)
        rows_recent = [(d, r) for d in recent_days if d in per_day for r in per_day[d].get(pid, {}).get("rows", [])]
        latest_date, latest = rows_recent[-1]
        peak_date = max((d for d in calendar if series[calendar.index(d)]), key=lambda d: (series[calendar.index(d)], d))
        peak_row = max(per_day[peak_date][pid]["rows"], key=lambda r: r["articles"])
        keywords = collections.Counter(k for _, r in rows_recent for k in r["keywords"] if k not in person["name"])
        outlets = set().union(*(per_day[d][pid]["outlets"] for d in recent_days if d in per_day and pid in per_day[d]))
        clusters = sum(per_day.get(d, {}).get(pid, {}).get("clusters", 0) for d in recent_days)
        entries.append({
            "id": pid,
            "name": person["name"],
            "category": field,
            "category_kr": dict(FIELDS).get(field, ""),
            "role": tidy(person["description"], 60),
            "rank": rank,
            "trend_score": round(recent / top_total * 100),
            "change_rate": rate,
            "change_dir": direction,
            "why_hot": latest["title"],
            "why_url": latest["url"],
            "why_press": latest["press"],
            "why_date": latest_date,
            "tags": ["#" + k for k, _ in keywords.most_common(5)],
            "sparkline": series,
            "sparkline_dates": calendar,
            "peak_event": peak_row["title"],
            "peak_date": peak_date,
            "peak_url": peak_row["url"],
            "metrics": {
                "news_articles_7d": recent,
                "news_articles_prev_7d": prior,
                "issue_clusters_7d": clusters,
                "outlets_7d": len(outlets),
            },
            "photo_url": person["photo_url"],
            "measured_at": measured_at,
            "source": source,
        })
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--site", type=Path, default=ROOT,
                        help="directory whose data/profiles/*.json holds published profiles (default: repo root)")
    parser.add_argument("--print", dest="show", action="store_true", help="print instead of writing")
    args = parser.parse_args()

    people = people_from_dir(args.site)
    if not people:
        print(f"{args.site}/data/profiles has no profiles", file=sys.stderr)
        return 2
    try:
        wall = []
        entries = build(people, wall_out=wall)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
        print(f"trending: archive unavailable ({error}); keeping the existing file", file=sys.stderr)
        return 1
    if not entries:
        print("trending: nobody was named in the window; keeping the existing file", file=sys.stderr)
        return 1
    # one person per line: a daily refresh shows up as one changed line per person
    payload = "[\n" + ",\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n]\n"
    if args.show:
        print(payload)
    else:
        args.output.write_text(payload, encoding="utf-8")
        if wall:
            WALL_OUTPUT.write_text(json.dumps({"schema": 1, "measured_at": entries[0]["measured_at"], "window_end": entries[0]["source"]["window_end"],
                                                "source": NEWS_LABEL, "people": wall}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"wrote {WALL_OUTPUT} — {len(wall)}명(사진 있는 최근 28일 보도 인물)")
        head = entries[0]
        print(f"wrote {args.output} — {len(entries)}명 · 1위 {head['name']} "
              f"{head['metrics']['news_articles_7d']}건/7일 · window {head['source']['window_start']}~"
              f"{head['source']['window_end']} · {len(head['source']['days_counted'])}일 집계")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
