import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_kci_papers as K

XML = """<MetaData><outputData>
<record><journalInfo><journal-name>한국경제학보</journal-name><pub-year>2020</pub-year></journalInfo>
<articleInfo article-id="A1"><title-group><article-title lang="original">금리와 가계부채</article-title></title-group>
<author-group><author>김철수(서울대학교)</author><author>이영희(연세대학교)</author></author-group></articleInfo></record>
<record><journalInfo><journal-name>경제연구</journal-name><pub-year>2018</pub-year></journalInfo>
<articleInfo><title-group><article-title>통화정책 전달경로</article-title></title-group>
<author-group><author>김철수(서울대학교 경제학부)</author></author-group></articleInfo></record>
<record><journalInfo><journal-name>다른학보</journal-name><pub-year>2019</pub-year></journalInfo>
<articleInfo><title-group><article-title>동명이인 논문</article-title></title-group>
<author-group><author>김철수(부산대학교)</author></author-group></articleInfo></record>
</outputData></MetaData>"""

out = K.papers_for("김철수", "서울대학교", "k", lambda params: XML)
assert out["n"] == 2 and out["p"][0][0] == "금리와 가계부채", out
assert K.papers_for("김철수", "부산대학교", "k", lambda p: XML) == {}        # 1편뿐이면 확정하지 않는다
assert K.papers_for("김철수", "", "k", lambda p: XML) == {}                  # 소속을 모르면 확정하지 않는다
print("OK kci")
