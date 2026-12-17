// 렛츠피플 — 대통령 지지율 (people-approval.js)
// 위키백과 「대한민국의 대통령 지지율」(CC BY-SA 4.0)을 주 1회 수집한 data/approval/approval.json을 그린다.
// 한국갤럽·리얼미터는 방식이 달라 합치거나 평균내지 않고 기관별로 따로 둔다.
const root = document.getElementById('approval-root');
const NS = 'http://www.w3.org/2000/svg';
const ORGS = ['한국갤럽', '리얼미터'];
const FOCUS_COLORS = ['var(--c-accent)', 'var(--c-ink-1)', 'var(--c-warn)', 'var(--c-pos)'];

function esc(v) {
  return String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function ymd(d) { return String(d || '').replace(/-/g, '.'); }
function dayNum(d) { return Math.floor(Date.parse(d + 'T00:00:00Z') / 86400000); }

// 선 그래프: series = [{key,label,color,pts:[[x,y]],width}], 축은 x 범위·y 0~100 고정
function chart({ series, xmin, xmax, xticks, xfmt, ymax = 100, label }) {
  const W = 640, H = 300, L = 38, R = 14, T = 12, B = 30;
  const px = (x) => L + ((x - xmin) / (xmax - xmin || 1)) * (W - L - R);
  const py = (y) => T + (1 - y / ymax) * (H - T - B);
  let g = '';
  for (let y = 0; y <= ymax; y += 20) {
    g += `<line x1="${L}" x2="${W - R}" y1="${py(y)}" y2="${py(y)}" stroke="var(--c-line)" stroke-width="1"/>`
      + `<text x="${L - 6}" y="${py(y) + 4}" text-anchor="end" font-size="11" fill="var(--c-ink-3)">${y}%</text>`;
  }
  for (const t of xticks) {
    const anc = t === xmax ? 'end' : (t === xmin ? 'start' : 'middle');
    g += `<text x="${px(t)}" y="${H - 8}" text-anchor="${anc}" font-size="11" fill="var(--c-ink-3)">${esc(xfmt(t))}</text>`;
  }
  for (const s of series) {
    if (!s.pts.length) continue;
    const d = s.pts.map(([x, y], i) => (i ? 'L' : 'M') + px(x).toFixed(1) + ' ' + py(y).toFixed(1)).join('');
    g += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.width || 1.5}" stroke-linejoin="round" stroke-linecap="round" opacity="${s.dim ? .32 : 1}"/>`;
    if (s.pts.length < 40) {
      for (const [x, y] of s.pts) g += `<circle cx="${px(x).toFixed(1)}" cy="${py(y).toFixed(1)}" r="2.4" fill="${s.color}"/>`;
    }
  }
  return `<svg class="ap-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}" preserveAspectRatio="xMidYMid meet">${g}</svg>`;
}

function lastOf(series) { return series && series.length ? series[series.length - 1] : null; }

function sectionCurrent(cur) {
  const blocks = ORGS.filter((o) => (cur.series[o] || []).length).map((o) => {
    const rows = cur.series[o];
    const x0 = dayNum(rows[0].d), x1 = dayNum(rows[rows.length - 1].d);
    const mid = Math.round((x0 + x1) / 2);
    const fmt = (n) => new Date(n * 86400000).toISOString().slice(0, 7).replace('-', '.');
    const svg = chart({
      series: [{ pts: rows.map((r) => [dayNum(r.d), r.v]), color: 'var(--c-accent)', width: 2 }],
      xmin: x0, xmax: x1, xticks: [x0, mid, x1], xfmt: fmt, label: `${cur.name} ${o} 지지율`,
    });
    const last = lastOf(rows);
    return `<article class="ap-card"><header><h3>${esc(o)}</h3><p class="ap-now"><b>${last.v}%</b><span>${esc(last.l)} · ${ymd(last.d)}</span></p></header>${svg}</article>`;
  }).join('');
  return `<section class="ap-sec"><h2>${esc(cur.name)} 대통령</h2>
    <p class="ap-note"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg><span>위키백과 표에 실린 <b>2025년 11월까지의 기록</b>입니다. 그 이후 조사는 이 페이지에 아직 반영되지 않았습니다.</span></p>
    <div class="ap-grid">${blocks}</div></section>`;
}

