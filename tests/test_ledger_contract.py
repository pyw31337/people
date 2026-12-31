#!/usr/bin/env python3
"""원장 연결 규격(ledger/index.json · org/case 256-버킷 샤드 · 갭 큐 보강 · case↔law 연계) 단위 테스트."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import fill_gap_queue as gap  # noqa: E402
import ledger_publish as lp  # noqa: E402


class TestLedgerContract(unittest.TestCase):
    def test_shard_hash_matches_lets_entity_js(self) -> None:
        # NFKC, lowercase, whitespace collapse, h = (h * 31 + codePoint) % 256
        self.assertEqual(lp.search_text("  삼성전자  "), "삼성전자")
        self.assertEqual(lp.search_text("ＳＫ\t하이닉스"), "sk 하이닉스")
        # 직접 계산과 일치
        for sample in ("삼성전자", "이태원 참사", "n번방", "김철수", "sk 하이닉스"):
            norm = lp.search_text(sample)
            h = 0
            for ch in norm:
                h = (h * 31 + ord(ch)) % 256
            self.assertEqual(lp.shard_of(sample), f"{h:02x}")

    def test_org_and_case_shards_and_index(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            # person exact shard 1건 생성
            (out / "data" / "search" / "exact").mkdir(parents=True)
            for i in range(256):
                (out / "data" / "search" / "exact" / f"{i:02x}.json").write_text("{}", encoding="utf-8")
            b = lp.shard_of("홍길동")
            (out / "data" / "search" / "exact" / f"{b}.json").write_text(
                json.dumps({"홍길동": [["wd-Q1", "홍길동"]]}, ensure_ascii=False), encoding="utf-8"
            )
            # org index + detail
            (out / "data" / "orgs").mkdir(parents=True)
            oid = "org-0123456789ab"
            (out / "data" / "orgs" / "index.json").write_text(
                json.dumps({"schema": 1, "total": 1, "orgs": [{"id": oid, "name": "삼성전자", "type": "company", "type_kr": "기업"}]}, ensure_ascii=False),
                encoding="utf-8",
            )
            (out / "data" / "orgs" / f"{oid}.json").write_text(
                json.dumps({
                    "id": oid, "name": "삼성전자", "aliases": ["Samsung Electronics"],
                    "type": "company", "type_kr": "기업",
                    "dart": {"corp_code": "00126380", "stock_code": "005930"},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            # crime issues
            (out / "data" / "crime").mkdir(parents=True)
            (out / "data" / "crime" / "issues.json").write_text(
                json.dumps({
                    "schema": 1,
                    "issues": [{"id": "nbang", "title": "n번방(박사방) 사건", "kind": "디지털 성착취", "status": "재판 종료"}],
                }, ensure_ascii=False),
                encoding="utf-8",
            )

            stats = lp.publish_ledger(out, person_count=1, now=datetime(2026, 12, 31, 4, 0, tzinfo=timezone.utc))
            self.assertEqual(stats["org"], 1)
            self.assertEqual(stats["case"], 1)

            idx = json.loads((out / "ledger" / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx["schema"], "lets.ledger_index.v1")
            self.assertEqual(idx["owner"], "people")
            self.assertEqual(idx["kinds"]["org"]["buckets"], 256)
            self.assertEqual(idx["kinds"]["case"]["buckets"], 256)

            # org alias lookup
            org_shard = json.loads((out / "ledger" / "name-shards" / "org" / f"{lp.shard_of('samsung electronics')}.json").read_text(encoding="utf-8"))
            self.assertEqual(org_shard["samsung electronics"][0]["id"], oid)
            self.assertEqual(org_shard["samsung electronics"][0]["corp_code"], "00126380")

            # case parenthetical alias lookup
            case_shard = json.loads((out / "ledger" / "name-shards" / "case" / f"{lp.shard_of('박사방')}.json").read_text(encoding="utf-8"))
            self.assertEqual(case_shard["박사방"][0]["id"], "nbang")

    def test_gap_queue_priority_and_missing(self) -> None:
        state, items = gap.load_queue(None, Path("/nonexistent/people.json"))
        self.assertEqual(state, "missing")
        self.assertEqual(items, [])

        sample = [
            {"name": "일반인물", "entity_kind": "person", "source_service": "culture", "count": 50, "last_seen": "2026-12-31"},
            {"name": "작곡가A", "entity_kind": "person", "source_service": "music", "count": 3, "last_seen": "2026-12-30"},
            {"name": "뉴스기업B", "entity_kind": "org", "source_service": "news", "count": 2, "last_seen": "2026-12-29"},
            {"name": "뉴스기업A", "entity_kind": "org", "source_service": "news", "count": 10, "last_seen": "2026-12-31"},
        ]
        ordered = sorted(sample, key=gap.priority_key)
        self.assertEqual([x["name"] for x in ordered], ["뉴스기업A", "뉴스기업B", "작곡가A", "일반인물"])

    def test_gap_queue_offline_fixture(self) -> None:
        fixture = [
            {"name": "삼성전자", "entity_kind": "org", "source_service": "news", "count": 12, "last_seen": "2026-12-31"},
            {"name": "미등록작곡가테스트999", "entity_kind": "person", "source_service": "music", "count": 5, "last_seen": "2026-12-31"},
        ]
        resolved, review = gap.process_items(fixture, max_items=10, time_budget_sec=30, offline=True)
        self.assertEqual(resolved["schema"], "lets.gap_resolution.v1")
        self.assertEqual(review["schema"], "lets.gap_review.v1")
        self.assertEqual(resolved["stats"]["processed"], 2)
        # 삼성전자는 로컬 원장/DART에서 바로 해석되어야 함
        by_name = {r["name"]: r for r in resolved["resolved"]}
        self.assertIn("삼성전자", by_name)

    def test_crime_issues_law_refs_valid(self) -> None:
        issues = json.loads((ROOT / "data" / "crime" / "issues.json").read_text(encoding="utf-8"))["issues"]
        self.assertGreaterEqual(len(issues), 11)
        statute_count = 0
        precedent_count = 0
        for iss in issues:
            refs = iss.get("law_refs") or {}
            self.assertTrue(refs.get("statutes"), f"missing statutes on {iss['id']}")
            for st in refs["statutes"]:
                self.assertRegex(str(st["id"]), r"^\d{6}$")
                self.assertTrue(st.get("name"))
                statute_count += 1
            for pr in refs.get("precedents") or []:
                self.assertIn(pr["t"], ("prec", "detc", "expc", "decc"))
                self.assertRegex(str(pr["id"]), r"^\d+$")
                self.assertRegex(str(pr["y"]), r"^\d{4}$")
                precedent_count += 1
        self.assertGreaterEqual(statute_count, 20)
        self.assertGreaterEqual(precedent_count, 4)


    def test_person_id_pattern_covers_live_prefixes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            (out / "data" / "search" / "exact").mkdir(parents=True)
            for i in range(256):
                (out / "data" / "search" / "exact" / f"{i:02x}.json").write_text("{}", encoding="utf-8")
            (out / "data" / "orgs").mkdir(parents=True)
            (out / "data" / "orgs" / "index.json").write_text(json.dumps({"orgs": []}), encoding="utf-8")
            lp.publish_ledger(out, person_count=9, now=datetime(2026, 12, 31, tzinfo=timezone.utc))
            idx = json.loads((out / "ledger" / "index.json").read_text(encoding="utf-8"))
            pat = re.compile(idx["kinds"]["person"]["id_pattern"])
            for valid in ("wd-Q494036", "p-131a9c8b718e", "elite-9e02f749d06d", "dart-976f37ce0d",
                          "na-HWI1479R", "hr-ZZ21032", "exec-00126380-jaihyuk-song",
                          "med-doctors-4181507", "med_172102"):
                self.assertIsNotNone(pat.fullmatch(valid), f"Should match {valid}")
            for invalid in ("wd-Q0", "org-7ba1691e2d7a", "bad id", ""):
                self.assertIsNone(pat.fullmatch(invalid), f"Should not match {invalid}")


if __name__ == "__main__":
    unittest.main()
