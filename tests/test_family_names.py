import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from family_names import family_name, split_family_names  # noqa: E402

SPEC = importlib.util.spec_from_file_location("build_public_site", ROOT / "scripts" / "build_public_site.py")
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)


class FamilyNamesTest(unittest.TestCase):
    def test_spouse_parenthetical_comma_not_split(self):
        # 정가은(wd-Q6180236): 배우자 1명이 결혼/이혼 이벤트로 쪼개지던 사례
        self.assertEqual(split_family_names("김유진 (2016년 결혼, 2018년 이혼)"), ["김유진"])

    def test_event_only_fragment_has_no_name(self):
        self.assertEqual(family_name("2018년 이혼)"), "")
        self.assertEqual(family_name("(2016년 결혼"), "")
        self.assertEqual(family_name("김유진 (2016년 결혼"), "김유진")
        self.assertEqual(split_family_names("2018년 이혼"), [])

    def test_multiple_spouses_and_alias_parenthetical(self):
        self.assertEqual(
            split_family_names("마둥민 (馬東敏, Dongmin Ma), 김철수 (2010년 결혼; 2015년 이혼)"),
            ["마둥민", "김철수"])

    def test_family_rel_merges_fragments_and_duplicates(self):
        rel, labels = BUILD.family_rel({
            "id": "wd-Q6180236", "name": "정가은",
            "relatives": [{"kind": "spouse", "name": "김유진", "id": "wd-Q9"},
                          {"kind": "spouse", "name": "김유진 (2016년 결혼", "id": "wd-Q9"}],
            "family": {"spouse": ["김유진 (2016년 결혼", "2018년 이혼)"]},
        })
        self.assertEqual(len(rel), 1)
        self.assertEqual(labels[rel[0][0]][0], "김유진")

    def test_person_js_hides_nameless_family_rows(self):
        person_js = (ROOT / "assets" / "nbp" / "person.js").read_text(encoding="utf-8")
        self.assertIn("const name = famName((L[r[0]] || [])[0] || '');", person_js)
        self.assertIn("if (!name || name === rawName || name === nm) continue;", person_js)


if __name__ == "__main__":
    unittest.main()
