#!/usr/bin/env python3
"""인물별 뉴스 댓글 반응(성별·연령대·어조·베스트 댓글)을 날짜별로 쌓는다.

원천: 렛츠뉴스 today.json 의 이슈별 `opinion`(네이버 뉴스 댓글 공감순 상위 표본 + 네이버가 공개한 댓글 참여자 성별·연령 통계).
      이 스크립트는 새로 긁지 않고, 이미 수집된 이슈 댓글을 이슈에 이름이 오른 인물에게 잇는다(RULE #75 단일 진실 소스).
연결: 이슈 entities 에 같은 이름이 있고 + 렛츠피플 묶음(data/nbp)에서 그 이름이 한 사람뿐(ns=false)인 경우만. 동명이인은 잇지 않는다.
저장: data/comments/<인물id>.json — 날짜별 이슈 항목(이슈 id 단위 덮어쓰기라 여러 번 돌려도 같은 결과, 최근 120일만 보관).
담지 않는 것: 댓글 작성자 닉네임·아이디. 댓글 본문은 공감순 상위 3건·200자까지만(공개 베스트 댓글).
한계(화면에도 적는다): 어조는 단어 기반 추정이고 인물에 대한 찬반이 아니다. 성별·연령은 네이버가 공개한 댓글 참여자 통계다.
  python3 scripts/collect_person_comments.py [--today PATH_OR_URL]
RULE #79: 읽기가 실패하면 기존 data/comments 를 그대로 두고 성공으로 끝낸다.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "comments"
NBP = ROOT / "data" / "nbp" / "x"
TODAY_URL = "https://pyw31337.github.io/news/data/today.json"
KEEP_DAYS = 120
UA = "LetsPeopleComments/1.0 (https://pyw31337.github.io/people/)"

POS = ("응원", "감사", "고맙", "훌륭", "잘한", "잘했", "최고", "존경", "지지", "대단", "멋지", "좋은", "좋아", "화이팅", "파이팅",
       "박수", "축하", "칭찬", "공감", "옳", "정의", "당연", "믿습니다", "믿어", "고생", "수고", "힘내")
NEG = ("사퇴", "탄핵", "구속", "처벌", "규탄", "비판", "최악", "쓰레기", "한심", "부끄", "창피", "거짓", "범죄", "분노", "화나",
       "싫", "반대", "의혹", "물러", "사과", "실망", "역겹", "어이없", "무능", "퇴진", "망했", "개판", "답답", "문제", "심각", "책임")
NEGATION = re.compile(r"(않|못|아니|없)")


def tone(text):
    """+1 긍정 · -1 부정 · 0 중립(단어 기반). 긍정 단어 뒤 6자 안에 부정어(않·못·아니·없)가 있으면 그 단어는 부정으로 센다."""
    pos = neg = 0
    for word in POS:
        for m in re.finditer(re.escape(word), text):
            if NEGATION.search(text[m.end():m.end() + 6]):
                neg += 1
            else:
                pos += 1
    for word in NEG:
        for m in re.finditer(re.escape(word), text):
            if NEGATION.search(text[m.end():m.end() + 4]) and word in ("문제", "책임", "심각"):
                pos += 1
            else:
                neg += 1
    return 1 if pos > neg else -1 if neg > pos else 0


def read_today(source):
    if source and not str(source).startswith("http"):
        return json.loads(Path(source).read_text(encoding="utf-8"))
    request = Request(source or TODAY_URL, headers={"User-Agent": UA})
    with urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def unique_name_ids(names):
    """data/nbp 묶음에서 이름이 하나뿐(ns=false)인 위키데이터 인물의 {이름: 프로필 id}."""
    found, seen = {}, set()
    if not NBP.is_dir():
        return found
    for path in sorted(NBP.glob("*.json.gz")):
        try:
            shard = json.loads(gzip.open(path, "rt", encoding="utf-8").read())
        except (OSError, ValueError):
            continue
        for key, row in shard.items():
            name = row.get("n")
            if name in names:
                if name in seen or row.get("ns") is not False:
                    found.pop(name, None)
                    seen.add(name)
                    continue
                seen.add(name)
                found[name] = key.replace("wd:", "wd-")
    return found


def entry_for(issue):
    op = issue.get("opinion") or {}
    top = [c for c in (op.get("top") or []) if isinstance(c, dict) and c.get("text")]
    if not op.get("total") or not top:
        return None
    counts = {"pos": 0, "neg": 0, "neu": 0}
    weights = {"pos": 0, "neg": 0, "neu": 0}
    for comment in top:
        key = {1: "pos", -1: "neg", 0: "neu"}[tone(comment["text"])]
        counts[key] += 1
        weights[key] += int(comment.get("like") or 0)
    best = sorted(top, key=lambda c: -int(c.get("like") or 0))[:3]
    links = [u for u in (op.get("links") or []) if str(u).startswith("https://n.news.naver.com/")][:2]
    return {
        "issue": issue.get("id"), "title": str(issue.get("title") or "")[:120], "total": int(op.get("total") or 0),
        "articles": int(op.get("articles") or 0), "gender": op.get("gender") or None, "ages": op.get("ages") or None,
        "words": [w for w in (op.get("words") or [])[:8] if isinstance(w, list) and len(w) == 2],
        "like": int(op.get("like") or 0), "dislike": int(op.get("dislike") or 0),
        "tone": counts, "tone_like": weights, "sample": len(top),
        "best": [{"t": str(c["text"])[:200], "like": int(c.get("like") or 0), "dislike": int(c.get("dislike") or 0)} for c in best],
        "links": links,
    }


def merge(existing, name, pid, day, entries):
    doc = existing or {"schema": 1, "id": pid, "name": name, "days": {}}
    bucket = {e["issue"]: e for e in doc["days"].get(day, [])}
    for entry in entries:
        bucket[entry["issue"]] = entry
    doc["days"][day] = sorted(bucket.values(), key=lambda e: -e["total"])
    doc["name"] = name
    for old in sorted(doc["days"])[:-KEEP_DAYS]:
        del doc["days"][old]
    doc["updated"] = day
    return doc


def run(today, day=None):
    day = day or str(today.get("date") or date.today())[:10]
    issues = [i for i in today.get("issues", []) if (i.get("opinion") or {}).get("total")]
    by_name = {}
    for issue in issues:
        entry = entry_for(issue)
        if not entry:
            continue
        for name in {str(n) for n in issue.get("entities") or [] if isinstance(n, str)}:
            by_name.setdefault(name, []).append(entry)
    ids = unique_name_ids(set(by_name))
    OUT.mkdir(parents=True, exist_ok=True)
    wrote = 0
    for name, pid in ids.items():
        path = OUT / f"{pid}.json"
        existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        doc = merge(existing, name, pid, day, by_name[name])
        path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        wrote += 1
    index = sorted(p.stem for p in OUT.glob("wd-*.json"))
    (OUT / "index.json").write_text(json.dumps({"schema": 1, "ids": index}, ensure_ascii=False), encoding="utf-8")
    return {"issues_with_comments": len(issues), "names_matched": len(ids), "files_written": wrote, "people_total": len(index)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--today")
    args = parser.parse_args()
    try:
        today = read_today(args.today)
    except (OSError, ValueError) as error:
        print(f"today.json read failed ({error}); keeping the last data/comments")
        return 0
    print(json.dumps(run(today), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
