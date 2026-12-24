#!/usr/bin/env python3
"""작품 페이지 자료 — 코드가 같은 항목만 잇고, 관계·보도는 원장에 있는 것만 싣는다."""
import subprocess
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import collect_work_facts as F  # noqa: E402
import work_details as W  # noqa: E402


def check(condition, message):
    print(("  ok  " if condition else "  FAIL ") + message)
    if not condition:
        raise SystemExit(1)


def claim(value, rank="normal", **qualifiers):
    snak = lambda v: {"snaktype": "value", "datavalue": {"value": v}}  # noqa: E731
    return {"rank": rank, "mainsnak": snak(value), "qualifiers": {k: [snak(v)] for k, v in qualifiers.items()}}


def date(text, precision=11):
    return {"time": f"+{text}T00:00:00Z", "precision": precision}


film = {"claims": {"P8921": [claim("20254904")], "P57": [claim({"id": "Q1"})], "P2047": [claim({"amount": "+165", "unit": "http://www.wikidata.org/entity/Q7727"})],
                   "P577": [claim(date("2026-09-06")), claim(date("2026-10-23"), P291={"id": "Q884"})],
                   "P166": [claim({"id": "Q50"}, P585=date("2026-00-00", 9), P1346={"id": "Q2"})]}}
twin = {"claims": {"P8921": [claim("20111111")]}}
found = F.match({"Q10": film, "Q11": twin, "Q12": twin}, {"20254904", "20111111"})
check(found == {"20254904": "Q10"}, "같은 코드를 두 항목이 쓰면 잇지 않는다")
fact = F.facts(film)
check(fact["runtime"] == 165 and fact["first_release"] == "2026-09-06" and fact["korea_release"] == "2026-10-23", "상영시간과 국내 공개일을 읽는다")
check(F.day(date("2026-00-00", 9)) == "2026", "연도만 아는 날짜는 연도까지만 쓴다")
check(F.lead("영화 《가》는 2020년 영화이다. 감독은 나이다.\n둘째 문단") == "영화 《가》는 2020년 영화이다. 감독은 나이다.", "소개문은 첫 문단만")


def person(name, **more):
    return {"name": name, "birth_date": "1970", "works": [], **more}


def work(wid, title, credits, **more):
    return {"id": wid, "title": title, "credits": [{"id": p, "name": p, "role": r, "photo": ""} for p, r in credits], "credited_names": [],
            "identifiers": {"kobis": wid[-8:]}, "references": [], **more}


people = {"wd-Q1": person("감독", kmdb_films=[{"title": "가능한 사랑", "year": 2026}]), "wd-Q2": person("배우"), "wd-Q3": person("신인")}
works = [work("kobis-20254904", "가능한 사랑", [("wd-Q2", "배우"), ("wd-Q1", "감독"), ("wd-Q3", "배우")]),
         work("kobis-20070115", "밀양", [("wd-Q1", "감독"), ("wd-Q2", "배우")], year=2007, runtime="142"),
         work("kobis-20180001", "버닝", [("wd-Q1", "감독")], year=2018)]
news = {"wd-Q2": [("2026-12-20", "배우 ‘가능한 사랑’으로 수상", "https://example.org/1", "신문"),
                  ("2026-12-21", "누구에게나 가능한 사랑 이야기", "https://example.org/2", "신문")]}
W.enrich(works, people, {}, {"works": {"20254904": {"qid": "Q10", **fact}, "20070115": {"qid": "Q9", "runtime": 1}}, "labels": {"Q50": "어느 영화상", "Q1": "감독"}}, news)
one, two = works[0], works[1]
check([c["id"] for c in one["credits"]][0] == "wd-Q1", "감독이 먼저 온다")
check(one["year"] == 2026 and one["filled"]["year"] == "KMDb", "빈 제작연도는 같은 사람의 같은 제목 기록으로 채운다")
check(two["runtime"] == "142" and "filled" not in two, "KOBIS 값은 덮어쓰지 않는다")
check(one["together"]["total"] == 1 and one["together"]["rows"][0]["title"] == "밀양", "두 사람 이상이 다시 만난 작품만 표에 싣는다")
check([r["title"] for r in one["others"][0]["works"]] == ["버닝"], "표에 나온 작품은 되풀이하지 않는다")
check([r["url"] for r in one["news"]] == ["https://example.org/1"], "제목이 따옴표로 적힌 기사만 싣는다")
check(one["honours"] == [{"award": "어느 영화상", "won": True, "year": "2026", "who": [{"id": "wd-Q2", "name": "배우"}]}], "수상은 받은 사람과 해까지")

if node := shutil.which("node"):
    script = Path(tempfile.mkdtemp()) / "t.mjs"
    script.write_text((ROOT / "js" / "people-film.js").read_text(encoding="utf-8") + '''
const work = { title: '챔피언', year: 2017, credits: [{ name: '마동석' }, { name: '권율' }], credited_names: [{ name: '한예리' }] };
const film = (more) => ({ title: '챔피언', original_title: '챔피언', release: '2018-05-01', cast: [], directors: [], writers: [], ...more });
const cases = [[sameFilm(work, film({ title: '보이카', original_title: 'Boyka', cast: [{ name: 'Scott' }] })), false],
  [sameFilm(work, film({ cast: [{ name: '마동석' }] })), true],
  [sameFilm(work, film({ cast: [{ name: '김가' }, { name: '이나' }, { name: '박다' }] })), false],
  [sameFilm({ ...work, identifiers: { tmdb: '7' } }, film({ tmdb: 8, cast: [{ name: '마동석' }] })), false], [sameFilm(work, null), false]];
if (cases.some(([a, b]) => a !== b)) { console.log(JSON.stringify(cases)); process.exit(1); }
''', encoding="utf-8")
    check(subprocess.run([node, str(script)]).returncode == 0, "제목만 비슷한 다른 영화의 줄거리·포스터는 쓰지 않는다")
