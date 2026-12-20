/* Politics — polls and the National Assembly, every number from its source file.
   Data: data/politics/*.json (scripts/collect_politics.py → build_public_site.politics_report).
   Charts are hand-drawn SVG (no chart library) so they share the page's type and colours. */
import { avatar, bindPullDoc, consumeLoginFragment, element, getJSON, icon, link, privateFetch, profileURL, refreshBlur, renderAccount, rollTo, skel, sourceLink } from './people-common.js';

const byId = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pct = (v, d = 1) => (v == null ? '—' : Number(v).toFixed(d));
const signed = (v, d = 1) => (v == null ? '' : (v > 0 ? '+' : v < 0 ? '−' : '±') + Math.abs(v).toFixed(d) + '%p');
const md = (d) => { const p = String(d || '').split('-'); return p.length === 3 ? p[1] + '.' + p[2] : ''; };
const ymd = (d) => String(d || '').slice(0, 10).replace(/-/g, '.');
const yy = (d) => String(d || '').slice(2, 10).replace(/-/g, '.');
const eok = (k) => { // 천원 → 억 원
  if (k == null) return '—';
  const v = k / 100000;
  return (Math.abs(v) >= 100 ? Math.round(v).toLocaleString('ko-KR') : v.toFixed(1)) + '억 원';
};
const PARTY = {
  '더불어민주당': '#1f4fb5', '국민의힘': '#d6334a', '조국혁신당': '#0b8bd0', '개혁신당': '#f08c00', '진보당': '#c2185b',
  '기타정당': '#8b93a3', '없음': '#b8bec9', '모름/무응답': '#d9dde3', '무소속': '#6b7280'
};
const partyColor = (name) => PARTY[name] || PARTY[Object.keys(PARTY).find((k) => String(name || '').includes(k))] || '#6b7280';
const SVGNS = 'http://www.w3.org/2000/svg';
let links = { members: {}, names: {}, series: [] };
const NEWS = 'https://pyw31337.github.io/news/';
const memberPhoto = (m) => (m?.photo_local ? NEWS + m.photo_local : m?.photo || '');
let members = [];

function svg(w, h, cls) {
  const node = document.createElementNS(SVGNS, 'svg');
  node.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
  node.setAttribute('class', cls || 'pol-svg');
  node.setAttribute('role', 'img');
  return node;
}
function personLink(name, className) {
  const pid = links.names[name];
  return pid ? link(name, profileURL(pid), className) : element('span', name, className);
}
function source(label, url) {
  const a = sourceLink(label, url, 'pol-src');
  if (!a) return element('span', label, 'pol-src');
  a.target = '_blank';
  a.rel = 'noopener';
  a.append(icon('external', 12));
  return a;
}

/* ── line chart ─────────────────────────────────────────── */
function lineChart(host, { labels, series, min = 0, max = 100, height = 260, ticks = [20, 40, 60, 80], label = '', valueLabels = 'first', sub = [] }) {
  const W = 960, H = height, L = 44, R = 132, T = 24, B = sub.length ? 46 : 30;
  const n = labels.length;
  const x = (i) => L + (n <= 1 ? (W - L - R) / 2 : (i * (W - L - R)) / (n - 1));
  const y = (v) => T + (1 - (v - min) / (max - min)) * (H - T - B);
  const s = svg(W, H);
  s.setAttribute('aria-label', label);
  let html = '';
  for (const t of ticks) html += '<line class="grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(t) + '" y2="' + y(t) + '"/><text class="tick" x="' + (L - 10) + '" y="' + (y(t) + 4) + '" text-anchor="end">' + t + '</text>';
  const every = Math.max(1, Math.ceil(n / 11));
  labels.forEach((lab, i) => {
    if (i !== n - 1 && (i % every || n - 1 - i < every * 0.8)) return;
    const anchor = n > 1 && i === n - 1 ? 'end' : n > 1 && i === 0 ? 'start' : 'middle';
    const dx = anchor === 'end' ? 8 : anchor === 'start' ? -8 : 0;
    html += '<text class="tick" x="' + (x(i) + dx) + '" y="' + (H - B + 18) + '" text-anchor="' + anchor + '">' + esc(lab) + '</text>';
    if (sub[i]) html += '<text class="tick sub" x="' + (x(i) + dx) + '" y="' + (H - B + 34) + '" text-anchor="' + anchor + '">' + esc(sub[i]) + '</text>';
  });
  const ends = [];
  for (const line of series) {
    const pts = (line.values || []).map((v, i) => (v == null ? null : [x(i), y(v), v, i]));
    let d = '';
    let pen = false;
    for (const p of pts) {
      if (!p) { if (!line.connect) pen = false; continue; }
      d += (pen ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1);
      pen = true;
    }
    const cls = 'ln' + (line.dim ? ' dim' : '') + (line.bold ? ' bold' : '');
    html += '<path class="' + cls + '" d="' + d + '" stroke="' + line.color + '"' + (line.dash ? ' stroke-dasharray="5 5"' : '') + '/>';
    const real = pts.filter(Boolean);
    if (line.dim || !real.length) continue;
    if (line.dots !== false) for (const p of real) html += '<circle class="pt" cx="' + p[0] + '" cy="' + p[1] + '" r="' + (line.bold ? 4 : 3) + '" stroke="' + line.color + '"/>';
    const mode = line.valueLabels || valueLabels;
    const show = mode === 'all' ? real.slice(0, -1) : mode === 'first' ? [real[0]] : [];
    for (const p of show) {
      if (p === real[real.length - 1]) continue;
      html += '<text class="val" x="' + (p[3] === 0 ? p[0] + 2 : p[0]) + '" y="' + (p[1] - 9) + '" text-anchor="' + (p[3] === 0 ? 'start' : 'middle') + '" fill="' + line.color + '">' + pct(p[2], line.decimals ?? 1) + '</text>';
    }
    const last = real[real.length - 1];
    if (line.name) ends.push({ x: last[0], y: last[1], want: last[1], text: line.name + ' ' + pct(last[2], line.decimals ?? 1), color: line.color, bold: line.bold });
  }
  // end labels: keep them from overlapping (minimum 16px apart), then draw a short leader line
  ends.sort((a, b) => a.want - b.want);
  for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 16) ends[i].y = ends[i - 1].y + 16;
  const over = ends.length ? ends[ends.length - 1].y - (H - B) : 0;
  if (over > 0) for (const e of ends) e.y -= over;
  for (let i = ends.length - 2; i >= 0; i--) if (ends[i + 1].y - ends[i].y < 16) ends[i].y = ends[i + 1].y - 16;
  for (const e of ends) {
    html += '<path class="lead" d="M' + (e.x + 5) + ' ' + e.want + 'L' + (e.x + 12) + ' ' + e.y + '" stroke="' + e.color + '"/>';
    html += '<text class="end' + (e.bold ? ' b' : '') + '" x="' + (e.x + 15) + '" y="' + (e.y + 5) + '" fill="' + e.color + '">' + esc(e.text) + '</text>';
  }
  s.innerHTML = html;
  host.replaceChildren(s);
}

/* ── 1. approval ────────────────────────────────────────── */
function approvalParts(tab) {
  const total = tab.rows[0].values;
  const cols = tab.columns;
  const pos = [], neg = [];
  cols.forEach((c, i) => {
    if (i === tab.pos || i === tab.neg || /모름|합/.test(c)) return;
    if (/잘못/.test(c)) neg.push({ name: c, value: total[i], i });
    else if (/잘하|잘함|잘 하/.test(c)) pos.push({ name: c, value: total[i], i });
  });
  return { pos: total[tab.pos], neg: total[tab.neg], dk: tab.dk != null ? total[tab.dk] : null, posParts: pos, negParts: neg.reverse() };
}
const short = (c) => c.replace(/([^\s])편$/, '$1 편').replace(/하고\s*있음|하고있음/, '함').replace(/하고\s*있는\s*편|하고있는편/, '하는 편').replace(/잘못함$/, '잘못');

