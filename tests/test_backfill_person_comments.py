import json, sys, tempfile
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_person_comments as cc
import backfill_person_comments as b

assert list(b.months_back(2025, date(2026, 2, 10))) == [(2026, 2), (2026, 1), (2025, 12), (2025, 11), (2025, 10), (2025, 9), (2025, 8), (2025, 7), (2025, 6), (2025, 5), (2025, 4), (2025, 3), (2025, 2), (2025, 1)]
assert b.month_range(2025, 12) == (date(2025, 12, 1), date(2025, 12, 31))

PAGE = ('<div data-sds-comp="Profile">2024.03.05.<a href="https://n.news.naver.com/mnews/article/001/0001?sid=100" data-heatmap-target=".tit"><span>홍길동 \'지지\' 발언</span></a></div>'
        '<div data-sds-comp="Profile"><a href="https://n.news.naver.com/mnews/article/001/0002" data-heatmap-target=".tit"><span>다른 사람 기사</span></a></div>'
        '<div data-sds-comp="Profile"><a href="https://n.news.naver.com/mnews/article/001/0001" data-heatmap-target=".tit"><span>홍길동 중복</span></a></div>')
got = b.parse_search(PAGE, "홍길동")
assert len(got) == 1 and got[0]["oid"] == "001" and got[0]["day"] == "2024-03-05", got

CB = 'cb(' + json.dumps({"result": {"count": {"comment": 321}, "graph": {"gender": {"male": 60, "female": 40}, "old": [{"age": "20", "value": 30}]},
      "commentList": [{"contents": "응원합니다", "sympathyCount": 9, "antipathyCount": 0, "commentNo": "1", "userName": "a", "maskedUserId": "ab**"},
                      {"contents": "사퇴하라", "sympathyCount": 4, "antipathyCount": 1}]}}) + ')'

def fake(url, ref):
    if "search.naver.com" in url: return PAGE
    return CB

with tempfile.TemporaryDirectory() as t:
    cc.OUT = Path(t) / "comments"
    b.STATE_DIR = Path(t) / "state"
    db = b.open_queue()
    today = date(2026, 12, 22)
    b.seed(db, [{"id": "wd-Q1", "name": "홍길동"}], 2024, today)
    n_jobs = db.execute("SELECT count(*) FROM jobs").fetchone()[0]
    assert n_jobs == 36, n_jobs
    b.seed(db, [{"id": "wd-Q1", "name": "홍길동"}], 2024, today)
    assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == n_jobs          # 다시 채워도 늘지 않음(체크포인트)
    r = b.run(db, today, 2, get=fake, sleep=lambda: None)
    assert r["jobs_done"] == 2 and r["articles_with_comments"] == 2, r
    doc = json.loads((cc.OUT / "wd-Q1.json").read_text(encoding="utf-8"))
    assert doc["months"]["2024-03"]["total"] == 321 and doc["months"]["2024-03"]["gender"]["male"] == 60 and doc["months"]["2024-03"]["best"][0]["like"] == 9
    first = json.dumps(doc, sort_keys=True)
    db.execute("UPDATE jobs SET state='todo'"); db.commit()
    b.run(db, today, 2, get=fake, sleep=lambda: None)
    assert json.dumps(json.loads((cc.OUT / "wd-Q1.json").read_text(encoding="utf-8")), sort_keys=True) == first   # 멱등
    assert any(m["total"] == 321 for m in doc["months"].values())                                                  # 180일 지난 것은 달별 요약으로 접힘
    def blocked(url, ref): return "자동입력 방지"
    db.execute("UPDATE jobs SET state='todo'"); db.commit()
    assert b.run(db, today, 3, get=blocked, sleep=lambda: None)["jobs_done"] == 0                                 # 차단되면 조용히 멈춤
    assert b.status(db)["todo"] == n_jobs
print("backfill ok")
