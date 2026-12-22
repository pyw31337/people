#!/usr/bin/env python3
"""과거 댓글 소급 수집기 — 아이맥(집 공유기·본인 IP)에서 돌린다. 클라우드 IP는 네이버가 막는다.

사람 × 달 단위 작업(unit)을 로컬 큐(SQLite, data/_comment_backfill/queue.sqlite, git 제외)에 쌓고, 최근 달부터 거꾸로 하나씩 처리한다.
  1) 네이버 뉴스 검색(where=news, 기간 ds/de, 관련도순)에서 그 달 그 사람 이름이 제목에 든 네이버 기사(n.news.naver.com) 최대 3건
  2) 기사별 공감순 댓글 상위 20건 + 네이버가 공개한 참여자 성별·연령 통계(cbox API, 렛츠뉴스 enrich.py 와 같은 주소)
  3) collect_person_comments.entry_for/merge 로 data/comments/<인물id>.json 에 합친다(기사 id 단위 덮어쓰기라 몇 번을 돌려도 같은 결과,
     180일이 지난 것은 달별 요약으로 접혀 영구 보관).
저장은 로컬 파일이 먼저다(RULE #79). --push 를 주면 한 번 돌린 뒤 data/comments 만 커밋·push 한다(실패해도 로컬 결과는 남는다).
요청 사이 2.5~4.5초 쉬고, 막히면(연속 6회 실패·차단 문구) 그 자리에서 조용히 멈췄다가 다음 실행에서 이어 간다. 기사 본문은 저장하지 않는다.
외부 의존 지점: search.naver.com(검색 HTML) · apis.naver.com/commentBox(댓글). 네이버 약관·robots 를 확인한 뒤 낮은 빈도로만 쓰고, 한도는 --max-jobs 로 둔다.

  python3 scripts/backfill_person_comments.py --since 2018 --max-jobs 60 [--people 20] [--push]
  python3 scripts/backfill_person_comments.py --status
"""
from __future__ import annotations

import argparse
import html
import json
import random
import re
import sqlite3
import subprocess
import sys
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_person_comments as cc  # noqa: E402

ROOT = cc.ROOT
STATE_DIR = ROOT / "data" / "_comment_backfill"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
PER_MONTH = 3
ARTICLE_RE = re.compile(r'href="(https://n\.news\.naver\.com/mnews/article/(\d+)/(\d+)[^"]*)"')
DATE_RE = re.compile(r"(20\d\d)\.(\d{1,2})\.(\d{1,2})\.")
BLOCK_WORDS = ("자동입력 방지", "비정상적인 접근", "서비스 이용이 제한")


def months_back(since_year, today):
    """오늘이 든 달부터 since_year 1월까지 (연, 월) 을 최근순으로."""
    y, m = today.year, today.month
    while y >= since_year:
        yield y, m
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def month_range(y, m):
    first = date(y, m, 1)
    last = (date(y + (m == 12), m % 12 + 1, 1)) - timedelta(days=1)
    return first, last


def open_queue(path=None):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path or STATE_DIR / "queue.sqlite"))
    db.execute("CREATE TABLE IF NOT EXISTS jobs (pid TEXT, name TEXT, month TEXT, state TEXT DEFAULT 'todo', found INTEGER DEFAULT 0, "
               "at TEXT, PRIMARY KEY (pid, month))")
    return db


def seed(db, people, since, today):
    """작업 목록(사람×달)을 한 번만 채운다. 이미 있으면 건드리지 않는다(체크포인트)."""
    rows = [(p["id"], p["name"], f"{y}-{m:02d}") for p in people for y, m in months_back(since, today)]
    db.executemany("INSERT OR IGNORE INTO jobs (pid, name, month) VALUES (?,?,?)", rows)
    db.commit()


