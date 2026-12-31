#!/usr/bin/env python3
"""기업·단체 원장과 학제 추산이 공개 규칙대로 만들어지는지 검사한다.

  python3 tests/test_orgs.py
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_public_site as B  # noqa: E402
import orgs  # noqa: E402
import sync_asset_symbols as asset_symbols  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("  ok  " if cond else "  FAIL ") + msg)
    fails += not cond


# ── 이름 정리·분류 ──
check(orgs.clean_name("(주)카카오") == "카카오", "법인 표기를 이름에서 뺀다")
check(orgs.clean_name("주식회사 블러썸 엔터테인먼트") == "블러썸 엔터테인먼트", "‘주식회사’ 접두어를 뺀다")
check(not orgs.usable("무소속") and not orgs.usable("대한민국 의료계"), "소속이 아닌 값을 조직으로 만들지 않는다")
check(orgs.classify("블러썸 엔터테인먼트", set()) == "agency", "엔터테인먼트사는 소속사·제작사")
check(orgs.classify("KBS", set()) == "broadcast", "방송사는 방송·언론")
check(orgs.classify("더불어민주당", set()) == "party", "정당은 정당")
check(orgs.classify("국민의힘", set()) == "party", "국민의힘도 정당")
check(orgs.classify("국민구제당", set()) == "party", "‘당’으로 끝나는 다른 나라 정당도 정당")
check(orgs.classify("CJ제일제당", {"CJ제일제당"}) == "company", "DART 상장법인 CJ제일제당은 ‘당’으로 끝나도 기업")
check(orgs.classify("국순당", {"국순당"}) == "company", "DART 상장법인 국순당도 기업")
check(orgs.classify("삼성전자", {"삼성전자"}) == "company", "DART 상장법인은 기업")
check(orgs.classify("서울대학교", set()) == "school", "대학교는 학교")
check(orgs.org_id("카카오") == orgs.org_id("카카오"), "조직 ID는 같은 이름에 늘 같다")
check(len(orgs.org_id("카카오")) == 16, "조직 ID는 org- + 12자리")

# ── 렛츠에셋 종목 키 ──
universe = {"items": [["005930", "삼성전자", "KOSPI", "stock"], ["032800", "판타지오", "KOSDAQ", "stock"],
                      ["0017J0", "세미티에스", "KOSDAQ", "stock"], ["069500", "KODEX 200", "KOSPI", "etf"],
                      ["AAPL", "Apple", "NASDAQ", "stock"]]}
check(asset_symbols.symbols_from_universe(universe) == {"005930": "005930.KS", "032800": "032800.KQ", "0017J0": "0017J0.KQ"},
      "국내 상장 주식만 종목 키(시장 .KS/.KQ)로 바꾼다")
check(asset_symbols.names_from_universe(universe) == {"005930": "삼성전자", "032800": "판타지오", "0017J0": "세미티에스"},
      "국내 상장 주식만 종목 이름을 따로 모은다")
stock_symbols = asset_symbols.load()
check(stock_symbols.get("005930") == "005930.KS" and stock_symbols.get("032800") == "032800.KQ",
      "저장한 렛츠에셋 종목 표에 대표 종목이 있다")

# ── 소속 인물 다듬기 ──
members = [{"id": f"wd-Q{i}", "name": f"사람{i}", "role": "소속", "start": str(2000 + i), "end": "",
            "source": "wikidata", "rank": i} for i in range(300)]
org = {"id": orgs.org_id("테스트"), "name": "테스트", "aliases": [], "members": members, "sources": []}
prepared = orgs.prepare(org, limit=160)
check(len(prepared["members"]) == 160 and prepared["member_count"] == 300 and prepared["truncated"],
      "소속 인물은 상한까지만, 전체 수는 따로 남긴다")
starts = [member["start"] for member in prepared["members"]]
check(starts == sorted(starts), "기간 순으로 정렬한다")

# ── 학제 추산 ──
profiles = {
    "wd-Q1": {"id": "wd-Q1", "name": "차태현", "description": "대한민국의 배우", "birth_date": "1976-03-25",
              "educations": ["서울일원초등학교", "중동중학교", "서초고등학교", "경기대학교"], "source": "wikidata_sparql"},
    "wd-Q2": {"id": "wd-Q2", "name": "John Smith", "description": "American actor", "birth_date": "1976-03-25",
              "educations": ["Harvard University"], "source": "wikidata_sparql"},
}
B.estimate_education_periods(profiles)
check(profiles["wd-Q1"].get("edu_periods") == {"서울일원초등학교": [1983, 1989], "중동중학교": [1989, 1992],
                                               "서초고등학교": [1992, 1995]},
      "초·중·고 기간을 학제로 추산한다")
check(profiles["wd-Q1"].get("edu_estimated") and "경기대학교" not in profiles["wd-Q1"]["edu_estimated"],
      "대학은 추산하지 않는다")
check("edu_periods" not in profiles["wd-Q2"], "대한민국 인물이 아니면 추산하지 않는다")

# ── 원장 쓰기 ──
with tempfile.TemporaryDirectory() as tmp:
    data, out = Path(tmp) / "data", Path(tmp) / "out"
    (data / "evidence").mkdir(parents=True)
    (data / "evidence" / "dart_corp_codes.json").write_text(
        json.dumps({"corps": [{"corp_code": "00126380", "name": "삼성전자", "stock_code": "005930"}]}), encoding="utf-8")
    (data / "evidence" / "asset_stock_symbols.json").write_text(
        json.dumps({"schema": 1, "symbols": {"005930": "005930.KS"}}), encoding="utf-8")
    profiles = {
        "wd-Q1": {"id": "wd-Q1", "name": "이재용", "photo_url": "", "sitelinks": 30,
                  "affiliations": [{"org": "삼성전자", "start": 1991}], "primary_org": "삼성전자"},
        "wd-Q2": {"id": "wd-Q2", "name": "차태현", "photo_url": "", "sitelinks": 20,
                  "agencies": [{"name": "블러썸 엔터테인먼트", "current": True, "source": "wikipedia"}]},
    }
    stats = orgs.write(data, out, profiles, {}, "2026-12-07")
    index = json.loads((out / "data" / "orgs" / "index.json").read_text(encoding="utf-8"))
    names = {row["name"] for row in index["orgs"]}
    check(stats["orgs"] == 2 and {"삼성전자", "블러썸 엔터테인먼트"} == names, "소속 기록에서 조직을 만든다")
    samsung = next(row for row in index["orgs"] if row["name"] == "삼성전자")
    detail = json.loads((out / "data" / "orgs" / f"{samsung['id']}.json").read_text(encoding="utf-8"))
    check(detail["dart"]["stock_code"] == "005930" and detail["members"][0]["id"] == "wd-Q1",
          "DART 상장법인 연결과 소속 인물")
    check(detail.get("asset_symbol") == "005930.KS" and stats.get("asset_links") == 1,
          "종목코드가 같은 기업에 렛츠에셋 종목 키를 붙인다")
    other = next(row for row in index["orgs"] if row["name"] == "블러썸 엔터테인먼트")
    other_detail = json.loads((out / "data" / "orgs" / f"{other['id']}.json").read_text(encoding="utf-8"))
    check("asset_symbol" not in other_detail, "종목코드가 없으면 렛츠에셋 링크를 만들지 않는다")
    check(profiles["wd-Q2"]["org_links"]["블러썸 엔터테인먼트"] == orgs.org_id("블러썸 엔터테인먼트"),
          "인물에 조직 링크를 붙인다")
    check((out / "data" / "orgs" / "hits.json").exists(), "검색용 가벼운 색인도 쓴다")

# ── 상장법인 씨앗: 소속 기록에 없는 국내 상장사를 기업 org로 올린다 ──
with tempfile.TemporaryDirectory() as tmp:
    data, out = Path(tmp) / "data", Path(tmp) / "out"
    (data / "evidence").mkdir(parents=True)
    (data / "evidence" / "dart_corp_codes.json").write_text(json.dumps({"corps": [
        {"corp_code": "00126380", "name": "삼성전자", "stock_code": "005930"},
        {"corp_code": "00113359", "name": "교보증권", "stock_code": "030610"},
        {"corp_code": "00311030", "name": "미래에셋증권", "stock_code": "037620"},
        {"corp_code": "00111722", "name": "미래에셋증권", "stock_code": "006800"},
        {"corp_code": "00635134", "name": "CJ제일제당", "stock_code": "097950"},
        {"corp_code": "00999001", "name": "비상장법인", "stock_code": ""},
    ]}, ensure_ascii=False), encoding="utf-8")
    (data / "evidence" / "asset_stock_symbols.json").write_text(json.dumps({"schema": 1, "symbols": {
        "005930": "005930.KS", "030610": "030610.KS", "006800": "006800.KS", "005935": "005935.KS",
        "097950": "097950.KS"}, "names": {"005930": "삼성전자", "030610": "교보증권",
        "006800": "미래에셋증권", "005935": "삼성전자우", "097950": "CJ제일제당"}},
        ensure_ascii=False), encoding="utf-8")
    (data / "logos").mkdir(parents=True)
    (data / "logos" / "sites.json").write_text(json.dumps({"schema": 1, "sites": {"교보증권": "kyobo.com"}},
                                                         ensure_ascii=False), encoding="utf-8")
    profiles = {
        "wd-Q1": {"id": "wd-Q1", "name": "이재용", "photo_url": "", "sitelinks": 30,
                  "affiliations": [{"org": "삼성전자", "start": 1991}], "primary_org": "삼성전자"},
        "wd-Q3": {"id": "wd-Q3", "name": "시험인물", "photo_url": "", "sitelinks": 1,
                  "affiliations": [{"org": "CJ제일제당", "start": 2010}]},
    }
    stats = orgs.write(data, out, profiles, {}, "2026-12-07")
    index = json.loads((out / "data" / "orgs" / "index.json").read_text(encoding="utf-8"))
    rows = {row["name"]: row for row in index["orgs"]}
    check(set(rows) == {"삼성전자", "교보증권", "미래에셋증권", "CJ제일제당"} and stats["seeded_companies"] == 2,
          "소속 기록에 없는 국내 상장법인만 기업 org로 더한다(비상장법인 제외)")
    check(index["types"].get("company") == 4 and rows["CJ제일제당"]["type"] == "company",
          "CJ제일제당은 정당이 아니라 기업으로 분류한다")
    kyobo = json.loads((out / "data" / "orgs" / f"{rows['교보증권']['id']}.json").read_text(encoding="utf-8"))
    check(kyobo["type"] == "company" and kyobo["member_count"] == 0 and kyobo["members"] == [],
          "씨앗 기업은 소속 인물 0명의 기업 org로 만든다")
    check(kyobo["dart"] == {"corp_code": "00113359", "stock_code": "030610"}
          and kyobo.get("stock_code") == "030610" and kyobo.get("asset_symbol") == "030610.KS",
          "씨앗 기업에 DART 고유번호·종목코드와 렛츠에셋 종목 키를 붙인다")
    check(kyobo["info"].get("website") == "https://kyobo.com" and kyobo.get("logo", "") == "",
          "공식 홈페이지로 모은 도메인은 기업 정보에 쓰고 외부 파비콘 핫링크는 쓰지 않는다")
    future = json.loads((out / "data" / "orgs" / f"{rows['미래에셋증권']['id']}.json").read_text(encoding="utf-8"))
    check(future["stock_code"] == "006800", "같은 이름에 옛 종목코드가 있으면 현재 상장 종목코드를 고른다")
    samsung = json.loads((out / "data" / "orgs" / f"{rows['삼성전자']['id']}.json").read_text(encoding="utf-8"))
    check("삼성전자우" in samsung["aliases"] and rows["삼성전자"]["count"] == 1,
          "우선주는 대표 보통주 org의 다른 표기로 붙이고 소속 인물은 유지한다")
    check(rows["교보증권"].get("stock_code") == "030610" and rows["교보증권"]["count"] == 0,
          "색인에도 종목코드를 남긴다")

print(f"\n실패 {fails} 건")
sys.exit(1 if fails else 0)
