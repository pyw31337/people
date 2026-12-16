#!/usr/bin/env python3
"""여론조사 원천 탐색: 한국어 위키백과에서 대선 여론조사 문서를 찾고 표 구조를 출력한다(저장 없음)."""
import json, re, sys, urllib.parse, urllib.request

UA = "LetsPeopleBot/1.0 (https://pyw31337.github.io/people/; poll research)"
API = "https://ko.wikipedia.org/w/api.php"

def get(params):
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        return json.load(r)

for q in ["대통령 선거 여론조사", "차기 대통령 선거 여론조사", "차기 대한민국 대통령 선거 후보 지지도", "제22대 대통령 선거"]:
    hits = get({"action": "query", "list": "search", "srsearch": q, "srlimit": 8})["query"]["search"]
    print("검색", q, "->", [h["title"] for h in hits])

titles = [t for t in sys.argv[1:] if t] or ["대한민국 제22대 대통령 선거"]
for t in titles:
    page = get({"action": "parse", "page": t, "prop": "wikitext|sections"})
    if "parse" not in page:
        print("없음", t, page); continue
    wt = page["parse"]["wikitext"]
    print("==", t, len(wt), "bytes; 표", wt.count("{|"), "개")
    print([s["line"] for s in page["parse"]["sections"]][:40])
    i = wt.find("{|")
    print(wt[i:i + 3000])
    j = wt.find("여론조사")
    print("--- 여론조사 첫 언급", j, wt[max(0,j-200):j+400])
