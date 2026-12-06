#!/usr/bin/env python3
"""scripts/collect_wikipedia_facts.py — 위키 문법 정리·인포박스·절 목록·리다이렉트·증분 규칙을 가짜 응답으로 검사한다."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_wikipedia_facts as W  # noqa: E402

WT = """{{정보상자 배우
| 이름 = 송강호
| 출생일 = {{출생일과 나이|1967|1|17}}
| 출생지 = [[대한민국]] [[경상남도]] [[김해시]]<ref>출처</ref>
| 학력 = [[경남정보대학교]]<br>[[부산대학교]] 중퇴
| 소속사 = [[마이컴퍼니]]
| 수상 = [[청룡영화상]] 남우주연상
| 웹사이트 = [https://example.com 공식]
| 무관한항목 = 버려짐
}}
'''송강호'''는 배우이다.

== 경력 ==
* 1991년 연극 《붉은 낙타》 데뷔<ref name="a"/>
* [[봉준호]] 감독과 《살인의 추억》 (2003)
* 1991년 연극 《붉은 낙타》 데뷔
== 수상 ==
* 2019년 [[칸 영화제]] 황금종려상 ([[기생충]])
== 외부 링크 ==
* 무시됨
"""
EXTRACT = "송강호는 대한민국의 배우이다. " + "그는 많은 작품에 출연했다. " * 40

info = W.parse_infobox(WT)
assert info["birth"] == "1967-1-17" and info["birthplace"] == "대한민국 경상남도 김해시", info
assert info["edu"] == "경남정보대학교, 부산대학교 중퇴" and info["org"] == "마이컴퍼니" and info["award"].endswith("남우주연상"), info
assert info["site"] == "공식" and "무관한항목" not in info
sections = W.parse_sections(WT)
assert sections["career"] == ["1991년 연극 《붉은 낙타》 데뷔", "봉준호 감독과 《살인의 추억》 (2003)"], sections   # 중복·각주 제거
assert sections["award"] == ["2019년 칸 영화제 황금종려상 (기생충)"] and "무시됨" not in str(sections)
s = W.summarize(EXTRACT); assert len(s) <= W.SUMMARY_MAX + 2 and s.startswith("송강호는"), len(s)
assert W.title_of("https://ko.wikipedia.org/wiki/%EC%86%A1%EA%B0%95%ED%98%B8_(%EB%B0%B0%EC%9A%B0)") == "송강호 (배우)"
assert W.title_of("https://en.wikipedia.org/wiki/X") == "" and W.parse_infobox("본문만") == {}

# 리다이렉트: 요청한 제목으로 되돌아와야 한다
def fake(query):
    assert query["action"] == "query" and len(query["titles"].split("|")) <= 20
    return {"query": {"redirects": [{"from": "송강호 (배우)", "to": "송강호"}],
                      "pages": [{"title": "송강호", "extract": EXTRACT, "revisions": [{"slots": {"main": {"content": WT}}}]},
                                {"title": "없는문서", "missing": True}]}}
res = W.collect(["wd-Q1", "wd-Q2"], {"wd-Q1": "송강호 (배우)", "wd-Q2": "없는문서"}, fetch=fake)
assert res["wd-Q1"]["t"] == "송강호 (배우)" and "i" in res["wd-Q1"] and "x" in res["wd-Q1"] and "wd-Q2" not in res, res.keys()

# 증분: 처음 보는 사람 먼저 → 지명도 순, 60일 안에 확인한 사람은 건너뜀
found = {"wd-A": ("a", 10), "wd-B": ("b", 99), "wd-C": ("c", 50)}
today = date(2026, 12, 6)
assert W.due(found, {"wd-B": "2026-12-01"}, 5, today) == ["wd-C", "wd-A"]
assert W.due(found, {}, 2, today) == ["wd-B", "wd-C"]
print("OK wikipedia facts")