function donut(parts) {
  const R = 80, r = 50, C = 100;
  const s = svg(200, 200, 'pol-donut');
  let a = -Math.PI / 2, html = '';
  const total = parts.reduce((t, p) => t + (p.value || 0), 0) || 100;
  for (const p of parts) {
    if (!p.value) continue;
    const da = (p.value / total) * Math.PI * 2;
    const b = a + da;
    const large = da > Math.PI ? 1 : 0;
    const P = (rad, ang) => (C + rad * Math.cos(ang)).toFixed(2) + ' ' + (C + rad * Math.sin(ang)).toFixed(2);
    html += '<path d="M' + P(R, a) + ' A' + R + ' ' + R + ' 0 ' + large + ' 1 ' + P(R, b) + ' L' + P(r, b) + ' A' + r + ' ' + r + ' 0 ' + large + ' 0 ' + P(r, a) + 'Z" fill="' + p.color + '"><title>' + esc(p.name + ' ' + pct(p.value)) + '%</title></path>';
    a = b;
  }
  html += '<text x="100" y="96" text-anchor="middle" class="d-t">국정운영</text><text x="100" y="116" text-anchor="middle" class="d-s">전체 응답</text>';
  s.innerHTML = html;
  s.setAttribute('aria-label', parts.map((p) => p.name + ' ' + pct(p.value) + '%').join(', '));
  return s;
}

function renderApproval(series) {
  const rounds = (series?.rounds || []).filter((r) => r.approval);
  const body = byId('approval-body');
  if (!rounds.length) { body.replaceChildren(element('p', '아직 읽어 온 국정운영 평가 결과가 없습니다.', 'quiet')); return; }
  const last = rounds[rounds.length - 1], prev = rounds[rounds.length - 2];
  const cur = approvalParts(last.approval), old = prev ? approvalParts(prev.approval) : null;
  const meth = (last.methods || []).map((m) => m.method + (m.share < 100 ? ' ' + m.share + '%' : '')).join(' · ');
  byId('approval-meta').textContent = [series.name, last.round, ymd(last.dates?.[0]) + '~' + md(last.dates?.[1]), '전국 만 18세 이상 ' + (last.n || 0).toLocaleString('ko-KR') + '명', meth,
    last.response != null && '응답률 ' + last.response + '%', last.moe && '95% 신뢰수준 ±' + last.moe + '%p'].filter(Boolean).join(' · ');
  const posC = ['#1d4ed8', '#7aa2f7'], negC = ['#d6334a', '#f29aa6'];
  const parts = [...cur.posParts.map((p, i) => ({ ...p, color: posC[i] || posC[1] })), ...cur.negParts.map((p, i) => ({ ...p, color: negC[i] || negC[1] })),
    { name: '모름', value: cur.dk, color: '#c3c8d1' }];
  const box = element('div', null, 'pol-approval-in');
  const fig = element('figure', null, 'pol-donut-fig');
  fig.append(donut(parts));
  const cards = element('div', null, 'pol-kpis');
  const kpi = (cls, label, value, delta, sub) => {
    const k = element('div', null, 'pol-kpi ' + cls);
    const top = element('p', null, 'k-top');
    top.append(element('span', label, 'k-l'), element('b', pct(value) + '%', 'k-v num'));
    if (delta != null) top.append(element('span', signed(delta), 'k-d num'));
    k.append(top);
    if (sub?.length) {
      const ul = element('ul', null, 'k-sub');
      for (const p of sub) {
        const li = element('li');
        const dot = element('i');
        dot.style.background = p.color;
        li.append(dot, element('span', short(p.name)), element('b', pct(p.value) + '%', 'num'));
        ul.append(li);
      }
      k.append(ul);
    }
    return k;
  };
  cards.append(kpi('pos', '긍정', cur.pos, old && cur.pos - old.pos, parts.slice(0, cur.posParts.length)),
    kpi('neg', '부정', cur.neg, old && cur.neg - old.neg, parts.slice(cur.posParts.length, cur.posParts.length + cur.negParts.length)),
    kpi('dk', '모름', cur.dk, old && cur.dk != null && old.dk != null ? cur.dk - old.dk : null));
  const foot = element('p', null, 'pol-meta');
  foot.append('증감은 직전 조사(' + (prev ? prev.round + ' · ' + ymd(prev.dates?.[1]) : '없음') + ') 대비 · 세부 응답은 반올림으로 합계가 다를 수 있음 · ', source('결과분석 원문(PDF)', last.report?.url), ' · ', source('여심위 등록 정보', last.url));
  box.append(fig, cards);
  body.replaceChildren(box, foot);

  lineChart(byId('approval-trend'), {
    labels: rounds.map((r) => yy(r.dates?.[1])), sub: rounds.map((r) => r.round || ''),
    series: [{ name: '부정', color: '#d6334a', values: rounds.map((r) => approvalParts(r.approval).neg), bold: true },
      { name: '긍정', color: '#1d4ed8', values: rounds.map((r) => approvalParts(r.approval).pos), bold: true }],
    label: '국정운영 평가 추이', valueLabels: rounds.length <= 14 ? 'all' : 'first'
  });
  byId('approval-trend-meta').textContent = rounds.length + '회 조사 · ' + ymd(rounds[0].dates?.[1]) + ' ~ ' + ymd(last.dates?.[1]) + ' · 단위 %';

  const segs = byId('approval-segments');
  segs.replaceChildren();
  const want = [['중도', '중도층'], ['무당층(없음+모름)', '무당층'], ['무당층', '무당층'], ['더불어민주당', '민주당 지지층'], ['국민의힘', '국민의힘 지지층'], ['조국혁신당', '조국혁신당 지지층']];
  const seen = new Set();
  for (const [label, title] of want) {
    const row = last.approval.rows.find((r) => r.label === label && r.group !== 'approval');
    if (!row || seen.has(title)) continue;
    seen.add(title);
    const p = row.values[last.approval.pos], n = row.values[last.approval.neg];
    const li = element('li', null, 'pol-seg');
    li.append(element('span', title, 'pol-seg-t'));
    const bar = element('span', null, 'pol-seg-bar');
    const a = element('i', null, 'pos'); a.style.width = (p || 0) + '%';
    const b = element('i', null, 'neg'); b.style.width = (n || 0) + '%';
    bar.append(a, b);
    li.append(bar, element('span', '긍정 ' + pct(p) + ' · 부정 ' + pct(n), 'pol-seg-v num'));
    li.title = '사례수 ' + row.n + '명(가중 ' + (row.wn ?? '—') + '명)';
    segs.append(li);
  }
}

