import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_public_site", ROOT / "scripts" / "build_public_site.py")
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)


class FamilyLedgerTest(unittest.TestCase):
    def test_bundle_carries_facts_rel_first(self):
        bundle = BUILD.person_bundle({
            "id": "wd-Q1", "name": "본인",
            "relatives": [
                {"kind": "spouse", "name": "배우자", "id": "wd-Q2"},
                {"kind": "father", "name": "부친"},
                {"kind": "child", "name": "본인", "id": "wd-Q1"},
            ],
            "family": {"spouse": ["배우자"], "mother": ["모친"]},
        })
        self.assertEqual([row[2] for row in bundle["rel"]], ["spouse", "father", "mother"])
        self.assertEqual(bundle["rel"][0][0], "wd:Q2")
        self.assertEqual(bundle["L"]["wd:Q2"], ["배우자", "family", "배우자", None, 1])
        self.assertEqual(bundle["L"]["fam:모친"][4], 0)

    def test_bundle_without_family_omits_rel(self):
        bundle = BUILD.person_bundle({"id": "wd-Q1", "name": "본인"})
        self.assertNotIn("rel", bundle)
        self.assertNotIn("L", bundle)

    def test_merge_keeps_whole_rel(self):
        people_js = (ROOT / "js" / "people-nbp.js").read_text(encoding="utf-8")
        person_js = (ROOT / "assets" / "nbp" / "person.js").read_text(encoding="utf-8")
        self.assertIn("return { rel: [...ledger.rel, ...rest], labels };", people_js)
        self.assertIn("학연(school)·경력(career)", people_js)
        self.assertIn("B.rel = [...v, ...rest];", person_js)


if __name__ == "__main__":
    unittest.main()
