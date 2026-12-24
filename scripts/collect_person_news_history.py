#!/usr/bin/env python3
"""인물별 ① 사망 당시 보도(왜·언제·어떻게) ② 화제도 높았던 보도 타임라인을 구글뉴스 RSS 기간 검색으로 모은다.

저장: data/news_history/<인물id>.json  {id,name,death:{date,items[],causes[]}, hot:[{d,title,press,url,heat,articles}], checked}
담는 것: 제목·언론사·날짜·링크(구글뉴스 주소 그대로). 본문은 담지 않는다. 추측하지 않는다 — 사인은 제목에 실제로 쓰인 표현만 센다.
화제도: 같은 사건을 다룬 기사(제목 단어가 겹치는 묶음)를 낸 서로 다른 언론사 수. 5년 단위 창마다 가장 큰 묶음 하나(3개 사 이상)만 올린다.
  지금 보도에 자주 오르는 인물(data/hero_wall.json)은 먼저, 한 해씩 나눠 찾아 해마다 큰 묶음 셋(2개 사 이상)까지 싣는다(schema 2).
동명이인: 이름이 렛츠피플에서 한 사람뿐(검색 색인 exact 가 1건)인 경우만 받는다.
외부 의존 지점: news.google.com RSS(요청 사이 1.5초, 실패는 건너뛰고 다음 실행에서 이어감 — RULE #79). 하루 --limit 명.
  python3 scripts/collect_person_news_history.py --profiles <빌드된 data/profiles 폴더> [--limit 80] [--rss-fixture FILE]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.parse
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_trending_people import shared_names  # noqa: E402
OUT = ROOT / "data" / "news_history"
STATE = OUT / "_state.json"
RSS = "https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko"
UA = "Mozilla/5.0 (compatible; LetsPeopleNewsHistory/1.0)"
DEATH_WORDS = "(사망 OR 별세 OR 숨져 OR 타계 OR 숨진 OR 서거 OR 부고)"
CAUSES = [("암·투병", r"암\b|투병|항암|종양"), ("심장·심정지", r"심장|심정지|심근|심부전"), ("교통사고", r"교통사고|차량|추돌"),
          ("극단적 선택 보도", r"극단적 선택|스스로 목숨|숨진 채 발견|자살"), ("노환", r"노환|고령|천수"), ("폐렴·감염", r"폐렴|패혈증|감염|코로나|확진"),
          ("뇌 질환", r"뇌출혈|뇌경색|뇌졸중|뇌사"), ("사고", r"사고|추락|익사|화재|폭발"), ("피살·사건", r"피살|살해|총격|암살|테러|흉기"),
          ("지병·병환", r"지병|병환|투병|합병증|악화")]
MIN_YEAR = 2005


def parse_rss(text):
    out = []
    for block in re.findall(r"<item>(.*?)</item>", text, re.S):
        title = re.search(r"<title>(.*?)</title>", block, re.S)
        link = re.search(r"<link>(.*?)</link>", block, re.S)
        pub = re.search(r"<pubDate>(.*?)</pubDate>", block, re.S)
        if not (title and link and pub):
            continue
        raw = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", title.group(1))).strip()
        head, _, press = raw.rpartition(" - ")
        try:
            day = parsedate_to_datetime(pub.group(1)).date().isoformat()
        except (TypeError, ValueError):
            continue
        out.append({"title": head or raw, "press": press if head else "", "d": day, "url": html.unescape(link.group(1)).strip()})
    return out


def fetch(query, fixture=None):
    if fixture:
        return parse_rss(Path(fixture).read_text(encoding="utf-8"))
    request = Request(RSS.format(q=urllib.parse.quote(query)), headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                return parse_rss(response.read().decode("utf-8", "replace"))
        except OSError:
            time.sleep(3 * (attempt + 1))
    return None


def tokens(title, name):
    """한국어는 조사·어미가 붙어 단어가 달라지므로 글자 2개 조각(바이그램)으로 비교한다."""
    text = re.sub(r"[^가-힣A-Za-z0-9]", "", title.replace(name, ""))
    return {text[i:i + 2] for i in range(len(text) - 1)}


def clusters(items, name):
    """제목 단어가 많이 겹치는 기사끼리 묶고, 묶음마다 서로 다른 언론사 수를 센다."""
    groups = []
    for item in sorted(items, key=lambda i: i["d"]):
        toks = tokens(item["title"], name)
        if not toks:
            continue
        for g in groups:
            if len(toks & g["toks"]) / len(toks | g["toks"]) >= 0.15 and abs((date.fromisoformat(item["d"]) - date.fromisoformat(g["first"]["d"])).days) <= 14:
                g["items"].append(item)
                g["toks"] |= toks
                break
        else:
            groups.append({"first": item, "items": [item], "toks": set(toks)})
    for g in groups:
        g["heat"] = len({i["press"] or i["url"] for i in g["items"]})
    return groups


def hot_timeline(name, items, span=5, keep=1, least=3):
    """span 년 창마다 가장 많은 언론사가 다룬 묶음 keep 개(least 개 사 이상)."""
    named = [i for i in items if name in i["title"]]
    by_window = {}
    for g in clusters(named, name):
        by_window.setdefault(int(g["first"]["d"][:4]) // span, []).append(g)
    events = []
    for _, groups in sorted(by_window.items()):
        for best in sorted(groups, key=lambda g: (-g["heat"], -len(g["items"]), g["first"]["d"]))[:keep]:
            if best["heat"] < least:
                break
            f = best["first"]
            events.append({"d": f["d"], "title": f["title"], "press": f["press"], "url": f["url"], "heat": best["heat"], "articles": len(best["items"])})
    return events


def death_block(name, death_date, items):
    d0 = date.fromisoformat(death_date)
    window = [i for i in items if name in i["title"] and re.search(r"사망|별세|숨져|타계|숨진|서거|부고|영면|운명", i["title"])
              and d0 - timedelta(days=2) <= date.fromisoformat(i["d"]) <= d0 + timedelta(days=10)]
    window.sort(key=lambda i: i["d"])
    causes = []
    for label, pattern in CAUSES:
        n = sum(1 for i in window if re.search(pattern, i["title"]))
        if n:
            causes.append({"label": label, "titles": n})
    causes.sort(key=lambda c: -c["titles"])
    return {"date": death_date, "items": window[:8], "causes": causes[:4]}


def process(person, fixture=None, sleep=1.5):
    name, pid = person["name"], person["id"]
    span = 1 if person.get("yearly") else 5
    doc = {"schema": 2 if span == 1 else 1, "id": pid, "name": name, "checked": date.today().isoformat()}
    ok = True
    dd = person.get("death_date") or ""
    try:  # 위키 원장에 1950-00-00·2020-02-30 같은 존재하지 않는 날짜가 섞여 있어 전체 실행이 죽은 적이 있다
        d0 = date.fromisoformat(dd) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", dd) else None
    except ValueError:
        d0 = None
    if d0 and d0.year >= MIN_YEAR:
        q = f'"{name}" {DEATH_WORDS} after:{(d0 - timedelta(days=2)).isoformat()} before:{(d0 + timedelta(days=10)).isoformat()}'
        got = fetch(q, fixture)
        ok &= got is not None
        doc["death"] = death_block(name, dd, got or [])
        time.sleep(0 if fixture else sleep)
    hot = []
    start = max(MIN_YEAR, int((person.get("birth_date") or "1990")[:4]) + 18)
    end = int(dd[:4]) if dd[:4].isdigit() else date.today().year
    for y in range(start - start % span, end + 1, span):
        a, b = max(date(y, 1, 1), date(MIN_YEAR, 1, 1)), min(date(y + span, 1, 1), date.today() + timedelta(days=1))
        if a >= b:
            continue
        got = fetch(f'"{name}" after:{a.isoformat()} before:{b.isoformat()}', fixture)
        ok &= got is not None
        hot.extend(got or [])
        time.sleep(0 if fixture else sleep)
    doc["hot"] = hot_timeline(name, hot, 1, 3, 2) if span == 1 else hot_timeline(name, hot)[:12]
    return doc, ok


def load_people(profiles_dir):
    people = []
    for path in sorted(Path(profiles_dir).glob("*.json")):
        for key, row in json.loads(path.read_text(encoding="utf-8")).get("profiles", {}).items():
            if row.get("name") and key.startswith("wd-"):
                people.append({"id": key, "name": row["name"], "death_date": row.get("death_date") or "", "birth_date": row.get("birth_date") or "",
                               "linked": bool(row.get("newsboard"))})
    names = {}
    for p in people:
        names[p["name"]] = names.get(p["name"], 0) + 1
    return [p for p in people if names[p["name"]] == 1 and len(p["name"]) >= 2]


def on_the_news(people):
    """지금 보도에 자주 오르는 인물 → 순서. 같은 이름의 다른 사람이 알려져 있으면 이름 검색을 쓰지 않는다."""
    path = ROOT / "data" / "hero_wall.json"
    if not path.exists():
        return {}
    shared = shared_names(people)
    rows = sorted(json.loads(path.read_text(encoding="utf-8")).get("people", []), key=lambda r: -r.get("articles_28d", 0))
    known = {p["id"] for p in people if p["name"] not in shared}
    return {row["id"]: i for i, row in enumerate(rows) if row["id"] in known}


def priority(person):
    dd = person["death_date"]
    recent_death = re.fullmatch(r"\d{4}-\d{2}-\d{2}", dd) and int(dd[:4]) >= MIN_YEAR
    return (0 if recent_death else 1 if person["linked"] else 2, person["id"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profiles", required=True)
    parser.add_argument("--limit", type=int, default=80)
    parser.add_argument("--yearly", type=int, default=30, help="해마다 나눠 찾을 화제 인물 수")
    parser.add_argument("--rss-fixture")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"done": {}}
    people = load_people(args.profiles)
    news = on_the_news(people)
    yearly = state.setdefault("yearly", {})
    first = [{**p, "yearly": True} for p in sorted(people, key=lambda p: news.get(p["id"], 10**9)) if p["id"] in news and p["id"] not in yearly][: args.yearly]
    chosen = {p["id"] for p in first}
    todo = (first + [p for p in sorted(people, key=priority) if p["id"] not in state["done"] and p["id"] not in chosen])[: args.limit]
    wrote = failed = 0
    for person in todo:
        doc, ok = process(person, args.rss_fixture)
        if not ok:
            failed += 1
            if failed >= 5:
                print("5 consecutive-ish failures; stopping, will resume next run")
                break
            continue
        (OUT / f"{person['id']}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        state["done"][person["id"]] = doc["checked"]
        if person.get("yearly"):
            yearly[person["id"]] = doc["checked"]
        wrote += 1
    STATE.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"processed": wrote, "failed": failed, "remaining": max(0, len(load_people(args.profiles)) - len(state["done"]))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
