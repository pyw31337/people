// 렛츠피플 — 내 취향 (people-taste.js)
// 관심(★)·좋아요(♥)한 인물을 직군·국가·시대·소속·학력·역할로 겹쳐 보고,
// 왜 추천하는지 이유를 붙여 인물을 골라 준다. 계산은 브라우저에서 한다.
import { readWatch, toggleWatch, mergeAccountWatch, profileURL, monogram, validId } from './people-common.js';

const KIND_W = { 직군: 1.0, 소속: 0.6, 역할: 0.55, 시대: 0.5, 학력: 0.45, 국가: 0.4 };
const HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.2s-7.4-4.6-9.2-9.1C1.2 7.6 3.4 4.6 6.6 4.6c2 0 3.6 1.1 4.4 2.7.8-1.6 2.4-2.7 4.4-2.7 3.2 0 5.4 3 4.8 6.5-1.8 4.5-9.2 9.1-9.2 9.1z"/></svg>';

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
  return String(role || '').split(/[,，·/|·\s]+/).map((x) => x.trim()).filter((x) => x.length >= 2 && x.length <= 12).slice(0, 4);
}
function facetsOf(p) {
  const f = [];
  if (p.catKr) f.push('직군:' + p.catKr);
  if (p.country) f.push('국가:' + p.country);
  if (p.year) f.push('시대:' + decade(p.year));
  if (p.org) f.push('소속:' + p.org);
  (p.edu || []).forEach((x) => { if (x) f.push('학력:' + x); });
  (p.occ || []).forEach((x) => { if (x) f.push('역할:' + x); });
  roleWords(p.role).forEach((x) => f.push('역할:' + x));
  return [...new Set(f)];
}
function labelOf(f) {
  const i = f.indexOf(':');
  return { kind: f.slice(0, i), label: f.slice(i + 1) };
}

function compute(rows) {
  const counts = new Map();
  rows.forEach((row) => row.facets.forEach((f) => {
    const c = counts.get(f) || { n: 0 };
    c.n += 1;
    counts.set(f, c);
  }));
  const total = rows.length;
  const weights = [];
  counts.forEach((c, f) => {
    const kind = f.split(':')[0];
    const share = c.n / Math.max(1, total);
    const w = share * (KIND_W[kind] || 0.3) + (c.n >= 2 ? 0.04 : 0);
    if (w > 0.02) weights.push({ f, w, share, n: c.n, kind });
  });
  weights.sort((a, b) => b.w - a.w);
  const wmap = {};
  weights.forEach((x) => { wmap[x.f] = x.w; });
  return { weights, wmap, total };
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
  const top = (kind, k) => t.weights.filter((x) => x.kind === kind).slice(0, k).map((x) => labelOf(x.f).label);
  const parts = [];
  const cats = top('직군', 2);
  if (cats.length) parts.push(cats.join(' · ') + ' 쪽 인물을 봅니다');
  const era = top('시대', 1);
  if (era.length) parts.push(era[0] + ' 인물에 끌립니다');
  const org = top('소속', 1);
  if (org.length) parts.push(org[0] + ' 소속을 따라갑니다');
  const role = top('역할', 1);
  if (role.length) parts.push(role[0] + ' 역할을 자주 봅니다');
  return parts.length ? parts.join(', ') + '.' : '관심 인물을 조금 더 담으면 취향이 또렷해집니다.';
}

function photoHTML(p) {
  if (p.photo) return `<img src="${esc(p.photo)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">`;
  return `<span class="mono">${esc(monogram(p.name || '?'))}</span>`;
}

function reasonsHTML(rs) {
  if (!rs || !rs.length) return '';
  return `<div class="t-reasons">${rs.slice(0, 3).map((r, i) => {
    const l = labelOf(r.f);
    return `<span class="t-reason${i === 0 ? ' on' : ''}">${esc(l.kind)} · ${esc(l.label)}</span>`;
  }).join('')}</div>`;
}

