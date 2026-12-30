/* Person page on the NewsBoard design standard.
   The ledger is Let's People's: every field the ledger has wins. Parts it does not hold yet
   (news bundle, dated photos, relations, parliament id) are filled from NewsBoard's published
   bundle and are marked for migration into the ledger. */
import { fillWorkPosters } from './people-film.js';
import { agendas, careerBook, chronicle, field, mergeWorks } from './people-chronicle.js';
import { getJSON, ldsDate, loadProfile, privateFetch, privateStats, renderAccount, skel } from './people-common.js';
import { birthLabel, birthYear, displayName, formatList, foreignText, koreanText, personName, splitList } from './people-format.js';

/* person.js(클래식 스크립트)도 같은 표시 정제 규칙을 쓰도록 모듈을 전역에 둡니다. */
window.PeopleFormat = { birthLabel, birthYear, displayName, formatList, foreignText, koreanText, personName, splitList };

/* 비공개 원장 아이콘: Tabler spy(MIT) + lock. 스프라이트에 없는 심볼은 여기서 보탠다. */
const LOCK_PATHS = '<path d="M5 13a2 2 0 0 1 2 -2h10a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-10a2 2 0 0 1 -2 -2l0 -6" /><path d="M11 16a1 1 0 1 0 2 0a1 1 0 0 0 -2 0" /><path d="M8 11v-4a4 4 0 1 1 8 0v4" />';
const SPY_PATHS = '<path d="M3 11h18" /><path d="M5 11v-4a3 3 0 0 1 3 -3h8a3 3 0 0 1 3 3v4" /><path d="M4 17a3 3 0 1 0 6 0a3 3 0 1 0 -6 0" /><path d="M14 17a3 3 0 1 0 6 0a3 3 0 1 0 -6 0" /><path d="M10 17h4" />';
const SYM = 'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"';
document.body.insertAdjacentHTML('afterbegin', `<svg xmlns="http://www.w3.org/2000/svg" style="position:absolute;width:0;height:0;overflow:hidden" aria-hidden="true">
<symbol id="i-lock" ${SYM}>${LOCK_PATHS}</symbol><symbol id="i-spy" ${SYM}>${SPY_PATHS}</symbol>
<symbol id="i-spy-lock" ${SYM}><g transform="translate(0 -1.5) scale(.9)">${SPY_PATHS}</g><rect x="12.2" y="11.4" width="11" height="11.6" rx="3" fill="var(--c-surface,#fff)" stroke="none"/><g transform="translate(13.1 12.6) scale(.4)" stroke-width="3.4">${LOCK_PATHS}</g></symbol></svg>`);

/* §32-6 데이터를 기다리는 동안 프로필 자리에 뼈대를 먼저 보여 준다 */
const personSkel = document.getElementById('person-skel');
if (personSkel) personSkel.innerHTML = skel(4, { avatar: true });

const NEWS = 'https://pyw31337.github.io/news/';
const SITE = document.querySelector('meta[name=people-site-root]')?.content || 'https://pyw31337.github.io/people/';

/* 긴 글 공통 표기 규칙(렛츠 공통): 한 줄로 이어 붙이지 않는다.
   · 연도로 시작하는 항목 목록(학력·경력)은 한 항목에 한 줄, 기간은 왼쪽 칸에 둔다.
   · 줄글이 3줄(약 150자)을 넘으면 문장 끝에서 문단을 나눈다. */
const PERIOD = /^(\d{4}년(?:\s*\d{1,2}월)?(?:\s*[~∼–-]\s*(?:\d{4}년)?(?:\s*\d{1,2}월)?)?)\s*[:：]\s*(.+)$/;
const YEAR_LEAD = /^(\d{4}년(?:\s*\d{1,2}월)?)\s+(.+)$/;
/* 기간 표기 규칙: 기간은 "1994.2 ~ 1996.2"로 쓰고 오른쪽에 일한 기간("2년", "3년 2개월")을 붙인다.
   한 시점이면 연도만 두고 월은 글 앞에 "2월 …"로 붙인다. 진행 중이면 "2002.2 ~". */
const monthsLabel = (months) => {
  if (!(months >= 1)) return '';
  const y = Math.floor(months / 12), m = months % 12;
  return [y ? y + '년' : '', m ? m + '개월' : ''].filter(Boolean).join(' ');
};
function periodView({ sy, sm, ey, em, open }) {
  const dot = (y, m) => (m ? `${y}.${m}` : `${y}`);
  if (ey) {
    const months = sm && em ? (ey - sy) * 12 + (em - sm) : 0;
    return { when: `${dot(sy, sm)} ~ ${dot(ey, em)}`, note: monthsLabel(months), prefix: '' };
  }
  if (open) return { when: `${dot(sy, sm)} ~`, note: '', prefix: '' };
  return { when: String(sy), note: '', prefix: sm ? `${sm}월 ` : '' };
}
const DATE_RX = /(\d{4})년?(?:\s*(\d{1,2})월)?/;
function parsePeriodText(text) {
  const [a, b] = String(text).split(/\s*[~∼–-]\s*/);
  const s1 = DATE_RX.exec(a || '');
  if (!s1) return null;
  const e1 = b ? DATE_RX.exec(b) : null;
  return { sy: +s1[1], sm: s1[2] ? +s1[2] : 0, ey: e1 ? +e1[1] : 0, em: e1 && e1[2] ? +e1[2] : 0, open: /[~∼–-]/.test(String(text)) && !e1 };
}
function itemLines(items) {
  const rows = items.map((item) => {
    const m = String(item).match(PERIOD) || String(item).match(YEAR_LEAD);
    const parsed = m && parsePeriodText(m[1]);
    if (!parsed) return ['', '', String(item)];
    const view = periodView(parsed);
    return [view.when, view.note, view.prefix + m[2]];
  });
  return '<ul class="plines">' + rows.map(([when, note, what]) =>
    `<li><span class="pl-when">${esc(when)}</span><span class="pl-what">${esc(what)}${note ? ` <small class="pl-note">${esc(note)}</small>` : ''}</span></li>`).join('') + '</ul>';
}
function proseHtml(text, limit = 150, chunk = 110) {
  const t = String(text || '').trim();
  if (!t) return '';
  if (t.length <= limit) return `<p>${esc(t)}</p>`;
  const sentences = t.split(/(?<=[가-힣)”’"」』][.!?])\s+/);
  const paras = []; let cur = '';
  for (const sentence of sentences) {
    if (cur && (cur + ' ' + sentence).length > chunk) { paras.push(cur); cur = sentence; } else cur = cur ? cur + ' ' + sentence : sentence;
  }
  if (cur) paras.push(cur);
  return paras.map((para) => `<p>${esc(para)}</p>`).join('');
}

async function shardOf(key) {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(key)));
  return parseInt([...bytes.slice(0, 3)].map((x) => x.toString(16).padStart(2, '0')).join(''), 16) % 256;
}

