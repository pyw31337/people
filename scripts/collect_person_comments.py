#!/usr/bin/env python3
"""인물별 뉴스 댓글 반응(성별·연령대·어조·베스트 댓글)을 날짜별로 쌓는다.

원천: 렛츠뉴스 today.json 의 이슈별 `opinion`(네이버 뉴스 댓글 공감순 상위 표본 + 네이버가 공개한 댓글 참여자 성별·연령 통계).
      이 스크립트는 새로 긁지 않고, 이미 수집된 이슈 댓글을 이슈에 이름이 오른 인물에게 잇는다(RULE #75 단일 진실 소스).
연결: 이슈 entities 에 같은 이름이 있고 + 렛츠피플 묶음(data/nbp)에서 그 이름이 한 사람뿐(ns=false)인 경우만. 동명이인은 잇지 않는다.
저장: data/comments/<인물id>.json — 날짜별 이슈 항목(이슈 id 단위 덮어쓰기라 여러 번 돌려도 같은 결과, 최근 120일만 보관).
보관: 베스트 댓글은 네이버가 공개한 표시명·가린 아이디(예: abcd****)·댓글 번호·원문 주소와 함께 둔다. 이슈별 상세는 최근 180일,
      그 전은 달별 요약(months)으로 접어 기간 제한 없이 누적한다. 선택: LLM_ENDPOINT(OpenAI 호환, 예: 로컬 Ollama)가 있으면 달별 요약문을 만든다.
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
DETAIL_DAYS = 180   # 이 기간은 이슈별로, 그보다 오래된 것은 달별 요약으로 접어 영구 보관한다(지우지 않는다)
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
        "best": [{"t": str(c["text"])[:200], "like": int(c.get("like") or 0), "dislike": int(c.get("dislike") or 0),
                  "nick": str(c.get("nick") or "")[:30], "uid": str(c.get("uid") or "")[:20], "no": c.get("no"),
                  "at": str(c.get("at") or "")[:19], "src": str(c.get("src") or "")} for c in best],
        "links": links,
    }


def aggregate(entries):
    """이슈 항목들을 달별 요약 하나로 합친다(댓글 수 가중 평균, 어조·공감 합산)."""
    total = sum(e["total"] for e in entries)

    def wavg(key):
        acc, w = {}, 0
        for e in entries:
            m = e.get(key)
            if not m:
                continue
            w += e["total"]
            for k, v in m.items():
                acc[k] = acc.get(k, 0) + v * e["total"]
        return {k: round(v / w, 1) for k, v in acc.items()} if w else None

    words = {}
    for e in entries:
        for w, v in e.get("words") or []:
            words[w] = words.get(w, 0) + float(v)
    tone = {k: sum((e.get("tone") or {}).get(k, 0) for e in entries) for k in ("pos", "neg", "neu")}
    best = sorted((b for e in entries for b in e.get("best") or []), key=lambda b: -b["like"])[:3]
    top = sorted(entries, key=lambda e: -e["total"])[:5]
    return {"issues": len(entries), "total": total, "gender": wavg("gender"), "ages": wavg("ages"), "tone": tone,
            "words": [[w, round(v, 1)] for w, v in sorted(words.items(), key=lambda x: -x[1])[:10]],
            "best": best, "events": [{"title": e["title"], "total": e["total"], "day": e.get("day", "")} for e in top]}


def rollup(doc, today_day):
    """DETAIL_DAYS 보다 오래된 날짜를 달별 요약으로 접는다. 이미 있는 달은 합쳐 다시 계산하지 않고 이슈 수만 더하지 않도록 한 번만 접는다."""
    cutoff = date.fromisoformat(today_day).toordinal() - DETAIL_DAYS
    old_days = [d for d in doc["days"] if date.fromisoformat(d).toordinal() < cutoff]
    by_month = {}
    for d in old_days:
        for e in doc["days"].pop(d):
            by_month.setdefault(d[:7], []).append(dict(e, day=d))
    months = doc.setdefault("months", {})
    for month, entries in by_month.items():
        if month in months:  # 같은 달이 이미 접혀 있으면 늦게 들어온 이슈만 더한다(이슈 id 로 중복 제거)
            seen = set(months[month].get("ids", []))
            entries = [e for e in entries if e["issue"] not in seen]
            if not entries:
                continue
            prev = months[month]
            merged = aggregate(entries)
            merged["ids"] = sorted(seen | {e["issue"] for e in entries})
            merged["issues"] += prev["issues"]
            merged["total"] += prev["total"]
            months[month] = merged
            continue
        months[month] = aggregate(entries)
        months[month]["ids"] = sorted({e["issue"] for e in entries})
    return doc


def merge(existing, name, pid, day, entries):
    doc = existing or {"schema": 2, "id": pid, "name": name, "days": {}, "months": {}}
    doc["schema"] = 2
    bucket = {e["issue"]: e for e in doc["days"].get(day, [])}
    for entry in entries:
        bucket[entry["issue"]] = entry
    doc["days"][day] = sorted(bucket.values(), key=lambda e: -e["total"])
    doc["name"] = name
    rollup(doc, day)
    doc["updated"] = day
    return doc


def summarize_months(doc):
    """선택: LLM_ENDPOINT 가 있으면 요약문이 없는 달에 2문장 요약을 붙인다. 실패하면 조용히 넘어간다."""
    import os
    endpoint = os.environ.get("LLM_ENDPOINT")
    if not endpoint:
        return
    for month, m in doc.get("months", {}).items():
        if m.get("summary"):
            continue
        prompt = (f"{doc['name']}에 대한 {month} 뉴스 댓글 요약. 사건: " + "; ".join(e["title"] for e in m["events"]) +
                  ". 베스트 댓글: " + " / ".join(b["t"] for b in m["best"]) +
                  ". 특정 정파·인물을 단정하거나 평가하지 말고 댓글에 드러난 반응을 두 문장으로 요약하라.")
        try:
            body = json.dumps({"model": os.environ.get("LLM_MODEL", "local"), "messages": [{"role": "user", "content": prompt}]}).encode()
            request = Request(endpoint, data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("LLM_API_KEY", "x")})
            with urlopen(request, timeout=60) as response:
                m["summary"] = json.loads(response.read())["choices"][0]["message"]["content"].strip()[:400]
        except (OSError, ValueError, KeyError, IndexError):
            return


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
        summarize_months(doc)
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