function cardHTML(p, x) {
  const fav = readWatch().some((row) => row.id === p.id);
  return `<article class="t-person">
    <a class="t-photo" href="${esc(profileURL(p.id))}" aria-hidden="true" tabindex="-1">${photoHTML(p)}</a>
    <div class="t-body">
      <a class="t-name" href="${esc(profileURL(p.id))}">${esc(p.name)}</a>
      <p class="t-role">${esc([p.role, p.org].filter(Boolean).join(' · '))}</p>
      <p class="t-meta">${esc([p.catKr, p.year ? p.year + '년생' : '', p.country].filter(Boolean).join(' · '))}</p>
      ${x ? reasonsHTML(x.reasons) : ''}
    </div>
    <button type="button" class="t-like${fav ? ' on' : ''}" data-lets-like="p:${esc(p.id)}" data-lets-title="${esc(p.name)}" data-lets-url="${esc('https://pyw31337.github.io' + profileURL(p.id))}" data-lets-image="${esc(p.photo || '')}" aria-pressed="${fav}" aria-label="${esc(p.name)} 좋아요">${HEART}</button>
  </article>`;
}

function barsHTML(t) {
  const top = t.weights.slice(0, 12);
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
  const liked = new Set(watched.map((p) => p.id));
  if (summary) summary.innerHTML = watched.length ? `<b>${watched.length}</b>명 관심` : (window.LetsAuth && window.LetsAuth.token ? '관심 0명' : '로그인 전');

  if (!watched.length) {
    const popular = pool.slice().sort((a, b) => (Math.log10((b.rank || 0) + 10) + dailyNoise(b.id) * 1.6) - (Math.log10((a.rank || 0) + 10) + dailyNoise(a.id) * 1.6)).slice(0, 8);
    root.innerHTML = `<div class="t-empty"><h2>관심 인물로 취향을 만듭니다</h2>
      <p>인물 카드·프로필의 <b>★ 관심</b>을 누르면 직군·국가·시대·소속·학력·역할이 겹쳐지고, 그 위에 이유가 붙은 추천이 나옵니다. 아래 인물의 ♥로 바로 시작해도 됩니다.</p>
      ${window.LetsAuth && !window.LetsAuth.token ? '<button type="button" class="t-cta" data-lauth="login">로그인하고 이어서 보기</button>' : ''}</div>
      <section class="t-sec"><div class="t-sec-h"><h2>지금 많이 보는 인물</h2><span>추천 순</span></div><div class="t-grid">${popular.map((p) => cardHTML(p)).join('')}</div></section>`;
    return;
  }

  const rows = watched.map((p) => ({ p, facets: facetsOf(p) }));
  const t = compute(rows);
  const sp = sentence(t);
  const scored = pool.filter((p) => !liked.has(p.id)).map((p) => {
    const r = score(facetsOf(p), t.wmap);
    const quality = Math.min(0.08, Math.log10((p.rank || 0) + 10) * 0.012);
    return { p, s: r.s + quality + dailyNoise(p.id) * 0.35, reasons: r.reasons };
  }).filter((x) => x.s > 0.12).sort((a, b) => b.s - a.s);
  const recs = diversify(scored, (x) => x.p.cat, 3, 12);

  root.innerHTML = `<p class="t-sum">${esc(sp)}</p>
    <section class="t-sec"><div class="t-sec-h"><h2>취향 요소</h2><span>${t.total}명 관심 · ${t.weights.length}개 축</span></div>${barsHTML(t)}</section>
    <section class="t-sec"><div class="t-sec-h"><h2>오늘의 맞춤 인물</h2><span>${dayKey().replace(/-/g, ".")} · 매일 0시 새로 골라집니다</span></div>
      ${recs.length ? `<div class="t-grid">${recs.map((x) => cardHTML(x.p, x)).join('')}</div>` : '<p class="t-quiet">추천할 인물이 아직 없습니다. 관심 인물을 조금 더 담아 보세요.</p>'}
    </section>
    <p class="t-fine">★ 관심과 ♥ 좋아요는 함께 움직입니다. 좋아요는 렛츠 통합 계정에 저장되어 다른 기기와 이어집니다. 인물 정보는 공개 기록과 출처로 확인합니다.</p>`;
  // 추천 카드의 하트는 SDK가 토글한다 — 바뀌면 관심 목록을 다시 읽어 화면을 갱신한다.
}

async function boot() {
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
    A.on('reactions', () => { mergeAccountWatch(); render(); });
  }
  window.addEventListener('lets:reactions', () => { mergeAccountWatch(); render(); });
  window.addEventListener('lets-watch-merged', render);
}

boot();