/* ── 2. presidents ─────────────────────────────────────── */
const PRES_COLORS = { '노태우': '#a3a9b5', '김영삼': '#7c8aa5', '김대중': '#3c8d5a', '노무현': '#e0a100', '이명박': '#4b74c9', '박근혜': '#c2185b', '문재인': '#0b8bd0', '윤석열': '#e1503c', '이재명': '#1d4ed8' };
function qLabel(i) { return (Math.floor(i / 4) + 1) + '년차 ' + (i % 4 + 1) + '분기'; }
function renderPresidents(data) {
  const list = (data?.presidents || []).filter((p) => p.quarters?.length);
  const body = byId('pres-body');
  if (!list.length) { body.replaceChildren(element('p', '한국갤럽 역대 대통령 자료를 아직 읽지 못했습니다.', 'quiet')); return; }
  const now = list.reduce((a, b) => (b.term > a.term ? b : a));
  const k = now.quarters.reduce((acc, q, i) => (q.pos != null ? i : acc), -1);
  const weekly = (data.weekly || []).slice(-1)[0];
  byId('pres-meta').textContent = '한국갤럽 데일리 오피니언 · 같은 질문(2점 척도, 재질문 1회) · ' + (data.basis ? '제' + data.basis.issue + '호(' + data.basis.label + ') 기준' : '');
  const rank = list.map((p) => ({ p, v: p.quarters[k]?.pos })).filter((r) => r.v != null).sort((a, b) => b.v - a.v);
  const box = element('div', null, 'pol-pres-in');
  const lead = element('div', null, 'pol-pres-lead');
  lead.append(element('p', '취임 ' + qLabel(k) + ' 직무 긍정률', 'k-l'));
  const big = element('p', null, 'pol-pres-big');
  big.append(personLink(now.name, 'nm'), element('b', (now.quarters[k].pos) + '%', 'num'));
  lead.append(big);
  const order = rank.findIndex((r) => r.p === now) + 1;
  lead.append(element('p', '같은 시기 ' + rank.length + '명 중 ' + order + '번째' + (weekly ? ' · 최근 주간 ' + weekly.pos + '% (' + weekly.label + ')' : ''), 'pol-meta'));
  if (weekly) lead.append(source('최근 주간 조사 원문', weekly.url));
  const bars = element('ol', null, 'pol-rank');
  const maxV = Math.max(...rank.map((r) => r.v), 1);
  for (const r of rank) {
    const li = element('li', null, r.p === now ? 'on' : '');
    li.append(element('span', r.p.term + '대', 'tm num'), personLink(r.p.name, 'nm'));
    const bar = element('span', null, 'bar');
    const fill = element('i');
    fill.style.width = (r.v / maxV) * 100 + '%';
    fill.style.background = PRES_COLORS[r.p.name] || '#8b93a3';
    bar.append(fill);
    li.append(bar, element('b', r.v + '%', 'num'));
    bars.append(li);
  }
  box.append(lead, bars);
  body.replaceChildren(box);

  const active = new Set([now.name, '문재인', '윤석열', '노무현', '김대중']);
  const legend = byId('pres-legend');
  const draw = () => {
    lineChart(byId('pres-chart'), {
      labels: Array.from({ length: 20 }, (_, i) => (i % 4 === 0 ? (i / 4 + 1) + '년차' : (i % 4 + 1) + 'Q')),
      series: list.map((p) => ({ name: active.has(p.name) ? p.name : '', color: PRES_COLORS[p.name] || '#8b93a3', values: Array.from({ length: 20 }, (_, i) => p.quarters[i]?.pos ?? null),
        dim: !active.has(p.name), bold: p === now, decimals: 0, valueLabels: p === now ? 'all' : 'none', dots: p === now })).sort((a, b) => (a.dim === b.dim ? 0 : a.dim ? -1 : 1)),
      label: '역대 대통령 재임 분기별 직무 긍정률', ticks: [20, 40, 60, 80]
    });
  };
  legend.replaceChildren();
  for (const p of list) {
    const b = element('button', p.name, 'chip' + (active.has(p.name) ? ' on' : ''));
    b.type = 'button';
    b.style.setProperty('--c', PRES_COLORS[p.name] || '#8b93a3');
    b.setAttribute('aria-pressed', String(active.has(p.name)));
    b.addEventListener('click', () => {
      if (active.has(p.name) && p !== now) active.delete(p.name); else active.add(p.name);
      b.classList.toggle('on', active.has(p.name));
      b.setAttribute('aria-pressed', String(active.has(p.name)));
      draw();
    });
    legend.append(b);
  }
  draw();
  const notes = byId('pres-notes');
  notes.replaceChildren(...(data.notes || []).map((t) => element('li', t)),
    (() => { const li = element('li'); li.append('출처: ', source('한국갤럽 데일리 오피니언' + (data.basis ? ' 제' + data.basis.issue + '호' : ''), data.basis?.url || data.source?.url), data.basis?.pdf ? ' · ' : '', data.basis?.pdf ? source('PDF', data.basis.pdf) : ''); return li; })(),
    element('li', '현재 분기(' + qLabel(k) + ')는 진행 중인 분기로, 이후 주간 조사가 더해지면 값이 바뀔 수 있습니다.'));
}


/* ── 3. 조사기관별 비교: 여러 기관의 결과분석 PDF(orgpolls.json) + 여심위 주간 정당 표(weekly.json) ── */
const ORG_COLORS = ['#1d4ed8', '#d6334a', '#0b8bd0', '#f08c00', '#3c8d5a', '#7c3aed', '#c2185b', '#0e7490', '#a16207', '#4b5563', '#db2777', '#65a30d', '#9333ea', '#0891b2'];
const DAY = 86400000;
const weekKey = (d) => { // 조사 종료일이 속한 주의 월요일(YYYY-MM-DD)
  const t = new Date(String(d).slice(0, 10) + 'T00:00:00Z');
  if (Number.isNaN(t.getTime())) return '';
  const back = (t.getUTCDay() + 6) % 7;
  return new Date(t.getTime() - back * DAY).toISOString().slice(0, 10);
};
const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const round1 = (v) => (v == null ? null : Math.round(v * 10) / 10);

/** 기관×주 평균 표와, 기관 가중치를 같게 둔 주별 종합(3주 이동평균). */
function weekGrid(points, weeks) {
  const by = new Map(); // org -> week -> [values]
  for (const p of points) {
    if (!p.org || !weeks.includes(p.week)) continue;
    if (!by.has(p.org)) by.set(p.org, new Map());
    const m = by.get(p.org);
    if (!m.has(p.week)) m.set(p.week, []);
    m.get(p.week).push(p.v);
  }
  const grid = new Map([...by].map(([org, m]) => [org, weeks.map((w) => round1(mean(m.get(w) || [])))]));
  const raw = weeks.map((_, i) => mean([...grid.values()].map((vs) => vs[i]).filter((v) => v != null)));
  const agg = raw.map((_, i) => round1(mean(raw.slice(Math.max(0, i - 2), i + 1).filter((v) => v != null))));
  return { grid, agg, raw };
}

/** 하우스 효과: 같은 주에 다른 기관들이 낸 평균과 비교해 이 기관이 평균 몇 %p 높게/낮게 나오는가. */
function houseEffects(grid, minWeeks = 3) {
  const out = [];
  for (const [org, vs] of grid) {
    const diffs = [];
    vs.forEach((v, i) => {
      if (v == null) return;
      const others = [...grid].filter(([o]) => o !== org).map(([, xs]) => xs[i]).filter((x) => x != null);
      if (others.length >= 2) diffs.push(v - mean(others));
    });
    if (diffs.length >= minWeeks) out.push({ org, d: mean(diffs), n: diffs.length });
  }
  return out.sort((a, b) => b.d - a.d);
}

function houseBars(host, effects, { unit = '%p', caption = '' } = {}) {
  host.replaceChildren();
  if (!effects.length) { host.append(element('p', '비교할 만큼 겹치는 주가 아직 적습니다.', 'quiet')); return; }
  const max = Math.max(2, ...effects.map((e) => Math.abs(e.d)));
  const ul = element('ul', null, 'pol-house');
  for (const e of effects) {
    const li = element('li');
    const bar = element('span', null, 'hb');
    const fill = element('i', null, e.d >= 0 ? 'up' : 'down');
    fill.style.width = (Math.abs(e.d) / max) * 50 + '%';
    fill.style[e.d >= 0 ? 'left' : 'right'] = '50%';
    bar.append(fill);
    li.append(element('span', e.org, 'nm'), bar, element('b', (e.d > 0 ? '+' : e.d < 0 ? '−' : '±') + Math.abs(e.d).toFixed(1) + unit, 'num'), element('span', e.n + '주', 'num m-sub'));
    ul.append(li);
  }
  host.append(ul);
  if (caption) host.append(element('p', caption, 'pol-meta'));
}

function orgChips(host, orgs, active, colorOf, onChange) {
  host.replaceChildren();
  for (const org of orgs) {
    const b = element('button', null, 'chip org-chip' + (active.has(org) ? ' on' : ''));
    b.type = 'button';
    const dot = element('i'); dot.style.background = colorOf(org);
    b.append(dot, org);
    b.setAttribute('aria-pressed', String(active.has(org)));
    b.addEventListener('click', () => {
      if (active.has(org)) active.delete(org); else active.add(org);
      b.setAttribute('aria-pressed', String(active.has(org)));
      onChange();
    });
    host.append(b);
  }
}

function spanWeeks(first, last, cap) {
  if (!first || !last) return cap;
  const n = Math.round((new Date(weekKey(last)) - new Date(weekKey(first))) / (7 * DAY)) + 1;
  return Math.max(8, Math.min(cap, n));
}
function weeksBack(n, lastDay) {
  const end = new Date(weekKey(lastDay) + 'T00:00:00Z').getTime();
  return Array.from({ length: n }, (_, i) => new Date(end - (n - 1 - i) * 7 * DAY).toISOString().slice(0, 10));
}

