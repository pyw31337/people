#!/usr/bin/env python3
"""지지율 문서 원문을 저장(개발용 표본)."""
import json, urllib.parse, urllib.request
UA = "LetsPeopleBot/1.0 (https://pyw31337.github.io/people/; poll research)"
url = "https://ko.wikipedia.org/w/api.php?" + urllib.parse.urlencode({"action": "parse", "page": "대한민국의 대통령 지지율", "prop": "wikitext|revid", "format": "json", "formatversion": "2"})
d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60))
open("probe_wikitext.txt", "w").write(d["parse"]["wikitext"])
print("revid", d["parse"]["revid"], len(d["parse"]["wikitext"]))
