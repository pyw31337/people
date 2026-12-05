/* Person page on the NewsBoard design standard.
   The ledger is Let's People's: every field the ledger has wins. Parts it does not hold yet
   (news bundle, dated photos, relations, parliament id) are filled from NewsBoard's published
   bundle and are marked for migration into the ledger. */
import { getJSON, loadProfile } from './people-common.js';

const NEWS = 'https://pyw31337.github.io/news/';
const SITE = document.querySelector('meta[name=people-site-root]')?.content || 'https://pyw31337.github.io/people/';

async function shardOf(key) {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(key)));
  return parseInt([...bytes.slice(0, 3)].map((x) => x.toString(16).padStart(2, '0')).join(''), 16) % 256;
}

async function newsBundle(personId) {
  if (!/^wd-Q\d+$/.test(personId)) return null;
  const key = 'wd:' + personId.slice(3);
  try {
    const slot = String(await shardOf(key)).padStart(3, '0');
    const response = await fetch(`${NEWS}data/p/x/${slot}.json`);
    return response.ok ? (await response.json())[key] || null : null;
  } catch { return null; }
}

const year = (value) => (String(value || '').match(/\d{4}/) || [null])[0];
const absolute = (url) => (!url ? '' : /^https?:/.test(url) ? url : SITE + url.replace(/^\//, ''));
const label = (row, keys) => keys.map((key) => row?.[key]).find(Boolean) || '';

function career(person) {
  const rows = (field, keys) => (person[field] || []).map((row) => typeof row === 'string'
    ? [row, null, null, '']
    : [label(row, keys), year(row.start), year(row.end), '']).filter((row) => row[0]);
  const out = {
    pos: rows('positions', ['role']), party: rows('party', ['name']), emp: rows('affiliations', ['org']),
    team: rows('teams', ['name']), edu: rows('educations', ['name']), award: rows('awards', ['name']),
    occ: rows('occupations', ['name'])
  };
  return Object.fromEntries(Object.entries(out).filter(([, value]) => value.length));
}

function events(history) {
  const rows = [];
  for (const row of history?.records || []) {
    if (!['career', 'activity'].includes(row.kind)) continue;
    const date = row.start || row.date || '';
    const stamp = row.end ? `${row.start || ''}~${row.end}` : date;
    const source = (row.sources || [])[0] || {};
    rows.push([stamp, row.title, row.field === 'educations' ? 'edu' : row.kind === 'activity' ? 'office' : 'career',
      '', (row.detail || '').slice(0, 240), source.publisher || '', source.url || '', null]);
  }
  return rows;
}

async function toBundle(person) {
  const news = (await newsBundle(person.id)) || {};
  const history = await getJSON('data/history/' + encodeURIComponent(person.id) + '.json').catch(() => null);
  const ev = events(history);
  const own = {
    id: person.id, n: person.name, k: person.category_kr, o: person.primary_role || person.primary_org || '',
    d: person.description || '', b: year(person.birth_date) ? Number(year(person.birth_date)) : undefined,
    dd: year(person.death_date) ? Number(year(person.death_date)) : undefined, bp: (person.birth_places || [])[0],
    ph: person.photo_url ? { u: absolute(person.photo_url), s: absolute(person.photo_url), src: person.source_url || '',
      lic: person.photo_credit?.license || '', by: person.photo_credit?.author || '', o: 'wm' } : undefined,
    src: { wd: person.id.startsWith('wd-') ? 'https://www.wikidata.org/wiki/' + person.id.slice(3) : undefined,
      wiki: person.wikipedia_url || undefined, site: person.source_url || undefined },
    car: career(person), ev: ev.length ? ev : undefined
  };
  const merged = { ...news };
  for (const [key, value] of Object.entries(own)) {
    if (value === undefined || value === '' || (Array.isArray(value) && !value.length)) continue;
    if (value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 0) continue;
    merged[key] = key === 'src' ? { ...(news.src || {}), ...Object.fromEntries(Object.entries(value).filter(([, v]) => v)) } : value;
  }
  merged.id = person.id;
  merged.t = 1;
  Object.defineProperty(merged, '_profile', { value: person, enumerable: false });
  Object.defineProperty(merged, '_history', { value: history, enumerable: false });
  return merged;
}

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const safe = (url) => { try { const u = new URL(url, location.href); return /^https?:$/.test(u.protocol) ? u.href : ''; } catch { return ''; } };
const anchor = (text, url) => (safe(url) ? `<a class="lnk" href="${esc(safe(url))}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text));

const CULTURE = 'https://pyw31337.github.io/culture/data/works.json';
const normTitle = (t) => String(t || '').normalize('NFKC').toLowerCase().replace(/[\s\-_:·.,!?'"“”‘’()\[\]<>《》〈〉/]+/g, '');
let cultureCache;
/* 작품·포스터 원장은 컬처플로우가 소유합니다. 이 페이지는 읽기만 합니다. */
function cultureWorks() {
  cultureCache ||= fetch(CULTURE).then((r) => (r.ok ? r.json() : null)).then((d) => {
    if (!d?.works) return null;
    const byKey = new Map(), byTitle = new Map();
    for (const w of d.works) {
      if (!(w.poster || w.poster_remote)) continue;
      byKey.set(normTitle(w.title) + ':' + (w.year || ''), w);
      if (!byTitle.has(normTitle(w.title))) byTitle.set(normTitle(w.title), w);
    }
    return { works: d.works, byKey, byTitle };
  }).catch(() => null);
  return cultureCache;
}

/* People-owned sections that the NewsBoard layout has no slot for yet. */
async function extraSections(B) {
  const person = B._profile;
  const out = [];
  const credits = (person.works || []).map((w) => ({ year: w.year, title: w.title, role: [w.role, w.source].filter(Boolean).join(' · '), url: 'work/' + encodeURIComponent(w.id) + '/', own: true }));
  const known = new Set(credits.map((c) => normTitle(c.title)));
  for (const w of person.notable_works || []) if (!known.has(normTitle(w.title))) { credits.push({ year: w.year, title: w.title, role: '대표작', url: '' }); known.add(normTitle(w.title)); }
  const registry = await cultureWorks();
  const matchedPoster = (c) => registry && (registry.byKey.get(normTitle(c.title) + ':' + (c.year || '')) || registry.byTitle.get(normTitle(c.title)));
  for (const c of credits) { const hit = matchedPoster(c); if (hit) { c.poster = hit.poster || hit.poster_remote; c.alt = hit.poster_remote; c.ext = hit.link; } }
  // Culture Flow 가 현재 상영·공연 중으로 보유한 작품 중 이 인물이 출연·연출인 것
  if (registry && person.name) {
    for (const w of registry.works) {
      if (known.has(normTitle(w.title))) continue;
      if (w.director === person.name || (w.cast || []).includes(person.name)) {
        credits.push({ year: w.year, title: w.title, role: (w.director === person.name ? '연출' : '출연') + ' · 현재 상영·공연', url: '', poster: w.poster || w.poster_remote, alt: w.poster_remote, ext: w.link });
        known.add(normTitle(w.title));
      }
    }
  }
  credits.sort((a, b) => (Number(b.year) || 0) - (Number(a.year) || 0));
  if (credits.length) {
    const withPoster = credits.filter((c) => c.poster).length;
    const cards = credits.map((c) => {
      const href = c.url || safe(c.ext) || '';
      const art = c.poster
        ? `<img src="${esc(safe(c.poster))}" ${c.alt ? `data-alt="${esc(safe(c.alt))}" ` : ''}alt="${esc(c.title)} 포스터" loading="lazy" decoding="async" onerror="if(this.dataset.alt&&this.src!==this.dataset.alt){this.src=this.dataset.alt}else{this.replaceWith(Object.assign(document.createElement('span'),{className:'wk-ph',textContent:this.alt.slice(0,2)}))}">`
        : `<span class="wk-ph">${esc(String(c.title).slice(0, 2))}</span>`;
      const body = `<div class="wk-art">${art}</div><div class="wk-t">${esc(c.title)}</div><div class="wk-m">${esc([c.year, c.role].filter(Boolean).join(' · '))}</div>`;
      return href ? `<a class="wk-card" href="${esc(href)}"${c.url ? '' : ' target="_blank" rel="noopener"'}>${body}</a>` : `<div class="wk-card">${body}</div>`;
    }).join('');
    out.push({ id: 's-works', title: '작품·크레딧', icon: 'movie', count: credits.length + '건', html:
      `<div class="wk-grid">${cards}</div>` + (registry ? `<p class="wk-src">포스터 ${withPoster}/${credits.length}건 · 작품·포스터 원장: 컬처플로우</p>` : '<p class="wk-src">포스터 원장(컬처플로우)에 연결하지 못했습니다</p>') });
  }
  if (person.activities?.length) {
    const rows = [...person.activities].sort((a, b) => String(b.date).localeCompare(String(a.date)));
    out.push({ id: 's-activity', title: '의정활동', icon: 'building-bank', count: rows.length + '건', html:
      '<div class="rows">' + rows.slice(0, 40).map((r) => `<div class="arow"><time>${esc(r.date || '')}</time><span class="arow-t">${anchor(r.title, r.url)}</span><span class="arow-p">${esc([r.role, r.status, r.publisher].filter(Boolean).join(' · '))}</span></div>`).join('') + '</div>' });
  }
  if (B._history?.records?.length) {
    const rows = B._history.records;
    out.push({ id: 's-timeline', title: '기록 타임라인', icon: 'history', count: rows.length + '건', html:
      '<div class="rows">' + rows.slice(0, 60).map((r) => `<div class="arow"><time>${esc(r.start || r.date || '')}</time><span class="arow-t">${esc(r.title)}</span><span class="arow-p">${(r.sources || []).slice(0, 2).map((src) => anchor(src.publisher || '출처', src.url)).join(' · ')}</span></div>`).join('') + '</div>' });
  }
  return out;
}

window.NB_SITE = '렛츠피플';
window.NB_FAIL_TEXT = '인물을 찾을 수 없습니다';
window.NB_EXTRA = extraSections;
window.NB_HOME = 'people.html';
window.NB_BUNDLE = async (rawId) => {
  const id = rawId || document.body.dataset.profileId;
  const loaded = await loadProfile(id);
  if (!loaded?.profile) return null;
  if (loaded.id !== id) history.replaceState(null, '', 'person.html?' + new URLSearchParams({ id: loaded.id }) + location.hash);
  return toBundle({ ...loaded.profile, id: loaded.id });
};

const peopleId = (id) => String(id).replace(/^wd:/, 'wd-');
const start = () => {
  NB.href.p = (id) => 'person.html?id=' + encodeURIComponent(peopleId(id));
  const script = document.createElement('script');
  script.src = document.querySelector('meta[name=nbp-person-src]').content;
  document.body.append(script);
};
start();
