#!/usr/bin/env python3
"""인물 사진 링크 검수: 원장의 photo_url이 실제로 열리는지 확인하고, 사진이 없는 이유를 분류한다.

결과: data/photos/audit.json(주소별 마지막 확인 결과, 체크포인트) + data/photos/audit_report.json(요약·깨진 목록).
RULE #79: 시간 예산(--minutes) 안에서 확인한 만큼 저장하고, 네트워크 오류는 죽지 않고 다음 실행에서 이어 확인한다.
"""
from __future__ import annotations
import argparse, glob, json, re, time, urllib.request, urllib.error
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "photos"
UA = "LetsPeopleBot/1.0 (https://github.com/pyw31337/people; photo link audit)"
FAKE_WIKI = re.compile(r"/wiki/wd:Q\d+$")


def profiles():
    for path in sorted(glob.glob(str(ROOT / "data" / "profiles" / "*.json"))):
        yield from json.load(open(path, encoding="utf-8"))["profiles"].items()


def probe(url: str, timeout: int = 25) -> int:
    """HEAD로 확인(일부 서버가 막으면 GET 1바이트). 상태 코드, 오류는 0."""
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Range": "bytes=0-0"} if method == "GET" else {"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (403, 405, 429): continue
            return e.code
        except Exception:
            return 0
    return 0


def classify(rows):
    """사진이 없는 프로필을 이유별로 센다."""
    c = Counter()
    for pid, p in rows:
        if p.get("photo_url"): continue
        wiki = p.get("wikipedia_url") or ""
        if FAKE_WIKI.search(wiki): c["가짜 위키 주소(wd:Q…)라 사진 보강 불가"] += 1
        elif wiki: c["위키 문서 있음(문서 대표 사진 보강 대상)"] += 1
        elif pid.startswith("wd-"): c["위키데이터만(P18 없음)"] += 1
        else: c["위키 연결 없음"] += 1
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=2500)
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument("--recheck-days", type=int, default=30)
    ap.add_argument("--rate", type=float, default=0.3, help="요청 간격(초)")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    state_path = OUT / "audit.json"
    state = json.load(open(state_path, encoding="utf-8")) if state_path.exists() else {"urls": {}}
    rows = list(profiles())
    owners: dict[str, list] = {}
    for pid, p in rows:
        u = p.get("photo_url") or ""
        if u.startswith("http"): owners.setdefault(u, []).append([pid, p.get("name", "")])
    cutoff = (date.today() - timedelta(days=a.recheck_days)).isoformat()
    todo = [u for u in owners if state["urls"].get(u, ["", ""])[1] < cutoff][: a.limit]
    t0 = time.time(); done = 0
    for u in todo:
        if time.time() - t0 > a.minutes * 60: break
        state["urls"][u] = [probe(u), date.today().isoformat()]; done += 1
        if done % 50 == 0: json.dump(state, open(state_path, "w", encoding="utf-8"), ensure_ascii=False)
        time.sleep(a.rate)
    state["urls"] = {u: v for u, v in state["urls"].items() if u in owners}
    json.dump(state, open(state_path, "w", encoding="utf-8"), ensure_ascii=False)
    checked = {u: v for u, v in state["urls"].items()}
    broken = [{"id": pid, "name": nm, "url": u, "status": v[0]} for u, v in checked.items() if v[0] not in (200, 206, 301, 302) for pid, nm in owners[u]]
    report = {"date": date.today().isoformat(), "profiles": len(rows), "with_photo": sum(len(v) for v in owners.values()),
              "urls": len(owners), "checked": len(checked), "unchecked": len(owners) - len(checked), "broken": len(broken),
              "broken_by_status": dict(Counter(str(b["status"]) for b in broken)), "no_photo_reasons": dict(classify(rows)),
              "broken_list": broken[:300]}
    json.dump(report, open(OUT / "audit_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in report.items() if k != "broken_list"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
