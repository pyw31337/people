#!/usr/bin/env python3
import urllib.request, ssl
UA = "LetsPeopleBot/1.0 (https://pyw31337.github.io/people/; approval research)"
def raw(url, verify=True):
    ctx = None if verify else ssl._create_unverified_context()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=45, context=ctx) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, repr(e)
for u in ["https://www.gallup.co.kr/robots.txt", "https://gallup.co.kr/robots.txt", "https://www.realmeter.net/robots.txt"]:
    s, t = raw(u); print("ROBOTS", u, s, t[:400].replace("\n", " | "))
s, t = raw("https://www.gallup.co.kr/gallupdb/report.asp"); print("REPORT", s, len(t), t[:300].replace("\n", " "))
