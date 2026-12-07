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

/* A bare corporate title ("최고경영자") is only meaningful with its company. */
const GENERIC = /^(최고\s*경영자|사장(\s*\(경영\))?|회장|부회장|이사|이사회\s*의장|대표\s*이사|임원|부서장)$/;
const titled = (row, keys) => (row.detail && GENERIC.test(label(row, keys)) ? row.detail + ' ' : '') + label(row, keys);

function career(person, known = {}) {
  /* The link key (4th cell) comes from NewsBoard's own group index; a row it does not know gets no link at all. */
  const rows = (field, keys) => (person[field] || []).map((row) => typeof row === 'string'
    ? [row, null, null, known[row] || '']
    : [titled(row, keys), year(row.start), year(row.end), known[label(row, keys)] || (row.detail && known[row.detail]) || '']).filter((row) => row[0]);
  const out = {
    pos: rows('positions', ['role']), party: rows('party', ['name']), emp: rows('affiliations', ['org']),
    team: rows('teams', ['name']), edu: rows('educations', ['name']), award: rows('awards', ['name']),
    occ: rows('occupations', ['name'])
  };
  return Object.fromEntries(Object.entries(out).filter(([, value]) => value.length));
}

function knownKeys(car) {
  const out = {};
  for (const rows of Object.values(car || {})) for (const row of rows) if (row?.[0] && row[3]) out[row[0]] = row[3];
  return out;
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

/* 작품·크레딧 행: [연도, 제목, 역할·출처, 링크]. 포스터는 뉴스보드 공통 화면이 컬처플로우 원장에서 붙입니다. */
function workRows(person) {
  const known = new Set();
  const rows = (person.works || []).map((w) => { known.add(String(w.title)); return [w.year || null, w.title, [w.role, w.source].filter(Boolean).join(' · '), 'work/' + encodeURIComponent(w.id) + '/']; });
  for (const w of person.notable_works || []) if (!known.has(String(w.title))) rows.push([w.year || null, w.title, '대표작', '']);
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
    car: career(person, knownKeys(news.car)), ev: ev.length ? ev : undefined, wk: workRows(person)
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
let careersPromise = null;
const careersData = () => (careersPromise ||= getJSON('data/careers.json').catch(() => null));
const personLink = (row) => `<a class="lnk" href="person.html?id=${encodeURIComponent(row.id)}">${row.photo ? `<img src="${esc(row.photo)}" alt="" width="22" height="22" loading="lazy" style="border-radius:50%;object-fit:cover;vertical-align:-6px;margin-right:6px">` : ''}${esc(row.name)}</a>`;

async function careerSection(person) {
  const career = person.career;
  if (!career) return null;
  const parts = [];
  const meta = [career.paths?.join(' · '), career.cohort ? `${career.cohort.kind} ${career.cohort.n}기` : '',
    (career.office || []).map((row) => row.label).join(' · ')].filter(Boolean);
  if (meta.length) parts.push(`<p class="arow-p">${esc(meta.join(' · '))}</p>`);
  if (career.firms?.length) {
    parts.push('<div class="rows">' + career.firms.map((firm) => `<div class="arow"><time>${esc(firm.year || '')}</time><span class="arow-t">법무법인 ${esc(firm.name)}${firm.role ? ' · ' + esc(firm.role) : ''}</span><span class="arow-p">${esc(firm.evidence || '')}</span></div>`).join('') + '</div>');
  }
  const timeline = (career.timeline || []).slice(0, 12);
  if (timeline.length) {
    parts.push('<div class="rows">' + timeline.map((row) => `<div class="arow"><time>${esc(row.year || '')}</time><span class="arow-t">${esc(row.label)}</span></div>`).join('') + '</div>');
  }
  if (career.corporate?.length) {
    parts.push(`<p class="arow-p">${esc(career.corporate.map((row) => `${row.company} ${row.role}`.trim()).join(' · '))}</p>`);
  }
  const data = await careersData();
  if (data && career.firms?.length) {
    const peers = [];
    for (const firm of career.firms) {
      const entry = (data.firms || []).find((row) => row.name === firm.name);
      for (const row of (entry?.people || []).slice(0, 8)) {
        if (row.id !== person.id && !peers.some((item) => item.id === row.id)) peers.push(row);
      }
    }
    if (peers.length) {
      parts.push(`<p class="arow-p">같은 로펌: ${peers.slice(0, 8).map(personLink).join(' · ')} · <a class="lnk" href="capital.html?firm=${encodeURIComponent(career.firms[0].name)}">로펌별 전관 보기</a></p>`);
    }
  }
  if (career.source) {
    parts.push(`<p class="src">ⓘ ${anchor('한국어 위키백과 경력 항목', career.source)} · ${esc(career.checked_at || '')} 확인 · CC BY-SA 4.0</p>`);
  }
  return { id: 's-career', title: '경력 이동', icon: 'briefcase', count: career.firms?.length ? career.firms.length + '곳' : '', html: parts.join('') };
}

async function extraSections(B) {
  const person = B._profile;
  const out = [];
  const career = await careerSection(person);
  if (career) out.push(career);
  if (person.activities?.length) {
    const rows = [...person.activities].sort((a, b) => String(b.date).localeCompare(String(a.date)));
    out.push({ id: 's-activity', title: '의정활동', icon: 'building-bank', count: rows.length + '건', html:
      '<div class="rows">' + rows.slice(0, 40).map((r) => `<div class="arow"><time>${esc(r.date || '')}</time><span class="arow-t">${anchor(r.title, r.url)}</span><span class="arow-p">${esc([r.role, r.status, r.publisher].filter(Boolean).join(' · '))}</span></div>`).join('') + '</div>' });
  }
  if (person.wiki && (person.wiki.s || person.wiki.x)) {
    const w = person.wiki, names = { career: '경력', edu: '학력', award: '수상', work: '작품' };
    const lists = Object.entries(w.x || {}).map(([k, items]) => `<div class="arow"><time>${esc(names[k] || k)}</time><span class="arow-t">${items.map(esc).join(' · ')}</span></div>`).join('');
    out.push({ id: 's-wiki', title: '위키백과 요약', icon: 'book', count: '', html:
      (w.s ? `<p>${esc(w.s)}</p>` : '') + (lists ? '<div class="rows">' + lists + '</div>' : '') +
      `<p class="src">ⓘ ${anchor('한국어 위키백과', w.url)} 문서에서 추린 사실 · CC BY-SA 4.0</p>` });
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
  /* An empty group key must not become a link to NewsBoard's "e/?k=" page. */
  for (const name of ['g', 'e']) {
    const make = NB.href[name];
    NB.href[name] = (key) => (key ? make(key) : '');
  }
  NB.href.p = (id) => 'person.html?id=' + encodeURIComponent(peopleId(id));
  const script = document.createElement('script');
  script.src = document.querySelector('meta[name=nbp-person-src]').content;
  document.body.append(script);
};
start();
