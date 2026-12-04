#!/usr/bin/env python3
"""DART 주식 보유 보고서 수집 — 임원·주요주주 소유상황(elestock)과 대량보유(majorstock).

무엇을 모으나
* `elestock`  임원·주요주주 특정증권등 소유상황보고서: 보고자(사람)별 보유주식 수와 지분율(%)
* `majorstock` 주식등의 대량보유상황보고서: 5% 이상 보유자(사람·기관)의 보유주식 수와 보유비율
* 평가액 = 보유주식 수 × 최근 종가. 종가는 네이버 금융 공개 시세(마지막 거래 시각 포함)를 쓰고,
  DART 공시에는 가격이 없으므로 "종가 기준 평가액(추정)"으로 표시한다. 공식 평가액이 아니다.

어떻게 도나
* OpenDART `corpCode.xml`로 상장법인(종목코드가 있는 회사) 전체를 받아, 회사마다 두 API를 부른다.
* 회차마다 이어서 받을 수 있도록 `data/evidence/capital_holdings_state.json`에 마지막 점검일과
  종가 캐시를 남긴다. 한도(020)나 시간 예산을 만나면 그때까지 받은 것만 저장하고 정상 종료한다.
* 결과는 `data/capital_holdings.json`(기업별 보유 상위 6명 + 집계)로 공개한다.

  OPENDART_API_KEY=... python3 scripts/collect_capital_holdings.py
  python3 scripts/collect_capital_holdings.py --probe 2       # 응답 필드 이름만 확인
  python3 scripts/collect_capital_holdings.py --no-price --limit 30
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EVIDENCE = DATA / "evidence"
OUT = DATA / "capital_holdings.json"
STATE = EVIDENCE / "capital_holdings_state.json"
CORPS = EVIDENCE / "dart_corp_codes.json"

DART = "https://opendart.fss.or.kr/api/"
KST = dt.timezone(dt.timedelta(hours=9))
UA = "LetsPeopleCapital/1.0 (https://pyw31337.github.io/people/)"
MAX_HOLDERS = 6
HOLDER_SHARE_FLOOR = 0  # 주식 수 0 인 보고는 버린다


def now() -> dt.datetime:
    return dt.datetime.now(KST)


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(path)


class Dart:
    """OpenDART 호출기 — 한도·일시 오류를 구분해 돌려준다."""

    def __init__(self, key: str, pause: float = 0.12):
        self.key = key
        self.pause = pause
        self.calls = 0
        self.capped = False

    def call(self, path: str, params: dict) -> dict:
        if self.capped:
            raise RuntimeError("DART daily quota reached")
        query = urllib.parse.urlencode({**params, "crtfc_key": self.key})
        request = urllib.request.Request(DART + path + ".json?" + query,
                                         headers={"User-Agent": UA, "Accept": "application/json"})
        for attempt in range(3):
            time.sleep(self.pause)
            self.calls += 1
            try:
                with urllib.request.urlopen(request, timeout=25) as response:
                    raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise ValueError("response too large")
                doc = json.loads(raw)
            except urllib.error.HTTPError as error:
                if attempt < 2 and error.code in {429, 500, 502, 503, 504}:
                    time.sleep(3 * (attempt + 1))
                    continue
                raise
            status = str(doc.get("status") or "")
            if status == "020":  # 일일 요청 한도 초과
                self.capped = True
                raise RuntimeError("DART daily quota reached")
            if status in {"000", "013"}:  # 정상 / 해당 없음
                return doc
            if status in {"800", "801", "802"} and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise ValueError("DART status " + (status if re.fullmatch(r"[0-9]{3}", status) else "unknown"))
        raise ValueError("DART request failed")


def number(value) -> float:
    if value in (None, "", "-"):
        return 0.0
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return 0.0


def pick(row: dict, *keys) -> str:
    for key in keys:
        value = row.get(key)
        if value not in (None, "", "-", " "):
            return " ".join(str(value).split())
    return ""


def receipt_date(receipt: str) -> str:
    match = re.match(r"(\d{4})(\d{2})(\d{2})", str(receipt or ""))
    return "-".join(match.groups()) if match else ""


def listed_corps(key: str) -> list[dict]:
    """corpCode.xml(ZIP) → 종목코드가 있는 상장법인 목록."""
    cached = load(CORPS, {})
    today = now().date().isoformat()
    if cached.get("checked") == today and cached.get("corps"):
        return cached["corps"]
    request = urllib.request.Request(DART + "corpCode.xml?" + urllib.parse.urlencode({"crtfc_key": key}),
                                     headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("corpCode too large")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        name = next((item for item in archive.namelist() if item.lower().endswith(".xml")), "")
        if not name:
            raise ValueError("corpCode xml missing")
        tree = ElementTree.fromstring(archive.read(name))
    corps = []
    for node in tree.iter("list"):
        code = (node.findtext("corp_code") or "").strip()
        stock = (node.findtext("stock_code") or "").strip()
        name = (node.findtext("corp_name") or "").strip()
        if re.fullmatch(r"[0-9]{8}", code) and re.fullmatch(r"[0-9A-Z]{6}", stock):
            corps.append({"corp_code": code, "name": name, "stock_code": stock})
    if len(corps) < 1000:
        raise ValueError("listed universe too small: %d" % len(corps))
    save(CORPS, {"checked": today, "corps": corps})
    return corps


def holdings(doc: dict, kind: str) -> list[dict]:
    """elestock / majorstock 응답 → 보고자별 보유 기록."""
    rows = []
    for row in doc.get("list") or []:
        name = pick(row, "repror", "repror_nm", "nm")
        # 소유상황(elestock)은 sp_stock_lmp_cnt·sp_stock_lmp_rate, 대량보유(majorstock)는
        # stkqy·stkrt 를 쓴다. 문서 판본에 따라 이름이 달라 둘 다 받는다.
        shares = number(pick(row, "sp_stock_lmp_cnt", "stkqy", "isu_shares"))
        rate = number(pick(row, "sp_stock_lmp_rate", "stkrt", "possess_rate"))
        if not name or shares <= HOLDER_SHARE_FLOOR:
            continue
        receipt = pick(row, "rcept_no")
        rows.append({
            "name": name,
            "role": pick(row, "isu_exctv_ofcps", "isu_main_shrholdr", "report_tp"),
            "shares": int(shares),
            "rate": round(rate, 4),
            "basis": pick(row, "rcept_dt", "isu_stlm_dt", "stlm_dt") or receipt_date(receipt),
            "receipt": receipt,
            "kind": kind,
        })
    return rows


def latest_per_holder(rows: list[dict]) -> list[dict]:
    """같은 보고자의 보고 중 접수번호가 가장 큰(최근) 것 = 현재 보유."""
    latest: dict[str, dict] = {}
    for row in rows:
        key = row["name"]
        if key not in latest or str(row["receipt"]) >= str(latest[key]["receipt"]):
            latest[key] = row
    return sorted(latest.values(), key=lambda row: (-row["shares"], row["name"]))


def price_of(stock_code: str) -> dict:
    """네이버 금융 공개 시세 — 마지막 체결가와 그 시각."""
    url = "https://m.stock.naver.com/api/stock/%s/basic" % urllib.parse.quote(stock_code)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (LetsPeople)"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                doc = json.loads(response.read(200_000))
            close = number(str(doc.get("closePrice") or "").replace(",", ""))
            traded = str(doc.get("localTradedAt") or "")[:10]
            if close > 0:
                return {"price": close, "date": traded}
        except (OSError, ValueError, urllib.error.HTTPError):
            if attempt == 0:
                time.sleep(2)
    return {}


def run(opt) -> int:
    key = os.environ.get("OPENDART_API_KEY", "").strip()
    if not key:
        print("OPENDART_API_KEY is not set", flush=True)
        return 2
    dart = Dart(key, pause=opt.pause)
    corps = listed_corps(key)
    if opt.debug:
        # 진단: 상장 대형사 한 곳의 응답 모양을 함께 확인한다(00126380 삼성전자).
        for probe_code in ("00126380",):
            for path in ("elestock", "majorstock"):
                doc = dart.call(path, {"corp_code": probe_code})
                rows = doc.get("list") or []
                print(f"probe {path} {probe_code}: status={doc.get('status')} rows={len(rows)}", flush=True)
                if rows:
                    print("  fields:", ",".join(sorted(rows[0].keys())), flush=True)
                    print("  sample:", json.dumps(rows[0], ensure_ascii=False)[:600], flush=True)
    if opt.probe:
        for corp in corps[:opt.probe]:
            for path in ("elestock", "majorstock"):
                doc = dart.call(path, {"corp_code": corp["corp_code"]})
                rows = doc.get("list") or []
                print(f"{path} {corp['name']}({corp['corp_code']}) status={doc.get('status')} rows={len(rows)}",
                      flush=True)
                if rows:
                    print("  fields:", ",".join(sorted(rows[0].keys())), flush=True)
                    print("  sample:", json.dumps({k: rows[0][k] for k in list(rows[0])[:12]},
                                                  ensure_ascii=False)[:700], flush=True)
        return 0

    state = load(STATE, {"schema": 1, "checked": {}, "prices": {}})
    checked = state.setdefault("checked", {})
    prices = state.setdefault("prices", {})
    previous = load(OUT, {"schema": 1, "companies": {}})
    companies = previous.get("companies") or {}
    # 회차마다 앞에서부터 다시 시작하면 예산에 걸렸을 때 뒤쪽 기업이 영원히 밀린다.
    # 마지막으로 본 자리에서 이어 돌고, 끝까지 가면 처음으로 돌아온다.
    start_index = int(state.get("cursor") or 0) % max(len(corps), 1)
    order = corps[start_index:] + corps[:start_index]

    today = now().date().isoformat()
    started = time.time()
    processed = 0
    valued = 0
    errors = 0
    stop_reason = ""
    workers = max(1, int(opt.workers))

    def fresh(corp: dict) -> bool:
        if not opt.refresh_days:
            return False
        stamp = checked.get(corp["corp_code"])
        if not stamp:
            return False
        try:
            return (now().date() - dt.date.fromisoformat(stamp)).days < opt.refresh_days
        except ValueError:
            return False

    def fetch_one(corp: dict):
        code = corp["corp_code"]
        return dart.call("elestock", {"corp_code": code}), dart.call("majorstock", {"corp_code": code})

    for position in range(0, len(order), workers):
        if opt.limit and processed >= opt.limit:
            stop_reason = "limit"
            break
        if time.time() - started > opt.budget_seconds:
            stop_reason = "budget"
            break
        chunk = [corp for corp in order[position:position + workers] if not fresh(corp)]
        if not chunk:
            continue
        try:
            with ThreadPoolExecutor(max_workers=len(chunk)) as pool:
                docs = list(pool.map(fetch_one, chunk))
        except RuntimeError as error:
            stop_reason = str(error)
            break
        except (ValueError, OSError) as error:
            errors += 1
            print(f"skip chunk at {position}: {type(error).__name__}", flush=True)
            continue
        for corp, (elestock, major) in zip(chunk, docs):
            code = corp["corp_code"]
            rows = latest_per_holder(holdings(elestock, "elestock") + holdings(major, "majorstock"))
            checked[code] = today
            processed += 1
            if opt.debug and processed <= opt.debug:
                sample = (elestock.get("list") or [None])[0]
                print(f"debug {corp['name']}: elestock={len(elestock.get('list') or [])} rows "
                      f"majorstock={len(major.get('list') or [])} rows kept={len(rows)}", flush=True)
                if sample:
                    print("  fields:", ",".join(sorted(sample.keys())), flush=True)
            if not rows:
                companies.pop(code, None)
                continue
            stock_code = corp["stock_code"]
            quote = {}
            if not opt.no_price:
                quote = prices.get(stock_code) or {}
                if not quote or quote.get("date", "") < (now().date() - dt.timedelta(days=3)).isoformat():
                    quote = price_of(stock_code) or quote
                    if quote:
                        prices[stock_code] = quote
                        time.sleep(opt.price_pause)
            price = float(quote.get("price") or 0)
            top = []
            for row in rows[:MAX_HOLDERS]:
                value = int(row["shares"] * price) if price else 0
                valued += bool(value)
                top.append({**row, "value": value})
            companies[code] = {
                "name": corp["name"],
                "stock_code": stock_code,
                "price": int(price),
                "price_date": quote.get("date", ""),
                "holders": len(rows),
                "top": top,
            }
        state["cursor"] = (start_index + position + len(chunk)) % max(len(corps), 1)
        if processed and processed % 200 < workers:
            print(f"… {processed}곳 · 보유 {len(companies)}개사 · 호출 {dart.calls}", flush=True)
            save(OUT, payload(companies, state, partial=True))

    quote_date = max((row.get("date") or "" for row in prices.values()), default="")
    save(OUT, payload(companies, {**state, "checked": checked, "prices": prices},
                      partial=bool(stop_reason), quote_date=quote_date))
    save(STATE, {**state, "checked": checked, "prices": prices, "schema": 1,
                 "updated": now().isoformat(timespec="seconds")})
    total_holders = sum(row["holders"] for row in companies.values())
    total_value = sum(holder["value"] for row in companies.values() for holder in row["top"])
    print(f"완료: 점검 {processed}곳 · 보유 기록 {len(companies)}개사 · 보유자 {total_holders}명 · "
          f"평가액 {total_value:,}원 · 호출 {dart.calls}회 · 오류 {errors}"
          + (f" · 중단({stop_reason})" if stop_reason else ""), flush=True)
    if stop_reason in {"budget", "limit"}:
        return 0
    if stop_reason:
        print("DART quota or outage: kept the data collected so far", flush=True)
    return 0


def payload(companies: dict, state: dict, partial: bool = False, quote_date: str = "") -> dict:
    rows = []
    for code, row in companies.items():
        for holder in row.get("top") or []:
            rows.append({"company": row["name"], "stock_code": row["stock_code"],
                         "holder": holder["name"], "role": holder.get("role", ""),
                         "shares": holder.get("shares", 0), "rate": holder.get("rate", 0),
                         "value": holder.get("value", 0), "basis": holder.get("basis", ""),
                         "receipt": holder.get("receipt", ""), "kind": holder.get("kind", "")})
    rows.sort(key=lambda row: (-row["value"], -row["shares"]))
    prices = state.get("prices") or {}
    quote_date = quote_date or max((row.get("date") or "" for row in prices.values()), default="")
    total_value = sum(row["value"] for row in rows)
    return {
        "schema": 1,
        "collected_at": now().isoformat(timespec="seconds"),
        "price_date": quote_date,
        "partial": partial,
        "source": {
            "dart": "https://opendart.fss.or.kr",
            "forms": ["임원·주요주주 특정증권등 소유상황보고서", "주식등의 대량보유상황보고서"],
            "price": "네이버 금융 공개 시세(마지막 체결가)",
        },
        "totals": {
            "companies": len(companies),
            "holders": sum(row["holders"] for row in companies.values()),
            "listed": len(state.get("checked") or {}),
            "reports": sum(len(row.get("top") or []) for row in companies.values()),
            "value_krw": total_value,
        },
        "companies": companies,
        "top": rows[:2000],
        "method": ("보유주식 수·지분율은 DART 소유상황·대량보유 보고서의 보고자별 최신 접수 건입니다. "
                   "평가액은 보유주식 수 × 마지막 체결가로 계산한 추정치이며 공시된 금액이 아닙니다."),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=0, help="이번 회차에 점검할 최대 기업 수(0=전체)")
    parser.add_argument("--budget-seconds", type=int, default=2100, help="이번 회차 시간 예산")
    parser.add_argument("--refresh-days", type=int, default=0, help="N일 안에 점검한 기업은 건너뛴다")
    parser.add_argument("--pause", type=float, default=0.12, help="DART 호출 간격(초)")
    parser.add_argument("--price-pause", type=float, default=0.08, help="시세 호출 간격(초)")
    parser.add_argument("--workers", type=int, default=4, help="동시에 부를 기업 수(1~8)")
    parser.add_argument("--no-price", action="store_true", help="시세를 받지 않고 주식 수·지분율만 저장")
    parser.add_argument("--probe", type=int, default=0, help="앞의 N개 기업 응답 필드 이름만 확인")
    parser.add_argument("--debug", type=int, default=0, help="앞의 N개 기업의 응답 건수와 필드 이름을 출력")
    opt = parser.parse_args()
    return run(opt)


if __name__ == "__main__":
    raise SystemExit(main())
