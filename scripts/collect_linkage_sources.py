#!/usr/bin/env python3
"""공식 원장에서 인물 연결·확장용 자료를 모은다 (열린국회정보 · 선관위 당선인 · DART 임원 상세).

단계(--only 로 고를 수 있음)
  assembly  열린국회정보: 역대 의원 인적사항(ALLNAMEMBER, 생년월일·한자), 현직 의원(생년월일·한자),
            위원회 경력, 겸직 결정, 직무상 국외활동 신고, 의원 SNS, 인사청문회 → data/official/assembly.json
  nec       선관위 당선인(공공데이터포털): 22대 총선 지역구·비례 당선인 득표수·득표율 → data/official/nec_winners.json
            (응답의 주소(addr)는 저장하지 않는다)
  dart      DART 정기보고서: 임원 현황(출생연월→연도만, 주요 경력, 등기·상근, 임기), 최대주주·특수관계인 지분,
            임원 보수 총액(회사 단위) → data/official/dart_people.json
            대상 회사·연도는 data/evidence/people_catalog.json 의 DART 보고서 목록을 따른다.

키(값은 출력하지 않는다): ASSEMBLY_KEY · DATA_GO_KR_KEY · OPENDART_API_KEY(또는 DART_API_KEY).
키가 없는 단계는 조용히 건너뛰고 기존 파일을 유지한다(RULE #79). 기관 서버가 연결을 자주 끊어 요청마다 재시도한다.

  python3 scripts/collect_linkage_sources.py --only assembly,nec,dart
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "official"
UA = "LetsPeopleOfficial/1.0 (https://pyw31337.github.io/people/)"
ASSEMBLY = "https://open.assembly.go.kr/portal/openapi/"
NEC = "https://apis.data.go.kr/9760000/WinnerInfoInqireService2/getWinnerInfoInqire"
DART = "https://opendart.fss.or.kr/api/"
ASSEMBLY_SOURCE = "https://open.assembly.go.kr/portal/data/service/selectAPIServicePage.do/"

# 열린국회정보 서비스 코드 → (저장 이름, 데이터셋 페이지 ID, 추가 인자)
ASSEMBLY_SETS = {
    "members_all": ("ALLNAMEMBER", "OBL7NF0011935G18076", {}),
    "members_22": ("nwvrqwxyaytdsfvhu", "OOWY4R001216HX11439", {}),
    "committee_careers": ("nyzrglyvagmrypezq", "ORNDP7000993P115502", {}),
    "concurrent_posts": ("nahfbzwvatmaxscwq", "OHAC6C000892WC13765", {}),
    "overseas_trips": ("nasnutdbapnfphwyr", "O87UNV000897E818234", {}),
    "sns": ("negnlnyvatsjwocar", "OET0D9001078G318850", {}),
    "hearings": ("nrvsawtaauyihadij", "O4W19G001189TV11044", {}),
}
# 저장할 열(그 밖의 열은 버린다)
KEEP = {
    "members_all": ("NAAS_CD", "NAAS_NM", "NAAS_CH_NM", "BIRDY_DT", "PLPT_NM", "ELECD_NM", "GTELT_ERACO", "NTR_DIV"),
    "members_22": ("MONA_CD", "HG_NM", "HJ_NM", "BTH_DATE", "POLY_NM", "ORIG_NM", "ELECT_GBN_NM", "CMITS", "REELE_GBN_NM", "UNITS", "SEX_GBN_NM"),
    "committee_careers": ("MONA_CD", "HG_NM", "HJ_NM", "FRTO_DATE", "PROFILE_SJ", "PROFILE_UNIT_NM"),
    "concurrent_posts": ("ORD_NUM", "YR", "OPB_DAY", "PN", "CCOF_INST_NM", "PSIT_NM", "CCOF_PSB_YN_CD"),
    "overseas_trips": ("UNIT_NM", "PN", "PURP_RSON", "SCH_DYS", "DSTN_NM", "EXPNS_SUPPT_INST_NM", "REPORT_YN"),
    "sns": ("MONA_CD", "HG_NM", "T_URL", "F_URL", "Y_URL", "B_URL"),
    "hearings": ("APPOINT_GRADE", "APPOINT_NAME", "BILL_NAME", "PROPOSE_DT", "CURR_COMMITTEE", "PRESENT_DT", "PROC_DT", "PROC_RESULT", "LINK_URL", "BILL_NO", "AGE", "BILL_ID"),
}


def fetch(url: str, attempts: int = 30, pause: float = 0.6) -> bytes:
    """기관 서버가 TLS 연결을 자주 끊는다 — 같은 요청을 여러 번 다시 보낸다."""
    last = None
    for attempt in range(attempts):
        target = url
        if attempt % 2 and url.startswith("https://apis.data.go.kr/"):
            target = "http://" + url[len("https://"):]   # 공공데이터포털은 http 도 같은 응답을 준다
        try:
            if attempt % 3 == 2 and shutil.which("curl"):
                # 일부 기관 서버는 파이썬 TLS 연결만 끊는다 — curl 로도 시도한다(주소는 표준입력으로 넘겨 프로세스 목록에 키가 남지 않게).
                done = subprocess.run(["curl", "-sS", "-f", "--max-time", "40", "-A", UA, "-K", "-"],
                                      input=f'url = "{target}"\n'.encode(), capture_output=True, timeout=60)
                if done.returncode == 0 and done.stdout:
                    return done.stdout
                raise RuntimeError(f"curl {done.returncode}")
            with urlopen(Request(target, headers={"User-Agent": UA}), timeout=40) as response:
                return response.read(60_000_000)
        except Exception as error:  # noqa: BLE001 — 재시도 뒤 마지막 오류만 알린다
            last = error
            time.sleep(pause * (1 + attempt % 4))
    raise RuntimeError(f"요청 실패({type(last).__name__})")


def write(name: str, payload: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
    if path.exists() and len(text.encode("utf-8")) < 0.7 * path.stat().st_size:
        # 응답이 이전보다 30% 넘게 줄면 일시 장애로 보고 기존 원장을 지킨다.
        print(f"{name}: 새 응답이 이전보다 크게 작아 덮어쓰지 않음", file=sys.stderr)
        return path
    path.write_text(text, encoding="utf-8")
    return path


def assembly_rows(service: str, key: str, extra: dict, page_size: int = 1000) -> list[dict]:
    rows, page = [], 1
    while True:
        params = {"KEY": key, "Type": "json", "pIndex": page, "pSize": page_size, **extra}
        data = json.loads(fetch(ASSEMBLY + service + "?" + urlencode(params)))
        block = data.get(service)
        if not block:
            code = (data.get("RESULT") or {}).get("CODE", "")
            if code == "INFO-200":
                return rows
            raise RuntimeError(f"{service}: {code}")
        total = block[0]["head"][0]["list_total_count"]
        rows.extend(block[1]["row"])
        if len(rows) >= total or not block[1]["row"]:
            return rows
        page += 1


def collect_assembly(key: str, today: str) -> dict:
    out = {"schema": 1, "collected": today, "sets": {}}
    for name, (service, dataset, extra) in ASSEMBLY_SETS.items():
        rows = assembly_rows(service, key, extra)
        keep = KEEP[name]
        out["sets"][name] = {"source": ASSEMBLY_SOURCE + dataset, "count": len(rows),
                             "rows": [{k: row.get(k) for k in keep if row.get(k) not in (None, "")} for row in rows]}
        print(f"assembly {name}: {len(rows)}")
    return out


def collect_nec(key: str, today: str, elections=(("20240410", 2), ("20240410", 7))) -> dict:
    out = {"schema": 1, "collected": today, "source": "https://www.data.go.kr/data/15000864/openapi.do", "winners": []}
    for sg_id, sg_type in elections:
        page = 1
        while True:
            params = {"serviceKey": unquote(key), "pageNo": page, "numOfRows": 100, "resultType": "json", "sgId": sg_id, "sgTypecode": sg_type}
            body = json.loads(fetch(NEC + "?" + urlencode(params)))["response"]
            if body["header"]["resultCode"] != "INFO-00":
                raise RuntimeError(body["header"]["resultCode"])
            items = (body["body"].get("items") or {}).get("item") or []
            if isinstance(items, dict):
                items = [items]
            for item in items:
                out["winners"].append({k: item.get(k) for k in ("sgId", "sgTypecode", "huboid", "sdName", "sggName", "jdName", "name",
                                                               "hanjaName", "gender", "birthday", "job", "edu", "career1", "career2",
                                                               "dugsu", "dugyul") if item.get(k) not in (None, "")})
            if page * 100 >= int(body["body"].get("totalCount") or 0):
                break
            page += 1
    print(f"nec winners: {len(out['winners'])}")
    return out


def birth_year(value: str) -> str:
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    return digits[:4] if len(digits) >= 4 else ""


def collect_dart(key: str, today: str) -> dict:
    snapshot = json.loads((DATA / "evidence" / "people_catalog.json").read_text(encoding="utf-8"))
    reports = sorted(snapshot.get("dart", {}))
    out = {"schema": 1, "collected": today, "source": "https://opendart.fss.or.kr", "reports": {}}
    for identity in reports:
        corp, year, code = identity.split(":")
        entry = {}
        for api, field in (("exctvSttus", "executives"), ("hyslrSttus", "holders"), ("hmvAuditAllSttus", "pay")):
            params = {"crtfc_key": key, "corp_code": corp, "bsns_year": year, "reprt_code": code}
            data = json.loads(fetch(DART + api + ".json?" + urlencode(params), attempts=6))
            if data.get("status") not in ("000", "013"):
                raise RuntimeError(f"DART {api}: {data.get('status')}")
            entry[field] = data.get("list") or []
        execs = [{"name": r.get("nm", "").strip(), "birth_year": birth_year(r.get("birth_ym", "")), "sex": r.get("sexdstn", ""),
                  "role": (r.get("ofcps") or "").strip(), "registered": r.get("rgist_exctv_at", ""), "fulltime": r.get("fte_at", ""),
                  "duty": " ".join((r.get("chrg_job") or "").replace("ㆍ", " ").split())[:160],
                  "career": " ".join((r.get("main_career") or "").replace("ㆍ", " · ").split())[:240],
                  "relation": r.get("mxmm_shrholdr_relate", "") if r.get("mxmm_shrholdr_relate") not in ("-", None) else "",
                  "tenure_end": r.get("tenure_end_on", "") if r.get("tenure_end_on") not in ("-", None) else "",
                  "receipt": r.get("rcept_no", ""), "basis_date": r.get("stlm_dt", ""), "company": r.get("corp_name", "")}
                 for r in entry["executives"] if (r.get("nm") or "").strip()]
        holders = [{"name": (r.get("nm") or "").strip(), "relation": r.get("relate", ""), "stock": r.get("stock_knd", ""),
                    "shares_end": r.get("trmend_posesn_stock_co", ""), "rate_end": r.get("trmend_posesn_stock_qota_rt", ""),
                    "receipt": r.get("rcept_no", ""), "basis_date": r.get("stlm_dt", "")}
                   for r in entry["holders"] if (r.get("nm") or "").strip() and (r.get("nm") or "").strip() not in ("계", "합계")]
        pay = [{"headcount": r.get("nmpr", ""), "total": r.get("mendng_totamt", ""), "average": r.get("jan_avrg_mendng_am", ""),
                "receipt": r.get("rcept_no", ""), "basis_date": r.get("stlm_dt", "")} for r in entry["pay"]]
        out["reports"][identity] = {"executives": execs, "holders": holders, "pay": pay}
        time.sleep(0.15)
    print(f"dart reports: {len(out['reports'])}")
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="assembly,nec,dart")
    args = parser.parse_args(argv)
    stages = {s.strip() for s in args.only.split(",") if s.strip()}
    today = date.today().isoformat()
    status = 0
    keys = {"assembly": os.environ.get("ASSEMBLY_KEY"), "nec": os.environ.get("DATA_GO_KR_KEY"),
            "dart": os.environ.get("OPENDART_API_KEY") or os.environ.get("DART_API_KEY")}
    jobs = {"assembly": (collect_assembly, "assembly.json"), "nec": (collect_nec, "nec_winners.json"),
            "dart": (collect_dart, "dart_people.json")}
    for stage in ("assembly", "nec", "dart"):
        if stage not in stages:
            continue
        if not keys[stage]:
            print(f"{stage}: 키가 없어 건너뜀")
            continue
        func, name = jobs[stage]
        try:
            write(name, func(keys[stage], today))
        except Exception as error:  # noqa: BLE001 — 한 단계 실패가 다른 단계를 막지 않는다
            print(f"{stage}: 수집 실패 — {error}", file=sys.stderr)
            status = 0
    return status


if __name__ == "__main__":
    sys.exit(main())
