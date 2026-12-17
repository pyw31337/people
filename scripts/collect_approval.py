#!/usr/bin/env python3
"""대통령 직무 평가(지지율) 시계열을 위키백과 「대한민국의 대통령 지지율」 표에서 읽어 저장한다.

- 원천: 한국어 위키백과(CC BY-SA 4.0) 문서의 표. 표의 수치는 한국갤럽·리얼미터가 공표한 조사값이며, 기관별로 따로 저장한다
  (기관이 달라 문항·방식이 다르므로 합치거나 평균내지 않는다).
- 저장: data/approval/approval.json  {"schema":1,"source":{…},"presidents":[{…}]}
- 실패(네트워크·표 구조 변경·이상치)하면 직전 결과를 그대로 두고 성공으로 끝낸다(RULE #79-4).
  새 결과의 관측 수가 직전보다 20% 넘게 줄면 구조가 바뀐 것으로 보고 교체하지 않는다.

  python3 scripts/collect_approval.py            # 내려받아 저장
  python3 scripts/collect_approval.py --file tests/fixtures/approval_wikitext.txt --out /tmp/x.json
"""
from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wikitable import grid, tables  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "approval" / "approval.json"
PAGE = "대한민국의 대통령 지지율"
UA = "LetsPeopleBot/1.0 (https://pyw31337.github.io/people/; approval research)"

# 선거 연도 → 대통령. 취임일은 헌법·공식 기록의 고정 사실이다.
PRESIDENTS = {
    1987: ("노태우", "1988-02-25", "1993-02-24"),
    1992: ("김영삼", "1993-02-25", "1998-02-24"),
    1997: ("김대중", "1998-02-25", "2003-02-24"),
    2002: ("노무현", "2003-02-25", "2008-02-24"),
    2007: ("이명박", "2008-02-25", "2013-02-24"),
    2012: ("박근혜", "2013-02-25", "2017-03-10"),
    2017: ("문재인", "2017-05-10", "2022-05-09"),
    2022: ("윤석열", "2022-05-10", "2025-04-04"),
    2025: ("이재명", "2025-06-04", None),
}
ORGS = ("한국갤럽", "리얼미터")


def fetch() -> tuple[str, int]:
    url = "https://ko.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "parse", "page": PAGE, "prop": "wikitext|revid", "format": "json", "formatversion": "2"})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
        d = json.load(r)
    return d["parse"]["wikitext"], int(d["parse"]["revid"])


PERIOD = re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(?:(\d)주)?(?:\s*~\s*(?:(\d{4})년\s*)?(\d{1,2})월)?")