/* 자체 사본(data/nbp/x/NNN.json.gz, scripts/collect_newsboard_bundle.py)을 먼저 읽고, 없거나 읽을 수 없을 때만 뉴스보드 공개 주소로 간다. */
async function gunzipJSON(response) {
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
  return JSON.parse(await new Response(stream).text());
}
async function newsBundle(personId) {
  if (!/^wd-Q\d+$/.test(personId)) return null;
  const key = 'wd:' + personId.slice(3);
  const slot = String(await shardOf(key)).padStart(3, '0');
  if (typeof DecompressionStream === 'function') {
    try {
      const own = await fetch(`${SITE}data/nbp/x/${slot}.json.gz`);
      if (own.ok) {
        const hit = (await gunzipJSON(own))[key];
        if (hit) return hit;
      }
    } catch { /* 사본을 못 읽으면 아래 공개 주소로 */ }
  }
  try {
    const response = await fetch(`${NEWS}data/p/x/${slot}.json`);
    const hit = response.ok ? (await response.json())[key] || null : null;
    /* 공개 주소의 묶음은 본인 확인을 거치지 않았다: 이름만으로 붙었을 수 있는 명부 이력은 쓰지 않는다(scripts/identity_events.py). */
    if (hit?.ev) hit.ev = hit.ev.filter((row) => !/당선인 명부|공판 기록|기자홈|열린국회정보|^공적 /.test(row[5] || ''));
    return hit;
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
  /* 직업 목록은 구분자 혼재(`가수, 배우` · `정치인/변호사` · `배우 · 감독`)를 하나로 펴서 항목별 태그로 보여 준다. */
  const occ = splitList(rows('occupations', ['name']).map((row) => row[0])).map((name) => [name, null, null, known[name] || '']);
  const out = {
    pos: rows('positions', ['role']), party: rows('party', ['name']), emp: rows('affiliations', ['org']),
    team: rows('teams', ['name']),
    edu: (person.educations || []).map((name) => {
      const span = person.edu_periods?.[name] || [];
      return [name, span[0] ?? null, span[1] ?? null, known[name] || ''];
    }),
    /* 수상 연도: 원장의 award_years(위키데이터 수여 시점)를 우선, 없으면 이름에 든 연도. 모르면 비워 둔다. */
    award: rows('awards', ['name']).map((row) => {
      const known = person.award_years?.[row[0]] || (String(row[0]).match(/(?<!\d)((?:19[5-9]|20[0-4])\d)(?!\d)/) || [])[1] || row[1];
      return [row[0], known ? Number(known) : null, row[2], row[3]];
    }),
    occ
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

/* 작품·크레딧 행: [연도, 제목, 역할, 링크]. 렛츠피플 원장·TMDB·KMDb 를 합쳐 같은 작품은 한 번만 싣는다. */
function workBook(person) {
  return mergeWorks([
    (person.works || []).map((w) => ({ title: w.title, year: w.year, role: w.role, source: w.source, url: 'work/' + encodeURIComponent(w.id) + '/' })),
    (person.kmdb_films || []).map((w) => ({ ...w, source: '한국영상자료원 KMDb', url: '' })),
    (person.notable_works || []).map((w) => ({ title: w.title, year: w.year, role: w.role || '대표작', source: person.tmdb_id && w.role ? 'TMDB(이 제품은 TMDB API를 사용하지만 TMDB의 보증을 받지 않습니다)' : '위키데이터', url: '' }))
  ]);
}

const FAMILY_KIND_LABEL = { spouse: '배우자', father: '부친', mother: '모친', child: '자녀',
  sibling: '형제자매', brother: '형제', sister: '자매', relative: '친척' };

/* 원장 가족(facts rel→relatives 먼저, family 이름 뒤)을 번들 rel/L 모양으로. 생성기 family_rel과 같은 모양. */
function familyRel(person) {
  const rel = [], labels = {}, seen = new Set();
  const add = (kind, name, targetId, source) => {
    name = String(name || '').trim();
    if (!name || name === person.name || seen.has(name)) return;
    if (targetId && targetId === person.id) return;
    seen.add(name);
    const key = targetId && targetId.startsWith('wd-') ? 'wd:' + targetId.slice(3) : targetId || 'fam:' + name;
    const sub = FAMILY_KIND_LABEL[kind] ? kind : 'relative';
    rel.push([key, 'family', sub, 1, source, 1]);
    labels[key] = [name, 'family', FAMILY_KIND_LABEL[sub], null, targetId ? 1 : 0];
  };
  const source = person.id.startsWith('wd-') ? 'https://www.wikidata.org/wiki/' + person.id.slice(3) : '렛츠피플 원장';
  for (const row of person.relatives || []) if (row && typeof row === 'object') add(row.kind, row.name, row.id, source);
  const family = person.family && typeof person.family === 'object' ? person.family : {};
  for (const kind of ['spouse', 'father', 'mother']) for (const name of family[kind] || []) add(kind, name, null, '렛츠피플 원장');
  return { rel, labels };
}

/* 원장 가족을 먼저 놓고, 뉴스 번들의 전체 rel을 뒤에 잇는다. 중복 가족만 빼고
   학연(school)·경력(career)·지연·정당·사건·테마와 원장에 없는 가족은 그대로 남긴다. */
function mergeRel(person, news) {
  const ledger = familyRel(person);
  const labels = { ...(news.L || {}) };
  for (const [key, label] of Object.entries(ledger.labels)) {
    const prev = labels[key];
    labels[key] = [label[0], (prev && prev[1]) || 'family', label[2], (prev && prev[3]) || label[3] || null,
      prev && prev[4] != null ? prev[4] : label[4]];
  }
  const ledgerIds = new Set(ledger.rel.map((row) => row[0]));
  const ledgerNames = new Set(Object.values(ledger.labels).map((label) => label[0]));
  const rest = [];
  for (const row of news.rel || []) {
    if (!row || !row[0]) continue;
    const newsLabel = (news.L || {})[row[0]] || [];
    if (row[1] === 'family' && (ledgerIds.has(row[0]) || ledgerNames.has(newsLabel[0]))) {
      const hit = ledger.rel.find((item) => ledger.labels[item[0]][0] === newsLabel[0]);
      if (hit && !labels[hit[0]][3] && newsLabel[3]) labels[hit[0]][3] = newsLabel[3];
      continue;
    }
    rest.push(row);
  }
  return { rel: [...ledger.rel, ...rest], labels };
}

/* 인물사전 생애 이력(data/bioev/NN.json.gz): 원장이 같은 사람으로 확인한 프로필에만 붙어 있다(이름으로 잇지 않는다). */
async function bioEvents(personId) {
  if (typeof DecompressionStream !== 'function') return [];
  try {
    const bytes = new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(personId)));
    const slot = String(parseInt([...bytes.slice(0, 3)].map((x) => x.toString(16).padStart(2, '0')).join(''), 16) % 64).padStart(2, '0');
    const response = await fetch(`${SITE}data/bioev/${slot}.json.gz`);
    return response.ok ? (await gunzipJSON(response))[personId] || [] : [];
  } catch { return []; }
}
const mergeEvents = (rows, extra) => {
  const seen = new Set(rows.map((r) => `${String(r[0]).slice(0, 4)}|${String(r[1]).replace(/\s+/g, '')}`));
  const out = rows.slice();
  for (const r of extra) {
    const k = `${String(r[0]).slice(0, 4)}|${String(r[1]).replace(/\s+/g, '')}`;
    if (!seen.has(k)) { seen.add(k); out.push(r); }
  }
  return out.sort((a, b) => String(a[0]).localeCompare(String(b[0])));
};

async function toBundle(person) {
  /* 네 파일은 서로 상관이 없으니 한 줄로 기다리지 않고 함께 받는다(느린 회선에서 왕복 4번 → 1번). */
  const [news, bio, history, newshist] = await Promise.all([
    newsBundle(person.id).catch(() => null),
    bioEvents(person.id),
    /* 이 두 파일은 해당 사람에게만 있다(빌드가 표시해 둔 사람만 받는다 — 없는 사람은 404 왕복을 줄인다). */
    person.history ? getJSON('data/history/' + encodeURIComponent(person.id) + '.json').catch(() => null) : null,
    person.has_news_history ? getJSON('data/news_history/' + encodeURIComponent(String(person.id).replace(/^wd:/, 'wd-')) + '.json').catch(() => null) : null
  ]);
  const newsData = news || {};
  const ev = events(history);
  const relMerge = mergeRel(person, newsData);
  const films = workBook(person);
  const born = birthYear(person.birth_date), died = birthYear(person.death_date);
  const own = {
    id: person.id, n: person.name, k: person.category_kr, rt: person.role_tags, o: formatList(person.primary_role) || formatList(person.primary_org) || '',
    d: person.description || '', b: born ? Number(born) : undefined,
    dd: died ? Number(died) : undefined, bp: (person.birth_places || [])[0], bps: person.birth_places || [], nat: person.nationalities?.length ? person.nationalities : (person.country ? [person.country] : []), aka: (person.aliases || []).filter((name) => name && name !== person.name), ag: (person.agencies || []).map((row) => typeof row === 'string' ? row : row?.name).filter(Boolean), memof: (person.member_of || []).map((row) => typeof row === 'string' ? row : row?.name).filter(Boolean), sportPos: person.sport?.position || [],
    ph: person.photo_url ? { u: absolute(person.photo_url), s: absolute(person.photo_url), src: person.source_url || '',
      lic: person.photo_credit?.license || '', by: person.photo_credit?.author || '', o: 'wm' } : undefined,
    src: { wd: person.id.startsWith('wd-') ? 'https://www.wikidata.org/wiki/' + person.id.slice(3) : undefined,
      wiki: person.wikipedia_url || undefined, site: person.website || person.source_url || undefined, quote: person.wikiquote_url || undefined },
    car: career(person, knownKeys(newsData.car)), ev: (() => { const all = mergeEvents(mergeEvents(Array.isArray(newsData.ev) ? newsData.ev : [], ev), bio); return all.length ? all : undefined; })(), wk: films.map((w) => [w.year, w.title, w.role, w.url]), wkSrc: [...new Set(films.flatMap((w) => w.source))],
    book: careerBook(person), mates: (person.collaborators || []).map((row) => row.name),
    rel: relMerge.rel, L: relMerge.labels
  };
  const merged = { ...newsData };
  for (const [key, value] of Object.entries(own)) {
    if (value === undefined || value === '' || (Array.isArray(value) && !value.length)) continue;
    if (value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 0) continue;
    merged[key] = key === 'src' ? { ...(newsData.src || {}), ...Object.fromEntries(Object.entries(value).filter(([, v]) => v)) } : value;
  }
  merged.id = person.id;
  merged.t = 1;
  Object.defineProperty(merged, '_profile', { value: person, enumerable: false });
  Object.defineProperty(merged, '_newshist', { value: newshist, enumerable: false });
  Object.defineProperty(merged, '_history', { value: history, enumerable: false });
  return merged;
}

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const safe = (url) => { try { const u = new URL(url, location.href); return /^https?:$/.test(u.protocol) ? u.href : ''; } catch { return ''; } };
const anchor = (text, url) => (safe(url) ? `<a class="lnk" href="${esc(safe(url))}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text));

/* 공식 원장(열린국회정보·선관위·DART·인사청문)에서 붙인 기록. 출처 링크와 연결 근거를 함께 둔다. */
const arow = (when, title, meta) => '<div class="arow"><time>' + esc(when || '') + '</time><span class="arow-t">' + title + '</span><span class="arow-p">' + esc(meta || '') + '</span></div>';
const basisNote = (link) => (link?.basis?.length ? '<p class="src">ⓘ 프로필 연결 근거: ' + esc(link.basis.join(', ')) + '</p>' : '');
function officialSections(person) {
  const out = [];
  const a = person.assembly;
  if (a && (a.ages?.length || a.election_22 || a.committee_careers?.length)) {
    const rows = [];
    const terms = (a.ages || []).length ? '제' + a.ages.join('·') + '대 국회의원' : '국회의원';
    rows.push(arow(a.current ? '현직' : '역대', esc(terms), [a.district, a.party, a.reelect].filter(Boolean).join(' · ')));
    const e = a.election_22;
    if (e) rows.push(arow('2024', '제22대 총선 ' + esc(e.kind || '') + ' 당선', [e.district, e.party, e.share != null ? '득표율 ' + Number(e.share).toFixed(2) + '%' : '', e.votes ? Number(e.votes).toLocaleString('ko-KR') + '표' : ''].filter(Boolean).join(' · ')));
    for (const r of (a.committee_careers || []).slice(0, 30)) rows.push(arow((r.start || '').slice(0, 7), esc(r.title), r.end ? '~ ' + r.end.slice(0, 7) : '현재'));
    for (const r of (a.concurrent_posts || []).slice(0, 10)) rows.push(arow(r.date, esc([r.org, r.position].filter(Boolean).join(' · ')), '겸직 · ' + (r.decision || '')));
    for (const r of (a.overseas_trips || []).slice(-6).reverse()) rows.push(arow(r.period, esc([r.destination, r.purpose].filter(Boolean).join(' · ')), '직무상 국외활동' + (r.funded_by ? ' · 경비 ' + r.funded_by : '')));
    const sns = Object.entries({ youtube: '유튜브', blog: '블로그', facebook: '페이스북', x: 'X' }).filter(([k]) => a.sns?.[k]).map(([k, label]) => anchor(label, a.sns[k]));
    const count = [a.committee_careers?.length && '위원회 ' + a.committee_careers.length, a.concurrent_posts?.length && '겸직 ' + a.concurrent_posts.length, a.overseas_trips?.length && '국외 ' + a.overseas_trips.length].filter(Boolean).join(' · ');
    out.push({ id: 's-assembly', title: '국회 기록', icon: 'building-bank', count, html:
      '<div class="rows">' + rows.join('') + '</div>' + (sns.length ? '<p class="src">의원 채널 · ' + sns.join(' · ') + '</p>' : '') +
      '<p class="src">ⓘ ' + anchor('열린국회정보', 'https://open.assembly.go.kr/portal/openapi/main.do') + ' · 중앙선거관리위원회 당선인 정보(공공데이터포털)</p>' + basisNote(a.link) });
  }
  if (person.hearings?.length) {
    const rows = person.hearings.map((r) => arow(r.hearing || r.decided || '', anchor(r.title + ' 후보자', r.url), [r.committee, r.result].filter(Boolean).join(' · ')));
    out.push({ id: 's-hearing', title: '국회 인사청문', icon: 'building-bank', count: person.hearings.length + '건', html:
      '<div class="rows">' + rows.join('') + '</div><p class="src">ⓘ 열린국회정보 인사청문회 · 의안정보시스템</p>' + basisNote(person.hearings[0].link) });
  }
  if (person.dart?.length) {
    const rows = person.dart.map((r) => arow(r.basis_date, anchor([r.company, r.role].filter(Boolean).join(' · '), r.url),
      [r.registered, r.fulltime, r.duty, r.career && '경력 ' + r.career, r.tenure_end && '임기 ' + r.tenure_end].filter(Boolean).join(' · ')));
    out.push({ id: 's-dart', title: '공시 임원 기록', icon: 'building', count: person.dart.length + '건', html:
      '<div class="rows">' + rows.join('') + '</div><p class="src">ⓘ 금융감독원 전자공시(DART) 정기보고서 임원 현황 · 결산기준일 기준, 출생은 연도만 표시</p>' + basisNote(person.dart[0].link) });
  }
  return out;
}

/* People-owned sections that the NewsBoard layout has no slot for yet. */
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
  const timeline = (career.timeline || []).slice(0, 30);
  if (timeline.length) {
    parts.push('<div class="rows">' + timeline.map((row) => {
      const m = String(row.label).match(PERIOD), parsed = m && parsePeriodText(m[1]), view = parsed ? periodView(parsed) : null;
      return `<div class="arow"><time>${esc(view ? view.when : (row.year || ''))}</time><span class="arow-t">${esc(view ? view.prefix + m[2] : row.label)}</span>${view && view.note ? `<span class="arow-p">${esc(view.note)}</span>` : ''}</div>`;
    }).join('') + '</div>');
  }
  if (career.corporate?.length) {
    parts.push(`<p class="arow-p">${esc(career.corporate.map((row) => `${row.company} ${row.role}`.trim()).join(' · '))}</p>`);
  }
  if (career.firms?.length) {
    parts.push(`<p class="arow-p"><a class="lnk" href="capital.html?firm=${encodeURIComponent(career.firms[0].name)}">같은 로펌 사람 모아 보기 →</a></p>`);
  }
  if (career.source) {
    parts.push(`<p class="src">ⓘ ${anchor('한국어 위키백과 경력 항목', career.source)} · ${esc(career.checked_at ? ldsDate(career.checked_at, { dateOnly: true }) : '')} 확인 · CC BY-SA 4.0</p>`);
  }
  return { id: 's-career', title: '경력 이동', icon: 'briefcase', count: career.firms?.length ? career.firms.length + '곳' : '', html: parts.join('') };
}

/* 비공개 원장: 같은 자리에 로그인하면 내용, 아니면 잠금 안내를 둔다(재산·범죄·체납·가족 원장). */
const PRIVATE_FIELDS = [
  ['crime', '범죄 · 사건 기록', [['category', '분류'], ['faction', '소속'], ['role', '역할'], ['summary', '내용']]],
  ['tax', '체납', [['category_kr', '구분'], ['delinquent_item', '세목'], ['delinquent_amount_fmt', '체납액'], ['overdue_period', '체납 기간'], ['jurisdiction', '관할'], ['due_date', '납기']]],
  ['family', '가족 원장', [['name', '이름'], ['sub', '관계'], ['role', '설명'], ['birth', '출생'], ['summary', '요약']]]
];
const lock = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:4px"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>';
async function privateSection(person) {
  let data = null;
  try { data = await privateFetch('/private/person?' + new URLSearchParams({ id: person.id, name: person.name })); } catch { data = null; }
  if (!data) {
    /* 사람별 건수는 존재 자체가 비공개 등급이라 로그인 전에는 밝히지 않는다. 대신 원장 전체 규모를 숫자로 보여 준다. */
    const stats = await privateStats();
    const held = stats?.facts;
    const signedIn = Boolean(window.LetsAuth && window.LetsAuth.token);
    if (signedIn) {
      /* 로그인은 되어 있는데 비공개 API가 거절한 경우: 허용 목록에 없거나, 구글·네이버 로그인이 확인되지 않은 계정이다. 잠금 문구로 오해하게 두지 않는다. */
      return { id: 's-private', title: '비공개 원장', icon: 'spy', count: held ? '원장 전체 ' + Number(held).toLocaleString('ko-KR') + '건' : '', html:
        `<p class="src">${lock}<b>로그인은 되어 있지만 이 계정으로는 비공개 원장을 열 수 없습니다.</b> 구글 또는 네이버로 연결된 허용 계정만 볼 수 있습니다. 마이페이지에서 구글·네이버 계정을 연결했는지, 그 이메일이 허용 목록에 있는지 확인해 주세요.</p>` };
    }
    return { id: 's-private', title: '비공개 원장', icon: 'spy', count: held ? '원장 전체 ' + Number(held).toLocaleString('ko-KR') + '건' : '', html:
      `<p class="src">${lock}<b>비공개</b> · 재산 · 범죄 · 체납 · 가족 원장은 로그인하면 볼 수 있는 정보입니다. 머리말의 [로그인]으로 들어오시면 같은 자리에 표시됩니다.</p>` };
  }
  const facts = data.facts || {}; wirePrivateRows(); privateDetails.length = 0;
  const parts = [];
  if ((facts.asset || []).length) {
    parts.push('<h3>재산 · 가족별 신고 내역</h3><div class="rows">' + facts.asset.map((r) => privateRow('asset', '재산 · 가족별 신고 내역 · ' + (r.rel || '본인'), r, facts, r.rel || '본인', [r.year ? r.year + '년 신고' : '', ...(r.assets || [])].filter(Boolean).join(' · '))).join('') + '</div>');
  }
  for (const [key, title, fields] of PRIVATE_FIELDS) {
    const rows = facts[key] || [];
    if (!rows.length) continue;
    parts.push('<h3>' + title + '</h3><div class="rows">' + rows.map((r) => privateRow(key, title, r, facts, r[fields[0][0]] || '', fields.slice(1).map(([k, l]) => (r[k] ? l + ' ' + r[k] : '')).filter(Boolean).join(' · '))).join('') + '</div>');
  }
  if ((facts.coverage || []).length) { parts.push('<h3>조사 상태</h3><div class="rows">' + facts.coverage.map((r) => privateRow('coverage', '조사 상태', r, facts, (!r.status || r.status === '미조사') ? '대상 아님 (공직자 공시 전용)' : r.status, [r.result, r.surveyed_at ? '조사일 ' + r.surveyed_at : '', r.note].filter(Boolean).join(' · '))).join('') + '</div>'); }   if (!parts.length) parts.push('<p class="src">이 인물은 비공개 원장 공시 대상(현직·최근 국회의원 재산공개 등 공직자 공시 전용)이 아닙니다. 재산·범죄·체납은 공직자 공시 원장에만 공개되므로 표시할 공개 기록이 없습니다.</p>');
  const privateTotal = Object.values(facts).reduce((s, v) => s + (Array.isArray(v) ? v.length : 0), 0);
  return { id: 's-private', title: '비공개 원장', icon: 'spy', count: privateTotal ? privateTotal.toLocaleString('ko-KR') + '건' : '대상 아님', html: parts.join('') };
}

const PRESIDENTS = new Set(['노태우', '김영삼', '김대중', '노무현', '이명박', '박근혜', '문재인', '윤석열', '이재명']);

/* 연도별 사진: data/portrait_archive/<id>.json(scripts/collect_portrait_archive.py). 위키미디어 공용의 자유 이용 사진 가운데 촬영 연도가 확인된 것만, 연도당 1장.
   고해상도 WebP 원본은 R2(letspeople-portraits)에 보관하고 이 화면은 공용 원본 쪽 크기 조절 주소로 보여 준다. 출처·이용 허락을 사진마다 적는다. */
async function portraitSection(person) {
  if (!person.has_portraits) return null;  /* 없는 사람은 요청하지 않는다 */
  const doc = await getJSON('data/portrait_archive/' + encodeURIComponent(String(person.id).replace(/^wd:/, 'wd-')) + '.json').catch(() => null);
  const photos = (doc?.photos || []).slice().sort((a, b) => a.year - b.year);
  if (photos.length < 2) return null;
  const born = Number(String(person.birth_date || '').slice(0, 4)) || 0;
  const cards = photos.map((p) => {
    const file = String(p.title || '').replace(/^File:/, '');
    const src = 'https://commons.wikimedia.org/wiki/Special:FilePath/' + encodeURIComponent(file) + '?width=640';
    const age = born ? `<small>${p.year - born}세</small>` : '';
    return `<figure class="pa-card"><a href="${esc(p.page)}" target="_blank" rel="noopener"><img src="${esc(src)}" alt="${esc(person.name)} ${p.year}년" loading="lazy" decoding="async" referrerpolicy="no-referrer"></a>` +
      `<figcaption><b>${p.year}</b>${age}<span>${esc(p.license)}${p.artist ? ' · ' + esc(p.artist) : ''}</span></figcaption></figure>`;
  }).join('');
  const first = photos[0].year; const last = photos[photos.length - 1].year;
  return { id: 's-portraits', title: '연도별 사진', icon: 'image', count: photos.length + '장', html:
    `<p class="src">${first}년부터 ${last}년까지 촬영 연도가 확인된 사진을 연도당 1장씩 모았습니다.</p><div class="pa-strip">${cards}</div>` +
    `<p class="src">ⓘ 위키미디어 공용 · 자유 이용 사진만 담고, 촬영 연도를 알 수 없는 사진은 넣지 않습니다. 수집 ${esc(String(doc.checked || '').replace(/-/g, '.'))}</p>` };
}


/* 비공개 원장 행 상세 팝업: 행을 누르면 원장이 실제로 가진 필드만 모아 보여 준다.
   데이터에 없는 필드는 만들지 않는다. 닫기는 닫기 버튼·Escape·바깥 클릭 모두 된다. */
const PRIVATE_LABELS = { rel: '구성원', year: '신고 연도', assets: '신고 내역', refused: '신고 거부', refuse_reason: '거부 사유',
  url: '출처 링크', official_url: '공식 출처', sources: '조사 출처', src: '출처 원장', match: '연결 방식', updated: '원장 갱신',
  status: '조사 상태', result: '조사 결과', surveyed_at: '조사일', note: '메모', crime: '죄명', sentence: '형량', date: '선고일',
  birth: '출생', death: '사망', id: '원장 ID' };
for (const [, , fields] of PRIVATE_FIELDS) for (const [k, l] of fields) if (!(k in PRIVATE_LABELS)) PRIVATE_LABELS[k] = l;
const privateDetails = [];
let privateDialog = null;
function privateValue(key, value) {
  if (value == null || value === '' || value === false) return '';
  if (key === 'refused') return value ? '거부' : '';
  if (key === 'match') return value === 'name' ? '이름으로 연결 (동명이인 확인 필요)' : value === 'id' ? 'ID로 연결' : esc(value);
  if (key === 'year') return esc(value) + '년'; if (key === 'updated' && Number(value) > 1e11) return esc(new Date(Number(value)).toLocaleDateString('ko-KR'));
  if (Array.isArray(value)) {
    const items = value.filter((v) => v != null && v !== '');
    if (!items.length) return '';
    return '<ul class="priv-list">' + items.map((v) => '<li>' + (typeof v === 'object' ? esc(JSON.stringify(v))
      : safe(v) && String(v).startsWith('http') ? anchor(String(v), v) : esc(v)) + '</li>').join('') + '</ul>';
  }
  if (typeof value === 'object') return esc(JSON.stringify(value));
  if (key.endsWith('url') && safe(value)) return anchor(String(value), value);
  return esc(value);
}
function privateDl(row) {
  const rows = Object.entries(row || {}).map(([k, v]) => [k, privateValue(k, v)]).filter(([, v]) => v);
  if (!rows.length) return '';
  return '<dl class="priv-dl">' + rows.map(([k, v]) => '<dt>' + esc(PRIVATE_LABELS[k] || k) + '</dt><dd>' + v + '</dd>').join('') + '</dl>';
}
function privateGroup(title, rows, keyOf, lineOf) {
  const groups = new Map();
  for (const r of rows) { const k = keyOf(r); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); }
  if (groups.size < 2) return '';
  return '<h4>' + esc(title) + '</h4><dl class="priv-dl">' + [...groups].map(([k, rs]) =>
    '<dt>' + esc(k) + '</dt><dd>' + rs.map(lineOf).filter(Boolean).map(esc).join('<br>') + '</dd>').join('') + '</dl>';
}
function privateDetailHtml(kind, row, facts) {
  const parts = [privateDl(row)];
  if (kind === 'asset') {
    const assets = facts.asset || [];
    parts.push(privateGroup('신고 연도별 내역', assets, (r) => (r.year ? r.year + '년 신고' : '연도 미상'),
      (r) => [r.rel || '본인', ...(r.assets || [])].join(' · ')));
    parts.push(privateGroup('가족 구성원별 신고 내역', assets, (r) => r.rel || '본인',
      (r) => [r.year ? r.year + '년 신고' : '', ...(r.assets || [])].filter(Boolean).join(' · ')));
  }
  const coverage = facts.coverage || [];
  if (kind !== 'coverage' && coverage.length) parts.push('<h4>조사 상태</h4>' + coverage.map((r) => privateDl(r)).join(''));
  return parts.filter(Boolean).join('') || '<p class="src">원장에 적힌 상세 필드가 없습니다.</p>';
}
function openPrivateDetail(index, trigger) {
  const detail = privateDetails[index];
  if (!detail) return;
  if (!privateDialog) {
    privateDialog = document.createElement('dialog');
    privateDialog.className = 'priv-dialog';
    privateDialog.setAttribute('aria-labelledby', 'priv-dialog-title');
    privateDialog.innerHTML = '<div class="priv-head"><h3 id="priv-dialog-title"></h3>'
      + '<button type="button" class="priv-close" aria-label="닫기">✕</button></div><div class="priv-body"></div>';
    document.body.append(privateDialog);
    privateDialog.querySelector('.priv-close').addEventListener('click', () => privateDialog.close());
    privateDialog.addEventListener('click', (e) => { if (e.target === privateDialog) privateDialog.close(); });
    privateDialog.addEventListener('close', () => { if (privateDialog._trigger) privateDialog._trigger.focus(); });
  }
  privateDialog._trigger = trigger;
  privateDialog.querySelector('#priv-dialog-title').textContent = detail.title;
  privateDialog.querySelector('.priv-body').innerHTML = detail.html;
  if (!privateDialog.open) privateDialog.showModal();
  privateDialog.querySelector('.priv-close').focus();
}
let privateWired = false;
function wirePrivateRows() {
  if (privateWired) return;
  privateWired = true;
  const style = document.createElement('style');
  style.textContent = '.priv-row{cursor:pointer}'
    + '.priv-row:focus-visible{outline:2px solid var(--c-accent,#2563eb);outline-offset:2px}'
    + '.priv-more{white-space:nowrap;color:var(--c-accent,#2563eb);font-weight:700;margin-left:8px}'
    + '.priv-dialog{border:0;border-radius:16px;padding:0;width:min(560px,calc(100vw - 32px));max-height:min(85vh,720px);color:inherit;background:var(--c-surface,#fff);box-shadow:0 24px 64px rgba(15,23,42,.28)}'
    + '.priv-dialog::backdrop{background:rgba(15,23,42,.45)}'
    + '.priv-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:16px 20px;border-bottom:1px solid var(--line,#e5e7eb)}'
    + '.priv-head h3{margin:0;font-size:18px;overflow-wrap:anywhere}'
    + '.priv-close{flex:none;width:40px;height:40px;border:1px solid var(--line,#e5e7eb);border-radius:999px;background:none;color:inherit;font-size:16px;cursor:pointer}'
    + '.priv-body{padding:16px 20px 20px;overflow:auto;max-height:calc(min(85vh,720px) - 73px);overflow-wrap:anywhere}'
    + '.priv-body h4{margin:18px 0 8px}'
    + '.priv-dl{display:grid;grid-template-columns:minmax(84px,max-content) minmax(0,1fr);gap:8px 16px;margin:0}'
    + '.priv-dl dt{font-weight:700;color:var(--c-muted,#64748b)}'
    + '.priv-dl dd{margin:0;min-width:0}'
    + '.priv-list{margin:0;padding-left:18px}'
    + '@media (max-width:560px){.priv-dialog{width:calc(100vw - 20px);max-height:90vh;border-radius:14px}'
    + '.priv-head{padding:14px 16px}.priv-body{padding:14px 16px 18px;max-height:calc(90vh - 69px)}'
    + '.priv-dl{grid-template-columns:minmax(72px,max-content) minmax(0,1fr);gap:8px 12px}}';
  document.head.append(style);
  document.addEventListener('click', (e) => {
    const row = e.target.closest ? e.target.closest('[data-private-detail]') : null;
    if (row) openPrivateDetail(Number(row.dataset.privateDetail), row);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const row = e.target.closest ? e.target.closest('[data-private-detail]') : null;
    if (row) { e.preventDefault(); openPrivateDetail(Number(row.dataset.privateDetail), row); }
  });
}
function privateRow(kind, title, row, facts, when, text) {
  const index = privateDetails.push({ title, html: privateDetailHtml(kind, row, facts) }) - 1;
  return '<div class="arow priv-row" role="button" tabindex="0" data-private-detail="' + index
    + '" aria-haspopup="dialog" aria-label="' + esc(title + ' 상세 보기') + '"><time>' + esc(when || '')
    + '</time><span class="arow-t">' + esc(text) + '<span class="priv-more" aria-hidden="true">상세 ›</span></span></div>';
}
/* 사망 당시 보도(왜·언제·어떻게): data/news_history/<id>.json. 사인은 제목에 실제로 쓰인 표현만 센다. 화제가 컸던 보도는 '기록 타임라인'에 섞는다. */ function newsHistorySection(doc) {
  if (!doc?.death?.items?.length) return null;
  const date = (d) => String(d || '').replace(/-/g, '.');
  const row = (r, extra) => `<div class="arow"><time>${esc(date(r.d))}</time><span class="arow-t">${anchor(r.title, r.url)}</span><span class="arow-p">${esc([r.press, extra].filter(Boolean).join(' · '))}</span></div>`;
  const parts = [];
  if (doc.death?.items?.length) {
    const causes = (doc.death.causes || []).map((c) => `<span class="tag">${esc(c.label)} ${c.titles}건</span>`).join(' ');
    parts.push(`<div class="reg"><h3 class="sub-t">사망 당시 보도 <small>${esc(date(doc.death.date))}</small></h3>` +
      (causes ? `<p class="src">보도 제목에 쓰인 사인 표현: ${causes}</p>` : '<p class="src">제목에서 사인 표현을 찾지 못했습니다. 원문을 확인해 주세요.</p>') +
      '<div class="rows">' + doc.death.items.map((r) => row(r)).join('') + '</div></div>');
  }
  parts.push('<p class="src">ⓘ 구글뉴스 기간 검색에서 모은 제목·언론사·날짜입니다. 사인 표현은 제목에 쓰인 말을 센 것으로 사실 확인이 아닙니다. 기준일 ' + esc(date(doc.checked)) + '</p>');
  return { id: 's-newshist', title: '사망 경위 보도', icon: 'history', count: doc.death.items.length + '건', html: parts.join('') };
}

/* 댓글 반응: data/comments/<id>.json(scripts/collect_person_comments.py)을 모아 성별·연령·어조·베스트 댓글로 보여 준다.
   성별·연령은 네이버가 공개한 댓글 참여자 통계, 어조는 단어 기반 추정이며 인물에 대한 찬반이 아니다. 순위·평균 점수를 매기지 않는다. */
async function commentsSection(person) {
  if (!person.has_comments) return null;  /* 없는 사람은 요청하지 않는다 */
  const doc = await getJSON('data/comments/' + encodeURIComponent(String(person.id).replace(/^wd:/, 'wd-')) + '.json').catch(() => null);
  if (!doc?.days) return null;
  const latest = new Map();
  for (const day of Object.keys(doc.days).sort()) for (const e of doc.days[day]) latest.set(e.issue, { ...e, day });
  const detail = [...latest.values()].filter((e) => e.total > 0);
  const folded = Object.entries(doc.months || {}).map(([m, v]) => ({ ...v, month: m, day: m + '-01', sample: (v.tone?.pos || 0) + (v.tone?.neg || 0) + (v.tone?.neu || 0), title: '' }));
  const rows = [...detail, ...folded];
  if (!rows.length) return null;
  const total = rows.reduce((s, e) => s + e.total, 0);
  const wavg = (pick) => {
    const acc = {}; let w = 0;
    for (const e of rows) { const m = pick(e); if (!m) continue; w += e.total; for (const [k, v] of Object.entries(m)) acc[k] = (acc[k] || 0) + v * e.total; }
    return w ? Object.fromEntries(Object.entries(acc).map(([k, v]) => [k, v / w])) : null;
  };
  const gender = wavg((e) => e.gender), ages = wavg((e) => e.ages);
  const sumTone = (list) => list.reduce((o, e) => { for (const k of ['pos', 'neg', 'neu']) o[k] += e.tone?.[k] || 0; return o; }, { pos: 0, neg: 0, neu: 0 });
  const tone = sumTone(rows), toneN = tone.pos + tone.neg + tone.neu;
  const pct = (v, n) => (n ? Math.round(v / n * 100) : 0);
  const bars = (items) => '<ul class="hbars">' + items.map(([l, v]) => `<li class="hbars-i"><span class="hbars-l">${esc(l)}</span><span class="hbars-tr"><span class="hbars-f" style="width:${Math.max(1, Math.min(100, v))}%"></span></span><span class="hbars-v">${Math.round(v)}%</span></li>`).join('') + '</ul>';
  const GL = { male: '남성', female: '여성', M: '남성', F: '여성' };
  const ageLabel = (k) => (/^\d+$/.test(k) ? k + '대' : k);
  const words = new Map();
  for (const e of rows) for (const [w, v] of e.words || []) words.set(w, (words.get(w) || 0) + Number(v || 0));
  const commentUrl = (b) => (/^https:\/\/n\.news\.naver\.com\//.test(b.src || '') ? b.src + (b.no ? (b.src.includes('?') ? '&' : '?') + 'commentNo=' + encodeURIComponent(b.no) : '') : '');
  const best = rows.flatMap((e) => (e.best || []).map((b) => ({ ...b, title: e.title || (e.events?.[0]?.title ?? ''), link: commentUrl(b) || (e.links || [])[0] }))).sort((a, b) => b.like - a.like).slice(0, 5);
  /* 시기별 변화: 이슈(사건)를 달로 묶어 그 달의 반응을 나란히 둔다. 어느 달이 좋거나 나쁘다고 순위를 매기지 않는다. */
  const byMonth = new Map();
  for (const e of rows) { const m = e.month || String(e.day).slice(0, 7); (byMonth.get(m) || byMonth.set(m, []).get(m)).push(e); }
  const monthRows = [...byMonth].sort((a, b) => b[0].localeCompare(a[0])).map(([m, list]) => {
    const n = list.reduce((s, e) => s + e.total, 0), tn = sumTone(list), tt = tn.pos + tn.neg + tn.neu;
    const events = list.flatMap((e) => (e.events ? e.events.map((x) => x.title) : [e.title])).filter(Boolean).slice(0, 4);
    const summary = list.map((e) => e.summary).find(Boolean) || '';
    return `<div class="reg"><h3 class="sub-t">${esc(m.replace('-', '.'))} <small>댓글 ${n.toLocaleString('ko-KR')}개 · 긍정 표현 ${pct(tn.pos, tt)}% · 부정 표현 ${pct(tn.neg, tt)}%</small></h3>` +
      (summary ? `<p class="src">${esc(summary)}</p>` : '') + events.map((x) => `<p class="src">${esc(x)}</p>`).join('') + '</div>';
  });
  const days = Object.keys(doc.days).sort();
  const first = Object.keys(doc.months || {}).sort()[0] || days[0];
  const block = (title, body) => `<div class="reg"><h3 class="sub-t">${title}</h3>${body}</div>`;
  const quote = (b) => `<figure class="quote"><blockquote>${esc(b.t)}</blockquote><figcaption>${esc([b.nick, b.uid ? '(' + b.uid + ')' : '', b.at ? b.at.slice(0, 10).replace(/-/g, '.') : ''].filter(Boolean).join(' '))}${b.nick || b.uid ? ' · ' : ''}공감 ${Number(b.like).toLocaleString('ko-KR')} · 비공감 ${Number(b.dislike).toLocaleString('ko-KR')}</figcaption></figure>` +
    `<p class="src">${b.link ? `<a class="lnk" href="${esc(b.link)}" target="_blank" rel="noopener">원문 댓글 보기 ↗</a> · ` : ''}${esc(b.title)}</p>`;
  const parts = [
    `<p class="src">${esc(String(first).replace('-', '.'))} ~ ${esc(days.at(-1).replace(/-/g, "."))} · 이슈 ${rows.reduce((s, e) => s + (e.issues || 1), 0)}건 · 댓글 ${total.toLocaleString('ko-KR')}개 · 분석 표본 ${rows.reduce((s, e) => s + (e.sample || 0), 0)}개</p>`,
    gender ? block('성별 비율', bars(Object.entries(gender).map(([k, v]) => [GL[k] || k, v]))) : '',
    ages ? block('연령대 비율', bars(Object.entries(ages).sort((a, b) => Number(a[0]) - Number(b[0])).map(([k, v]) => [ageLabel(k), v]))) : '',
    toneN ? block('댓글 어조(표현 기준)', bars([['긍정 표현', pct(tone.pos, toneN)], ['부정 표현', pct(tone.neg, toneN)], ['중립·기타', pct(tone.neu, toneN)]])) : '',
    words.size ? block('자주 나온 말', '<div class="tags">' + [...words].sort((a, b) => b[1] - a[1]).slice(0, 12).map(([w]) => `<span class="tag">${esc(w)}</span>`).join('') + '</div>') : '',
    best.length ? block('베스트 댓글', best.map(quote).join('')) : '',
    monthRows.length ? block('시기별 반응 변화', monthRows.join('')) : '',
    '<p class="src">ⓘ 네이버 뉴스 댓글(공감순 상위 표본)과 네이버가 공개한 댓글 참여자 성별·연령 통계입니다. 어조는 단어 기반 추정이라 이 인물에 대한 찬반을 뜻하지 않습니다. 표시명·가린 아이디는 네이버에 공개된 그대로이며, 렛츠뉴스 이슈에 이름이 오른 날부터 기간 제한 없이 누적됩니다.</p>',
  ].filter(Boolean);
  return { id: 's-comments', title: '댓글 반응', icon: 'message-circle', count: total.toLocaleString('ko-KR') + '개', html: parts.join('') };
}

async function extraSections(B) {
  const person = B._profile;
  const out = [];
  const career = await careerSection(person);
  if (career) out.push(career);
  const official = officialSections(person);
  out.push(...official);
  /* 연도별 사진·댓글 반응·비공개 원장은 각자 다른 파일이다 — 한 줄로 기다리지 않고 함께 받는다. */
  const [portraits, comments, priv] = await Promise.all([
    portraitSection(person),
    commentsSection(person),
    privateSection(person)
  ]);
  if (portraits) out.push(portraits);
  const newsHist = newsHistorySection(B._newshist);
  if (newsHist) out.push(newsHist);
  if (comments) out.push(comments);
  if (person.activities?.length) {
    const rows = [...person.activities].sort((a, b) => String(b.date).localeCompare(String(a.date)));
    out.push({ id: 's-activity', title: '의정활동', icon: 'building-bank', count: rows.length + '건', html:
      '<div class="rows">' + rows.slice(0, 40).map((r) => `<div class="arow"><time>${esc(r.date || '')}</time><span class="arow-t">${anchor(r.title, r.url)}</span><span class="arow-p">${esc([r.role, r.status, r.publisher].filter(Boolean).join(' · '))}</span></div>`).join('') + '</div>' });
  }
  if (person.elections?.length) {
    const types = { 1: '대통령', 2: '국회의원', 3: '시·도지사', 4: '구·시·군의 장', 5: '시·도의원', 6: '구·시·군의원', 7: '국회의원 비례', 8: '광역 비례', 9: '기초 비례' };
    const rows = person.elections.slice(0, 30).map((r) => `<div class="arow"><time>${esc((r.sg || '').slice(0, 4))}</time><span class="arow-t">${esc(types[r.t] || '선거')}${r.w ? ' · ' + esc(r.w) : ''}</span><span class="arow-p">${esc([r.j, r.g ? '기호 ' + r.g : '', r.st].filter(Boolean).join(' · '))}</span></div>`).join('');
    out.push({ id: 's-election', title: '출마 이력', icon: 'building-bank', count: person.elections.length + '건', html:
      '<div class="rows">' + rows + '</div><p class="src">ⓘ 중앙선거관리위원회 후보자 정보(공공데이터포털)</p>' });
  }
  const presidentTerm = PRESIDENTS.has(person.name) && /제\d+대 대통령/.test(`${person.profile_summary || ''} ${person.summary || ''}`);
  if (presidentTerm) {
    out.push({ id: 's-approval', title: '지지율', icon: 'chart', count: '', html:
      `<p class="src"><a class="lnk" href="politics.html#pol-pres-heading">정치·여론</a>에서 역대 대통령의 취임 후 분기별 국정운영 평가(한국갤럽)를 같은 기준으로 겹쳐 볼 수 있습니다. 조사 기관별 값은 합치거나 평균내지 않습니다.</p>` });
  }
  if (person.assembly?.id && !presidentTerm) {
    out.push({ id: 's-politics', title: '정치·여론', icon: 'chart', count: '', html:
      '<p class="src"><a class="lnk" href="politics.html#pol-asm-heading">정치·여론</a>에서 의원별 대표발의·가결·표결과 재산을 다른 의원과 나란히 볼 수 있고, 대선 후보 적합도 조사에 이름이 오른 경우 기관별 수치도 함께 나옵니다.</p>' });
  }
  if (priv) out.push(priv);
  return out;
}

window.NB_CHRONICLE = { agendas, chronicle, field };
window.NB_PROSE = proseHtml;
window.NB_SITE = '렛츠피플';
window.NB_FAIL_TEXT = '인물을 찾을 수 없습니다';
window.NB_EXTRA = extraSections;
fillWorkPosters();
window.NB_HOME = 'people.html';
/* 프로필 묶음은 person.js가 부르지만, 이 모듈이 실행되는 즉시 같은 주소로 시작해 둔다.
   person.js(42KB)를 받는 동안 프로필 조각과 수반 파일이 먼저 도착하고, 나중에 person.js가
   부르면 이미 만든 약속을 그대로 돌려준다. */
let bundleId = null, bundlePromise = null;
async function buildBundle(id) {
  const loaded = await loadProfile(id);
  if (!loaded?.profile) return null;
  if (loaded.id !== id) history.replaceState(null, '', 'person.html?' + new URLSearchParams({ id: loaded.id }) + location.hash);
  return toBundle({ ...loaded.profile, id: loaded.id });
}
window.NB_BUNDLE = (rawId) => {
  const id = rawId || document.body.dataset.profileId;
  if (bundlePromise && bundleId === id) return bundlePromise;
  bundleId = id;
  bundlePromise = buildBundle(id);
  bundlePromise.catch(() => {});  /* person.js가 붙기 전 실패해도 미처리 거절로 시끄럽지 않게 */
  return bundlePromise;
};
{
  const earlyId = document.body.dataset.profileId || new URLSearchParams(location.search).get('id');
  if (earlyId) window.NB_BUNDLE(earlyId);
}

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

/* 로그인·로그아웃하면 같은 화면에서 비공개 원장이 열리거나 잠긴다. */
renderAccount(null, () => location.reload());