def parse_search(page, name):
    """검색 결과 HTML → [{title, naver, oid, aid, day}]. 제목에 이름이 든 네이버 기사만, 같은 기사는 한 번."""
    out, seen = [], set()
    for chunk in page.split('data-sds-comp="Profile"')[1:]:
        t = re.search(r'href="([^"]+)"[^>]*data-heatmap-target="\.tit"><span[^>]*>(.*?)</span>', chunk, re.S)
        n = ARTICLE_RE.search(chunk)
        if not t or not n:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", t.group(2))).strip()
        if name not in title or (n.group(2), n.group(3)) in seen:
            continue
        seen.add((n.group(2), n.group(3)))
        d = DATE_RE.search(chunk[:chunk.find('data-heatmap-target=".tit"')] + chunk)
        out.append({"title": title, "naver": html.unescape(n.group(1)), "oid": n.group(2), "aid": n.group(3),
                    "day": f"{int(d.group(1)):04d}-{int(d.group(2)):02d}-{int(d.group(3)):02d}" if d else ""})
    return out


def http_get(url, referer):
    request = Request(url, headers={"User-Agent": UA, "Referer": referer, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urlopen(request, timeout=40) as response:
        return response.read().decode("utf-8", "replace")


def search_month(name, first, last, get=http_get):
    q = urllib.parse.quote(f'"{name}"')
    a, b = first.strftime("%Y.%m.%d"), last.strftime("%Y.%m.%d")
    url = (f"https://search.naver.com/search.naver?where=news&query={q}&sort=0&pd=3&ds={a}&de={b}"
           f"&nso={urllib.parse.quote(f'so:r,p:from{first:%Y%m%d}to{last:%Y%m%d}')}")
    page = get(url, "https://search.naver.com/")
    if any(w in page for w in BLOCK_WORDS):
        raise PermissionError("naver blocked")
    return parse_search(page, name)[:PER_MONTH]


def fetch_comments(oid, aid, get=http_get, n=20):
    url = ("https://apis.naver.com/commentBox/cbox/web_naver_list_jsonp.json?ticket=news&pool=cbox5&lang=ko&country=KR"
           f"&objectId=news{oid}%2C{aid}&pageSize={n}&page=1&sort=FAVORITE&initialize=true")
    text = get(url, f"https://n.news.naver.com/article/{oid}/{aid}")
    try:
        r = json.loads(text[text.index("(") + 1:text.rindex(")")])["result"]
    except (ValueError, KeyError):
        return None
    graph = r.get("graph") or {}
    return {"count": (r.get("count") or {}).get("comment", 0), "gender": graph.get("gender"),
            "ages": {o["age"]: o["value"] for o in graph.get("old", [])} or None,
            "list": [{"text": c["contents"][:300], "like": c.get("sympathyCount", 0), "dislike": c.get("antipathyCount", 0),
                      "no": c.get("commentNo"), "nick": (c.get("userName") or "")[:30], "uid": (c.get("maskedUserId") or "")[:20],
                      "at": (c.get("modTime") or c.get("regTime") or "")[:19]} for c in r.get("commentList", []) if c.get("contents")]}


def issue_for(article, comments):
    """기사 1건 → collect_person_comments.entry_for 가 받는 이슈 모양."""
    src = f"https://n.news.naver.com/article/comment/{article['oid']}/{article['aid']}"
    top = [dict(c, src=src) for c in comments["list"]]
    return {"id": f"bf-{article['oid']}-{article['aid']}", "title": article["title"],
            "opinion": {"total": comments["count"], "articles": 1, "gender": comments["gender"], "ages": comments["ages"], "words": [],
                        "like": sum(c["like"] for c in top), "dislike": sum(c["dislike"] for c in top), "links": [article["naver"].split("?")[0]],
                        "top": top}}


def store(person, article, comments, today):
    entry = cc.entry_for(issue_for(article, comments))
    if not entry:
        return False
    day = article["day"] or today.isoformat()
    path = cc.OUT / f"{person['id']}.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    doc = cc.merge(existing, person["name"], person["id"], day, [entry])
    cc.rollup(doc, today.isoformat())
    doc["updated"] = max(str((existing or {}).get("updated") or ""), today.isoformat())
    cc.OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return True


def pick_people(limit):
    """이름이 한 사람뿐인 인물 중 화제 인물(hero_wall)과 이미 댓글이 쌓인 인물부터."""
    names = {}
    for p in json.loads((ROOT / "data" / "hero_wall.json").read_text(encoding="utf-8")).get("people", []):
        names[p["name"]] = p["id"]
    for pid in json.loads((cc.OUT / "index.json").read_text(encoding="utf-8")).get("ids", []) if (cc.OUT / "index.json").exists() else []:
        f = cc.OUT / f"{pid}.json"
        if f.exists():
            names.setdefault(json.loads(f.read_text(encoding="utf-8")).get("name", ""), pid)
    unique = cc.unique_name_ids({n for n in names if len(n) >= 3})
    return [{"id": pid, "name": n} for n, pid in unique.items()][:limit]


def run(db, today, max_jobs, get=http_get, sleep=lambda: time.sleep(random.uniform(2.5, 4.5))):
    done = found = fails = 0
    by_id = {}
    for pid, name, month in db.execute("SELECT pid, name, month FROM jobs WHERE state='todo' ORDER BY month DESC, pid LIMIT ?", (max_jobs,)).fetchall():
        person = by_id.setdefault(pid, {"id": pid, "name": name})
        y, m = int(month[:4]), int(month[5:])
        first, last = month_range(y, m)
        try:
            articles = search_month(name, first, min(last, today), get)
            n = 0
            for article in articles:
                sleep()
                comments = fetch_comments(article["oid"], article["aid"], get)
                if comments and comments["count"] and store(person, article, comments, today):
                    n += 1
            db.execute("UPDATE jobs SET state='done', found=?, at=? WHERE pid=? AND month=?", (n, today.isoformat(), pid, month))
            db.commit()
            done += 1
            found += n
            fails = 0
        except PermissionError:
            print("네이버가 막았습니다 — 여기서 멈추고 다음 실행에서 이어 갑니다")
            break
        except OSError as error:
            fails += 1
            print("fail", name, month, str(error)[:60])
            if fails >= 6:
                print("연속 실패 — 멈춥니다")
                break
        sleep()
    cc.OUT.mkdir(parents=True, exist_ok=True)
    ids = sorted(p.stem for p in cc.OUT.glob("wd-*.json"))
    (cc.OUT / "index.json").write_text(json.dumps({"schema": 1, "ids": ids}, ensure_ascii=False), encoding="utf-8")
    return {"jobs_done": done, "articles_with_comments": found}


def status(db):
    todo, done, found = (db.execute(q).fetchone()[0] or 0 for q in (
        "SELECT count(*) FROM jobs WHERE state='todo'", "SELECT count(*) FROM jobs WHERE state='done'", "SELECT sum(found) FROM jobs"))
    return {"todo": todo, "done": done, "articles_with_comments": found}


def push():
    for cmd in (["git", "add", "-A", "data/comments"], ["git", "commit", "-q", "-m", "chore(comments): 과거 댓글 소급 수집"],
                ["git", "pull", "-q", "--rebase", "-X", "ours", "origin", "main"], ["git", "push", "-q", "origin", "HEAD:main"]):
        if subprocess.run(cmd, cwd=ROOT).returncode and cmd[1] != "commit":
            print("push 단계 실패:", " ".join(cmd[:2]), "— 로컬 결과는 그대로 남아 있습니다")
            return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=int, default=2018)
    ap.add_argument("--max-jobs", type=int, default=60)
    ap.add_argument("--people", type=int, default=20)
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()
    db = open_queue()
    if args.status:
        print(json.dumps(status(db), ensure_ascii=False))
        return 0
    today = date.today()
    seed(db, pick_people(args.people), args.since, today)
    print(json.dumps(run(db, today, args.max_jobs), ensure_ascii=False), json.dumps(status(db), ensure_ascii=False))
    if args.push:
        push()
    return 0


if __name__ == "__main__":
    sys.exit(main())
