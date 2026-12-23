/* Person page on the NewsBoard design standard.
   The ledger is Let's People's: every field the ledger has wins. Parts it does not hold yet
   (news bundle, dated photos, relations, parliament id) are filled from NewsBoard's published
   bundle and are marked for migration into the ledger. */
import { fillWorkPosters } from './people-film.js';
import { getJSON, ldsDate, loadProfile, privateFetch, privateStats, renderAccount, skel } from './people-common.js';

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
  const news = (await newsBundle(person.id)) || {};
  const bio = await bioEvents(person.id);
  const history = await getJSON('data/history/' + encodeURIComponent(person.id) + '.json').catch(() => null);
  const ev = events(history);
  const relMerge = mergeRel(person, news);
  const own = {
    id: person.id, n: person.name, k: person.category_kr, rt: person.role_tags, o: person.primary_role || person.primary_org || '',
    d: person.description || '', b: year(person.birth_date) ? Number(year(person.birth_date)) : undefined,
    dd: year(person.death_date) ? Number(year(person.death_date)) : undefined, bp: (person.birth_places || [])[0],
    ph: person.photo_url ? { u: absolute(person.photo_url), s: absolute(person.photo_url), src: person.source_url || '',
      lic: person.photo_credit?.license || '', by: person.photo_credit?.author || '', o: 'wm' } : undefined,
    src: { wd: person.id.startsWith('wd-') ? 'https://www.wikidata.org/wiki/' + person.id.slice(3) : undefined,
      wiki: person.wikipedia_url || undefined, site: person.source_url || undefined },
    car: career(person, knownKeys(news.car)), ev: (() => { const all = mergeEvents(mergeEvents(Array.isArray(news.ev) ? news.ev : [], ev), bio); return all.length ? all : undefined; })(), wk: workRows(person),
    rel: relMerge.rel, L: relMerge.labels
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
    for (const r of (a.committee_careers || []).slice(0, 12)) rows.push(arow((r.start || '').slice(0, 7), esc(r.title), r.end ? '~ ' + r.end.slice(0, 7) : '현재'));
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
  const timeline = (career.timeline || []).slice(0, 12);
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

const SCHOOL_LEVEL = (name) => /(초등학교|국민학교|보통학교|elementary|primary school)/i.test(name) ? '초등학교'
  : /(중학교|junior high|middle school)/i.test(name) ? '중학교'
  : /(고등학교|검정고시|high school|secondary school|preparatory|grammar school|gymnasium|lyc[eé]e)/i.test(name) ? '고등학교'
  : /(대학원|석사|박사|\bgraduate|school of (management|business|law|medicine|public|government|international)|business school|law school|medical school|\bMBA\b)/i.test(name) ? '대학원'
  : /\bacademy\b/i.test(name) ? ''   // 사관학교·예술학교·정부 연수원·고등학교가 모두 Academy 라 이름만으로 학제를 가릴 수 없다
  : '대학교';
/* 기간은 [시작, 끝] 자리를 지킨다. 한쪽만 있을 때 비어 있는 쪽을 ‘현재’로 채우지 않는다(위키데이터는 졸업 연도만 있는 경우가 많다). */
const spanText = (span, current) => {
  const [start, end] = (Array.isArray(span) ? span : []).map((v) => v || '');
  if (!start && !end) return current ? '현 소속' : '';
  if (start && end) return start + '~' + end;
  if (end) return '~' + end;
  return start + '~' + (current ? '현재' : '');
};
const orgLink = (person, name) => {
  const id = person.org_links?.[name];
  return id ? `<a class="lnk" href="org.html?id=${encodeURIComponent(id)}">${esc(name)}</a>` : esc(name);
};

/* 학력 — 학교 이름만 있던 기록에 학제(만 6세 다음 해 3월 입학)로 계산한 기간을 ‘(추산)’으로 붙인다. */
function educationSection(person) {
  const rows = (person.educations || []).map((name) => ({
    name,
    span: person.edu_periods?.[name],
    estimated: (person.edu_estimated || []).includes(name)
  })).filter((row) => row.span || row.estimated);
  if (!rows.length) return null;
  const html = '<div class="rows">' + rows.map((row) => `<div class="arow"><time>${esc(spanText(row.span))}${row.estimated ? ' <small>(추산)</small>' : ''}</time>` +
    `<span class="arow-t">${esc(row.name)}</span><span class="arow-p">${esc([SCHOOL_LEVEL(row.name), row.estimated && '학제 추산'].filter(Boolean).join(' · '))}</span></div>`).join('') + '</div>' +
    '<p class="src">ⓘ 초·중·고 기간은 출생연도와 대한민국 학제(만 6세 다음 해 3월 입학, 초 6년·중 3년·고 3년)로 계산한 추산입니다. ' +
    '대학·대학원은 재수·삼수 등 변수가 있어 원문에 기간이 있을 때만 표시합니다.</p>';
  return { id: 's-education', title: '학력', icon: 'school', count: rows.length + '곳', html };
}

/* 소속사 — 연예 기획사·음반사. 위키백과 인포박스의 현재 소속사와 경력 절의 이적 기록. */
function agencySection(person) {
  const rows = person.agencies || [];
  if (!rows.length) return null;
  const ordered = [...rows].sort((a, b) => (b.current ? 1 : 0) - (a.current ? 1 : 0) || String(b.start || '').localeCompare(String(a.start || '')));
  const html = '<div class="rows">' + ordered.map((row) => `<div class="arow"><time>${esc(row.start ? row.start + '~' : '')}${row.current ? '<small>현 소속</small>' : ''}</time>` +
    `<span class="arow-t">${orgLink(person, row.name)}</span><span class="arow-p">${esc(row.role || '소속')}</span></div>`).join('') + '</div>' +
    '<p class="src">ⓘ 한국어 위키백과 인포박스·경력 절에서 읽은 소속 기록입니다. 문서에 연도가 없는 소속은 기간을 비워 두었습니다.</p>';
  return { id: 's-agency', title: '소속사 이력', icon: 'briefcase', count: rows.length + '곳', html };
}

/* 소속·경력 — 고용주·팀·단체·음반사와 경력 절의 연도별 줄. 조직 이름은 기업·단체 화면으로 이어진다. */
function affiliationSection(person) {
  const parts = [];
  const affiliations = person.affiliations || [];
  if (affiliations.length) {
    parts.push('<h3>직장·소속</h3><div class="rows">' + affiliations.map((row) => `<div class="arow"><time>${esc(spanText([row.start, row.end], !row.end))}</time>` +
      `<span class="arow-t">${orgLink(person, row.org || '')}</span><span class="arow-p">${esc(row.detail || '')}</span></div>`).join('') + '</div>');
  }
  const groups = [['teams', '소속 팀'], ['member_of', '소속 단체'], ['record_labels', '음반사']];
  for (const [field, label] of groups) {
    const rows = person[field] || [];
    if (!rows.length) continue;
    parts.push(`<h3>${label}</h3><div class="rows">` + rows.map((row) => {
      const name = typeof row === 'string' ? row : row.name;
      return `<div class="arow"><time>${esc(spanText([row.start, row.end], false))}</time><span class="arow-t">${orgLink(person, name)}</span></div>`;
    }).join('') + '</div>');
  }
  const timeline = person.career_timeline || [];
  if (timeline.length) {
    parts.push('<h3>경력 기록</h3><div class="rows">' + timeline.map((row) => {
      const view = row.start ? periodView({ sy: +row.start, sm: row.start_month || 0, ey: row.end ? +row.end : 0, em: row.end_month || 0, open: !!row.open }) : { when: '', note: '', prefix: '' };
      return `<div class="arow"><time>${esc(view.when)}</time><span class="arow-t">${esc(view.prefix + row.label)}</span>${view.note ? `<span class="arow-p">${esc(view.note)}</span>` : ''}</div>`;
    }).join('') + '</div>');
  }
  if (!parts.length) return null;
  parts.push('<p class="src">ⓘ 위키데이터 고용주·직위·소속 팀과 위키백과 경력 절에서 읽은 기록입니다.</p>');
  return { id: 's-affiliation', title: '소속·경력', icon: 'building', count: '', html: parts.join('') };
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
      /* 로그인은 되어 있는데 비공개 API가 거절한 경우: 허용 목록에 없거나, 구글이 연결되지 않은 계정이다. 잠금 문구로 오해하게 두지 않는다. */
      return { id: 's-private', title: '비공개 원장', icon: 'spy', count: held ? '원장 전체 ' + Number(held).toLocaleString('ko-KR') + '건' : '', html:
        `<p class="src">${lock}<b>로그인은 되어 있지만 이 계정으로는 비공개 원장을 열 수 없습니다.</b> 구글로 연결된 허용 계정만 볼 수 있습니다. 마이페이지에서 구글 계정을 연결했는지, 그 이메일이 허용 목록에 있는지 확인해 주세요.</p>` };
    }
    return { id: 's-private', title: '비공개 원장', icon: 'spy', count: held ? '원장 전체 ' + Number(held).toLocaleString('ko-KR') + '건' : '', html:
      `<p class="src">${lock}<b>비공개</b> · 재산 · 범죄 · 체납 · 가족 원장은 로그인하면 볼 수 있는 정보입니다. 머리말의 [로그인]으로 들어오시면 같은 자리에 표시됩니다.</p>` };
  }
  const facts = data.facts || {};
  const parts = [];
  if ((facts.asset || []).length) {
    parts.push('<h3>재산 · 가족별 신고 내역</h3><div class="rows">' + facts.asset.map((r) => `<div class="arow"><time>${esc(r.rel || '본인')}</time><span class="arow-t">${esc([r.year ? r.year + '년 신고' : '', ...(r.assets || [])].filter(Boolean).join(' · '))}</span></div>`).join('') + '</div>');
  }
  for (const [key, title, fields] of PRIVATE_FIELDS) {
    const rows = facts[key] || [];
    if (!rows.length) continue;
    parts.push(`<h3>${title}</h3><div class="rows">` + rows.map((r) => `<div class="arow"><time>${esc(r[fields[0][0]] || '')}</time><span class="arow-t">${esc(fields.slice(1).map(([k, l]) => (r[k] ? l + ' ' + r[k] : '')).filter(Boolean).join(' · '))}</span></div>`).join('') + '</div>');
  }
  if (!parts.length) parts.push('<p class="src">이 인물의 재산·범죄·체납 기록은 비공개 원장에도 없습니다.</p>');
  const privateTotal = Object.values(facts).reduce((s, v) => s + (Array.isArray(v) ? v.length : 0), 0);
  return { id: 's-private', title: '비공개 원장', icon: 'spy', count: privateTotal ? privateTotal.toLocaleString('ko-KR') + '건' : '0건', html: parts.join('') };
}