function sectionOverlay(list) {
  const state = { focus: [list[list.length - 1].name] };
  const wrap = document.createElement('section');
  wrap.className = 'ap-sec';
  function draw() {
    const maxM = 60;
    const series = list.map((p) => {
      const rows = (p.series['한국갤럽'] || []).filter((r) => r.t <= maxM);
      const i = state.focus.indexOf(p.name);
      return { key: p.name, pts: rows.map((r) => [r.t, r.v]), color: i >= 0 ? FOCUS_COLORS[i % FOCUS_COLORS.length] : 'var(--c-ink-4)', width: i >= 0 ? 2.2 : 1.1, dim: i < 0, i };
    });
    series.sort((a, b) => (a.i >= 0) - (b.i >= 0));
    const svg = chart({ series, xmin: 0, xmax: maxM, xticks: [0, 12, 24, 36, 48, 60], xfmt: (t) => (t ? t + '개월' : '취임'), label: '역대 대통령 취임 후 한국갤럽 지지율 비교' });
    const chips = list.map((p) => {
      const i = state.focus.indexOf(p.name);
      const dot = i >= 0 ? `<i class="ap-dot" style="background:${FOCUS_COLORS[i % FOCUS_COLORS.length]}"></i>` : '<i class="ap-dot ap-dot-off"></i>';
      return `<button type="button" class="ap-chip" data-n="${esc(p.name)}" aria-pressed="${i >= 0}">${dot}${esc(p.name)}</button>`;
    }).join('');
    wrap.innerHTML = `<h2>취임 후 같은 시기 비교</h2>
      <p class="ap-sub">한국갤럽 기준 · 가로축은 취임일로부터 지난 개월 수 · 이름을 눌러 최대 ${FOCUS_COLORS.length}명을 강조합니다.</p>
      <div class="ap-chips">${chips}</div><div class="ap-card ap-wide">${svg}</div>`;
    wrap.querySelectorAll('.ap-chip').forEach((b) => b.addEventListener('click', () => {
      const n = b.dataset.n, i = state.focus.indexOf(n);
      if (i >= 0) { if (state.focus.length > 1) state.focus.splice(i, 1); } else {
        if (state.focus.length >= FOCUS_COLORS.length) state.focus.shift();
        state.focus.push(n);
      }
      draw();
    }));
  }
  draw();
  return wrap;
}

function sectionPolicy(list) {
  const withPolicy = list.filter((p) => Object.keys(p.policy || {}).length);
  if (!withPolicy.length) return null;
  const wrap = document.createElement('section');
  wrap.className = 'ap-sec';
  const state = { name: withPolicy[withPolicy.length - 1].name };
  function draw() {
    const p = withPolicy.find((x) => x.name === state.name);
    const topics = Object.entries(p.policy);
    const cards = topics.map(([topic, rows]) => {
      if (!rows.length) return '';
      if (rows.length < 3) {
        const r = rows[rows.length - 1];
        return `<article class="ap-card"><header><h3>${esc(topic)}</h3><p class="ap-now"><b>${r.v}%</b><span>${esc(r.l || '')}</span></p></header><div class="ap-bar" role="img" aria-label="${esc(topic)} 긍정률 ${r.v}%"><i style="width:${Math.max(0, Math.min(100, r.v))}%"></i></div></article>`;
      }
      const x0 = Math.min(...rows.map((r) => r.t)), x1 = Math.max(...rows.map((r) => r.t));
      const svg = chart({ series: [{ pts: rows.map((r) => [r.t, r.v]), color: 'var(--c-accent)', width: 1.8 }], xmin: x0, xmax: x1 || 1, xticks: [x0, x1], xfmt: (t) => Math.round(t) + '개월', label: `${p.name} ${topic} 긍정률` });
      const last = lastOf(rows);
      return `<article class="ap-card"><header><h3>${esc(topic)}</h3><p class="ap-now"><b>${last.v}%</b><span>${esc(last.l || '')}</span></p></header>${svg}</article>`;
    }).join('');
    const tabs = withPolicy.map((x) => `<button type="button" class="ap-chip" data-n="${esc(x.name)}" aria-pressed="${x.name === state.name}">${esc(x.name)}</button>`).join('');
    wrap.innerHTML = `<h2>분야별 긍정률</h2><p class="ap-sub">정책 분야별로 “잘하고 있다”고 답한 비율입니다. 가로축은 취임 후 개월입니다.</p><div class="ap-chips">${tabs}</div><div class="ap-grid">${cards}</div>`;
    wrap.querySelectorAll('.ap-chip').forEach((b) => b.addEventListener('click', () => { state.name = b.dataset.n; draw(); }));
  }
  draw();
  return wrap;
}

async function main() {
  let data;
  try {
    const res = await fetch('data/approval/approval.json');
    if (!res.ok) throw new Error(res.status);
    data = await res.json();
  } catch {
    root.innerHTML = '<p class="t-loading">지지율 자료를 불러오지 못했습니다. 잠시 뒤 다시 확인해 주세요.</p>';
    return;
  }
  const list = (data.presidents || []).slice().sort((a, b) => a.term_start.localeCompare(b.term_start));
  const cur = list[list.length - 1];
  root.innerHTML = '';
  const first = document.createElement('div');
  first.innerHTML = sectionCurrent(cur);
  root.append(first.firstElementChild);
  root.append(sectionOverlay(list));
  const pol = sectionPolicy(list);
  if (pol) root.append(pol);
  const src = data.source || {};
  const foot = document.createElement('p');
  foot.className = 'ap-src';
  foot.innerHTML = `ⓘ 출처: <a href="${esc(src.url)}" rel="noopener" target="_blank">위키백과 「${esc(src.title)}」</a>(${esc(src.license)})가 정리한 한국갤럽·리얼미터 조사값 · 수집 ${esc(String(data.fetched_at || '').slice(0, 10))} · 주 1회 자동 갱신. 정부별 조사 주기가 달라 초기 정부는 분기 단위입니다. 조사 기관마다 방식이 달라 값을 합산·평균하지 않았습니다.`;
  root.append(foot);
}
main();
