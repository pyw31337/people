#!/usr/bin/env python3
"""여론조사 원천 탐색(저장 없음): 공공데이터포털 robots·검색 결과 요약."""
import re, urllib.parse, urllib.request
UA = "LetsPeopleBot/1.0 (https://pyw31337.github.io/people/; poll research)"
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, repr(e)
s, t = get("https://www.data.go.kr/robots.txt"); print("robots", s, t[:600])
for kw in ["여론조사", "선거여론조사"]:
    url = "https://www.data.go.kr/tcs/dss/selectDataSetList.do?keyword=" + urllib.parse.quote(kw)
    s, t = get(url); print("검색", kw, s, len(t))
    titles = re.findall(r'class="title"[^>]*>\s*(?:<[^>]+>\s*)*([^<]{4,80})', t)
    print(titles[:15] or t[:300])
s, t = get("https://www.nesdc.go.kr/portal/main.do"); print("nesdc main", s, re.findall(r'(?i)open\s*api|오픈\s*API|공공데이터', t)[:5])
