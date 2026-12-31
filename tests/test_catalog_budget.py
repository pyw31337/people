#!/usr/bin/env python3
"""카탈로그 수집(KOBIS·OpenDART)이 시간 예산 안에 멈추고, 받은 만큼 저장해 다음 실행이 이어받는지 본다."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import collect_people_catalog as C  # noqa: E402

real_sleep = time.sleep
REAL_KOBIS = C.kobis
DAY_CODES = [f"2020{n:04d}" for n in range(1, 41)]


def setup(tmp):
    data = Path(tmp)
    (data / "evidence").mkdir()
    (data / "catalog_identities.json").write_text(json.dumps({"people": {}, "works": DAY_CODES}), encoding="utf-8")
    C.DATA = data
    C.OUT = data / "evidence" / "people_catalog.json"
    C.STATE.update({"store": None, "network_failures": 0, "stopped": ""})
    C.kobis = REAL_KOBIS
    C.STARTED = time.monotonic()
    os.environ["KOBIS_API_KEY"] = "test"
    os.environ.pop("OPENDART_API_KEY", None)
    sys.argv = ["collect_people_catalog.py"]
    C.time.sleep = lambda seconds: None


def film_doc(code):
    return {"movieInfoResult": {"movieInfo": {"movieCd": code, "movieNm": "영화 " + code}}}


def stored():
    return json.loads(C.OUT.read_text(encoding="utf-8")) if C.OUT.exists() else {}


# 1) 느린 KOBIS: 요청마다 0.3초 → 예산 2초 안에 받은 만큼만 저장하고 정상 종료(0)한다.
with tempfile.TemporaryDirectory() as tmp:
    setup(tmp)
    C.BUDGET_SECONDS = 2.0
    calls = []

    def slow(path, key, params):
        calls.append(path)
        real_sleep(0.3)
        if path == "movie/searchMovieInfo":
            return film_doc(params["movieCd"])
        raise ValueError("not used")

    C.kobis = slow
    C.discover_people = lambda store, bridge: None
    started = time.monotonic()
    code = C.main()
    elapsed = time.monotonic() - started
    films = stored().get("films", {})
    assert code == 0, code
    assert elapsed < 4.0, elapsed
    assert 0 < len(films) < len(DAY_CODES), len(films)
    assert C.STATE["stopped"] == "budget", C.STATE
    first_round = set(films)
    print(f"budget stop: {len(films)} films saved in {elapsed:.1f}s")

    # 2) 다음 실행: 예산이 넉넉하면 지난번에 받은 작품은 건너뛰고 나머지를 이어받는다.
    C.BUDGET_SECONDS = 600
    C.STARTED = time.monotonic()
    C.STATE.update({"network_failures": 0, "stopped": ""})
    asked = []

    def quick(path, key, params):
        if path == "movie/searchMovieInfo":
            asked.append(params["movieCd"])
            return film_doc(params["movieCd"])
        raise ValueError("not used")

    C.kobis = quick
    C.main()
    films = stored().get("films", {})
    assert set(films) == set(DAY_CODES), sorted(set(DAY_CODES) - set(films))
    assert not (set(asked) & first_round), "이미 받은 작품을 다시 받았다"
    print(f"resume: {len(asked)} remaining films fetched, {len(films)} total")

# 3) 끊긴 KOBIS: 요청마다 URLError → 연속 실패 한도에서 멈추고, 75분을 기다리지 않는다.
with tempfile.TemporaryDirectory() as tmp:
    setup(tmp)
    C.BUDGET_SECONDS = 600
    attempts = []

    def down(req, timeout=None):
        attempts.append(req.full_url.split("?")[0].rsplit("/", 1)[-1])
        raise URLError("timed out")

    C.urlopen = down          # 실제 request() 경로(연속 실패 계산)를 지나게 한다
    C.discover_people = lambda store, bridge: None
    code = C.main()
    assert len(attempts) == C.MAX_NETWORK_FAILURES, attempts
    assert C.STATE["stopped"] == "source", C.STATE
    assert C.OUT.exists(), "멈출 때 저장하지 않았다"
    print(f"circuit breaker: stopped after {len(attempts)} failed requests")

# 4) 단계 제한의 종료 신호(SIGTERM)를 받아도 메모리에 있는 진행분을 저장한다.
with tempfile.TemporaryDirectory() as tmp:
    setup(tmp)
    script = f"""
import sys, time, signal
sys.path.insert(0, {str(ROOT / 'scripts')!r})
import collect_people_catalog as C
from pathlib import Path
C.OUT = Path({str(C.OUT)!r})
C.STATE["store"] = {{"films": {{"20200001": {{"checked": "2026-12-31"}}}}}}
for sig in (signal.SIGTERM, signal.SIGINT):
    signal.signal(sig, C.save_on_signal)
print("ready", flush=True)
time.sleep(30)
"""
    proc = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    assert proc.stdout.readline().strip() == "ready"
    proc.send_signal(signal.SIGTERM)
    proc.wait(timeout=10)
    assert "20200001" in stored().get("films", {}), stored()
    print("signal: progress saved on SIGTERM")

print("OK catalog budget")