function renderOrgApproval(data) {
  const polls = (data?.polls || []).filter((p) => p.approval && p.org && p.dates?.length);
  const host = byId('org-approval-chart');
  if (!polls.length) { host.replaceChildren(element('p', '기관별 결과를 아직 읽지 못했습니다.', 'quiet')); return; }
  const days = polls.map((p) => p.dates[1] || p.dates[0]).sort();
  const lastDay = days[days.length - 1];
  const weeks = weeksBack(spanWeeks(days[0], lastDay, 52), lastDay);
  const pts = (key) => polls.map((p) => ({ org: p.org, week: weekKey(p.dates[1] || p.dates[0]), v: p.approval[key] }));
  const pos = weekGrid(pts('pos'), weeks), neg = weekGrid(pts('neg'), weeks);
  const count = new Map();
  for (const p of polls) if (weeks.includes(weekKey(p.dates[1] || p.dates[0]))) count.set(p.org, (count.get(p.org) || 0) + 1);
  const orgs = [...count.keys()].sort((a, b) => count.get(b) - count.get(a));
  const colorOf = (o) => ORG_COLORS[orgs.indexOf(o) % ORG_COLORS.length];
  const active = new Set(orgs.slice(0, 5));
  let metric = 'pos';
  const labels = weeks.map((w) => yy(w));
  const draw = () => {
    const g = metric === 'pos' ? pos : neg;
    lineChart(host, {
      labels,
      series: [
        ...orgs.map((o) => ({ name: active.has(o) ? o : '', color: colorOf(o), values: g.grid.get(o), dim: !active.has(o), connect: true, valueLabels: 'none', dots: false })),
        { name: '종합', color: metric === 'pos' ? '#111827' : '#7f1d1d', values: g.agg, bold: true, connect: true, valueLabels: 'none', dots: false }
      ].sort((a, b) => (a.dim === b.dim ? 0 : a.dim ? -1 : 1)),
      min: 20, max: 80, ticks: [30, 40, 50, 60, 70], label: '조사기관별 대통령 국정운영 ' + (metric === 'pos' ? '긍정' : '부정') + ' 평가 추이', height: 300
    });
  };
  const tabs = byId('org-approval-metric');
  tabs.replaceChildren();
  for (const [k, t] of [['pos', '긍정 평가'], ['neg', '부정 평가']]) {
    const b = element('button', t, 'chip');
    b.type = 'button';
    b.setAttribute('aria-pressed', String(metric === k));
    b.addEventListener('click', () => { metric = k; [...tabs.children].forEach((c) => c.setAttribute('aria-pressed', String(c === b))); draw(); });
    tabs.append(b);
  }
  orgChips(byId('org-approval-legend'), orgs, active, colorOf, draw);
  draw();
  const span = polls.filter((p) => weeks.includes(weekKey(p.dates[1] || p.dates[0])));
  const lastAgg = [...pos.agg].reverse().find((v) => v != null), lastNeg = [...neg.agg].reverse().find((v) => v != null);
  byId('org-approval-meta').textContent = orgs.length + '개 기관 · 조사 ' + span.length + '건 · ' + ymd(weeks[0]) + ' 주 ~ ' + ymd(lastDay) +
    ' · 종합은 주마다 기관별 평균을 같은 비중으로 낸 뒤 3주 이동평균' + (lastAgg != null ? ' · 최근 종합 긍정 ' + pct(lastAgg) + '% / 부정 ' + pct(lastNeg) + '%' : '');

  // 기관별 최신 카드
  const cards = byId('org-approval-cards');
  cards.replaceChildren();
  const latest = new Map();
  const prevOf = new Map();
  for (const p of [...polls].sort((a, b) => String(a.dates[1] || a.dates[0]).localeCompare(String(b.dates[1] || b.dates[0])))) {
    if (latest.has(p.org)) prevOf.set(p.org, latest.get(p.org));
    latest.set(p.org, p);
  }
  const fresh = [...latest.values()].filter((p) => (new Date(lastDay) - new Date(p.dates[1] || p.dates[0])) / DAY <= 45)
    .sort((a, b) => String(b.dates[1] || b.dates[0]).localeCompare(String(a.dates[1] || a.dates[0])));
  for (const p of fresh) {
    const prev = prevOf.get(p.org);
    const li = element('li', null, 'pol-orgcard');
    const h = element('p', null, 'oc-h');
    const dot = element('i'); dot.style.background = colorOf(p.org);
    h.append(dot, element('b', p.org), element('span', ymd(p.dates[0]).slice(2) + '~' + md(p.dates[1]), 'num m-sub'));
    const bar = element('span', null, 'oc-bar');
    for (const [k, cls] of [['pos', 'y'], ['dk', 'x'], ['neg', 'n']]) { const i = element('i', null, cls); i.style.width = (p.approval[k] || 0) + '%'; bar.append(i); }
    const nums = element('p', null, 'oc-n num');
    const dp = prev ? p.approval.pos - prev.approval.pos : null;
    nums.append(element('b', '긍정 ' + pct(p.approval.pos) + '%', 'y'), element('b', '부정 ' + pct(p.approval.neg) + '%', 'n'));
    if (dp != null) nums.append(element('span', '긍정 ' + signed(dp), 'm-sub ' + (dp > 0 ? 'up' : dp < 0 ? 'down' : '')));
    const who = p.org === 'NBS' ? 'NBS 전국지표조사(4사 공동)' : p.client && p.client !== p.agency ? p.client : '';
    if (p.approval.q) li.title = '문항: ' + p.approval.q;
    const meta = element('p', [who, p.method, p.n ? p.n.toLocaleString('ko-KR') + '명' : '', p.moe ? '±' + p.moe + '%p' : ''].filter(Boolean).join(' · '), 'm-sub');
    const links2 = element('p', null, 'm-sub');
    links2.append(source('결과표', p.report?.url), ' · ', source('여심위', p.url));
    li.append(h, bar, nums, meta, links2);
    cards.append(li);
  }
  houseBars(byId('org-approval-house'), houseEffects(pos.grid), { caption: '최근 ' + weeks.length + '주 · 같은 주에 조사한 다른 기관 평균과의 차이(긍정 평가). 조사방법(ARS·전화면접)·질문 문구·가중 방식 차이가 함께 담깁니다.' });
}

const PARTY_KEYS = [['더불어민주당', /민주/], ['국민의힘', /국민의힘|국힘/], ['조국혁신당', /조국/], ['개혁신당', /개혁/], ['진보당', /진보당/], ['무당층', /없음|무당/]];
function renderOrgParties(weekly) {
  const host = byId('org-party-chart');
  const rows = [];
  for (const wk of weekly?.weeks || []) {
    const idx = PARTY_KEYS.map(([, re]) => wk.parties.findIndex((p) => re.test(p)));
    for (const p of wk.polls || []) {
      if (!p.org) continue;
      const end = p.dates?.[1] || p.dates?.[0] || wk.period?.[1];
      const vals = Object.fromEntries(PARTY_KEYS.map(([k], j) => [k, idx[j] >= 0 ? p.values[idx[j]] : null]));
      rows.push({ org: p.org, week: weekKey(end), vals });
    }
  }
  if (!rows.length) { host.replaceChildren(element('p', '기관 정보가 붙은 주간 표가 아직 없습니다.', 'quiet')); return; }
  const allWeeks = rows.map((r) => r.week).filter(Boolean).sort();
  const lastWeek = allWeeks[allWeeks.length - 1];
  const weeks = weeksBack(spanWeeks(allWeeks[0], lastWeek, 52), lastWeek);
  const count = new Map();
  for (const r of rows) if (weeks.includes(r.week)) count.set(r.org, (count.get(r.org) || 0) + 1);
  const orgs = [...count.keys()].sort((a, b) => count.get(b) - count.get(a));
  const colorOf = (o) => ORG_COLORS[orgs.indexOf(o) % ORG_COLORS.length];
  const active = new Set(orgs.slice(0, 5));
  let party = '더불어민주당';
  const metricOf = (r) => (party === '격차' ? (r.vals['더불어민주당'] != null && r.vals['국민의힘'] != null ? r.vals['더불어민주당'] - r.vals['국민의힘'] : null) : r.vals[party]);
  const draw = () => {
    const g = weekGrid(rows.map((r) => ({ org: r.org, week: r.week, v: metricOf(r) })).filter((r) => r.v != null), weeks);
    const gap = party === '격차';
    const all = [...g.grid.values()].flat().filter((v) => v != null);
    const lo = gap ? Math.floor(Math.min(-10, ...all) / 10) * 10 : 0, hi = gap ? Math.ceil(Math.max(10, ...all) / 10) * 10 : Math.ceil(Math.max(50, ...all) / 10) * 10;
    const ticks = []; for (let t = lo + 10; t < hi; t += 10) ticks.push(t);
    lineChart(host, {
      labels: weeks.map((w) => yy(w)),
      series: [
        ...orgs.map((o) => ({ name: active.has(o) ? o : '', color: colorOf(o), values: g.grid.get(o), dim: !active.has(o), connect: true, valueLabels: 'none', dots: false })),
        { name: '종합', color: gap ? '#111827' : partyColor(party), values: g.agg, bold: true, connect: true, valueLabels: 'none', dots: false }
      ].sort((a, b) => (a.dim === b.dim ? 0 : a.dim ? -1 : 1)),
      min: lo, max: hi, ticks, label: '조사기관별 ' + (gap ? '민주당−국민의힘 격차' : party + ' 지지도') + ' 추이', height: 300
    });
    houseBars(byId('org-party-house'), houseEffects(g.grid), { caption: (gap ? '민주당−국민의힘 격차' : party + ' 지지도') + ' 기준 · 같은 주 다른 기관 평균과의 차이' });
  };
  const tabs = byId('org-party-metric');
  tabs.replaceChildren();
  for (const k of ['더불어민주당', '국민의힘', '격차', '조국혁신당', '개혁신당', '무당층']) {
    const b = element('button', k === '격차' ? '민주−국힘 격차' : k, 'chip');
    b.type = 'button';
    b.setAttribute('aria-pressed', String(party === k));
    b.addEventListener('click', () => { party = k; [...tabs.children].forEach((c) => c.setAttribute('aria-pressed', String(c === b))); draw(); });
    tabs.append(b);
  }
  orgChips(byId('org-party-legend'), orgs, active, colorOf, draw);
  byId('org-party-meta').textContent = orgs.length + '개 기관 · 주간 표 ' + rows.filter((r) => weeks.includes(r.week)).length + '건 · ' + ymd(weeks[0]) + ' 주부터 · 종합은 기관 동일 비중 3주 이동평균';
  draw();
}

