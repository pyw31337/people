"""scripts/collect_crime.py 해석기와 공개 원장 규칙 — 네트워크 없이 고정 문자열로 확인한다."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import collect_crime as cc  # noqa: E402


def item(title, day="2024-04-22", source="연합뉴스", link=None):
    return {"title": title, "date": day, "source": source, "link": link or f"https://news.example/{hash(title) & 0xffff}"}


def name_noise() -> None:
    for bad in ("한국판", "신상정보", "여대생", "김모씨", "방화범", "정인이", "윤성여", "조두순", "문신남", "현재"):
        assert not cc.valid_name(bad), bad
    for good in ("정유정", "김레아", "양광준", "박대성"):
        assert cc.valid_name(good), good
    links = {"a": {"label": "a", "url": "https://a.example", "date": "2026-01-01"}, "b": {"label": "b", "url": "https://b.example", "date": "2026-01-02"}}
    g = {"name": "김훈", "links": links, "ages": [None], "dates": ["2026-01-01"], "titles": []}
    assert cc.summarize_group(g) is None          # 두 글자 이름은 나이와 함께 보도된 경우만
    g["ages"] = [44]
    assert cc.summarize_group(g)["name"] == "김훈"


def main():
    # 이름·나이 두 형태
    assert cc.names_in("이별통보 여친 흉기로 살해 26세 김레아…검찰, 머그샷 첫 공개") == [("김레아", 26)]
    assert cc.names_in("'교제 살인' 서동하(34) 신상공개") == [("서동하", 34)]
    assert cc.names_in("30대 남성(34) 신상공개") == []            # 이름이 아닌 말은 버린다
    assert cc.names_in("여성(26) 살해 피의자 얼굴 공개") == []
    assert cc.names_in("경찰, '강서구 PC방 살인 사건' 피의자 김성수 신상정보 공개") == [("김성수", None)]
    assert cc.names_in("김성수는 신상공개 '모친살해'는 비공개") == [("김성수", None)]   # 조사 '는'을 떼어 낸다
    assert cc.names_in("오원춘·이영학서 김성수까지…살인범 신상공개 사례") == []          # 목록·회고 기사는 이름 옆에 공개가 없다
    assert cc.names_in("PC방 살인 피의자 신상공개") == []

    # 신상공개 보도만 쓰고, 알림e·부정문·요구 보도는 버린다
    hits = cc.disclosure_hits([
        item("헤어지자는 여친 살해한 26세 대학생 김레아 신상공개"),
        item("우리집 근처 성범죄자 신상정보 인터넷 공개 등 금지하는 아청법 합헌 홍길동(40)"),
        item("출소한 가수, 집단 성폭행에도 신상공개 면해 김철수(35)"),
        item("'신상공개 해야' 청원 잇따라…이영희(30)"),
        item("성범죄자 알림e 공개 박민수(45)"),
    ])
    assert [h["name"] for h in hits] == ["김레아"], hits

    # 같은 이름 묶음 → 출처 2건 이상, 미성년 제외
    g = {"name": "김레아", "ages": [26, 26], "dates": ["2024-04-22", "2024-04-21"],
         "titles": ["이별 통보 여친 살해 김레아 머그샷", "검찰, 김레아 신상 공개 여자친구 살해"],
         "links": {"a": {"label": "A · 2024-04-21", "url": "https://a.example/1", "date": "2024-04-21"},
                   "b": {"label": "B · 2024-04-22", "url": "https://b.example/2", "date": "2024-04-22"}}}
    rec = cc.summarize_group(g)
    assert rec and rec["disclosed"] == "2024-04-21" and rec["agency"] == "검찰" and rec["age"] == 26
    assert "교제살인" in rec["charges"] and "살인" not in rec["charges"], rec["charges"]
    assert rec["basis"].startswith("특정중대범죄")
    one = dict(g, links={"a": g["links"]["a"]})
    assert cc.summarize_group(one) is None                      # 보도 1건으로는 싣지 않는다
    unknown_age = dict(g, ages=[None, None])
    assert cc.summarize_group(unknown_age)["age"] is None        # 나이를 모르면 비워 둔다(추측하지 않음)
    minor = dict(g, ages=[17, 17])
    assert cc.summarize_group(minor) is None                    # 미성년자 제외
    assert "title" not in json.dumps(rec, ensure_ascii=False)    # 보도 제목(피해자 서술 가능)은 저장하지 않는다

    # 재판 단계: 공개일 이후 보도만, 구형은 형량으로 읽지 않는다, 가장 앞선 단계
    follow = [
        item("검찰, 김레아에 사형 구형", "2024-09-01"),
        item("'교제 살인' 김레아 1심 무기징역 선고", "2024-10-01"),
        item("김레아 항소심도 무기징역", "2025-05-19"),
        item("2019년 김레아 관련 옛 기사 징역 2년 확정", "2019-01-01"),
    ]
    st = cc.read_status("김레아", "2024-04-21", follow)
    assert st["stage"] == "2심" and st["sentence"] == "무기징역", st
    st = cc.read_status("김레아", "2024-04-21", follow + [item("대법, 김레아 무기징역 확정", "2025-09-01")])
    assert st["stage"] == "확정" and st["sentence"] == "무기징역" and st["source"]["url"].startswith("https://")
    st = cc.read_status("김레아", "2024-04-21", [item("검찰, 김레아에 사형 구형", "2024-09-01")])
    assert st["stage"] == "재판중" and st["sentence"] == ""
    assert cc.read_status("김레아", "2024-04-21", [])["stage"] == "확인 안 됨"

    assert cc.parse_years("2010-2012,2024", cc.date(2026, 12, 17)) == [2010, 2011, 2012, 2024]
    assert cc.parse_years("", cc.date(2026, 12, 17)) == [2025, 2026]
    assert len(cc.month_windows(2026, cc.date(2026, 3, 5))) == 3

    # 공개 원장: 모든 사건이 확정·형량·출처·짧은 요약을 갖고, 피해자·사진 필드가 없다
    curated = json.loads((ROOT / "data" / "crime" / "curated.json").read_text(encoding="utf-8"))
    ids = set()
    for c in curated["cases"]:
        assert c["id"] not in ids, c["id"]
        ids.add(c["id"])
        v = c["verdict"]
        assert v["status"] == "확정" and v["sentence"] and v["source"]["url"].startswith("https://"), c["id"]
        assert c["sources"] and all(s["url"].startswith("https://ko.wikipedia.org/") for s in c["sources"]), c["id"]
        assert 0 < len(c["summary"]) <= 240, c["id"]
        assert not ({"photo", "mugshot", "victims", "address"} & set(c)), c["id"]
        assert all(p.get("qid", "").startswith("Q") for p in c["people"]), c["id"]
    assert not any("sexoffender" in json.dumps(c, ensure_ascii=False) for c in curated["cases"])
    name_noise()
    trials = json.loads((ROOT / "data" / "crime" / "trials.json").read_text(encoding="utf8"))["trials"]
    assert set(trials) == ids, set(trials) ^ ids
    for cid, tr in trials.items():
        assert tr["source"]["url"].startswith("https://ko.wikipedia.org/"), cid
        assert all(s["stage"] in ("1심", "2심", "3심", "재판", "군사재판", "집행") for s in tr["stages"]), cid
        assert not ({"victim", "judge", "prosecutor", "lawyer"} & {k for s in tr["stages"] for k in s}), cid
    issues = json.loads((ROOT / "data" / "crime" / "issues.json").read_text(encoding="utf8"))["issues"]
    assert len({i["id"] for i in issues}) == len(issues)
    for i in issues:
        assert i["sources"] or i["outlets"], i["id"]
        for fig in i["figures"]:
            final = any("확정" in (st.get("result") or "") for st in fig["stages"])
            assert not fig.get("name") or final, (i["id"], fig.get("name"))
    print("crime parsers ok")


if __name__ == "__main__":
    main()
