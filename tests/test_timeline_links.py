#!/usr/bin/env python3
"""기록 타임라인 기사 원문 링크 — 인물 페이지(assets/nbp/person.js)의 연결 규칙."""
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class TimelineLinksTest(unittest.TestCase):
    def test_external_article_links_open_in_new_window(self):
        person_js = (ROOT / "assets" / "nbp" / "person.js").read_text(encoding="utf-8")
        self.assertIn('href="${esc(link)}" target="_blank" rel="noopener noreferrer"', person_js)
        self.assertIn("const link = safeLink(a.url);", person_js)
        self.assertIn("/^https?:$/.test(url.protocol)", person_js)

    def test_article_without_url_stays_plain_text(self):
        person_js = (ROOT / "assets" / "nbp" / "person.js").read_text(encoding="utf-8")
        self.assertIn("const tag = link ? 'a' : 'div';", person_js)

    def test_duplicate_articles_keep_url_from_later_source(self):
        person_js = (ROOT / "assets" / "nbp" / "person.js").read_text(encoding="utf-8")
        self.assertIn("if (!safeLink(seen.url) && safeLink(a.url)) seen.url = a.url;", person_js)

    def test_linked_title_has_hover_and_external_cue(self):
        css = (ROOT / "assets" / "nbp" / "components.css").read_text(encoding="utf-8")
        self.assertIn("a.yr-i:hover .yr-t{color:var(--c-accent);text-decoration:underline", css)
        person_js = (ROOT / "assets" / "nbp" / "person.js").read_text(encoding="utf-8")
        self.assertIn('class="yr-ext"', person_js)

    def test_safe_link_allows_only_http_and_https(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node 없음")
        person_js = (ROOT / "assets" / "nbp" / "person.js").read_text(encoding="utf-8")
        line = next(l for l in person_js.splitlines() if "const safeLink" in l).strip()
        expr = line[len("const safeLink = "):].rstrip(";")
        script = (
            f"const safeLink = {expr};\n"
            "const out = [safeLink('https://example.com/a?b=1'), safeLink('http://example.com'), "
            "safeLink('javascript:alert(1)'), safeLink('JAVASCRIPT:alert(1)'), safeLink('data:text/html,x'), "
            "safeLink('/relative'), safeLink(''), safeLink('ftp://example.com')];\n"
            "console.log(JSON.stringify(out));\n"
        )
        result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(
            result.stdout.strip(),
            '["https://example.com/a?b=1","http://example.com/","","","","","",""]')


if __name__ == "__main__":
    unittest.main()