function renderOrgCandidates(data) {
  const host = byId('org-cand');
  const polls = (data?.polls || []).filter((p) => p.candidates?.length && p.org && p.dates?.length)
    .sort((a, b) => String(a.dates[1] || a.dates[0]).localeCompare(String(b.dates[1] || b.dates[0])));
  if (!polls.length) { host.replaceChildren(element('p', '기관별 후보 적합도 결과를 아직 읽지 못했습니다.', 'quiet')); return; }
  const lastDay = polls[polls.length - 1].dates[1];
  const latest = new Map();
  for (const p of polls) if ((new Date(lastDay) - new Date(p.dates[1] || p.dates[0])) / DAY <= 60) latest.set(p.org, p);
  const cols = [...latest.values()].sort((a, b) => String(b.dates[1]).localeCompare(String(a.dates[1])));
  const names = new Map();
  for (const p of cols) for (const c of p.candidates) { if (!names.has(c.name)) names.set(c.name, []); names.get(c.name).push(c.v); }
  const rowsN = [...names].map(([name, vs]) => ({ name, avg: mean(vs), n: vs.length })).filter((r) => r.n >= Math.min(2, cols.length)).sort((a, b) => b.avg - a.avg).slice(0, 10);
  const max = Math.max(...cols.flatMap((p) => p.candidates.map((c) => c.v)), 1);
  const table = element('table', null, 'pol-table pol-matrix num');
  const thead = element('thead');
  const hr = element('tr');
  hr.append(element('th', '후보'), element('th', '평균'));
  for (const p of cols) { const th = element('th'); th.append(element('b', p.org), element('span', yy(p.dates[1]).slice(3), 'm-sub')); hr.append(th); }
  thead.append(hr);
  const tbody = element('tbody');
  for (const r of rowsN) {
    const tr = element('tr');
    const th = element('th'); th.append(personLink(r.name, 'nm')); tr.append(th);
    tr.append(element('td', pct(r.avg), 'avg'));
    for (const p of cols) {
      const c = p.candidates.find((x) => x.name === r.name);
      const td = element('td', c ? pct(c.v) : '—', c ? 'heat' : 'none');
      if (c) td.style.setProperty('--a', String(0.08 + (c.v / max) * 0.62));
      const rank = c ? p.candidates.indexOf(c) : -1;
      if (rank === 0) td.classList.add('top');
      tr.append(td);
    }
    tbody.append(tr);
  }
  const tf = element('tr', null, 'src');
  tf.append(element('th', '원문'), element('td', ''));
  for (const p of cols) { const td = element('td'); td.append(source('결과표', p.report?.url)); tf.append(td); }
  tbody.append(tf);
  table.append(thead, tbody);
  const wrap = element('div', null, 'pol-table-wrap');
  wrap.append(table);
  host.replaceChildren(wrap);
  byId('org-cand-meta').textContent = '최근 60일 안의 기관별 최신 조사 ' + cols.length + '건 · 후보 구성과 질문(적합도·선호도·지지도)이 기관마다 달라 칸끼리 바로 비교하기보다 순위와 흐름을 보세요 · 굵은 칸은 그 조사 1위';
}

/* ── 3. candidates ─────────────────────────────────────── */
const OTHER = /그\s*외|없음|모름|기타/;
function renderCandidates(series) {
  const rounds = (series?.rounds || []).filter((r) => r.candidates);
  const top = byId('cand-top');
  if (!rounds.length) { top.replaceChildren(element('li', '아직 읽어 온 후보 적합도 결과가 없습니다.', 'quiet')); return; }
  const last = rounds[rounds.length - 1], prev = rounds[rounds.length - 2];
  const tab = last.candidates, total = tab.rows[0].values;
  const prevMap = new Map();
  if (prev) prev.candidates.columns.forEach((c, i) => prevMap.set(c, prev.candidates.rows[0].values[i]));
  byId('cand-meta').textContent = [series.name, last.round, ymd(last.dates?.[0]) + '~' + md(last.dates?.[1]), (last.n || 0).toLocaleString('ko-KR') + '명', '증감은 직전 조사' + (prev ? '(' + prev.round + ')' : '') + ' 대비'].join(' · ');
  const people = tab.columns.map((c, i) => ({ name: c, v: total[i], d: prevMap.has(c) && total[i] != null ? total[i] - prevMap.get(c) : null })).filter((p) => !OTHER.test(p.name) && p.v != null).sort((a, b) => b.v - a.v);
  const byName = new Map(members.map((m) => [m.name, m]));
  top.replaceChildren();
  people.forEach((p, i) => {
    const li = element('li', null, i < 5 ? 'big' : 'small');
    const m = byName.get(p.name);
    li.append(avatar(p.name, memberPhoto(m), 'avatar pol-av'));
    const t = element('div', null, 'c-t');
    t.append(personLink(p.name, 'nm'));
    if (m) t.append(element('span', m.party + ' · ' + (m.district || ''), 'c-sub'));
    li.append(t, element('b', pct(p.v) + '%', 'num c-v'));
    if (p.d != null) li.append(element('span', '직전 대비 ' + signed(p.d), 'num c-d ' + (p.d > 0 ? 'up' : p.d < 0 ? 'down' : '')));
    top.append(li);
  });
  const rest = tab.columns.map((c, i) => [c, total[i]]).filter(([c]) => OTHER.test(c));
  if (rest.length) top.append(element('li', rest.map(([c, v]) => c + ' ' + pct(v) + '%').join(' · '), 'pol-meta rest'));
  const foot = element('li', null, 'pol-meta rest');
  foot.append(source('결과분석 원문(PDF)', last.report?.url), ' · ', source('여심위 등록 정보', last.url));
  top.append(foot);

  const host = byId('cand-segments');
  host.replaceChildren();
  const groups = [['국민의힘', '국민의힘 지지층'], ['더불어민주당', '더불어민주당 지지층'], ['중도', '중도층'], ['무당층(없음+모름)', '무당층']];
  const palette = ['#1d4ed8', '#d6334a', '#0b8bd0', '#f08c00', '#3c8d5a', '#7c3aed', '#c2185b', '#0e7490', '#a16207'];
  const colorOf = new Map(people.map((p, i) => [p.name, palette[i % palette.length]]));
  for (const [label, title] of groups) {
    const row = tab.rows.find((r) => r.label === label);
    if (!row) continue;
    const items = tab.columns.map((c, i) => ({ name: c, v: row.values[i] })).filter((x) => x.v != null);
    const named = items.filter((x) => !OTHER.test(x.name)).sort((a, b) => b.v - a.v);
    const shown = named.slice(0, 5);
    const etc = items.reduce((t, x) => t + x.v, 0) - shown.reduce((t, x) => t + x.v, 0);
    const card = element('div', null, 'pol-sb');
    const h = element('p', null, 'pol-sb-h');
    h.append(element('b', title), element('span', '가중 ' + (row.wn ?? row.n) + '명', 'num'));
    const bar = element('div', null, 'pol-sb-bar');
    for (const x of shown) { const s = element('i'); s.style.width = x.v + '%'; s.style.background = colorOf.get(x.name) || '#8b93a3'; s.title = x.name + ' ' + pct(x.v) + '%'; bar.append(s); }
    const e = element('i', null, 'etc'); e.style.width = Math.max(0, etc) + '%'; e.title = '그 외·없음·모름 ' + pct(etc) + '%'; bar.append(e);
    const ul = element('ul', null, 'pol-sb-list');
    for (const x of shown) { const li = element('li'); const d = element('i'); d.style.background = colorOf.get(x.name) || '#8b93a3'; li.append(d, personLink(x.name), element('b', pct(x.v) + '%', 'num')); ul.append(li); }
    const li = element('li', null, 'etc'); li.append(element('i'), element('span', '그 외·없음·모름'), element('b', pct(etc) + '%', 'num')); ul.append(li);
    card.append(h, bar, ul);
    host.append(card);
  }
}