const PRESIDENTS = new Set(['노태우', '김영삼', '김대중', '노무현', '이명박', '박근혜', '문재인', '윤석열', '이재명']);

/* 연도별 사진: data/portrait_archive/<id>.json(scripts/collect_portrait_archive.py). 위키미디어 공용의 자유 이용 사진 가운데 촬영 연도가 확인된 것만, 연도당 1장.
   고해상도 WebP 원본은 R2(letspeople-portraits)에 보관하고 이 화면은 공용 원본 쪽 크기 조절 주소로 보여 준다. 출처·이용 허락을 사진마다 적는다. */
async function portraitSection(person) {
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

/* 사망 당시 보도(왜·언제·어떻게)와 화제도 높았던 보도 타임라인: data/news_history/<id>.json(scripts/collect_person_news_history.py).
   사인은 제목에 실제로 쓰인 표현만 센다. 화제도는 같은 사건을 다룬 서로 다른 언론사 수다. 본문은 담지 않고 원문 링크로 잇는다. */
async function newsHistorySection(person) {
  const doc = await getJSON('data/news_history/' + encodeURIComponent(String(person.id).replace(/^wd:/, 'wd-')) + '.json').catch(() => null);
  if (!doc || (!doc.death?.items?.length && !doc.hot?.length)) return null;
  const date = (d) => String(d || '').replace(/-/g, '.');
  const row = (r, extra) => `<div class="arow"><time>${esc(date(r.d))}</time><span class="arow-t">${anchor(r.title, r.url)}</span><span class="arow-p">${esc([r.press, extra].filter(Boolean).join(' · '))}</span></div>`;
  const parts = [];
  if (doc.death?.items?.length) {
    const causes = (doc.death.causes || []).map((c) => `<span class="tag">${esc(c.label)} ${c.titles}건</span>`).join(' ');
    parts.push(`<div class="reg"><h3 class="sub-t">사망 당시 보도 <small>${esc(date(doc.death.date))}</small></h3>` +
      (causes ? `<p class="src">보도 제목에 쓰인 사인 표현: ${causes}</p>` : '<p class="src">제목에서 사인 표현을 찾지 못했습니다. 원문을 확인해 주세요.</p>') +
      '<div class="rows">' + doc.death.items.map((r) => row(r)).join('') + '</div></div>');
  }
  if (doc.hot?.length) {
    parts.push('<div class="reg"><h3 class="sub-t">화제가 컸던 보도 <small>기간별로 가장 많은 언론사가 다룬 사건</small></h3><div class="rows">' +
      doc.hot.map((r) => row(r, `${r.heat}개 언론사`)).join('') + '</div></div>');
  }
  parts.push('<p class="src">ⓘ 구글뉴스 기간 검색에서 모은 제목·언론사·날짜입니다. 사인 표현은 제목에 쓰인 말을 센 것으로 사실 확인이 아니며, 화제도는 같은 사건을 낸 언론사 수입니다. 기준일 ' + esc(date(doc.checked)) + '</p>');
  return { id: 's-newshist', title: doc.death?.items?.length ? '사망 경위 · 화제 보도' : '화제가 컸던 보도', icon: 'history', count: (doc.hot?.length || 0) + (doc.death?.items?.length || 0) + '건', html: parts.join('') };
}

/* 댓글 반응: data/comments/<id>.json(scripts/collect_person_comments.py)을 모아 성별·연령·어조·베스트 댓글로 보여 준다.
   성별·연령은 네이버가 공개한 댓글 참여자 통계, 어조는 단어 기반 추정이며 인물에 대한 찬반이 아니다. 순위·평균 점수를 매기지 않는다. */
async function commentsSection(person) {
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
  for (const section of [educationSection(person), agencySection(person), affiliationSection(person)]) {
    if (section) out.push(section);
  }
  const official = officialSections(person);
  out.push(...official);
  const portraits = await portraitSection(person);
  if (portraits) out.push(portraits);
  const newsHist = await newsHistorySection(person);
  if (newsHist) out.push(newsHist);
  const comments = await commentsSection(person);
  if (comments) out.push(comments);
  if (person.activities?.length) {
    const rows = [...person.activities].sort((a, b) => String(b.date).localeCompare(String(a.date)));
    out.push({ id: 's-activity', title: '의정활동', icon: 'building-bank', count: rows.length + '건', html:
      '<div class="rows">' + rows.slice(0, 40).map((r) => `<div class="arow"><time>${esc(r.date || '')}</time><span class="arow-t">${anchor(r.title, r.url)}</span><span class="arow-p">${esc([r.role, r.status, r.publisher].filter(Boolean).join(' · '))}</span></div>`).join('') + '</div>' });
  }
  const credits = (person.notable_works || []).filter((w) => w.role);
  if (person.tmdb_id && credits.length) {
    const rows = credits.slice(0, 20).map((w) => `<div class="arow"><time>${esc(w.year || '')}</time><span class="arow-t">${esc(w.title)}</span><span class="arow-p">${esc(w.role)}</span></div>`).join('');
    out.push({ id: 's-tmdb', title: '출연·연출 작품', icon: 'movie', count: credits.length + '건', html:
      '<div class="rows">' + rows + '</div><p class="src">ⓘ 작품 정보 출처: TMDB. 이 제품은 TMDB API를 사용하지만 TMDB의 보증을 받지 않습니다.</p>' });
  }
  if (person.elections?.length) {
    const types = { 1: '대통령', 2: '국회의원', 3: '시·도지사', 4: '구·시·군의 장', 5: '시·도의원', 6: '구·시·군의원', 7: '국회의원 비례', 8: '광역 비례', 9: '기초 비례' };
    const rows = person.elections.slice(0, 12).map((r) => `<div class="arow"><time>${esc((r.sg || '').slice(0, 4))}</time><span class="arow-t">${esc(types[r.t] || '선거')}${r.w ? ' · ' + esc(r.w) : ''}</span><span class="arow-p">${esc([r.j, r.g ? '기호 ' + r.g : '', r.st].filter(Boolean).join(' · '))}</span></div>`).join('');
    out.push({ id: 's-election', title: '출마 이력', icon: 'building-bank', count: person.elections.length + '건', html:
      '<div class="rows">' + rows + '</div><p class="src">ⓘ 중앙선거관리위원회 후보자 정보(공공데이터포털)</p>' });
  }
  if (person.kmdb_films?.length) {
    const rows = person.kmdb_films.slice(0, 20).map((w) => `<div class="arow"><time>${esc(w.year || '')}</time><span class="arow-t">${esc(w.title)}</span><span class="arow-p">${esc(w.role)}</span></div>`).join('');
    out.push({ id: 's-kmdb', title: '한국영화 작품', icon: 'movie', count: person.kmdb_films.length + '건', html:
      '<div class="rows">' + rows + '</div><p class="src">ⓘ 한국영상자료원 한국영화데이터베이스(KMDb)</p>' });
  }
  if (person.wiki && (person.wiki.s || person.wiki.x)) {
    const w = person.wiki, names = { career: '경력', edu: '학력', award: '수상', work: '작품' };
    const lists = Object.entries(w.x || {}).map(([k, items]) => `<div class="arow"><time>${esc(names[k] || k)}</time><span class="arow-t">${itemLines(items)}</span></div>`).join('');
    out.push({ id: 's-wiki', title: '위키백과 요약', icon: 'book', count: '', html:
      proseHtml(w.s) + (lists ? '<div class="rows">' + lists + '</div>' : '') +
      `<p class="src">ⓘ ${anchor('한국어 위키백과', w.url)} 문서에서 추린 사실 · CC BY-SA 4.0</p>` });
  }
  if (B._history?.records?.length) {
    const rows = B._history.records;
    out.push({ id: 's-timeline', title: '기록 타임라인', icon: 'history', count: rows.length + '건', html:
      '<div class="rows">' + rows.slice(0, 60).map((r) => `<div class="arow"><time>${esc(r.start || r.date || '')}</time><span class="arow-t">${esc(r.title)}</span><span class="arow-p">${(r.sources || []).slice(0, 2).map((src) => anchor(src.publisher || '출처', src.url)).join(' · ')}</span></div>`).join('') + '</div>' });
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
  out.push(await privateSection(person));
  return out;
}

window.NB_SITE = '렛츠피플';
window.NB_FAIL_TEXT = '인물을 찾을 수 없습니다';
window.NB_EXTRA = extraSections;
fillWorkPosters();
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

/* 로그인·로그아웃하면 같은 화면에서 비공개 원장이 열리거나 잠긴다. */
renderAccount(null, () => location.reload());
