#!/usr/bin/env python3
"""지지율 표 구조 탐색(저장 없음)."""
import json, urllib.parse, urllib.request
UA = "LetsPeopleBot/1.0 (https://pyw31337.github.io/people/; poll research)"
url = "https://ko.wikipedia.org/w/api.php?" + urllib.parse.urlencode({"action": "parse", "page": "대한민국의 대통령 지지율", "prop": "wikitext|sections", "format": "json", "formatversion": "2"})
d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60))
wt = d["parse"]["wikitext"]
open("/tmp/polls_wt.txt", "w").write(wt)
tables = []
i = 0
while True:
    a = wt.find("{|", i)
    if a < 0: break
    b = wt.find("\n|}", a)
    tables.append((a, wt[a:b + 3])); i = b + 3
print("tables", len(tables))
for n, (pos, t) in enumerate(tables):
    head = wt[max(0, pos - 160):pos].replace("\n", " ⏎ ")
    print(f"\n#### 표 {n} pos={pos} len={len(t)} 앞=[{head[-140:]}]")
    print(t[:1500] if n in (0, 1, 2, 3, 5, 11) else t[:350])