/* ── 4. parties ────────────────────────────────────────── */
function renderParties(data) {
  const weeks = (data?.weeks || []).filter((w) => w.polls?.length).slice().sort((a, b) => (a.period?.[1] || a.posted).localeCompare(b.period?.[1] || b.posted));
  if (!weeks.length) { byId('party-chart').replaceChildren(element('p', '주간 정당 지지도 자료가 아직 없습니다.', 'quiet')); return; }
  const recent = weeks.slice(-52);
  const avg = (w, party) => {
    const i = w.parties.indexOf(party);
    if (i < 0) return null;
    const v = w.polls.map((p) => p.values[i]).filter((x) => x != null);
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
  };
  const latest = recent[recent.length - 1];
  const main = ['더불어민주당', '국민의힘', '조국혁신당', '개혁신당', '진보당', '없음'].filter((p) => latest.parties.includes(p));
  lineChart(byId('party-chart'), {
    labels: recent.map((w) => yy(w.period?.[1] || w.posted)),
    series: main.map((p) => ({ name: p === '없음' ? '무당층' : p, color: partyColor(p), values: recent.map((w) => avg(w, p)), bold: p === '더불어민주당' || p === '국민의힘', dash: p === '없음', dots: false })),
    max: 60, ticks: [10, 20, 30, 40, 50], label: '주간 정당 지지도(등록 조사 단순평균)', height: 280
  });
  byId('party-meta').textContent = '여심위 주간 \'선거여론조사결과 주요 데이터\' · 그 주에 등록된 전국 조사의 단순평균(조사방법·표본이 서로 다름) · ' + recent.length + '주 · 최근 ' + latest.title;
  byId('party-legend').replaceChildren();
  const t = byId('party-table');
  const head = '<caption>' + esc(latest.title) + (latest.period?.length ? ' · 등록기간 ' + esc(ymd(latest.period[0])) + '~' + esc(md(latest.period[1])) : '') + '</caption><thead><tr><th>조사기관 · 의뢰자</th><th>조사일 · 방법</th><th>표본</th><th>응답률</th><th>오차</th>' +
    latest.parties.map((p) => '<th><i style="background:' + partyColor(p) + '"></i>' + esc(p.replace('더불어민주당', '민주당').replace('모름/무응답', '모름')) + '</th>').join('') + '</tr></thead>';
  const rows = latest.polls.map((p) => {
    const who = p.agency ? esc(p.agency) + '<small>' + esc(p.client || '') + '</small>' : esc(p.raw);
    const max = Math.max(...p.values.filter((v) => v != null));
    return '<tr><td>' + (p.url ? '<a href="' + esc(p.url) + '" target="_blank" rel="noopener">' + who + '</a>' : who) + '</td><td>' + esc((p.dates?.length ? md(p.dates[0]) + '~' + md(p.dates[1]) : '') + ' ' + (p.raw.match(/[무유선]+[^ ]*\(\d+\)|전화면접[^ ]*|ARS[^ ]*/g) || []).join(' ')) + '</td><td>' + p.n.toLocaleString('ko-KR') + '</td><td>' + pct(p.response) + '%</td><td>±' + pct(p.moe) + '</td>' +
      p.values.map((v) => '<td' + (v === max ? ' class="hi"' : '') + '>' + pct(v) + '</td>').join('') + '</tr>';
  }).join('');
  const means = '<tr class="avg"><td colspan="5">단순평균 (' + latest.polls.length + '건)</td>' + latest.parties.map((p) => '<td>' + pct(avg(latest, p)) + '</td>').join('') + '</tr>';
  t.innerHTML = head + '<tbody>' + rows + means + '</tbody>';
  const src = element('p', null, 'pol-meta');
  src.append('원문: ', source(latest.title, latest.url), ' · ', source('PDF', latest.file));
  t.parentElement.after(src);
}

