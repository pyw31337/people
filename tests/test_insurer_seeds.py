#!/usr/bin/env python3
"""렛츠인슈 보험사 씨앗(data/orgs/insurer_seeds.json)과 모회사↔자회사 관계 단위 테스트."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import orgs  # noqa: E402


class InsurerSeedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.seeds = json.loads((ROOT / "data" / "orgs" / "insurer_seeds.json").read_text(encoding="utf-8"))

    def test_seed_file_covers_33_insurers(self) -> None:
        ids = [row["insurer_id"] for row in self.seeds["insurers"]]
        self.assertEqual(len(ids), 33)
        self.assertEqual(len(set(ids)), 33)
        mapped = [row for row in self.seeds["insurers"] if row.get("people_org_id")]
        self.assertEqual(len(mapped), 9)
        self.assertEqual(len(self.seeds["orgs"]), 24)
        codes = [row["dart_corp_code"] for row in self.seeds["insurers"]]
        self.assertTrue(all(len(c) == 8 and c.isdigit() for c in codes))
        self.assertEqual(len(set(codes)), 33)

    def test_seed_ids_are_stable_name_hashes(self) -> None:
        for row in self.seeds["orgs"]:
            self.assertEqual(orgs.org_id(row["name"]), orgs.org_id(orgs.clean_name(row["name"])))

    def test_existing_org_is_reused_not_duplicated(self) -> None:
        existing = {"org-aaaaaaaaaaaa": {"id": "org-aaaaaaaaaaaa", "name": "KB손해보험", "aliases": [], "members": [], "sources": []}}
        seeds = {"orgs": [{"insurer_id": "insurer-004", "name": "KB손해보험", "aliases": ["케이비손해보험"]}]}
        resolved, added = orgs.seed_insurers(existing, seeds, {})
        self.assertEqual(added, 0)
        self.assertEqual(resolved["insurer-004"], "org-aaaaaaaaaaaa")
        self.assertEqual(len(existing), 1)

    def test_alias_match_reuses_existing_org(self) -> None:
        existing = {"org-bbbbbbbbbbbb": {"id": "org-bbbbbbbbbbbb", "name": "케이비손해보험", "aliases": [], "members": [], "sources": []}}
        seeds = {"orgs": [{"insurer_id": "insurer-004", "name": "KB손해보험", "aliases": ["케이비손해보험"]}]}
        resolved, added = orgs.seed_insurers(existing, seeds, {})
        self.assertEqual(added, 0)
        self.assertEqual(resolved["insurer-004"], "org-bbbbbbbbbbbb")

    def test_ambiguous_match_creates_nothing(self) -> None:
        existing = {
            "org-aaaaaaaaaaaa": {"id": "org-aaaaaaaaaaaa", "name": "KB손해보험", "aliases": [], "members": [], "sources": []},
            "org-bbbbbbbbbbbb": {"id": "org-bbbbbbbbbbbb", "name": "케이비손해보험", "aliases": [], "members": [], "sources": []},
        }
        seeds = {"orgs": [{"insurer_id": "insurer-004", "name": "KB손해보험", "aliases": ["케이비손해보험"]}]}
        resolved, added = orgs.seed_insurers(existing, seeds, {})
        self.assertEqual(added, 0)
        self.assertNotIn("insurer-004", resolved)
        self.assertEqual(len(existing), 2)

    def test_new_seed_and_relations_both_directions(self) -> None:
        existing = {"org-0ce5b550c789": {"id": "org-0ce5b550c789", "name": "KB금융", "aliases": [], "members": [], "sources": []}}
        seeds = {
            "orgs": [{"insurer_id": "insurer-004", "name": "KB손해보험", "aliases": []}],
            "relations": [{"child": "insurer-004", "parent": {"id": "org-0ce5b550c789", "name": "KB금융"},
                           "relation": "subsidiary", "stake_pct": 100.0, "basis": "test", "source": "OpenDART"}],
        }
        resolved, added = orgs.seed_insurers(existing, seeds, {})
        self.assertEqual(added, 1)
        child = resolved["insurer-004"]
        rels = orgs.insurer_relations(seeds, resolved, existing)
        self.assertEqual(rels[child][0]["kind"], "parent")
        self.assertEqual(rels[child][0]["id"], "org-0ce5b550c789")
        self.assertEqual(rels["org-0ce5b550c789"][0]["kind"], "subsidiary")
        self.assertEqual(rels["org-0ce5b550c789"][0]["id"], child)

    def test_relations_reference_known_insurers(self) -> None:
        ids = {row["insurer_id"] for row in self.seeds["insurers"]}
        for rel in self.seeds["relations"]:
            self.assertIn(rel["child"], ids)
            parent = rel["parent"]
            self.assertTrue(parent.get("id") or parent.get("insurer_id") or parent.get("name"))
            if parent.get("insurer_id"):
                self.assertIn(parent["insurer_id"], ids)
            self.assertIn(rel["relation"], ("subsidiary", "major_shareholder", "parent_external"))
            self.assertTrue(rel.get("basis"))


if __name__ == "__main__":
    unittest.main()
