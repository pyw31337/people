#!/usr/bin/env python3
"""렛츠에셋 국내 상장 주식의 종목 키 표 — 기업·단체(org.html) → 렛츠에셋 종목 화면 링크용.

조직 상세(`data/orgs/<id>.json`)에 종목코드(`stock_code`, DART 상장법인)가 있을 때
렛츠에셋 종목 화면(`asset/#/s/<코드>.<KS|KQ>`)으로 되돌아가는 링크를 만들려면 시장이 필요하다
(KOSPI → .KS · KOSDAQ → .KQ). 렛츠에셋이 공개하는 유니버스에서 국내 상장 주식만 추려
증거 파일로 둔다. DART 정보는 '연계'이고, 없는 이력은 만들지 않는다 — 여기서도 표에 있는
종목코드에만 링크한다.

  python3 scripts/sync_asset_symbols.py           # 렛츠에셋 공개 유니버스에서 다시 받는다
  python3 scripts/sync_asset_symbols.py --check   # 저장본 모양만 확인 (네트워크 없음)

저장: data/evidence/asset_stock_symbols.json
  {"schema": 1, "updated": "YYYY-MM-DD", "asof": "<유니버스 기준 시각>", "source": "…",
   "count": N, "symbols": {"005930": "005930.KS", …}, "names": {"005930": "삼성전자", …}}

`names`는 렛츠에셋이 보여 주는 종목 이름이다. DART 공식 사명과 다르면(예 유진증권 → 유진투자증권)
조직의 다른 표기로 붙이고, 우선주(예 005935 삼성전자우)는 대표 보통주 조직의 다른 표기로 붙인다.
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "evidence" / "asset_stock_symbols.json"
DEFAULT_URL = "https://pyw31337.github.io/asset/data/market/universe.json"
UA = "LetsPeople/1.0 (public data collector; +https://pyw31337.github.io/people/)"


def symbols_from_universe(payload: dict) -> dict:
    """유니버스 items([코드, 이름, 시장, 종류, …]) → 국내 상장 주식만 {코드: 코드.KS|코드.KQ}."""
    out = {}
    for row in (payload or {}).get("items") or []:
        if not isinstance(row, (list, tuple)) or len(row) < 4:
            continue
        code, market, kind = str(row[0]), str(row[2]), str(row[3])
        if market in ("KOSPI", "KOSDAQ") and kind == "stock":
            out[code] = code + (".KQ" if market == "KOSDAQ" else ".KS")
    return out


def names_from_universe(payload: dict) -> dict:
    """유니버스 items([코드, 이름, 시장, 종류, …]) → 국내 상장 주식만 {코드: 종목명}."""
    out = {}
    for row in (payload or {}).get("items") or []:
        if not isinstance(row, (list, tuple)) or len(row) < 4:
            continue
        code, name, market, kind = str(row[0]), str(row[1] or "").strip(), str(row[2]), str(row[3])
        if market in ("KOSPI", "KOSDAQ") and kind == "stock" and name:
            out[code] = name
    return out


def load(path: Path = OUT) -> dict:
    """저장본의 symbols 표. 파일이 없거나 깨지면 빈 표(링크를 만들지 않는다)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        symbols = data.get("symbols") if isinstance(data, dict) else None
        return symbols if isinstance(symbols, dict) else {}
    except (OSError, ValueError):
        return {}


def load_names(path: Path = OUT) -> dict:
    """저장본의 names 표. 없으면 빈 표(다른 표기를 붙이지 않는다)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        names = data.get("names") if isinstance(data, dict) else None
        return names if isinstance(names, dict) else {}
    except (OSError, ValueError):
        return {}


def fetch(url: str, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        symbols = load()
        print(f"asset_stock_symbols: {len(symbols)}종목" + (f" · {OUT}" if symbols else " — 없음"))
        return 0 if symbols else 1
    universe = fetch(args.url)
    symbols = symbols_from_universe(universe)
    if not symbols:
        print("렛츠에셋 유니버스에서 국내 상장 주식을 찾지 못했습니다 — 저장본을 그대로 둡니다.")
        return 1
    names = names_from_universe(universe)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"schema": 1, "updated": date.today().isoformat(), "asof": universe.get("updated_at"),
                               "source": args.url, "count": len(symbols), "symbols": symbols, "names": names},
                              ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"asset_stock_symbols: {len(symbols)}종목 → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