/* ── 5. assembly ───────────────────────────────────────── */
const PAGE = 24;
let asmShown = PAGE;
function memberStats(m) {
  const v = m.votes?.['22'] || {};
  const total = (v['찬성'] || 0) + (v['반대'] || 0) + (v['기권'] || 0) + (v['불참'] || 0);
  const a = m.assets || [];
  const last = a[a.length - 1], prev = a[a.length - 2];
  return { v, total, absent: total ? (v['불참'] || 0) / total : 0, dissent: (v['반대'] || 0) + (v['기권'] || 0), last, change: last && prev ? last.total - prev.total : null };
}
function voteBar(v, total) {
  const bar = element('span', null, 'pol-vote');
  for (const [k, cls] of [['찬성', 'y'], ['반대', 'n'], ['기권', 'a'], ['불참', 'x']]) {
    const i = element('i', null, cls);
    i.style.width = total ? ((v[k] || 0) / total) * 100 + '%' : '0';
    i.title = k + ' ' + (v[k] || 0).toLocaleString('ko-KR') + '회';
    bar.append(i);
  }
  return bar;
}
function spark(values) {
  const s = svg(120, 32, 'pol-spark');
  const vs = values.filter((v) => v != null);
  if (vs.length < 2) return s;
  const mn = Math.min(...vs), mx = Math.max(...vs), span = mx - mn || 1;
  const pts = values.map((v, i) => (4 + (i * 112) / (values.length - 1)).toFixed(1) + ',' + (28 - ((v - mn) / span) * 24).toFixed(1));
  s.innerHTML = '<polyline points="' + pts.join(' ') + '"/>';
  s.setAttribute('aria-label', '신고 재산 추이');
  return s;
}
function renderAssembly(data, candidates) {
  members = data?.members || [];
  const list = byId('asm-list');
  if (!members.length) { list.replaceChildren(element('li', '국회의원 자료가 아직 없습니다.', 'quiet')); return; }
  const parties = [...new Set(members.map((m) => m.party))].sort((a, b) => members.filter((m) => m.party === b).length - members.filter((m) => m.party === a).length);
  const sel = byId('asm-party');
  for (const p of parties) sel.append(new Option(p + ' (' + members.filter((m) => m.party === p).length + ')', p));
  byId('asm-meta').textContent = '현직 ' + members.length + '명 · 열린국회정보 의원·의안·본회의 표결, 국회공보 재산공개 · 갱신 ' + ymd(data.updated);
  const pol = byId('asm-policy');
  pol.replaceChildren(document.createTextNode('재산은 국회공보에 실린 본인 신고 총액과 연도만 싣습니다(렛츠피플 공개 등급). 가족별 내역과 범죄·전과 기록은 비공개 등급이라 공개 배포에 넣지 않습니다. 로그인하면 의원을 펼쳤을 때 비공개 원장에서 바로 보입니다. 출처: '),
    source('열린국회정보', data.source?.url), ' · ', source('정리 원장(뉴스보드)', data.source?.mirror));
  const candMap = new Map();
  if (candidates) candidates.columns.forEach((c, i) => candMap.set(c, candidates.rows[0].values[i]));
  const draw = () => {
    const q = byId('asm-query').value.trim().toLowerCase();
    const party = sel.value, sort = byId('asm-sort').value;
    const rows = members.filter((m) => (!party || m.party === party) && (!q || [m.name, m.district, m.committees, m.party].join(' ').toLowerCase().includes(q)))
      .map((m) => ({ m, s: memberStats(m) }));
    const key = { lead: (r) => r.m.bills?.lead || 0, passed: (r) => r.m.bills?.passed || 0, dissent: (r) => r.s.dissent, absent: (r) => r.s.absent,
      assets: (r) => r.s.last?.total ?? -Infinity, change: (r) => r.s.change ?? -Infinity }[sort];
    rows.sort(sort === 'name' ? (a, b) => a.m.name.localeCompare(b.m.name, 'ko') : (a, b) => key(b) - key(a) || a.m.name.localeCompare(b.m.name, 'ko'));
    byId('asm-count').textContent = rows.length + '명';
    rollTo(byId('asm-count'), rows.length + '명');
    list.replaceChildren();
    for (const { m, s } of rows.slice(0, asmShown)) list.append(memberItem(m, s, candMap));
    byId('asm-more').hidden = rows.length <= asmShown;
  };
  for (const id of ['asm-query', 'asm-party', 'asm-sort']) byId(id).addEventListener(id === 'asm-query' ? 'input' : 'change', () => { asmShown = PAGE; draw(); });
  byId('asm-more').addEventListener('click', () => { asmShown += PAGE; draw(); });
  draw();
}
function memberItem(m, s, candMap) {
  const li = element('li', null, 'pol-member');
  const det = element('details');
  const sum = element('summary');
  sum.append(avatar(m.name, memberPhoto(m), 'avatar pol-av'));
  const who = element('div', null, 'm-who');
  const pid = links.members[m.id];
  const nm = pid ? link(m.name, profileURL(pid), 'nm') : element('span', m.name, 'nm');
  const chip = element('span', m.party, 'pchip');
  chip.style.setProperty('--c', partyColor(m.party));
  who.append(nm, chip, element('span', [m.district, m.reelect].filter(Boolean).join(' · '), 'm-sub'));
  if (candMap.has(m.name)) who.append(element('span', '대선 적합도 ' + pct(candMap.get(m.name)) + '%', 'm-badge'));
  const bills = element('div', null, 'm-col');
  bills.append(element('span', '대표발의', 'k-l'), element('b', (m.bills?.lead ?? 0).toLocaleString('ko-KR') + '건', 'num'), element('span', '가결 ' + (m.bills?.passed ?? 0) + ' · 공동 ' + (m.bills?.co ?? 0).toLocaleString('ko-KR'), 'm-sub num'));
  const votes = element('div', null, 'm-col m-votes');
  votes.append(element('span', '22대 본회의 표결', 'k-l'), voteBar(s.v, s.total),
    element('span', s.total ? '찬 ' + (s.v['찬성'] || 0) + ' · 반 ' + (s.v['반대'] || 0) + ' · 기권 ' + (s.v['기권'] || 0) + ' · 불참 ' + Math.round(s.absent * 100) + '%' : '표결 기록 없음', 'm-sub num'));
  const assets = element('div', null, 'm-col');
  assets.append(element('span', '신고 재산' + (s.last ? ' (' + s.last.year + ')' : ''), 'k-l'), element('b', s.last ? eok(s.last.total) : '—', 'num'),
    element('span', s.change != null ? '전년 대비 ' + (s.change >= 0 ? '+' : '−') + eok(Math.abs(s.change)) : '', 'm-sub num ' + (s.change > 0 ? 'up' : s.change < 0 ? 'down' : '')));
  sum.append(who, bills, votes, assets, icon('chevron', 16));
  det.append(sum);
  det.addEventListener('toggle', () => { if (det.open && det.children.length === 1) det.append(memberDetail(m, s)); });
  li.append(det);
  return li;
}

/* 비공개 등급(로그인 전용): 범죄·전과, 가족별 재산. 공개 배포에는 없고, 로그인한 허용 계정만
   렛츠피플 비공개 API(/private/person, 인물 상세와 같은 경로)에서 받아 그린다. */
let account = null; // null: 아직 모름, '': 로그인 안 함/허용 안 됨, 'email': 로그인
function privateColumn(m, pid) {
  const c = element('div', null, 'm-dcol m-private');
  const h = element('h4');
  h.append(icon('lock', 13), ' 범죄·전과 · 가족 재산');
  c.append(h);
  if (!account) {
    c.append(element('p', '비공개 등급 정보입니다. 렛츠피플에 로그인하면 선관위 후보자 전과 기록과 가족별 재산 신고 내역을 볼 수 있습니다.', 'quiet'));
    if (window.LetsAuth?.login) {
      const b = element('button', '로그인하고 보기', 'chip');
      b.type = 'button';
      b.addEventListener('click', () => window.LetsAuth.login());
      c.append(b);
    }
    return c;
  }
  const body = element('div', '불러오는 중…', 'quiet');
  c.append(body);
  privateFetch('/private/person?' + new URLSearchParams({ id: pid || m.id, name: m.name })).then((res) => {
    const facts = res?.facts || {};
    const pick = (rows) => (rows || []).filter((r) => r.match === 'id' || !r.birth || !m.birth || String(r.birth).slice(0, 4) === String(m.birth).slice(0, 4));
    const crime = pick(facts.crime), asset = facts.asset || [];
    body.className = '';
    body.replaceChildren();
    if (crime.length) {
      const ul = element('ul');
      for (const r of crime) {
        const li = element('li');
        const text = [r.crime || r.category, r.sentence || r.role, r.date].filter(Boolean).join(' · ') || r.summary || '';
        li.append(element('span', text), r.url ? source(r.src || '출처', r.url) : element('span', r.src || '', 'm-sub'));
        if (r.match === 'name') li.append(element('span', '이름 일치 · 동명이인 확인 필요', 'm-sub'));
        ul.append(li);
      }
      body.append(element('p', '전과·사건 ' + crime.length + '건', 'm-sub num'), ul);
    } else body.append(element('p', '비공개 원장에 이 의원의 전과·사건 기록이 없습니다. 선관위 전과 자료는 선거일 뒤 비공개라, 선거 기간에 옮겨 둔 원장만 보입니다.', 'quiet'));
    if (asset.length) {
      const fam = asset.flatMap((a) => (Array.isArray(a.items) ? a.items : [a]));
      body.append(element('p', '가족별 재산 신고 ' + asset.length + '건' + (asset[0]?.year ? ' · ' + asset[0].year + '년' : ''), 'm-sub num'));
      const ul = element('ul');
      for (const a of asset.slice(0, 6)) { const li = element('li'); li.append(element('b', a.rel || '본인'), element('span', (a.assets || []).slice(0, 3).join(' · ') || (a.refused ? '고지거부' : ''), 'm-sub')); ul.append(li); }
      body.append(ul);
      void fam;
    }
  }).catch(() => { body.className = 'quiet'; body.textContent = '비공개 기록을 불러오지 못했습니다.'; });
  return c;
}

