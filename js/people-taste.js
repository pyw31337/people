// 렛츠피플 — 내 취향 (people-taste.js)
// 추천해요와 별로예요로 표시한 인물을 직군·국가·시대·소속·학력·역할로 겹쳐 보고,
// 왜 추천하는지 이유를 붙여 인물을 골라 준다. ♥ 좋아요는 마이페이지에 모으는 목록으로 따로 둔다.
// 계산은 브라우저에서 한다.
import { bindPullDoc, infoTip, readWatch, refreshBlur, rollNumbers, skel, toggleWatch, mergeAccountWatch, profileURL, monogram, validId } from './people-common.js';
import { UNKNOWN_NAME, birthYear, displayName, formatList, hasHangul, personRole, splitList } from './people-format.js';

const KIND_W = { 직군: 1.0, 소속: 0.6, 역할: 0.55, 시대: 0.5, 학력: 0.45, 국가: 0.4 };
const DOWN_W = 1.5;   // 별로예요는 같은 축에서 1.5배로 덜어낸다
const HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.2s-7.4-4.6-9.2-9.1C1.2 7.6 3.4 4.6 6.6 4.6c2 0 3.6 1.1 4.4 2.7.8-1.6 2.4-2.7 4.4-2.7 3.2 0 5.4 3 4.8 6.5-1.8 4.5-9.2 9.1-9.2 9.1z"/></svg>';
const TUP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 21V9l4.2-6 1.3 1a3 3 0 0 1 1 2.3V9h4.2a2 2 0 0 1 2 2.4l-1.2 7A2.2 2.2 0 0 1 16.3 20H7Z"/><path d="M3 9h4v12H3z"/></svg>';
const TDN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 3v12l-4.2 6-1.3-1a3 3 0 0 1-1-2.3V15H6.3a2 2 0 0 1-2-2.4l1.2-7A2.2 2.2 0 0 1 7.7 4H17Z"/><path d="M21 15h-4V3h4z"/></svg>';

