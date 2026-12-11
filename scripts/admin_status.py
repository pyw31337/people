"""관리자(/admin)가 읽는 공개 상태 파일을 만든다 — data/admin/status.json, data/admin/history.json

원칙(RULE #75): 모든 수치는 빌드가 이미 계산한 실측값(site.json·observability·수집 상태·배포 폴더 크기)에서만 옮긴다.
없으면 null. 비밀값(키·토큰·호스트 경로)과 비공개 등급 건수는 넣지 않는다 — 이 파일은 공개 주소로 그대로 서빙된다.

history.json 은 저장소에 커밋하지 않는다. 빌드할 때 직전에 배포된 같은 파일을 공개 주소에서 받아 오늘 한 줄을 더하고
다시 배포한다(하루 1점, 최근 90일). 받지 못하면(오프라인·첫 배포) 오늘 한 점부터 새로 쌓는다.
"""
from __future__ import annotations

import collections
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

REPO = "pyw31337/people"
SITE = "https://pyw31337.github.io/people/"
HUB_SITE = "https://pyw31337.github.io/lets/"
HISTORY_DAYS = 90
SITE_LIMIT_BYTES = 1_000_000_000          # GitHub Pages 배포물 권장 상한(1GB)
ADMIN_FILES = ("index.html", "admin.css", "admin.js")

SOURCE_LABELS = {
    "wikidata_sparql": "위키데이터(자동 수집)", "newsboard_people_bio": "뉴스보드 인물사전", "elite_network": "기존 인물 원장",
    "wikidata_institutional": "공식 기관 기록 + 위키데이터", "wikidata_korean_culture_creators": "위키데이터·문화예술",
    "wikidata_korean_jurists": "위키데이터·법조", "wikidata_korean_scholars_scientists": "위키데이터·학술",
    "public_wikipedia_medical": "위키백과 의료인", "wikipedia_medical": "위키백과 의료인", "wikidata_editorial": "편집 인물",
}
CATEGORY_LABELS = {"politics": "정치·행정", "public": "사회·공공", "culture": "문화·예술", "science": "학술·연구",
                   "sports": "스포츠", "business": "기업·경제", "legal": "법조·사법", "medical": "의료·보건"}


