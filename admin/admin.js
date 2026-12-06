/* 렛츠피플 관리 대시보드 — 읽기 전용.
 * 데이터: ../data/admin/status.json · history.json (빌드가 만든 실측 파일), ../data/observability/latest.json,
 *         GitHub 공개 API(실행 기록·열린 이슈, 인증 없음), 렛츠허브의 live_operations.json (공개 파일)
 * 비밀값·토큰·비공개 등급 자료는 이 화면에 없다. 구조는 렛츠아트 관리 화면(art/admin)을 따른다. */
(function () {
  "use strict";
  const REPO = "pyw31337/people";
  const HUB_RAW = "https://raw.githubusercontent.com/pyw31337/lets/main/data/live_operations.json";
  const $ = (s, r) => (r || document).querySelector(s);
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (v) => (v == null ? "—" : Number(v).toLocaleString("ko-KR"));
  const pct = (v, digits) => (v == null ? "—" : (100 * v).toFixed(digits == null ? (v < 0.1 && v > 0 ? 1 : 0) : digits) + "%");
  const kst = (iso, short) => {
    const d = new Date(iso);
    if (!iso || isNaN(d)) return "—";
    return d.toLocaleString("ko-KR", short ? { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }
      : { timeZone: "Asia/Seoul", year: "numeric", month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }) + (short ? "" : " (한국 시간)");
  };
  const ago = (iso) => {
    const d = new Date(iso);
    if (!iso || isNaN(d)) return "—";
    const m = Math.round((Date.now() - d) / 60000);
    if (m < 1) return "방금";
    if (m < 60) return m + "분 전";
    if (m < 2880) return Math.round(m / 60) + "시간 전";
    return Math.round(m / 1440) + "일 전";
  };
  const bytes = (b) => {
    if (b == null) return "—";
    const u = ["B", "KB", "MB", "GB", "TB"];
    let i = 0;
    while (b >= 1000 && i < 4) { b /= 1000; i++; }
    return (i > 1 ? b.toFixed(1) : Math.round(b)) + " " + u[i];
  };
  const base = new URL("../", location.href).href;
  let S = null, H = [], OBS = null, HUB = null;
  const GH = {};

  const getJSON = (url, opt) => fetch(url, opt || { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  function cached(key, ttlMs, loader) {
    try { const c = JSON.parse(sessionStorage.getItem(key) || "null"); if (c && Date.now() - c.t < ttlMs) return Promise.resolve(c.v); } catch (e) { /* 저장소를 못 쓰면 그냥 새로 받는다 */ }
    return loader().then((v) => { try { sessionStorage.setItem(key, JSON.stringify({ t: Date.now(), v })); } catch (e) { /* 용량 초과 등은 무시 */ } return v; });
  }
  function loadAll(force) {
    if (force) ["lp_gh_runs", "lp_gh_issues", "lp_hub"].forEach((k) => sessionStorage.removeItem(k));
    const gh = { headers: { Accept: "application/vnd.github+json" } };
    return Promise.all([
      getJSON(base + "data/admin/status.json").then((v) => { S = v; }),
      getJSON(base + "data/admin/history.json").then((v) => { H = v.points || []; }).catch(() => { H = []; }),
      getJSON(base + "data/observability/latest.json").then((v) => { OBS = v; }).catch(() => { OBS = null; }),
      cached("lp_gh_runs", 300000, () => getJSON("https://api.github.com/repos/" + REPO + "/actions/runs?per_page=30", gh))
        .then((v) => { GH.runs = v.workflow_runs || []; }).catch((e) => { GH.runs = null; GH.err = String(e.message || e); }),
      cached("lp_gh_issues", 300000, () => getJSON("https://api.github.com/repos/" + REPO + "/issues?state=open&per_page=30", gh))
        .then((v) => { GH.issues = v.filter((i) => !i.pull_request); }).catch(() => { GH.issues = null; }),
      cached("lp_hub", 300000, () => getJSON(HUB_RAW)).then((v) => { HUB = v; }).catch(() => { HUB = null; })
    ]);
  }

  /* ---------------- 공통 조각 */
  const head = (ey, title, sub) => '<div class="ph"><p class="ey">' + esc(ey) + "</p><h1>" + esc(title) + "</h1>" + (sub ? "<p>" + sub + "</p>" : "") + "</div>";
  const dot = (cls) => '<span class="dot ' + cls + '"></span>';
  const stCls = (s) => (s === "success" ? "ok" : (s === "partial" || s === "degraded" || s === "observed" || s === "recorded" ? "warn" : (!s || s === "not_started" || s === "manual" || s === "unknown" || s === "pending_pages_deployment" ? "" : "bad")));
  const stWord = { success: "정상", partial: "일부 실패", failed: "실패", failure: "실패", not_started: "시작 전", manual: "수동 입력", unknown: "미확인", degraded: "주의", observed: "관측", recorded: "기록", artifact_built: "빌드 완료", pending_pages_deployment: "배포 대기" };
  function delta(cur, key) {
    const pts = H.filter((p) => p[key] != null);
    if (pts.length < 2) return '<span class="flat">추이 쌓는 중</span>';
    const d = cur - pts[pts.length - 2][key];
    if (!d) return '<span class="flat">지난 빌드와 같음</span>';
    return '<b class="' + (d > 0 ? "up" : "down") + '">' + (d > 0 ? "+" : "") + num(d) + "</b> 지난 빌드 대비";
  }
  function cov(label, ratio, note, tone) {
    const p = ratio == null ? 0 : ratio;
    return '<div class="cov-row"><div class="h"><b>' + esc(label) + "</b><span>" + (note ? esc(note) : "") + "</span><em>" + pct(ratio) + '</em></div><div class="bar ' + (tone || "") + '"><i class="a" style="width:' + Math.max(p * 100, p > 0 ? 1 : 0) + '%"></i></div></div>';
  }
  function chart(key, label, color) {
    const pts = H.filter((p) => p[key] != null);
    if (pts.length < 2) return '<p class="empty">추이를 쌓는 중이에요. 배포가 하루 이상 쌓이면 그려져요.</p>';
    const W = 640, Hh = 150, pad = 28, vals = pts.map((p) => p[key]);
    let lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    if (hi === lo) { hi += 1; lo -= 1; }
    const x = (i) => pad + (i * (W - pad * 2)) / (pts.length - 1), y = (v) => Hh - 24 - ((v - lo) / (hi - lo)) * (Hh - 52);
    const line = pts.map((p, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p[key]).toFixed(1)).join(" ");
    const area = line + " L" + x(pts.length - 1).toFixed(1) + " " + (Hh - 24) + " L" + x(0).toFixed(1) + " " + (Hh - 24) + " Z";
    const lbl = [0, pts.length - 1].map((i) => '<text x="' + x(i) + '" y="' + (Hh - 6) + '" text-anchor="' + (i ? "end" : "start") + '">' + esc(pts[i].date.slice(5)) + "</text>").join("")
      + '<text x="' + (W - pad) + '" y="14" text-anchor="end">' + num(vals[vals.length - 1]) + "</text>";
    return '<svg class="chart" viewBox="0 0 ' + W + " " + Hh + '" role="img" aria-label="' + esc(label) + ' 추이"><path d="' + area + '" fill="' + color + '" opacity=".1"/><path d="' + line + '" fill="none" stroke="' + color + '" stroke-width="2.5" stroke-linejoin="round"/>' + lbl + "</svg>";
  }
  const kpi = (l, v, d) => '<div class="kpi"><div class="l">' + esc(l) + '</div><div class="v">' + num(v) + '</div><div class="d">' + d + "</div></div>";
  function issueRow(i) {
    return '<div class="issue"><span class="sev ' + i.severity + '">' + { high: "높음", medium: "보통", low: "낮음" }[i.severity] + "</span><div><h4>" + esc(i.title) + "</h4><p>" + esc(i.detail) + "</p>"
      + (i.action ? '<a class="act" target="_blank" rel="noopener" href="' + esc(i.action.url) + '">' + esc(i.action.label) + " →</a>" : "") + "</div>"
      + '<div class="cnt">' + (i.count != null ? num(i.count) + "<small>건</small>" : "") + "</div></div>";
  }
  function runRow(r) {
    const run = r.status !== "completed", ok = r.conclusion === "success";
    const cls = run ? "live" : (ok ? "ok" : (r.conclusion === "cancelled" || r.conclusion === "skipped" ? "" : "bad"));
    const word = run ? "진행 중" : ({ success: "성공", failure: "실패", cancelled: "취소", skipped: "건너뜀", timed_out: "시간 초과" }[r.conclusion] || r.conclusion);
    const dur = (!run && r.run_started_at) ? Math.max(1, Math.round((new Date(r.updated_at) - new Date(r.run_started_at)) / 1000)) : null;
    const msg = ((r.head_commit && r.head_commit.message) || "").split("\n")[0];
    const ev = { schedule: "예약 실행", workflow_dispatch: "수동 실행", push: "푸시", workflow_run: "연쇄 실행", pull_request: "PR 검증" }[r.event] || r.event;
    return '<div class="run"><div>' + dot(cls) + '</div><div><h4><a href="' + esc(r.html_url) + '" target="_blank" rel="noopener">' + esc(r.name) + '</a> <span class="t-' + (cls === "ok" ? "ok" : cls === "bad" ? "bad" : "mute") + '" style="font-size:13px;font-weight:700">' + esc(word) + "</span></h4>"
      + "<p>" + esc(msg || r.display_title || "") + " · " + esc(ev) + "</p></div>"
      + '<div class="when"><b>' + esc(ago(r.created_at)) + "</b>" + esc(kst(r.created_at, true)) + (dur ? " · " + (dur >= 60 ? Math.floor(dur / 60) + "분 " + (dur % 60) + "초" : dur + "초") : "") + "</div></div>";
  }
  const FIELDS = [["photo_url", "사진"], ["birth_date", "출생연도"], ["educations", "학력"], ["birth_places", "출생지"], ["awards", "수상"], ["positions", "직위 이력"], ["party", "정당"], ["relatives", "가족 연결"], ["assembly", "국회 약력"], ["newsboard", "뉴스보드 연동"], ["history", "기록 타임라인"], ["field_evidence", "항목별 원문"]];

  /* ---------------- 화면 */
  const V = {};
  V.overview = function () {
    const t = S.totals, o = S.overall, lv = S.info_levels, n = t.profiles || 1, top = S.coverage["40+"] || {};
    const lastRun = GH.runs && GH.runs.filter((x) => x.name.indexOf("Ingestion") >= 0)[0];
    const lead = o.level === "ok" ? "모든 파이프라인이 정상이에요" : "확인할 항목이 " + (o.high + o.medium + o.low) + "건 있어요";
    const iss = S.issues.slice(0, 4).map(issueRow).join("") || '<p class="empty">지금은 확인할 항목이 없어요.</p>';
    const seg = [["full", "정보 충실"], ["basic", "기본 정보"], ["thin", "정보 부족"]];
    const bar = seg.map((s) => '<i class="' + s[0] + '" style="width:' + (100 * lv[s[0]] / n) + '%" title="' + s[1] + '"></i>').join("");
    const leg = seg.map((s, i) => '<span style="--c:' + ["#1f7a4d", "#6b93f2", "#e3a23b"][i] + '">' + s[1] + " " + num(lv[s[0]]) + "</span>").join("");
    return head("개요", "렛츠피플 운영 현황", "마지막 빌드 " + esc(kst(S.build.built_at)) + " · " + esc(ago(S.build.built_at)))
      + '<section class="banner ' + (o.level === "ok" ? "" : "attn") + '"><div><div class="k">' + dot(o.level === "ok" ? "ok" : "warn") + (o.level === "ok" ? "정상 운영" : "확인 필요") + "</div><h2>" + esc(lead) + "</h2><p>"
      + (lastRun ? "마지막 일일 수집 " + esc(ago(lastRun.created_at)) + " · " + esc(lastRun.conclusion === "success" ? "성공" : lastRun.conclusion || "진행 중") : "수집은 매일 돌아요(한국 시간 05시·17시 무렵)") + "</p></div>"
      + '<div class="pills">' + (o.high ? '<span class="pill">높음 ' + o.high + "</span>" : "") + (o.medium ? '<span class="pill">보통 ' + o.medium + "</span>" : "") + (o.low ? '<span class="pill">낮음 ' + o.low + "</span>" : "") + "</div></section>"
      + '<section class="sec"><div class="grid g4">'
      + kpi("공개 프로필", t.profiles, delta(t.profiles, "profiles"))
      + kpi("사진이 있는 프로필", t.with_photo, pct(t.with_photo / n) + " · " + delta(t.with_photo, "with_photo"))
      + kpi("기록 타임라인", t.history_records, num(t.history_profiles) + "명 · " + delta(t.history_records, "history_records"))
      + kpi("직위·정당을 채운 인물", t.wikidata_facts_profiles, "위키데이터 진술 · " + delta(t.wikidata_facts_profiles, "facts_profiles")) + "</div></section>"
      + '<section class="sec"><div class="cols"><div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em;margin-bottom:22px">상위 인물 채움률</h2><p class="sub" style="margin:-14px 0 18px;font-size:13px;color:var(--mute)">위키백과 40개 언어판 이상 ' + num(top.profiles) + "명 기준(뉴스보드 인물 페이지와 같은 수준을 목표로 해요)</p><div class=\"cov\">"
      + cov("사진", top.photo_url) + cov("학력", top.educations) + cov("직위 이력", top.positions, "위키데이터 P39", (top.positions || 0) < 0.5 ? "warn" : "")
      + cov("정당", top.party, "위키데이터 P102") + cov("뉴스보드 연동", top.newsboard, "인물 페이지가 있는 인물") + cov("가족 연결", top.relatives, "프로필로 이동", (top.relatives || 0) < 0.3 ? "warn" : "") + cov("항목별 원문", top.field_evidence, "", (top.field_evidence || 0) < 0.3 ? "warn" : "") + "</div></div>"
      + '<div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em;margin-bottom:6px">정보 충실도</h2><p style="font-size:14px;color:var(--mute);margin-bottom:12px">공개 프로필 ' + num(t.profiles) + "명 기준</p>"
      + '<div style="font-size:44px;font-weight:800;letter-spacing:-.05em">' + pct(lv.thin / n) + '</div><p style="font-size:14px;color:var(--ink2);margin:2px 0 6px">이름만 있는 프로필(정보 부족) ' + num(lv.thin) + '명</p><div class="lvl">' + bar + '</div><div class="legend">' + leg + "</div></div></div></section>"
      + '<section class="sec"><h2>먼저 볼 항목</h2><div class="card" style="margin-top:14px">' + iss + "</div>" + (S.issues.length > 4 ? '<p style="margin-top:12px"><a class="link" href="#/quality">전체 ' + S.issues.length + "건 보기 →</a></p>" : "") + "</section>"
      + '<section class="sec"><div class="cols"><div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em;margin-bottom:6px">공개 프로필 수 추이</h2><p style="font-size:14px;color:var(--mute);margin-bottom:10px">배포마다 하루 한 점씩 쌓아요</p>' + chart("profiles", "공개 프로필", "#1d4ed8") + "</div>"
      + '<div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em;margin-bottom:6px">최근 실행</h2><p style="font-size:14px;color:var(--mute);margin-bottom:6px">GitHub Actions</p>'
      + (GH.runs ? GH.runs.slice(0, 4).map((r2) => '<div style="padding:12px 0;border-top:1px solid var(--line);font-size:14px">' + dot(r2.status !== "completed" ? "live" : r2.conclusion === "success" ? "ok" : "bad") + "<b>" + esc(r2.name) + '</b><span style="color:var(--mute)"> · ' + esc(ago(r2.created_at)) + "</span></div>").join("") + '<p style="margin-top:12px"><a class="link" href="#/deploy">전체 보기 →</a></p>' : '<p class="empty">GitHub 기록을 불러오지 못했어요.</p>') + "</div></div></section>";
  };

  V.pipeline = function () {
    const cl = S.collect, st = cl.stages || {}, names = { collect: "수집", analyze: "분석", quality: "품질", publish: "배포" };
    const info = {
      collect: (s) => (s.ok != null ? num(s.ok) + "건 확인" : s.query_status || ""), analyze: (s) => (s.ok != null ? "누적 " + num(s.ok) + "건 분석" : ""),
      quality: (s) => (s.checked ? esc(s.checked) + " " + num(s.checked_count) + "건" : s.detail || ""), publish: (s) => (s.built_at ? kst(s.built_at, true) : "")
    };
    const flow = ["collect", "analyze", "quality", "publish"].map((k, i) => {
      const s = st[k] || {};
      return '<div class="st"><div class="n">단계 ' + (i + 1) + "</div><h4>" + dot(stCls(s.status)) + names[k] + "</h4><p>" + esc(stWord[s.status] || s.status || "—") + " · " + esc((info[k] || (() => ""))(s)) + "</p></div>";
    }).join("");
    const rows = cl.domains.map((d) => '<tr><td><b>' + esc(d.name) + '</b></td><td class="num">' + num(d.offset) + "</td><td class=\"num\">" + num(d.cycles) + "</td><td>" + esc(d.last_run ? ago(d.last_run) : "—") + "<small>" + esc(d.last_run ? kst(d.last_run, true) : "") + "</small></td></tr>").join("");
    const ingest = (GH.runs || []).filter((r) => /Ingestion|Catalog|Check/.test(r.name)).slice(0, 5).map(runRow).join("");
    const h = cl.health || {};
    return head("수집 파이프라인", "수집 단계와 마지막 실적", "마지막 성공 " + esc(cl.last_success_at ? kst(cl.last_success_at) : "기록 없음") + (cl.age_hours != null ? " · " + Math.round(cl.age_hours) + "시간 전" : ""))
      + '<div class="card flush"><div class="flow">' + flow + "</div></div>"
      + '<section class="sec"><h2>마지막 수집 실적</h2><div class="card" style="margin-top:14px"><dl class="kv"><dt>수집 전 → 후 인물 수</dt><dd>' + num(cl.records_before) + " → " + num(cl.records_after) + "</dd><dt>이번에 늘어난 수</dt><dd>" + num(cl.added) + "</dd><dt>발견 / 기록</dt><dd>" + num(cl.discovered) + " / " + num(cl.written)
      + "</dd><dt>충실한 프로필(수집 전 → 후)</dt><dd>" + num(cl.rich_before) + " → " + num(cl.rich_after) + "</dd><dt>질의 성공</dt><dd>" + num(h.successful_queries) + " / " + num(h.attempted_queries) + "</dd><dt>원장 DB 크기</dt><dd>" + (h.database_storage_mb != null ? h.database_storage_mb + " MB" : "—") + "</dd></dl></div></section>"
      + '<section class="sec"><h2>분야별 수집 위치</h2><p class="sub">이어받기 위치(offset)와 한 바퀴 돈 횟수예요. 위치가 0이면 처음부터 다시 도는 중이에요.</p><div class="card flush scroll"><table class="tbl"><thead><tr><th>수집 분야</th><th class="num">이어받기 위치</th><th class="num">한 바퀴</th><th>마지막 실행</th></tr></thead><tbody>' + (rows || '<tr><td colspan="4" class="t-mute">기록 없음</td></tr>') + "</tbody></table></div></section>"
      + '<section class="sec"><h2>최근 수집·점검 실행</h2><div class="card flush" style="margin-top:14px">' + (ingest || '<p class="empty" style="padding:24px">기록이 없어요.</p>') + "</div></section>";
  };

  V.deploy = function () {
    const wf = {}, list = GH.runs || [];
    list.forEach((r) => { wf[r.name] = (wf[r.name] || 0) + 1; });
    const filter = sessionStorage.getItem("lp_wf") || "";
    const chips = '<button class="chip ' + (!filter ? "on" : "") + '" data-wf="">전체 ' + list.length + "</button>" + Object.keys(wf).map((k) => '<button class="chip ' + (filter === k ? "on" : "") + '" data-wf="' + esc(k) + '">' + esc(k) + " " + wf[k] + "</button>").join("");
    const rows = list.filter((r) => !filter || r.name === filter).slice(0, 20).map(runRow).join("");
    const fails = list.filter((r) => r.conclusion === "failure").length;
    const issues = (GH.issues || []).slice(0, 6).map((i) => '<div class="run"><div>' + dot("warn") + '</div><div><h4><a target="_blank" rel="noopener" href="' + esc(i.html_url) + '">#' + i.number + " " + esc(i.title) + "</a></h4><p>" + esc((i.labels || []).map((l) => l.name).join(", ")) + '</p></div><div class="when"><b>' + esc(ago(i.updated_at)) + "</b>" + esc(kst(i.updated_at, true)) + "</div></div>").join("");
    return head("배포·빌드", "실행 기록", GH.runs ? "최근 " + list.length + "건 중 실패 " + fails + "건 · 사이트 데이터 빌드 " + esc(S.build.id || "—") + " (" + num(S.build.shards) + "개 조각)" : "GitHub 공개 API를 불러오지 못했어요 (시간당 호출 한도일 수 있어요).")
      + '<div class="chips" id="wfChips">' + chips + '</div><div class="card flush">' + (rows || '<p class="empty" style="padding:24px">기록이 없어요. <a class="link" target="_blank" rel="noopener" href="' + esc(S.links.actions) + '">GitHub Actions에서 보기</a></p>') + "</div>"
      + '<section class="sec"><h2>열린 이슈</h2><p class="sub">사람이 확인해야 하는 문제예요.</p><div class="card flush">' + (GH.issues ? (issues || '<p class="empty" style="padding:24px">열린 이슈가 없어요.</p>') : '<p class="empty" style="padding:24px">불러오지 못했어요.</p>') + "</div>"
      + '<p style="margin-top:12px"><a class="link" target="_blank" rel="noopener" href="' + esc(S.links.issues) + '">이슈 전체 →</a> <a class="link" target="_blank" rel="noopener" href="' + esc(S.links.pulls) + '">PR →</a></p></section>';
  };

  V.quality = function () {
    const bands = [["top10000", "지명도 상위 1만 명(깊이 목표)"], ["40+", "위키백과 40개 언어판 이상"], ["10-39", "10~39개"], ["1-9", "1~9개"], ["0", "위키 문서 없음"]];
    const head1 = '<tr><th>지명도 구간</th><th class="num">프로필</th>' + FIELDS.map((f) => '<th class="num">' + f[1] + "</th>").join("") + '<th class="num">충실</th><th class="num">부족</th></tr>';
    const body = bands.map((b) => {
      const c = S.coverage[b[0]] || {};
      return "<tr><td><b>" + esc(b[1]) + '</b></td><td class="num">' + num(c.profiles) + "</td>" + FIELDS.map((f) => '<td class="num">' + pct(c[f[0]]) + "</td>").join("") + '<td class="num">' + num(c.full) + '</td><td class="num">' + num(c.thin) + "</td></tr>";
    }).join("");
    const src = S.sources.map((s) => "<tr><td><b>" + esc(s.label) + '</b><small>' + esc(s.id) + '</small></td><td class="num">' + num(s.profiles) + '<span class="mini"><i style="width:' + Math.max(2, 100 * s.profiles / S.totals.profiles) + '%"></i></span></td></tr>').join("");
    const spaces = { "wd-Q": "위키데이터 ID(wd-Q…)", p: "뉴스보드 인물사전(p-…)", elite: "기존 인물 원장(elite-…)", med: "위키백과 의료인(med…)" };
    const sp = S.id_spaces.map((s) => "<tr><td><b>" + esc(spaces[s.id] || s.id) + '</b></td><td class="num">' + num(s.profiles) + "</td></tr>").join("");
    const cat = Object.keys(S.totals.by_category).map((k) => "<tr><td>" + esc(k) + '</td><td class="num">' + num(S.totals.by_category[k]) + "</td></tr>").join("");
    return head("데이터 품질", "점검 항목과 채움률", "실측값으로만 판단해요. 항목은 빌드마다 다시 계산돼요.")
      + '<div class="card">' + (S.issues.map(issueRow).join("") || '<p class="empty">점검 항목이 없어요.</p>') + "</div>"
      + '<section class="sec"><h2>지명도 구간별 채움률</h2><p class="sub">위키백과 언어판 수로 나눈 구간이에요. 뉴스보드 인물 페이지 수준은 상위 구간(약 6천 명)을 먼저 맞추는 것이 목표예요.</p><div class="card flush scroll"><table class="tbl"><thead>' + head1 + "</thead><tbody>" + body + "</tbody></table></div></section>"
      + '<section class="sec"><div class="grid g2"><div class="card flush scroll"><table class="tbl"><thead><tr><th>데이터 공급원</th><th class="num">프로필</th></tr></thead><tbody>' + src + "</tbody></table></div>"
      + '<div class="grid" style="gap:16px"><div class="card flush"><table class="tbl"><thead><tr><th>식별자 종류</th><th class="num">프로필</th></tr></thead><tbody>' + sp + '</tbody></table></div>'
      + '<div class="card flush"><table class="tbl"><thead><tr><th>분야</th><th class="num">프로필</th></tr></thead><tbody>' + cat + "</tbody></table></div></div></div></section>"
      + '<section class="sec"><h2>중복 후보</h2><div class="card"><div style="font-size:40px;font-weight:800;letter-spacing:-.05em">' + num(S.duplicate_candidates) + '</div><p style="font-size:14px;color:var(--ink2);margin-top:4px">이름과 출생연도가 같은 프로필 묶음 수예요. 같은 사람이 위키데이터·뉴스보드 인물사전·기존 원장에 따로 있을 수 있어서, 안전하게 확인되는 경우만 하나로 합쳐요.</p><div style="margin-top:16px">' + chart("duplicates", "중복 후보", "#a16207") + "</div></div></section>";
  };

  V.storage = function () {
    const s = S.storage, bd = s.breakdown, tot = s.site_bytes, lg = s.ledger || {};
    const names = { profiles: "프로필 조각", search: "검색 색인", history: "기록 타임라인", works: "작품 페이지", static_profiles: "고유 주소 프로필(검색 노출용)", other: "화면 파일·기타" };
    const parts = Object.keys(bd).map((k) => "<tr><td><b>" + esc(names[k] || k) + '</b></td><td class="num">' + bytes(bd[k]) + '</td><td class="num">' + pct(bd[k] / tot) + "</td></tr>").join("");
    const sp = 100 * tot / s.site_limit_bytes;
    return head("저장소", "사이트 용량과 원장", "GitHub Pages 배포물은 1GB 이하를 권장해요. 원장 DB는 저장소 밖(비공개 R2·릴리스·외장 볼트)에 둬요.")
      + '<div class="grid g2"><div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em">사이트 배포 용량</h2><div style="font-size:40px;font-weight:800;letter-spacing:-.05em;margin:12px 0 4px">' + bytes(tot) + '</div><p style="font-size:14px;color:var(--mute);margin-bottom:16px">권장 상한 ' + bytes(s.site_limit_bytes) + " 중 " + pct(tot / s.site_limit_bytes, 1) + '</p><div class="bar ' + (sp > 80 ? "bad" : sp > 60 ? "warn" : "") + '"><i class="a" style="width:' + Math.min(sp, 100) + '%"></i></div></div>'
      + '<div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em">인물 원장(SQLite)</h2><div style="font-size:40px;font-weight:800;letter-spacing:-.05em;margin:12px 0 4px">' + bytes(lg.bytes) + '</div><p style="font-size:14px;color:var(--mute);margin-bottom:16px">저장소에는 지문(sha256)만 남기고 파일은 두지 않아요</p><dl class="kv"><dt>기록 수</dt><dd>' + num(lg.records) + "</dd><dt>지문</dt><dd>" + esc(lg.sha || "—") + "</dd></dl></div></div>"
      + '<section class="sec"><div class="card flush"><table class="tbl"><thead><tr><th>배포물 구성</th><th class="num">용량</th><th class="num">비중</th></tr></thead><tbody>' + parts + "</tbody></table></div></section>"
      + '<section class="sec"><h2>용량 추이</h2><div class="card" style="margin-top:14px">' + chart("site_bytes", "배포 용량", "#1d4ed8") + "</div></section>";
  };

  V.hub = function () {
    const h = S.hub, o = OBS || {}, age = o.observed_at ? (Date.now() - new Date(o.observed_at)) / 3600000 : null, st = o.stages || {}, cn = o.counts || {};
    const checks = [
      ["원장 형식(schema)", o.schema === "lets_observability_v1", o.schema || "없음", ""],
      ["run_id가 실행마다 고유", !!o.run_id, o.run_id || "없음", ""],
      ["observed_at이 36시간 이내", age != null && age < 36, o.observed_at ? kst(o.observed_at, true) + " (" + ago(o.observed_at) + ")" : "없음", ""],
      ["단계 상태(stages.collect.status)", !!(st.collect && st.collect.status), st.collect ? (stWord[st.collect.status] || st.collect.status) : "없음", ""],
      ["records(전체 건수) 실측", typeof cn.records === "number", num(cn.records), ""]
    ];
    const chk = checks.map((c) => { const cls = c[1] ? "ok" : (c[3] === "warn" ? "warn" : "bad"); return '<div class="check">' + dot(cls) + "<div><b>" + esc(c[0]) + "</b><small>" + esc(c[2]) + '</small></div><span class="' + (c[1] ? "t-ok" : cls === "warn" ? "t-warn" : "t-bad") + '" style="font-weight:700;font-size:13px">' + (c[1] ? "통과" : "확인") + "</span></div>"; }).join("");
    const hub = HUB && (HUB.services || []).filter((x) => x.id === "people")[0];
    const hubCard = hub
      ? '<div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em;margin-bottom:6px">허브가 보는 렛츠피플</h2><p style="font-size:14px;color:var(--mute)">' + esc(kst(HUB.generated_at, true)) + " 집계 (" + esc(ago(HUB.generated_at)) + ")</p>"
        + '<div style="font-size:22px;font-weight:700;margin:16px 0 4px;letter-spacing:-.03em">' + dot(hub.status === "healthy" ? "ok" : "warn") + esc(hub.label || hub.status) + '</div><p style="font-size:14px;color:var(--ink2)">' + esc(hub.detail || "") + "</p>"
        + '<dl class="kv" style="margin-top:18px"><dt>다음 조치(허브 제안)</dt><dd>' + esc(hub.next || "—") + "</dd><dt>열린 이슈</dt><dd>" + num(hub.open_issues) + "건</dd></dl></div>"
      : '<div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em;margin-bottom:6px">허브가 보는 렛츠피플</h2><p class="empty">허브 파일을 불러오지 못했거나 렛츠피플 항목이 아직 없어요. <a class="link" target="_blank" rel="noopener" href="' + esc(h.hub_url) + '">렛츠허브 열기</a></p></div>';
    const eps = [["허브가 읽는 관측 원장", h.observability_url, "수집·분석·품질·배포 단계와 건수"],
      ["관리 상태 JSON (이 화면의 원본)", h.status_url, "KPI·채움률·점검 항목·저장소. 공개 읽기 전용"],
      ["뉴스보드 연동 피드(people.public.v1)", h.feed_url, "공개 등급 프로필. 뉴스보드가 읽는 계약 · 직위·정당 필드 포함"],
      ["관리 화면", h.admin_url, "비밀번호 화면 잠금이 있는 화면"], ["렛츠허브 관제", h.hub_url, "전체 서비스 운영 현황"]];
    const ep = eps.map((e) => '<div class="ep"><div><b>' + esc(e[0]) + "</b><code>" + esc(e[1]) + '</code><div style="font-size:12px;color:var(--mute);margin-top:3px">' + esc(e[2]) + '</div></div><div class="acts"><button class="link" data-copy="' + esc(e[1]) + '">복사</button><a class="link" target="_blank" rel="noopener" href="' + esc(e[1]) + '">열기</a></div></div>').join("");
    return head("연동", "허브·뉴스보드와 이어지는 데이터", "렛츠허브는 서비스마다 <code>data/observability/latest.json</code>을 읽어 운영 현황을 만들어요.")
      + '<div class="grid g2"><div class="card"><h2 style="font-size:20px;font-weight:800;letter-spacing:-.04em;margin-bottom:18px">허브 원장 계약 점검</h2>' + chk + "</div>" + hubCard + "</div>"
      + '<section class="sec"><h2>연동 주소</h2><div class="card" style="margin-top:14px">' + ep + "</div></section>"
      + '<section class="sec"><h2>바로가기</h2><div class="card"><div style="display:flex;gap:6px 22px;flex-wrap:wrap">'
      + [["사이트", S.links.site], ["뉴스보드", S.links.newsboard], ["저장소", S.links.repo], ["Actions", S.links.actions], ["이슈", S.links.issues], ["Pages 설정", S.links.pages_settings], ["운영 문서", S.links.docs]].map((l) => '<a class="link" target="_blank" rel="noopener" href="' + esc(l[1]) + '">' + esc(l[0]) + " ↗</a>").join("") + "</div></div></section>";
  };

  /* ---------------- 라우터 */
  const ROUTES = [["overview", "개요"], ["pipeline", "수집 파이프라인"], ["deploy", "배포·빌드"], ["quality", "데이터 품질"], ["storage", "저장소"], ["hub", "연동"]];
  const route = () => { const r = location.hash.replace(/^#\/?/, "") || "overview"; return V[r] ? r : "overview"; };
  function render() {
    if (!S) return;
    const r = route(), nIssues = S.issues.filter((i) => i.severity === "high").length;
    $("#rail").innerHTML = '<div class="grp">운영</div>' + ROUTES.map((x) => '<a href="#/' + x[0] + '" class="' + (x[0] === r ? "on" : "") + '"' + (x[0] === r ? ' aria-current="page"' : "") + ">" + x[1] + (x[0] === "quality" && nIssues ? '<span class="n">' + nIssues + "</span>" : "") + "</a>").join("")
      + '<div class="grp">바로가기</div><a class="ext" target="_blank" rel="noopener" href="../">사이트 보기</a><a class="ext" target="_blank" rel="noopener" href="' + esc(S.links.actions) + '">Actions</a><a class="ext" target="_blank" rel="noopener" href="' + esc(S.hub.hub_url) + '">렛츠허브</a>';
    $("#topMeta").innerHTML = "<span>빌드 <b>" + esc(ago(S.build.built_at)) + "</b></span><span>읽기 전용</span>";
    $("#main").innerHTML = V[r]() + '<p class="foot">이 화면의 수치는 빌드가 남긴 실측 파일(data/admin/status.json)과 GitHub·렛츠허브의 공개 파일을 그대로 보여 줘요. 수정 기능과 비밀값, 비공개 등급 자료는 없어요. 비밀번호 잠금은 브라우저 안의 화면 잠금이며 서버 인증이 아니에요.</p>';
    document.title = ROUTES.filter((x) => x[0] === r)[0][1] + " · 관리 · 렛츠피플";
    const chips = $("#wfChips");
    if (chips) chips.addEventListener("click", (e) => { const b = e.target.closest("[data-wf]"); if (!b) return; sessionStorage.setItem("lp_wf", b.getAttribute("data-wf")); render(); });
  }
  function start() {
    document.body.classList.remove("locked");
    $("#gate").hidden = true;
    $("#app").hidden = false;
    loadAll(false).then(render).catch(() => { $("#main").innerHTML = head("오류", "상태 파일을 불러오지 못했어요", "data/admin/status.json 이 아직 만들어지지 않았을 수 있어요. 잠시 뒤 새로고침해 주세요."); });
    window.scrollTo(0, 0);
  }
  $("#main").addEventListener("click", (e) => { const b = e.target.closest("[data-copy]"); if (!b) return; if (navigator.clipboard) navigator.clipboard.writeText(b.getAttribute("data-copy")); b.textContent = "복사됨"; setTimeout(() => { b.textContent = "복사"; }, 1400); });
  window.addEventListener("hashchange", () => { render(); window.scrollTo(0, 0); });

  /* ---------------- 잠금·비밀번호 */
  const form = $("#gateForm"), msg = $("#gateMsg");
  if (!LPAuth.supported) { msg.textContent = "이 브라우저는 보안 연결(HTTPS)에서만 로그인할 수 있어요."; $("#gateBtn").disabled = true; }
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const pw = $("#gatePw").value;
    $("#gateBtn").disabled = true;
    LPAuth.login(pw).then((r) => {
      $("#gateBtn").disabled = false;
      if (r.ok) { $("#gatePw").value = ""; start(); } else { msg.textContent = r.wait ? r.wait + "초 뒤에 다시 시도해 주세요." : "비밀번호가 맞지 않아요."; $("#gatePw").select(); }
    });
  });
  $("#btnOut").addEventListener("click", () => { LPAuth.logout(); location.reload(); });
  $("#btnRefresh").addEventListener("click", () => { $("#main").innerHTML = '<p class="loading">불러오는 중…</p>'; loadAll(true).then(render); });
  const dlg = $("#pwDlg"), pm = $("#pwMsg");
  $("#btnPw").addEventListener("click", () => { pm.textContent = ""; $("#pwForm").reset(); $("#pwReset").hidden = !LPAuth.isCustom(); dlg.showModal(); });
  $("#pwCancel").addEventListener("click", () => { dlg.close(); });
  $("#pwReset").addEventListener("click", () => { LPAuth.resetLocal(); pm.style.color = "var(--ok)"; pm.textContent = "이 기기의 변경을 지웠어요. 기본 비밀번호로 돌아갔어요."; $("#pwReset").hidden = true; });
  $("#pwForm").addEventListener("submit", (e) => {
    e.preventDefault();
    pm.style.color = "";
    LPAuth.change($("#pwOld").value, $("#pwNew").value).then((r) => {
      if (r.ok) { pm.style.color = "var(--ok)"; pm.textContent = "바꿨어요. 이 기기에서만 적용돼요."; $("#pwForm").reset(); $("#pwReset").hidden = false; } else pm.textContent = r.reason;
    });
  });
  if (LPAuth.isLoggedIn()) start();
})();