// 데일리 로테이션 — 한국 시간 날짜 시드. 같은 날은 같고, 자정이 지나면 새 추천 묶음.
function dayKey() { return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10); }
function hash32(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
function dailyNoise(id) { return (hash32(dayKey() + '|people|' + id) % 1000) / 1000; }

const root = document.getElementById('taste-root');
const summary = document.getElementById('taste-summary');
let pool = null;

function esc(v) {
  return String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function decade(year) {
  const y = Number(year);
  if (!y) return '연대 미상';
  if (y < 1950) return '1950년대 이전';
  return Math.floor(y / 10) * 10 + '년대';
}
function roleWords(role) {
  /* 영문 위키 설명은 한국어 역할 축에 넣지 않는다(한국어 낱말만). */
  return String(role || '').split(/[,，·/|·\s]+/).map((x) => x.trim()).filter((x) => x.length >= 2 && x.length <= 12 && hasHangul(x)).slice(0, 4);
}
function facetsOf(p) {
  const f = [];
  if (p.catKr) f.push('직군:' + p.catKr);
  if (p.country) f.push('국가:' + p.country);
  if (p.year) f.push('시대:' + decade(p.year));
  if (p.org) f.push('소속:' + formatList(p.org));
  (p.edu || []).forEach((x) => { if (x) f.push('학력:' + x); });
  splitList(p.occ, { koreanOnly: true }).forEach((x) => f.push('역할:' + x));
  roleWords(p.role).forEach((x) => f.push('역할:' + x));
  return [...new Set(f)];
}
function labelOf(f) {
  const i = f.indexOf(':');
  return { kind: f.slice(0, i), label: f.slice(i + 1) };
}

function compute(rows) {
  const counts = new Map();
  let up = 0, down = 0;
  rows.forEach((row) => {
    const sign = row.value === -1 ? -1 : 1;
    if (sign === -1) down++; else up++;
    row.facets.forEach((f) => {
      const c = counts.get(f) || { n: 0, up: 0, down: 0 };
      c.n += 1;
      if (sign === 1) c.up += 1; else c.down += 1;
      counts.set(f, c);
    });
  });
  const total = rows.length;
  const weights = [];
  counts.forEach((c, f) => {
    const kind = f.split(':')[0];
    const base = KIND_W[kind] || 0.3;
    const w = c.up * base - c.down * base * DOWN_W;
    if (Math.abs(w) > 0.05) weights.push({ f, w, n: c.n, up: c.up, down: c.down, kind });
  });
  weights.sort((a, b) => b.w - a.w);
  const posSum = weights.reduce((m, x) => (x.w > 0 ? m + x.w : m), 0) || 1;
  weights.forEach((x) => { x.share = x.w > 0 ? x.w / posSum : 0; });
  const wmap = {};
  weights.forEach((x) => { wmap[x.f] = x.w; });
  return { weights, pos: weights.filter((x) => x.w > 0), neg: weights.filter((x) => x.w < 0), wmap, total, up, down };
}

function score(facets, wmap) {
  let s = 0;
  const reasons = [];
  facets.forEach((f) => {
    const w = wmap[f];
    if (!w) return;
    s += w;
    reasons.push({ f, w });
  });
  reasons.sort((a, b) => b.w - a.w);
  return { s, reasons };
}

function diversify(list, keyOf, cap, limit) {
  const out = [];
  const by = {};
  for (const x of list) {
    if (out.length >= limit) break;
    const k = keyOf(x);
    if ((by[k] || 0) >= cap) continue;
    by[k] = (by[k] || 0) + 1;
    out.push(x);
  }
  return out;
}

function sentence(t) {
  const top = (kind, k) => t.pos.filter((x) => x.kind === kind).slice(0, k).map((x) => labelOf(x.f).label);
  const parts = [];
  const cats = top('직군', 2);
  if (cats.length) parts.push(cats.join(' · ') + ' 쪽 인물을 봅니다');
  const era = top('시대', 1);
  if (era.length) parts.push(era[0] + ' 인물에 끌립니다');
  const org = top('소속', 1);
  if (org.length) parts.push(org[0] + ' 소속을 따라갑니다');
  const role = top('역할', 1);
  if (role.length) parts.push(role[0] + ' 역할을 자주 봅니다');
  return parts.length ? parts.join(', ') + '.' : '추천해요나 별로예요를 조금 더 누르면 취향이 또렷해집니다.';
}

function photoHTML(p) {
  if (p.photo) return `<img src="${esc(p.photo)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-lds-blur onerror="this.remove()">`;
  return `<span class="mono">${esc(monogram(displayName(p.name) || '?'))}</span>`;
}

function reasonsHTML(rs) {
  if (!rs || !rs.length) return '';
  return `<div class="t-reasons">${rs.slice(0, 3).map((r, i) => {
    const l = labelOf(r.f);
    return `<span class="t-reason${i === 0 ? ' on' : ''}">${esc(l.kind)} · ${esc(l.label)}</span>`;
  }).join('')}</div>`;
}

/* 취향 표시(추천해요·별로예요) — 좋아요(♥)와 다른 버튼. 누른 기록만 추천을 배운다. */
function prefBar(p) {
  const tags = facetsOf(p);
  return `<span class="t-pref" data-re="p:${esc(p.id)}" data-lets-title="${esc(displayName(p.name) || UNKNOWN_NAME)}" data-lets-tags="${esc(tags.join(','))}" data-lets-url="${esc('https://pyw31337.github.io' + profileURL(p.id))}" role="group" aria-label="취향 표시 — 추천해요·별로예요">`
    + `<button type="button" class="t-pref-b up" data-re-val="1" aria-pressed="false" aria-label="추천해요" title="추천해요 — 내 취향으로 배워 맞춤 추천에 씁니다">${TUP}</button>`
    + `<button type="button" class="t-pref-b down" data-re-val="-1" aria-pressed="false" aria-label="별로예요" title="별로예요 — 맞춤 추천에서 줄입니다">${TDN}</button></span>`;
}

function cardHTML(p, x) {
  const fav = readWatch().some((row) => row.id === p.id);
  const name = displayName(p.name, p.aliases) || UNKNOWN_NAME;
  const role = personRole(p.role, p.primary_role, p.occ);
  const org = formatList(p.org);
  const born = birthYear(p.year);
  return `<article class="t-person">
    <a class="t-photo" href="${esc(profileURL(p.id))}" aria-hidden="true" tabindex="-1">${photoHTML(p)}</a>
    <div class="t-body">
      <a class="t-name" href="${esc(profileURL(p.id))}">${esc(name)}</a>
      <p class="t-role">${esc([role, org].filter(Boolean).join(' · '))}</p>
      <p class="t-meta">${esc([p.catKr, born ? born + '년생' : '', p.country].filter(Boolean).join(' · '))}</p>
      ${x ? reasonsHTML(x.reasons) : ''}
    </div>
    <div class="t-acts">
      <button type="button" class="t-like${fav ? ' on' : ''}" data-lets-like="p:${esc(p.id)}" data-lds-heart="true" data-lets-title="${esc(name)}" data-lets-url="${esc('https://pyw31337.github.io' + profileURL(p.id))}" data-lets-image="${esc(p.photo || '')}" aria-pressed="${fav}" aria-label="${esc(name)} 좋아요" title="좋아요 — 마이페이지에 모읍니다">${HEART}</button>
      ${prefBar(p)}
    </div>
  </article>`;
}

function negHTML(t) {
  if (!t.neg.length) return '';
  return `<div class="t-neg"><span class="k">덜 보여 줄 결</span>${t.neg.slice(0, 8).map((x) => `<span class="chip">${esc(labelOf(x.f).label)}</span>`).join('')}</div>`;
}

function barsHTML(t) {
  const top = t.pos.slice(0, 12);
  const max = top.length ? top[0].w : 1;
  return `<div class="t-bars">${top.map((x, i) => {
    const l = labelOf(x.f);
    return `<div class="t-bar"><span class="k" title="${esc(l.kind)}">${esc(l.kind)} · ${esc(l.label)}</span><span class="track"><i class="${i < 3 ? 'on' : ''}" style="width:${Math.max(7, Math.round(x.w / max * 100))}%"></i></span><span class="pc">${Math.round(x.share * 100)}%</span></div>`;
  }).join('')}</div>`;
}

function render() {
  if (!pool) return;
  const rows0 = readWatch();
  const watched = rows0.map((row) => {
    const full = pool.find((p) => p.id === row.id);
    if (full) return full;
    return { id: row.id, name: row.name, role: row.note || '', catKr: '', country: '', year: '', org: '', edu: [], occ: [], photo: row.photo || '' };
  }).filter((p) => validId(p.id));
  /* 취향 표시(추천해요·별로예요)만 취향 계산에 넣는다. 좋아요(♥)는 모은 목록으로 따로 보여 준다. */
  const A = window.LetsAuth;
  const prefs = [];
  if (A && A.prefs) {
    Object.keys(A.prefs).forEach((key) => {
      if (key.indexOf('people:p:') !== 0) return;
      const r = A.prefs[key];
      if (!r || (r.value !== 1 && r.value !== -1)) return;
      const id = key.slice(9);
      if (!validId(id)) return;
      const full = pool.find((p) => p.id === id);
      const facets = full ? facetsOf(full) : (r.tags || []);
      if (!facets.length) return;
      prefs.push({ id, value: r.value, facets });
    });
  }
  const liked = new Set(prefs.map((r) => r.id).concat(watched.map((p) => p.id)));
  if (summary) {
    const up = prefs.filter((r) => r.value === 1).length;
    const down = prefs.filter((r) => r.value === -1).length;
    summary.innerHTML = `좋아요 <b><span data-roll="${watched.length}">0</span></b> 추천해요 <b><span data-roll="${up}">0</span></b> 별로예요 <b><span data-roll="${down}">0</span></b>`;
    rollNumbers(summary);
  }

  if (!prefs.length) {
    const popular = pool.slice().sort((a, b) => (Math.log10((b.rank || 0) + 10) + dailyNoise(b.id) * 1.6) - (Math.log10((a.rank || 0) + 10) + dailyNoise(a.id) * 1.6)).slice(0, 8);
    root.innerHTML = `<div class="t-empty"><h2>인물을 골라 주시면 취향이 시작됩니다</h2>
      <p>인물 카드의 <b>추천해요</b>나 <b>별로예요</b>를 누르면 직군·국가·시대·소속·학력·역할이 겹쳐지고, 그 위에 이유가 붙은 추천이 나옵니다. <b>좋아요</b>는 마이페이지에 모으는 목록입니다.</p>
      ${window.LetsAuth && !window.LetsAuth.token ? '<button type="button" class="t-cta" data-lauth="login">로그인하고 이어서 보기</button>' : ''}</div>
      <section class="t-sec"><div class="t-sec-h"><h2>지금 많이 보는 인물</h2><span>추천 순</span></div><div class="t-grid">${popular.map((p) => cardHTML(p)).join('')}</div></section>`;
    return;
  }

  const rows = prefs;
  const t = compute(rows);
  const sp = sentence(t);
  const scored = pool.filter((p) => !liked.has(p.id)).map((p) => {
    const r = score(facetsOf(p), t.wmap);
    const quality = Math.min(0.08, Math.log10((p.rank || 0) + 10) * 0.012);
    return { p, s: r.s + quality + dailyNoise(p.id) * 0.35, reasons: r.reasons };
  }).filter((x) => x.s > 0.12).sort((a, b) => b.s - a.s);
  const recs = diversify(scored, (x) => x.p.cat, 3, 12);

  root.innerHTML = `<p class="t-sum">${esc(sp)}</p>
    <section class="t-sec"><div class="t-sec-h"><h2>취향 요소</h2><span>${t.total}명 표시 · ${t.pos.length}개 취향 축</span></div>${barsHTML(t)}${negHTML(t)}</section>
    <section class="t-sec"><div class="t-sec-h"><h2>오늘의 맞춤 인물</h2></div>
      ${recs.length ? `<div class="t-grid">${recs.map((x) => cardHTML(x.p, x)).join('')}</div>` : '<p class="t-quiet">추천할 인물이 아직 없습니다. 취향 표시를 조금 더 남겨 보세요.</p>'}
    </section>
    ${watched.length ? `<section class="t-sec"><div class="t-sec-h"><h2>좋아요로 모은 인물</h2><span><a href="https://pyw31337.github.io/lets-sdk/me.html">마이페이지에서 전체 보기</a></span></div>
      <div class="t-liked">${watched.slice(0, 16).map((p) => { const nm = displayName(p.name) || UNKNOWN_NAME; const rl = personRole(p.role, p.primary_role, p.occ); return `<a class="t-lrow" href="${esc(profileURL(p.id))}"><b>${esc(nm)}</b><span>${esc([rl, formatList(p.org)].filter(Boolean).join(' · '))}</span></a>`; }).join('')}</div></section>` : ''}`;
  // 추천 카드의 좋아요/추천해요·별로예요는 SDK가 토글한다 — 바뀌면 목록과 취향을 다시 읽어 화면을 갱신한다.
  refreshBlur(root);
}

async function boot() {
  /* §32-6 뼈대 먼저 보이기 */
  if (root) root.innerHTML = skel(4, { avatar: true });
  /* §32-7 당기면 늘어나기 */
  bindPullDoc(() => location.reload());
  /* 취향 표시(추천해요·별로예요·좋아요)의 뜻은 (i) 뒤에 둔다. */
  document.querySelector('.t-head h1')?.append(' ', infoTip('추천해요와 별로예요로 표시한 인물을 직군·국가·시대·소속·학력·역할로 겹쳐 봅니다. 취향이 쌓일수록 추천이 또렷해지고, 왜 골랐는지도 함께 보여 줍니다. ♥ 좋아요는 마이페이지에 모읍니다.', '내 취향'));
  try {
    const r = await fetch('data/taste_pool.json', { cache: 'no-cache' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    pool = await r.json();
  } catch (e) {
    root.innerHTML = '<div class="t-empty"><h2>취향 후보를 불러오지 못했습니다</h2><p>잠시 뒤 새로고침해 주세요.</p></div>';
    return;
  }
  mergeAccountWatch();
  render();
  const A = window.LetsAuth;
  if (A) {
    A.on('ready', () => { mergeAccountWatch(); render(); });
    A.on('auth', () => { mergeAccountWatch(); render(); });
    A.on('likes', () => { mergeAccountWatch(); render(); });
    A.on('prefs', () => render());
  }
  window.addEventListener('lets:likes', () => { mergeAccountWatch(); render(); });
  window.addEventListener('lets:prefs', () => render());
  window.addEventListener('lets-watch-merged', render);
}

boot();