def _load(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _age_hours(ts):
    try:
        moment = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return round((datetime.now(timezone.utc) - moment).total_seconds() / 3600, 1)


def _dir_bytes(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


def storage(output: Path, root_data: Path) -> dict:
    data = output / "data"
    breakdown = {
        "profiles": _dir_bytes(data / "profiles"), "search": _dir_bytes(data / "search"),
        "history": _dir_bytes(data / "history"), "works": _dir_bytes(data / "works"),
        "static_profiles": _dir_bytes(output / "person"),
    }
    total = _dir_bytes(output)
    breakdown["other"] = max(total - sum(breakdown.values()), 0)
    ledger = _load(root_data / "ledger.json", {}) or {}
    return {"site_bytes": total, "site_limit_bytes": SITE_LIMIT_BYTES, "breakdown": breakdown,
            "ledger": {"bytes": ledger.get("bytes"), "records": ledger.get("records"),
                       "sha": (ledger.get("sha256") or "")[:12] or None}}


def duplicate_candidates(profiles: dict) -> int:
    """같은 이름·같은 출생연도인 프로필 묶음 수(같은 사람이 여러 번 있을 수 있는 후보)."""
    groups = collections.Counter((p["name"], (p.get("birth_date") or "")[:4]) for p in profiles.values()
                                 if p.get("name") and len(p.get("birth_date") or "") >= 4)
    return sum(1 for count in groups.values() if count > 1)


def issues_for(totals, levels, coverage, collect, store, dups, spotlight_stale):
    out = []
    add = lambda severity, key, title, detail, count=None, url=None, label=None: out.append(
        {"severity": severity, "key": key, "title": title, "detail": detail, "count": count,
         "action": {"label": label, "url": url} if url else None})
    actions = f"https://github.com/{REPO}/actions"
    stage = (collect.get("stages") or {}).get("collect") or {}
    if stage.get("status") not in (None, "success", "observed"):
        add("high", "collect-stage", "수집 단계가 정상이 아니에요", f"마지막 수집 상태: {stage.get('status')}", None, actions + "/workflows/daily_ingest.yml", "수집 워크플로 보기")
    age = collect.get("age_hours")
    if age is not None and age > 36:
        add("medium", "collect-stale", "수집이 36시간 넘게 기록되지 않았어요", f"마지막 성공 기록 {age:.0f}시간 전", None, actions + "/workflows/daily_ingest.yml", "수집 워크플로 보기")
    profiles = totals.get("profiles") or 0
    if profiles and levels.get("thin", 0) / profiles > 0.25:
        add("medium", "thin-share", "이름만 있는 프로필이 많아요",
            f"전체의 {100 * levels['thin'] / profiles:.0f}% — 위키 문서·사진·출생연도가 모두 없어 검색 순위를 낮추고 화면에서 '정보 부족'으로 표시해요.",
            levels.get("thin"), f"https://github.com/{REPO}/blob/main/docs/ROADMAP.md", "로드맵 보기")
    top = coverage.get("40+") or {}
    if top.get("profiles") and (top.get("positions") or 0) < 0.5:
        add("medium", "positions-coverage", "상위 인물의 직위 이력 수집이 진행 중이에요",
            f"위키백과 40개 언어판 이상 인물 {top['profiles']:,}명 중 직위 이력이 있는 비율 {100 * (top.get('positions') or 0):.0f}% — 매일 3,000명씩 채워요.",
            top["profiles"], actions + "/workflows/daily_ingest.yml", "수집 워크플로 보기")
    if dups:
        add("medium", "duplicates", "같은 사람일 수 있는 중복 후보가 있어요",
            "이름·출생연도가 같은 프로필 묶음입니다. 같은 분야·소스별 1건이면 하나로 합치고, 동명이인 가능성이 있으면 그대로 둬요.", dups)
    if spotlight_stale:
        add("low", "spotlight-stale", "홈 스포트라이트가 저장본이에요", "실시간 뉴스를 받지 못해 마지막 저장본을 보여 주고 있어요.", None, actions + "/workflows/pages.yml", "배포 워크플로 보기")
    if store["site_bytes"] > 0.8 * store["site_limit_bytes"]:
        add("high" if store["site_bytes"] > 0.95 * store["site_limit_bytes"] else "medium", "site-size", "배포 용량이 한도에 가까워요",
            f"{store['site_bytes'] / 1e6:.0f}MB / {store['site_limit_bytes'] / 1e6:.0f}MB")
    return out


def fetch_history(url: str) -> list:
    try:
        with urlopen(Request(url, headers={"User-Agent": "LetsPeopleAdmin/1.0"}), timeout=10) as resp:
            points = json.loads(resp.read()).get("points", [])
        return [p for p in points if isinstance(p, dict) and p.get("date")]
    except (OSError, ValueError):
        return []


def hub_summary(status: dict) -> dict:
    """허브(렛츠어드민)가 읽는 kpis/datasets/checks를 같은 실측에서 뽑는다.

    배경: data/admin/status.json은 totals/sources/issues 키로 실측을 갖고
    있었지만, 허브가 기대하는 kpis/datasets/checks 키가 없어 허브 카드가
    0으로 보였다. 값을 새로 만드는 것이 아니라 이미 계산한 totals·sources·
    issues·collect를 같은 숫자로 다시 포장만 한다. 어느 한쪽이 0이면
    다른 쪽도 0이다 — 숫자를 부풀리지 않는다.
    """
    totals = status.get("totals", {}) or {}
    levels = status.get("info_levels", {}) or {}
    collect = status.get("collect", {}) or {}
    stages = collect.get("stages", {}) or {}
    collect_stage = stages.get("collect", {}) or {}
    kpis = [
        {"id": "profiles", "label": "공개 프로필", "value": totals.get("profiles") or 0},
        {"id": "with_photo", "label": "사진이 있는 프로필", "value": totals.get("with_photo") or 0},
        {"id": "history_records", "label": "기록 타임라인", "value": totals.get("history_records") or 0},
        {"id": "wikidata_facts_profiles", "label": "직위·정당을 채운 인물", "value": totals.get("wikidata_facts_profiles") or 0},
        {"id": "duplicate_candidates", "label": "중복 후보", "value": status.get("duplicate_candidates") or 0},
        {"id": "thin", "label": "정보 부족 프로필", "value": levels.get("thin") or 0},
    ]
    datasets = [
        {"id": src.get("id"), "label": src.get("label"), "count": src.get("profiles") or 0}
        for src in status.get("sources", []) or []
    ]
    checks = []
    stage_status = collect_stage.get("status")
    checks.append({
        "id": "collect", "label": "수집 단계",
        "status": "ok" if stage_status in ("success", "observed") else "fail" if stage_status else "warn",
        "detail": collect.get("last_success_at") or "기록 없음",
    })
    checks.append({
        "id": "observability", "label": "관측 원장",
        "status": "ok" if status.get("hub", {}).get("observability_schema") else "fail",
        "detail": status.get("hub", {}).get("observability_run_id") or "없음",
    })
    for issue in status.get("issues", []) or []:
        checks.append({
            "id": issue.get("key"), "label": issue.get("title"),
            "status": "fail" if issue.get("severity") == "high" else "warn",
            "detail": issue.get("detail") or "",
        })
    return {"kpis": kpis, "datasets": datasets, "checks": checks}


def hub_status(status: dict) -> dict:
    """허브가 읽는 관용 경로(data/status.json)에 쓸 요약본."""
    summary = hub_summary(status)
    return {
        "schema": "people_status_v1", "service_id": status.get("service_id", "people"),
        "generated_at": status.get("generated_at"), "build": status.get("build", {}),
        "overall": status.get("overall", {}),
        "kpis": summary["kpis"], "datasets": summary["datasets"], "checks": summary["checks"],
        "status_url": (status.get("hub") or {}).get("status_url"),
    }


def build(meta: dict, publication: dict, profiles: dict, commit: str, output: Path, root_data: Path,
          spotlight_stale: bool = False, history_url: str | None = None) -> tuple[dict, dict]:
    counts, coverage = meta.get("counts", {}), meta.get("coverage", {})
    levels = collections.Counter(p.get("info_level") for p in profiles.values())
    by_source = collections.Counter(p.get("source") for p in profiles.values())
    by_space = collections.Counter(("wd-Q" if pid.startswith("wd-Q") else pid.split("-")[0].split("_")[0]) for pid in profiles)
    by_category = collections.Counter(p.get("category") for p in profiles.values())
    hist = meta.get("history") or {}
    totals = {
        "profiles": len(profiles), "source_records": counts.get("source_records"), "with_photo": counts.get("with_photo"),
        "works": counts.get("works"), "indexable_profiles": counts.get("indexable_profiles"),
        "merged_duplicates": counts.get("merged_duplicates"), "legacy_redirects": counts.get("legacy_redirects"),
        "wikidata_facts_profiles": counts.get("wikidata_facts_profiles"), "institutional_facts": counts.get("institutional_facts"),
        "statement_sources": counts.get("statement_sources"), "assembly_profiles": counts.get("assembly_profiles"),
        "newsboard_linked": counts.get("newsboard_linked"),
        "history_profiles": hist.get("profiles") or sum(1 for p in profiles.values() if p.get("history")),
        "history_records": hist.get("records") or sum((p.get("history") or {}).get("count", 0) for p in profiles.values()),
        "by_category": {CATEGORY_LABELS.get(k, k): v for k, v in by_category.most_common()},
    }
    state = _load(root_data / "collector_state.json", {}) or {}
    last = state.get("_last_run") or {}
    pulse = _load(root_data / "collection_health_pulse.json", {}) or {}
    stages = publication.get("stages", {})
    collect = {
        "stages": stages, "last_success_at": (stages.get("collect") or {}).get("last_success_at"),
        "age_hours": _age_hours((stages.get("collect") or {}).get("last_success_at")),
        "records_before": last.get("records_before"), "records_after": last.get("records_after"), "added": last.get("added"),
        "discovered": last.get("discovered"), "written": last.get("written"),
        "rich_before": last.get("rich_before"), "rich_after": last.get("rich_after"),
        "health": {k: pulse.get(k) for k in ("status", "successful_queries", "attempted_queries", "database_storage_mb", "last_checked_kst")},
        "domains": [{"name": k, "offset": v.get("offset"), "last_run": v.get("last_run"), "cycles": v.get("completed_cycles")}
                    for k, v in state.items() if not k.startswith("_") and isinstance(v, dict)],
    }
    store = storage(output, root_data)
    dups = duplicate_candidates(profiles)
    issues = issues_for(totals, levels, coverage, collect, store, dups, spotlight_stale)
    order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: order[i["severity"]])
    sev = collections.Counter(i["severity"] for i in issues)
    now = datetime.now(timezone.utc)
    shards = len(list((output / "data" / "profiles").glob("*.json")))
    status = {
        "schema": "people_admin_status_v1", "service_id": "people", "service_name": "렛츠피플",
        "generated_at": now.isoformat(timespec="seconds"),
        "build": {"id": commit[:12], "built_at": now.isoformat(timespec="seconds"), "age_hours": 0, "shards": shards},
        "overall": {"level": "ok" if not (sev["high"] or sev["medium"]) else "attn", "high": sev["high"], "medium": sev["medium"], "low": sev["low"]},
        "totals": totals, "info_levels": {k: levels.get(k, 0) for k in ("full", "basic", "thin")},
        "duplicate_candidates": dups, "coverage": coverage,
        "sources": [{"id": k, "label": SOURCE_LABELS.get(k, k), "profiles": v} for k, v in by_source.most_common()],
        "id_spaces": [{"id": k, "profiles": v} for k, v in by_space.most_common(6)],
        "collect": collect, "issues": issues, "storage": store,
        "links": {"site": SITE, "repo": f"https://github.com/{REPO}", "actions": f"https://github.com/{REPO}/actions",
                  "issues": f"https://github.com/{REPO}/issues", "pulls": f"https://github.com/{REPO}/pulls",
                  "pages_settings": f"https://github.com/{REPO}/settings/pages", "docs": f"https://github.com/{REPO}/blob/main/docs/ROADMAP.md",
                  "newsboard": "https://pyw31337.github.io/news/"},
        "hub": {"observability_url": SITE + "data/observability/latest.json", "status_url": SITE + "data/admin/status.json",
                "admin_url": SITE + "admin/", "hub_url": HUB_SITE, "feed_url": SITE + "data/feed/people.public.v1.json",
                "observability_schema": publication.get("schema"), "observability_run_id": publication.get("run_id"),
                "observability_observed_at": publication.get("observed_at")},
    }
    # 허브가 기대하는 키도 같은 실측으로 채운다(없으면 허브 카드가 0으로 보인다).
    status.update(hub_summary(status))
    point = {"date": now.strftime("%Y-%m-%d"), "built_at": status["build"]["built_at"], "profiles": len(profiles),
             "with_photo": totals["with_photo"], "full": levels.get("full", 0), "basic": levels.get("basic", 0),
             "thin": levels.get("thin", 0), "facts_profiles": totals["wikidata_facts_profiles"],
             "history_records": totals["history_records"], "works": totals["works"], "site_bytes": store["site_bytes"],
             "duplicates": dups}
    previous = fetch_history(history_url or SITE + "data/admin/history.json") if history_url != "" else []
    points = [p for p in previous if p.get("date") != point["date"]] + [point]
    cutoff = (now - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")
    history = {"schema": "people_admin_history_v1", "points": [p for p in points if p["date"] >= cutoff]}
    return status, history


def copy_admin(root: Path, output: Path) -> None:
    target = output / "admin"
    target.mkdir(parents=True, exist_ok=True)
    for name in ADMIN_FILES:
        shutil.copyfile(root / "admin" / name, target / name)
