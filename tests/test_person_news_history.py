import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_person_news_history as c

def rss(items):
    return "<rss><channel>" + "".join(f"<item><title>{t} - {p}</title><link>https://news.google.com/rss/articles/{i}</link><pubDate>{d}</pubDate></item>" for i, (t, p, d) in enumerate(items)) + "</channel></rss>"

items = c.parse_rss(rss([
    ("김기덕 감독 라트비아서 코로나19 합병증으로 사망", "A일보", "Fri, 11 Dec 2020 10:00:00 GMT"),
    ("영화감독 김기덕 별세 코로나 합병증", "B뉴스", "Fri, 11 Dec 2020 11:00:00 GMT"),
    ("김기덕 감독 별세 라트비아 코로나 합병증 숨져", "C방송", "Sat, 12 Dec 2020 01:00:00 GMT"),
    ("김기덕 신작 개봉", "D", "Mon, 01 Jun 2015 01:00:00 GMT"),
]))
assert len(items) == 4 and items[0]["press"] == "A일보" and items[0]["d"] == "2020-12-11"
d = c.death_block("김기덕", "2020-12-11", items)
assert len(d["items"]) == 3 and d["causes"][0]["label"] in ("폐렴·감염", "지병·병환") and all("본문" not in i for i in d["items"])
hot = c.hot_timeline("김기덕", items)
assert hot and hot[0]["heat"] >= 3 and hot[0]["d"].startswith("2020")
assert c.priority({"death_date": "2020-12-11", "linked": False, "id": "wd-1"}) < c.priority({"death_date": "", "linked": True, "id": "wd-0"})
# 존재하지 않는 날짜(1950-00-00·2020-02-30)가 있어도 전체 수집이 죽지 않는다(2026-12-22 사고)
c.fetch = lambda q, fixture=None: []
for bad in ("2020-00-00", "2020-02-30", "2020-13-01"):
    doc, ok = c.process({"name": "테스트", "id": "wd-9", "death_date": bad, "birth_date": "1950-00-00"}, sleep=0)
    assert "death" not in doc
print("person news history ok")
