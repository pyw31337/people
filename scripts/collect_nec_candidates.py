#!/usr/bin/env python3
"""중앙선거관리위원회 후보자정보(공공데이터포털)에서 정치인의 출마 이력·학력·경력 줄을 모은다.

연결 규칙(동명이인 오염 방지): 후보자 이름 + 출생연도(생년월일 앞 4자리)가 같은 프로필이 **정확히 1명**이고 그 프로필의 분야가
정치·행정 계열일 때만 붙인다. 하나라도 어긋나거나 둘 이상이면 붙이지 않는다.

가져오는 값(후보자 등록 정보): 선거명·선거종류·선거구·정당·기호·직업·학력·경력1·경력2·등록 상태. 주소·상세 사생활 항목은 가져오지 않는다.
저장: data/nec/<버킷>.json {"schema":1,"people":{"프로필 id":[{"sg":선거ID,"t":선거종류코드,"w":선거구,"j":정당,"g":기호,"job":직업,"edu":학력,"c1":경력1,"c2":경력2,"st":상태}…]}}
       data/nec/state.json {"done":{"선거ID|종류":"YYYY-MM-DD"}}   (한 번 끝까지 받은 (선거,종류)는 다시 받지 않음 — 과거 선거는 변하지 않는다)
키: 환경변수 DATA_GO_KR_KEY (공공데이터포털 '인증키(Decoding)'). 없으면 아무것도 하지 않고 정상 종료. 오류도 예외로 죽지 않고 그날 수집만 멈춘다(RULE #79).

  DATA_GO_KR_KEY=… python3 scripts/collect_nec_candidates.py --pages 40
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "nec"
BASE = "http://apis.data.go.kr/9760000/PofelcddInfoInqireService/"
# 후보자 등록 현황(Pofelcdd). 예비후보자는 Poelpcdd — 철자가 비슷해 환경변수로 바꿀 수 있게 둔다.
OPERATION = os.environ.get("NEC_OPERATION", "getPofelcddRegistSttusInfoInqire")
UA = "LetsPeopleNEC/1.0 (https://pyw31337.github.io/people/)"
ROWS = 100
POLITICAL = {"정치·행정", "고위 공직자·관료", "정계·관료"}
# 선거ID(투표일) → 종류코드: 1 대통령 2 국회의원 3 시·도지사 4 구·시·군의 장 5 시·도의원 6 구·시·군의원 7 국회의원비례 8 광역비례 9 기초비례
ELECTIONS = {
    "20240410": (2, 7), "20200415": (2, 7), "20160413": (2, 7), "20120411": (2, 7),
    "20220601": (3, 4, 5, 6, 8, 9), "20180613": (3, 4, 5, 6, 8, 9), "20140604": (3, 4, 5, 6, 8, 9),
    "20220309": (1,), "20170509": (1,), "20120919": (1,),
}
FIELDS = {"sg": "sgId", "t": "sgTypecode", "w": "sggName", "j": "jdName", "g": "giho", "job": "job", "edu": "edu",
          "c1": "career1", "c2": "career2", "st": "status"}


def get(params: dict, fetch=None) -> str:
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if "%" in key:                       # '인증키(Encoding)' 값을 넣었으면 되돌린다(아니면 urlencode 가 한 번 더 인코딩해 거부됨)
        key = unquote(key)
    query = {"serviceKey": key, "resultType": "json", **params}
    if fetch:
        return fetch(query)
    req = Request(BASE + OPERATION + "?" + urlencode(query), headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=40) as resp:
                return resp.read().decode("utf-8", "replace")
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503):
                time.sleep(3 * (attempt + 1))
                continue
            body = exc.read(300).decode("utf-8", "replace") if hasattr(exc, "read") else ""
            raise RuntimeError(f"선관위 HTTP {exc.code} {OPERATION}: {' '.join(body.split())}") from exc
        except OSError:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("선관위 API 요청 실패")


def parse(text: str) -> tuple[int, list[dict], str]:
    """응답(JSON 또는 XML) → (전체 건수, 항목들, 결과 코드). 형식이 달라도 항목 이름으로 찾는다."""
    text = text.strip()
    if text.startswith("{"):
        body = json.loads(text)
        resp = body.get("response") or body
        header, content = resp.get("header") or {}, resp.get("body") or {}
        items = (content.get("items") or {})
        items = items.get("item") if isinstance(items, dict) else items
        items = [items] if isinstance(items, dict) else (items or [])
        return int(content.get("totalCount") or 0), items, str(header.get("resultCode", ""))
    root = ET.fromstring(text)
    items = [{child.tag: (child.text or "").strip() for child in node} for node in root.iter("item")]
    return int((root.findtext(".//totalCount") or "0") or 0), items, (root.findtext(".//resultCode") or "")


def clip(value, size=300) -> str:
    return " ".join(str(value or "").split())[:size]


def record(item: dict) -> dict:
    return {key: clip(item.get(src)) for key, src in FIELDS.items() if clip(item.get(src))}


def person_index() -> dict[tuple[str, str], list[str]]:
    index: dict[tuple[str, str], list[str]] = {}
    for path in sorted((DATA / "profiles").glob("*.json")):
        for pid, p in json.loads(path.read_text(encoding="utf-8"))["profiles"].items():
            if p.get("category_kr") in POLITICAL and (p.get("birth_date") or "")[:4].isdigit():
                index.setdefault((p["name"], p["birth_date"][:4]), []).append(pid)
    return index


def match(item: dict, index: dict) -> str:
    key = (clip(item.get("name")), clip(item.get("birthday"))[:4])
    ids = index.get(key, [])
    return ids[0] if len(ids) == 1 else ""


def bucket(pid: str) -> str:
    return f"{sum(map(ord, pid)) % 64:02x}"


def fetch_election(sg: str, code: int, pages: int, index: dict, fetch=None, pause: float = 0.3):
    """(선거, 종류) 하나를 끝까지. 반환: (프로필별 기록, 끝까지 받았는지, 사용한 쪽 수)."""
    found: dict[str, list] = {}
    used = 0
    for page in range(1, pages + 1):
        total, items, result = parse(get({"sgId": sg, "sgTypecode": code, "pageNo": page, "numOfRows": ROWS}, fetch))
        used += 1
        if result not in ("", "00", "INFO-00"):
            raise RuntimeError(f"선관위 응답 코드 {result}")
        for item in items:
            if pid := match(item, index):
                rec = record(item)
                if rec not in found.setdefault(pid, []):
                    found[pid].append(rec)
        if page * ROWS >= total or not items:
            return found, True, used
        if fetch is None:
            time.sleep(pause)
    return found, False, used


def load_state() -> dict:
    path = OUT / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1, "done": {}}


def save(found: dict[str, list], state: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    touched: dict[str, dict] = {}
    for pid in found:
        path = OUT / f"{bucket(pid)}.json"
        touched.setdefault(bucket(pid), json.loads(path.read_text(encoding="utf-8"))["people"] if path.exists() else {})
    for pid, rows in found.items():
        have = touched[bucket(pid)].setdefault(pid, [])
        for rec in rows:
            if rec not in have:
                have.append(rec)
    for key, people in touched.items():
        (OUT / f"{key}.json").write_text(json.dumps({"schema": 1, "people": dict(sorted(people.items()))},
                                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    state["done"] = dict(sorted(state["done"].items()))
    (OUT / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", type=int, default=600, help="한 번에 쓸 최대 API 호출 수(하루 한도 보호)")
    ap.add_argument("--minutes", type=float, default=30, help="시간 예산(분). 넘기 전에 저장하고 멈춘다(워크플로우 제한시간 보호)")
    args = ap.parse_args(argv)
    if not os.environ.get("DATA_GO_KR_KEY"):
        print("선관위 후보자 수집: 키(DATA_GO_KR_KEY)가 없어 건너뜁니다")
        return 0
    state, index, left, matched, today = load_state(), person_index(), args.pages, {}, date.today().isoformat()
    todo = [(sg, code) for sg, codes in ELECTIONS.items() for code in codes if f"{sg}|{code}" not in state["done"]]
    finished = 0
    deadline = time.monotonic() + args.minutes * 60
    for sg, code in todo:
        if left <= 0 or time.monotonic() > deadline:
            break
        try:
            found, complete, used = fetch_election(sg, code, left, index)
        except (RuntimeError, HTTPError, ValueError, ET.ParseError) as exc:
            print(f"선관위 후보자 수집 중단({type(exc).__name__}: {exc}) — 받은 데이터까지 저장합니다")
            break
        left -= used
        for pid, rows in found.items():
            matched.setdefault(pid, []).extend(rows)
        if complete:
            state["done"][f"{sg}|{code}"] = today
            finished += 1
        save(found, state)                      # 단위마다 저장: 중간에 끊겨도 받은 만큼은 남는다(RULE #79)
    save({}, state)

    print(f"선관위 후보자 수집: (선거,종류) {finished}개 완료 / 남은 {len(todo) - finished}개 · 프로필에 연결된 사람 {len(matched):,}명 · API 호출 {args.pages - left}회")
    return 0


if __name__ == "__main__":
    sys.exit(main())