function memberDetail(m, s) {
  const box = element('div', null, 'm-detail');
  const col = (title) => { const c = element('div', null, 'm-dcol'); c.append(element('h4', title)); box.append(c); return c; };
  const b = col('최근 대표발의');
  const recent = m.bills?.recent || [];
  if (recent.length) {
    const ul = element('ul');
    for (const x of recent) { const li = element('li'); li.append(element('time', ymd(x.date), 'num'), x.url ? source(x.name, x.url.replace(/^http:/, 'https:')) : element('span', x.name), element('span', x.result || '', 'm-sub')); ul.append(li); }
    b.append(ul);
  } else b.append(element('p', '최근 법안 목록은 의원 상세에서 확인할 수 있습니다.', 'quiet'));
  const br = Object.entries(m.bills?.by_result || {});
  if (br.length) b.append(element('p', br.map(([k, v]) => k + ' ' + v).join(' · '), 'm-sub num'));
  const d = col('반대·기권한 본회의 표결 · 22대');
  const dr = m.votes?.dissent_recent || [];
  if (dr.length) {
    const ul = element('ul');
    for (const x of dr) { const li = element('li'); li.append(element('time', ymd(x.date), 'num'), source(x.name, 'https://likms.assembly.go.kr/bill/billDetail.do?billId=' + encodeURIComponent(x.id)), element('span', x.vote, 'm-sub')); ul.append(li); }
    d.append(ul, element('p', '반대·기권 ' + (m.votes?.dissent ?? 0) + '건 가운데 최근 ' + dr.length + '건', 'm-sub'));
  } else d.append(element('p', '22대 본회의에서 반대·기권한 표결이 없습니다.', 'quiet'));
  const a = col('신고 재산 추이(본인 신고 총액)');
  const as = m.assets || [];
  if (as.length) {
    a.append(spark(as.map((x) => x.total)));
    const ul = element('ul');
    for (const x of as.slice(-4).reverse()) { const li = element('li'); li.append(element('time', String(x.year), 'num'), element('b', eok(x.total), 'num'), x.url ? source(x.kind || '국회공보', x.url) : element('span', x.kind || '')); ul.append(li); }
    a.append(ul);
  } else a.append(element('p', '국회공보에서 확인된 신고 기록이 없습니다.', 'quiet'));
  const o = m.official || {};
  if (o.election || o.concurrent || o.trips || o.committees) {
    const c = col('선거·겸직·국외활동');
    const ul = element('ul');
    if (o.election) {
      const li = element('li');
      const res = [o.election.kind, o.election.district, o.election.party].filter(Boolean).join(' · ');
      li.append(element('b', '22대 총선', 'num'),
        element('span', o.election.share != null ? '득표율 ' + o.election.share.toFixed(2) + '% · ' + (o.election.votes || 0).toLocaleString('ko-KR') + '표' : '비례대표 당선'),
        element('span', res, 'm-sub'));
      ul.append(li);
    }
    for (const x of o.committees || []) { const li = element('li'); li.append(element('time', x.start.slice(0, 7), 'num'), element('span', x.title), element('span', x.end ? '~' + x.end.slice(0, 7) : '현재', 'm-sub')); ul.append(li); }
    for (const x of o.concurrent?.recent || []) { const li = element('li'); li.append(element('time', ymd(x.date), 'num'), element('span', x.org + (x.position ? ' · ' + x.position : '')), element('span', '겸직', 'm-sub')); ul.append(li); }
    for (const x of o.trips?.recent || []) { const li = element('li'); li.append(element('time', x.period, 'num'), element('span', x.destination + ' · ' + x.purpose), element('span', '국외활동 · ' + x.funded_by, 'm-sub')); ul.append(li); }
    c.append(ul);
    const counts = [o.concurrent && '겸직 ' + o.concurrent.count + '건', o.trips && '직무상 국외활동 ' + o.trips.count + '건'].filter(Boolean);
    if (counts.length) c.append(element('p', counts.join(' · '), 'm-sub num'));
    c.append(source('열린국회정보 · 선관위', 'https://open.assembly.go.kr/portal/openapi/openApiNaListPage.do'));
  }
  const pid = links.members[m.id];
  box.append(privateColumn(m, pid));
  const foot = element('p', null, 'm-links');
  if (pid) foot.append(link('인물 상세 · 경력 · 관계 보기', profileURL(pid)), ' · ');
  if (m.committees) foot.append(element('span', m.committees, 'm-sub'));
  const sns = o.sns || {};
  for (const [k, label] of [['youtube', '유튜브'], ['blog', '블로그'], ['facebook', '페이스북'], ['x', 'X']]) {
    if (sns[k]) foot.append(' · ', source(label, sns[k]));
  }
  box.append(foot);
  return box;
}

/* ── 6. registry ───────────────────────────────────────── */
let regShown = 20;
function renderRegistry(data) {
  const polls = data?.polls || [];
  byId('reg-meta').textContent = '중앙선거여론조사심의위원회 \'여론조사결과 등록현황\' 최근 ' + polls.length + '건 · 갱신 ' + ymd(data?.updated);
  const list = byId('reg-list');
  const draw = () => {
    const q = byId('reg-query').value.trim().toLowerCase();
    const rows = polls.filter((p) => !q || [p.agency, p.client, p.title, p.region, p.area, p.election].join(' ').toLowerCase().includes(q));
    byId('reg-count').textContent = rows.length + '건';
    rollTo(byId('reg-count'), rows.length + '건');
    list.replaceChildren();
    for (const p of rows.slice(0, regShown)) {
      const li = element('li', null, 'pol-reg');
      const top = element('p', null, 'r-top');
      top.append(element('span', '#' + p.reg, 'num r-no'), element('b', p.agency || ''), element('span', p.client ? '의뢰 ' + p.client : '', 'm-sub'), element('span', p.region || p.area || '', 'r-area'));
      const title = element('p', (p.title || p.list_title || '').replace(/\s*\(.*\)\s*$/, ''), 'r-title');
      const meta = element('p', [p.dates?.length ? ymd(p.dates[0]) + '~' + md(p.dates[1]) : '', p.n ? p.n.toLocaleString('ko-KR') + '명' : '',
        (p.methods || []).map((m) => m.method + ' ' + m.share + '%').join(' + '), p.response != null ? '응답률 ' + p.response + '%' : '', p.moe ? '±' + p.moe + '%p' : '',
        p.published ? '공표 ' + ymd(p.published) : ''].filter(Boolean).join(' · '), 'm-sub num');
      const links_ = element('p', null, 'r-links');
      links_.append(source('여심위 원문', p.url));
      for (const f of p.files || []) links_.append(' · ', source(f.kind === 'result' ? '결과분석' : '설문지', f.url));
      if (!(p.files || []).some((f) => f.kind === 'result')) links_.append(element('span', ' · 결과분석은 공표 24~48시간 뒤 공개', 'm-sub'));
      li.append(top, title, meta, links_);
      list.append(li);
    }
    byId('reg-more').hidden = rows.length <= regShown;
  };
  byId('reg-query').addEventListener('input', () => { regShown = 20; draw(); });
  byId('reg-more').addEventListener('click', () => { regShown += 20; draw(); });
  draw();
}

async function start() {
  consumeLoginFragment();
  /* §32-6 뼈대 먼저 보이기 — 자료를 기다리는 자리에 뼈대를 먼저 채운다 */
  ['approval-body', 'pres-body', 'cand-top', 'org-approval-cards', 'org-cand', 'party-chart', 'asm-list', 'reg-list', 'pres-chart'].forEach((id) => {
    const el = byId(id);
    if (el) el.innerHTML = id.endsWith('list') || id.endsWith('-top') ? '<li class="lds-skel-li" aria-hidden="true">' + skel(2, { title: false }) + '</li>' : skel(3, { title: false });
  });
  /* §32-7 당기면 늘어나기 */
  bindPullDoc(() => location.reload());
  const opt = (path) => getJSON(path).catch(() => null);
  links = (await opt('data/politics/links.json')) || links;
  const seriesFile = links.series?.[0]?.file;
  const [series, presidents, weekly, assembly, registry, orgpolls] = await Promise.all([
    seriesFile ? opt(seriesFile) : null, opt('data/politics/presidents.json'), opt('data/politics/weekly.json'),
    opt('data/politics/assembly.json'), opt('data/politics/registry.json'), opt('data/politics/orgpolls.json')]);
  try { account = (await renderAccount(null, (next) => { account = next; })) || ''; } catch { account = ''; }
  const lastCand = (series?.rounds || []).filter((r) => r.candidates).slice(-1)[0]?.candidates;
  const run = (fn, ...args) => { try { fn(...args); } catch (error) { console.error(error); window.__errors?.push(String(error)); } };
  run(renderAssembly, assembly, lastCand);
  run(renderApproval, series);
  run(renderPresidents, presidents);
  run(renderCandidates, series);
  run(renderParties, weekly);
  run(renderOrgApproval, orgpolls);
  run(renderOrgParties, weekly);
  run(renderOrgCandidates, orgpolls);
  run(renderRegistry, registry);
  const upd = [series?.updated, weekly?.updated, presidents?.updated].filter(Boolean).sort().pop();
  if (upd) byId('pol-note').textContent = '중앙선거여론조사심의위원회에 등록된 여론조사와 국회 공개 자료를 같은 인물 ID로 잇습니다. 매일 자동 수집 · 마지막 갱신 ' + ymd(upd) + '.';
  refreshBlur(document.getElementById('main'));
}
start();
