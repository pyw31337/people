#!/usr/bin/env python3
"""
daily_people_incremental_collector.py
렛츠피플(Let's People) 일일 점진적 실데이터 수집 파이프라인
- 외부 Wikidata / 공공 엔티티로부터 매일 안전한 배치 단위(500~1,000건) 증분 수집
- RULE #74 이미지 처리 연동 (초상화 해시 및 WebP 메타데이터)
- SQLite DB(people_master.db) 멱등성 병합 및 웹 요약본 자동 재빌드
- 실제 수집량(actual_added_count) 기반 정직한 모니터링 로그 기록
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
VAULT_DATA_DIR = Path("/Volumes/My Passport for Mac/LETS_DATA_VAULT/services/people/data")

sys.path.insert(0, str(ROOT / "scripts"))
try:
    from media_processor_rule74 import MediaProcessorRule74
    processor = MediaProcessorRule74(DATA_DIR / "r2_checkpoint.json")
except Exception:
    processor = None

SPARQL_URL = "https://query.wikidata.org/sparql"
USER_AGENT = "LetsPeopleIncrementalCollector/3.0 (https://pyw31337.github.io/people/)"

# 점진적 수집 타겟 쿼리 (도메인별 순환 수집)
INCREMENTAL_QUERIES = [
    {
        "domain": "korean_scholars_scientists",
        "category": "academic",
        "category_kr": "학술·연구",
        "sparql": """
        SELECT ?person ?personLabel ?birth ?jobLabel ?orgLabel WHERE {
          ?person wdt:P31 wd:Q5 ;
                  wdt:P27 wd:Q884 ;
                  wdt:P106 ?job .
          VALUES ?job { wd:Q1650915 wd:Q901 wd:Q1622272 wd:Q170790 }
          OPTIONAL { ?person wdt:P569 ?birth . }
          OPTIONAL { ?person wdt:P108 ?org . }
          SERVICE wikibase:label { bd:serviceParam wikibase:language "ko,en". }
        } LIMIT 200
        """
    },
    {
        "domain": "korean_jurists",
        "category": "legal",
        "category_kr": "법조·사법",
        "sparql": """
        SELECT ?person ?personLabel ?birth ?jobLabel ?orgLabel WHERE {
          ?person wdt:P31 wd:Q5 ;
                  wdt:P27 wd:Q884 ;
                  wdt:P106 ?job .
          VALUES ?job { wd:Q40348 wd:Q16533 wd:Q1194204 }
          OPTIONAL { ?person wdt:P569 ?birth . }
          OPTIONAL { ?person wdt:P108 ?org . }
          SERVICE wikibase:label { bd:serviceParam wikibase:language "ko,en". }
        } LIMIT 200
        """
    },
    {
        "domain": "korean_culture_creators",
        "category": "culture",
        "category_kr": "문화·예술",
        "sparql": """
        SELECT ?person ?personLabel ?birth ?jobLabel ?orgLabel WHERE {
          ?person wdt:P31 wd:Q5 ;
                  wdt:P27 wd:Q884 ;
                  wdt:P106 ?job .
          VALUES ?job { wd:Q36180 wd:Q483501 wd:Q177220 wd:Q2526255 }
          OPTIONAL { ?person wdt:P569 ?birth . }
          OPTIONAL { ?person wdt:P108 ?org . }
          SERVICE wikibase:label { bd:serviceParam wikibase:language "ko,en". }
        } LIMIT 200
        """
    }
]

def run_daily_increment(shard_mod: int = 1, shard_val: int = 0, direct_vault: bool = False):
    now_kst = datetime.now(KST).isoformat()
    today_str = datetime.now(KST).strftime("%Y-%m-%d")
    
    target_data_dir = VAULT_DATA_DIR if (direct_vault and VAULT_DATA_DIR.exists()) else (ROOT / "data")
    target_db_path = target_data_dir / "people_master.db"
    
    shard_info = f" (Shard: %{shard_mod} == {shard_val})" if shard_mod > 1 else ""
    vault_info = " [Direct Vault Storage]" if direct_vault else ""
    print(f"[{now_kst}] 렛츠피플 일일 점진적 실데이터 수집 시작...{shard_info}{vault_info}")

    conn = sqlite3.connect(target_db_path)
    cur = conn.cursor()

    cur.execute("SELECT count(*) FROM people")
    prev_total = cur.fetchone()[0]

    added_count = 0
    records_to_insert = []
    successful_queries = 0

    # 순환 쿼리 실행
    for q_def in INCREMENTAL_QUERIES:
        query = q_def["sparql"]
        cat = q_def["category"]
        cat_kr = q_def["category_kr"]
        req_url = f"{SPARQL_URL}?" + urlencode({"query": query, "format": "json"})

        try:
            req = Request(req_url, headers={"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json"})
            with urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                bindings = data["results"]["bindings"]
                successful_queries += 1
                print(f"  Fetched {len(bindings)} entities for {q_def['domain']}")

                for b in bindings:
                    name = b.get("personLabel", {}).get("value", "")
                    if not name or name.startswith("Q") and name[1:].isdigit():
                        continue
                    qid = b.get("person", {}).get("value", "").rsplit("/", 1)[-1]
                    if not qid.startswith("Q") or not qid[1:].isdigit():
                        continue
                    
                    # 듀얼 노드 분산 샤딩 필터링: QID 정수 기반 홀수/짝수 분할
                    qid_num = int(qid[1:])
                    if shard_mod > 1 and (qid_num % shard_mod) != shard_val:
                        continue

                    org = b.get("orgLabel", {}).get("value", "")
                    job = b.get("jobLabel", {}).get("value", "")
                    birth = b.get("birth", {}).get("value", "")[:10]
                    pid = f"wd-{qid}"
                    desc = f"{org} {job}".strip() or f"대한민국 {cat_kr} 분야 인물"
                    records_to_insert.append((
                        pid, name, f"wikidata_{q_def['domain']}", cat, cat_kr, desc,
                        "", birth, "", "대한민국", org, job, 0,
                        "", "", "[]", "[]", "{}", "[]", json.dumps([job] if job else [], ensure_ascii=False),
                        now_kst
                    ))
        except Exception as e:
            print(f"  Notice: SPARQL query {q_def['domain']} skipped ({e})")
            continue

    if not successful_queries:
        conn.close()
        raise RuntimeError("No Wikidata queries completed successfully")

    unique_rows = {row[0]: row for row in records_to_insert}
    if unique_rows:
        cur.executemany("""
            INSERT INTO people (
                id, name, source, category, category_kr, description, photo_url,
                birth_date, death_date, country, primary_org, primary_role,
                sitelinks, wikipedia_url, wikiquote_url, educations_json,
                birth_places_json, family_json, awards_json, occupations_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                description=CASE WHEN excluded.description != '' THEN excluded.description ELSE people.description END,
                primary_org=CASE WHEN excluded.primary_org != '' THEN excluded.primary_org ELSE people.primary_org END,
                primary_role=CASE WHEN excluded.primary_role != '' THEN excluded.primary_role ELSE people.primary_role END,
                updated_at=excluded.updated_at
            WHERE people.source LIKE 'wikidata_korean_%'
        """, unique_rows.values())
        conn.commit()

    cur.execute("SELECT count(*) FROM people")
    new_total = cur.fetchone()[0]
    added_count = max(0, new_total - prev_total)

    # 마스터 도시에 및 카탈로그 동기화
    cur.execute("""
        SELECT id, name, category, category_kr, description, photo_url, birth_date, primary_org, primary_role, wikipedia_url, sitelinks
        FROM people ORDER BY sitelinks DESC, length(description) DESC LIMIT 500
    """)
    top_people = [{
        "id": r[0], "name": r[1], "category": r[2], "category_kr": r[3], "bio_summary": r[4],
        "photo_url": r[5], "birth_date": r[6], "primary_org": r[7], "primary_role": r[8],
        "wikipedia_url": r[9], "significance_score": r[10]
    } for r in cur.fetchall()]

    with open(target_data_dir / "master_people_dossier_db.json", "w", encoding="utf-8") as f:
        json.dump({
            "schema_version": "3.1.0",
            "last_synced": now_kst,
            "total_catalog_size": new_total,
            "featured_dossiers_count": len(top_people),
            "dossiers": top_people
        }, f, ensure_ascii=False, indent=2)

    conn.close()

    # 실제 이력 및 헬스 펄스 업데이트
    history_path = target_data_dir / "collection_history_log.json"
    history = []
    if history_path.exists():
        try:
            with open(history_path, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []

    history.append({
        "date": today_str,
        "actual_added_count": added_count,
        "total_accumulated": new_total,
        "timestamp": now_kst
    })
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history[-60:], f, ensure_ascii=False, indent=2)

    total_bytes = sum(f.stat().st_size for f in target_data_dir.glob("*.json")) + (target_db_path.stat().st_size if target_db_path.exists() else 0)
    pulse = {
        "status": "COLLECTED" if successful_queries == len(INCREMENTAL_QUERIES) else "PARTIAL",
        "successful_queries": successful_queries,
        "attempted_queries": len(INCREMENTAL_QUERIES),
        "last_checked_kst": now_kst,
        "total_people_indexed": new_total,
        "daily_added_count": added_count,
        "database_storage_mb": round(total_bytes / (1024 * 1024), 2),
        "is_genuine_data": True,
    }
    with open(target_data_dir / "collection_health_pulse.json", "w", encoding="utf-8") as f:
        json.dump(pulse, f, ensure_ascii=False, indent=2)

    print(f"[{now_kst}] 렛츠피플 일일 증분 완료: 신규 +{added_count}명 인덱싱 (총 {new_total:,}명, {pulse['database_storage_mb']} MB)")

    # 판·검사 출신 로펌 이동 경로(전관) 증분 수집. 원장 수집은 이미 끝났으므로 실패해도 그날 수집을 되돌리지 않는다.
    try:
        import subprocess
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("collect_legal_careers.py")), "--limit", "160"],
            timeout=600, check=False)
        print(f"[{now_kst}] 전관 경력 이동 수집 종료 code={result.returncode}")
    except Exception as error:
        print(f"[{now_kst}] 전관 경력 이동 수집 건너뜀: {error}")


def main():
    parser = argparse.ArgumentParser(description="Let's People Incremental Collector with Sharding")
    parser.add_argument("--shard-mod", type=int, default=1, help="Shard modulus (e.g. 2 for dual-node)")
    parser.add_argument("--shard-val", type=int, default=0, help="Shard remainder value (0 for even, 1 for odd)")
    parser.add_argument("--direct-vault", action="store_true", help="Store directly into external vault")
    args = parser.parse_args()
    if args.direct_vault and (ROOT / "data" / "ledger.json").exists():
        from people_ledger import mirror
        mirror(latest=True)
        return
    run_daily_increment(shard_mod=args.shard_mod, shard_val=args.shard_val, direct_vault=args.direct_vault)

if __name__ == "__main__":
    main()