def period(label: str):
    """'2025년 6월 2주' → (날짜, 정밀도) / '1988년 3월 ~ 5월' → 구간 가운데. 읽지 못하면 None."""
    m = PERIOD.search(label or "")
    if not m:
        return None
    y, mo, wk, y2, mo2 = int(m[1]), int(m[2]), m[3], m[4], m[5]
    if not 1 <= mo <= 12:
        return None
    if wk:
        last = calendar.monthrange(y, mo)[1]
        return date(y, mo, min(last, (int(wk) - 1) * 7 + 4)), "week"
    if mo2:
        y_end = int(y2) if y2 else (y + 1 if int(mo2) < mo else y)
        a = y * 12 + mo - 1
        b = y_end * 12 + int(mo2) - 1
        mid = (a + b) // 2
        return date(mid // 12, mid % 12 + 1, 15), "quarter"
    return date(y, mo, 15), "month"


def pct(cell: str):
    m = re.fullmatch(r"\s*(\d{1,3}(?:\.\d+)?)\s*%?\s*", cell or "")
    if not m:
        return None
    v = float(m[1])
    return v if 0 <= v <= 100 else None


def org_name(cell: str) -> str:
    if "리얼미터" in cell or "realmeter" in cell.lower():
        return "리얼미터"
    return "한국갤럽"


def term_months(day: date, start: str) -> float:
    s = date.fromisoformat(start)
    return round((day - s).days / 30.4375, 2)


def read_series(g: list[list[str]], start: str) -> dict[str, list]:
    """표의 '조사 기간' 열마다 이어지는 기관 열(한국갤럽·리얼미터)을 읽어 기관별 시계열로 모은다."""
    head = next((i for i, r in enumerate(g) if r and r[0] == "조사 기간" and len(r) > 1 and r[1] != "지지율"
                 and any(("갤럽" in c or "리얼" in c or "url=" in c) for c in r)), None)
    if head is None:
        return {}
    cols = g[head]
    starts = [i for i, c in enumerate(cols) if c == "조사 기간"]
    out: dict[str, list] = {}
    for n, a in enumerate(starts):
        b = starts[n + 1] if n + 1 < len(starts) else len(cols)
        orgs = {i: org_name(cols[i]) for i in range(a + 1, b)}
        for row in g[head + 1:]:
            if len(row) <= a:
                continue
            got = period(row[a])
            if not got:
                continue
            day, precision = got
            for i, org in orgs.items():
                if i >= len(row):
                    continue
                v = pct(row[i])
                if v is None:
                    continue
                out.setdefault(org, []).append({
                    "d": day.isoformat(), "t": term_months(day, start), "v": v, "p": precision, "l": row[a]})
    for rows in out.values():
        rows.sort(key=lambda r: r["d"])
        seen, uniq = set(), []
        for r in rows:  # 같은 날짜·정밀도의 중복은 첫 값만
            k = (r["d"], r["p"])
            if k not in seen:
                seen.add(k)
                uniq.append(r)
        rows[:] = uniq
    return out


def read_policy(g: list[list[str]], start: str) -> dict[str, list]:
    """분야별 긍정률 표: 첫 줄이 '조사 기간 | 분야…' 블록의 반복이다."""
    if not g or not g[0] or g[0][0] != "조사 기간":
        return {}
    cols = g[0]
    starts = [i for i, c in enumerate(cols) if c == "조사 기간"]
    out: dict[str, list] = {}
    for n, a in enumerate(starts):
        b = starts[n + 1] if n + 1 < len(starts) else len(cols)
        for row in g[3:]:
            if len(row) <= a:
                continue
            got = period(row[a])
            if not got:
                continue
            day, _ = got
            for i in range(a + 1, min(b, len(row))):
                v = pct(row[i])
                if v is None or not cols[i]:
                    continue
                out.setdefault(cols[i], []).append({"d": day.isoformat(), "t": term_months(day, start), "v": v, "l": row[a]})
    for rows in out.values():
        rows.sort(key=lambda r: r["d"])
    return out


def parse(wikitext: str) -> list[dict]:
    presidents: list[dict] = []
    current = None
    for _, text in tables(wikitext):
        g = grid(text)
        if not g:
            continue
        lead = next((r[0] for r in g[:3] if r and "대선" in r[0]), "")
        m = re.search(r"(\d{4})년\s*대선", lead)
        if m and int(m[1]) in PRESIDENTS:
            name, start, end = PRESIDENTS[int(m[1])]
            share = next((pct(r[1]) for r in g[:3] if r and "대선" in r[0] and len(r) > 1), None)
            current = {"name": name, "term_start": start, "term_end": end, "election_year": int(m[1]),
                       "election_share": share, "series": read_series(g, start), "policy": {}}
            presidents.append(current)
        elif current and g[0] and g[0][0] == "조사 기간":
            for topic, rows in read_policy(g, current["term_start"]).items():
                current["policy"].setdefault(topic, []).extend(rows)
    return presidents


def count(presidents: list[dict]) -> int:
    return sum(len(rows) for p in presidents for rows in p["series"].values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    try:
        if args.file:
            wikitext, revid = Path(args.file).read_text(encoding="utf-8"), 0
        else:
            wikitext, revid = fetch()
        presidents = parse(wikitext)
    except Exception as exc:  # 네트워크·형식 오류: 직전 결과 유지
        print("수집 실패, 직전 결과를 유지합니다:", repr(exc)[:200])
        return 0
    new = count(presidents)
    old = 0
    if out.exists():
        try:
            old = count(json.loads(out.read_text(encoding="utf-8")).get("presidents", []))
        except Exception:
            old = 0
    if len(presidents) < 9 or new == 0 or (old and new < old * 0.8):
        print(f"표 구조가 바뀐 것으로 보여 저장하지 않습니다(대통령 {len(presidents)}명, 관측 {new}건, 직전 {old}건).")
        return 0
    doc = {"schema": 1,
           "source": {"title": PAGE, "url": "https://ko.wikipedia.org/wiki/" + urllib.parse.quote(PAGE.replace(" ", "_")),
                      "revid": revid, "license": "CC BY-SA 4.0",
                      "note": "한국갤럽·리얼미터 조사값을 위키백과가 정리한 표. 기관별로 따로 둔다."},
           "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ") if not args.file else None,
           "presidents": presidents}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"저장: 대통령 {len(presidents)}명, 관측 {new}건 → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
