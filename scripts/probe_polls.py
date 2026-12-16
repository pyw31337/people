#!/usr/bin/env python3
"""지지율 원천 탐색(저장 없음)."""
import json, re, urllib.parse, urllib.request
UA = "LetsPeopleBot/1.0 (https://pyw31337.github.io/people/; poll research)"
def raw(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, repr(e)
def wiki(params):
    s, t = raw("https://ko.wikipedia.org/w/api.php?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"}))
    return json.loads(t)
for q in ["대통령 지지율", "이재명 대통령 지지율", "대한민국 대통령 직무 수행 평가", "한국갤럽 대통령 직무 긍정률"]:
    hits = wiki({"action": "query", "list": "search", "srsearch": q, "srlimit": 8})["query"]["search"]
    print("검색", q, "->", [h["title"] for h in hits])
for t in ["이재명 정부", "대한민국의 대통령 지지율", "대통령 지지율"]:
    p = wiki({"action": "parse", "page": t, "prop": "wikitext|sections", "redirects": 1})
    if "parse" not in p: print("없음", t); continue
    wt = p["parse"]["wikitext"]; print("==", t, len(wt), "표", wt.count("{|"), [s["line"] for s in p["parse"]["sections"]][:30])
    j = wt.find("지지율"); print(wt[max(0, j-100):j+600] if j >= 0 else "지지율 없음")
for u in ["https://www.gallup.co.kr/robots.txt", "https://www.realmeter.net/robots.txt"]:
    s, t = raw(u); print("robots", u, s, t[:300].replace("\n", " | "))
