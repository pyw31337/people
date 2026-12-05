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

/* People-owned sections that the NewsBoard layout has no slot for yet. */
async function extraSections(B) {
  const person = B._profile;
  const out = [];
  const workRows = [...(person.works || []).map((w) => [w.year, w.title, [w.role, w.source].filter(Boolean).join(' · '), 'work/' + encodeURIComponent(w.id) + '/']),
    ...(person.notable_works || []).map((w) => [w.year, w.title, '대표작', ''])];
  if (workRows.length) {
    out.push({ id: 's-works', title: '작품·크레딧', icon: 'movie', count: workRows.length + '건', html:
      '<div class="rows">' + workRows.map(([y, t, r, u]) => `<div class="arow"><time>${esc(y || '')}</time><span class="arow-t">${u ? `<a class="lnk" href="${esc(u)}">${esc(t)}</a>` : esc(t)}</span><span class="arow-p">${esc(r)}</span></div>`).join('') + '</div>' });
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
