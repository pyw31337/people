export function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

export function link(value, href, className) {
  const node = element('a', value, className);
  node.href = href;
  return node;
}

export function profileURL(id) {
  return 'person.html?' + new URLSearchParams({ id });
}

/** The relation atlas lives inside the person page (light canvas), anchored at #atlas. */
export function atlasURL(id) {
  return profileURL(id) + '#atlas';
}

export function directoryURL(params = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== '' && value != null && value !== false) query.set(key, value === true ? '1' : String(value));
  }
  const search = query.toString();
  return 'people.html' + (search ? '?' + search : '') + '#list';
}

export function searchURL(value) {
  return directoryURL({ q: value });
}

export function sourceLink(label, url, className) {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' ? link(label, parsed.href, className) : null;
  } catch {
    return null;
  }
}

export const validId = (id) => /^[a-zA-Z0-9_-]{1,90}$/.test(id || '');

export function bucket(id) {
  return (Array.from(id).reduce((acc, char) => acc + char.codePointAt(0), 0) % 64).toString(16).padStart(2, '0');
}

export const categoryClass = (code) => 'c-' + (code || 'public');

export const monogram = (name) => Array.from((name || '?').trim())[0] || '?';

export function normalize(value) {
  return String(value || '').normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();
}

/* Stroke icons drawn on a 24px grid (LDS: no emoji or glyph icons). */
const ICONS = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  star: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"/>',
  heart: '<path d="M12 20.2s-7.4-4.6-9.2-9.1C1.2 7.6 3.4 4.6 6.6 4.6c2 0 3.6 1.1 4.4 2.7.8-1.6 2.4-2.7 4.4-2.7 3.2 0 5.4 3 4.8 6.5-1.8 4.5-9.2 9.1-9.2 9.1z"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  person: '<circle cx="12" cy="8.5" r="4"/><path d="M4.5 20.5c1.4-3.9 4.2-5.8 7.5-5.8s6.1 1.9 7.5 5.8"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>'
};

export function icon(name, size = 18) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('width', size);
  svg.setAttribute('height', size);
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', 'icon');
  svg.innerHTML = ICONS[name] || '';
  return svg;
}

/* Every place a person is named shows this badge beside the name: the photo when
   the collection has one, otherwise the name's first letter as a monogram. */
export function avatar(name, photoURL, className = 'avatar') {
  const frame = element('span', null, className);
  frame.setAttribute('aria-hidden', 'true');
  frame.append(element('span', monogram(name), 'ini'));
  if (photoURL) {
    const img = element('img');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.addEventListener('error', () => img.remove(), { once: true });
    img.src = photoURL;
    frame.append(img);
  }
  return frame;
}

export function portrait(profile, className = 'portrait') {
  return avatar(profile.name, profile.photo_url, className);
}

export async function getJSON(path) {
  // 12초 제한 — 응답이 없으면 끝나지 않는 '불러오는 중' 대신 오류 안내로 넘어간다.
  const controller = typeof AbortController === 'function' ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), 12000) : 0;
  try {
    const response = await fetch(path, controller ? { signal: controller.signal } : undefined);
    if (!response.ok) throw new Error('Request failed: ' + response.status);
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

const shards = new Map();
const aliasShards = new Map();

/** Resolve a profile ID (following legacy/merged aliases) to { id, profile } or null. */
export async function loadProfile(lookup) {
  if (!validId(lookup)) return null;
  const shard = async (id) => {
    const key = bucket(id);
    if (!shards.has(key)) {
      shards.set(key, getJSON('data/profiles/' + key + '.json').catch((error) => {
        shards.delete(key);
        throw error;
      }));
    }
    return (await shards.get(key)).profiles;
  };
  let id = lookup;
  let profiles = await shard(id);
  if (!Object.hasOwn(profiles, id)) {
    // Merged IDs live in the alias shard of their own hash bucket, so an old
    // person.html?id=p-… link fetches one small file instead of the whole map.
    const key = bucket(id);
    if (!aliasShards.has(key)) {
      aliasShards.set(key, getJSON('data/profile-aliases/' + key + '.json').catch(() => ({})));
    }
    const aliases = await aliasShards.get(key);
    if (!Object.hasOwn(aliases, id)) return null;
    id = aliases[id];
    profiles = await shard(id);
  }
  return Object.hasOwn(profiles, id) ? { id, profile: profiles[id] } : null;
}

let clusterPromise;
export function loadClusters() {
  clusterPromise ??= getJSON('data/people_clusters.json').catch((error) => {
    clusterPromise = undefined;
    throw error;
  });
  return clusterPromise;
}

let groupPromise;
/** Members of a labelled group (연수원 기수, 학과, 국회 대수, 정당, 출생연도 …), excluding one person. */
export async function groupMembers(kind, label, exceptId) {
  groupPromise ??= getJSON('data/people_groups.json').catch((error) => {
    groupPromise = undefined;
    throw error;
  });
  const data = await groupPromise;
  const row = (data.kinds?.[kind] || []).find((item) => item.group === label);
  if (!row) return { members: [], total: 0 };
  return {
    members: row.members.filter((member) => member.id !== exceptId),
    total: row.count,
    relation: row.relation || '',
    periodCoverage: row.period_coverage || 0,
    overlapPairs: row.overlap_pairs || 0
  };
}

/** Members of the named alumni or regional cluster, excluding one person. */
export async function clusterMembers(kind, names, exceptId) {
  const data = await loadClusters();
  const byName = new Map(data[kind === 'school' ? 'alumni_clusters' : 'regional_clusters'].map((c) => [c.cluster, c]));
  const out = new Map();
  let total = 0;
  for (const name of names) {
    const cluster = byName.get(name);
    if (!cluster) continue;
    total += cluster.count;
    for (const member of cluster.members) if (member.id !== exceptId) out.set(member.id, member);
  }
  return { members: [...out.values()], total };
}

/* Watchlist is a per-viewer convenience kept in this browser only. */
const WATCH_KEY = 'lets-people.watch.v1';
export function readWatch() {
  try {
    const rows = JSON.parse(localStorage.getItem(WATCH_KEY) || '[]');
    return Array.isArray(rows) ? rows.filter((row) => validId(row?.id) && typeof row.name === 'string').slice(0, 50) : [];
  } catch {
    return [];
  }
}
export function toggleWatch(person) {
  const rows = readWatch();
  const index = rows.findIndex((row) => row.id === person.id);
  if (index >= 0) rows.splice(index, 1);
  else rows.unshift({
    id: person.id, name: person.name, note: person.description || person.category_kr || '',
    photo: person.photo || person.photo_url || ''
  });
  try {
    localStorage.setItem(WATCH_KEY, JSON.stringify(rows));
  } catch {
    /* Storage can be unavailable (private mode); the button still reflects this page view. */
  }
  syncAccountWatch(person, index < 0);
  return index < 0;
}
export function removeWatch(id) {
  const rows = readWatch().filter((row) => row.id !== id);
  try {
    localStorage.setItem(WATCH_KEY, JSON.stringify(rows));
  } catch { /* ignore */ }
  syncAccountWatch({ id }, false);
  return rows;
}

/* 좋아요(♥)는 이 기기에 저장하고, 로그인 상태면 렛츠 통합 계정 좋아요(app:people, /me/likes)에도
   남긴다. 마이페이지와 다른 기기가 같은 목록을 이어받는다. 취향(👍/👎)은 따로 표시한다. */
function syncAccountWatch(person, on) {
  const A = window.LetsAuth;
  if (!A || !A.token || !person || !person.id) return;
  try {
    A.setLike('p:' + person.id, on ? 1 : 0, {
      title: person.name || person.id,
      subtitle: [person.category_kr || person.category || '', person.primary_org || person.org || ''].filter(Boolean).join(' · '),
      image_url: person.photo || person.photo_url || '',
      target_url: canonicalProfileURL(person)
    });
  } catch { /* 오프라인 */ }
}

// 다른 기기·마이페이지에서 누른 좋아요를 이 기기 목록에 합친다.
export function mergeAccountWatch() {
  const A = window.LetsAuth;
  if (!A || !A.token || !A.likes) return false;
  const rows = readWatch();
  let changed = false;
  for (const key of Object.keys(A.likes)) {
    if (key.indexOf('people:p:') !== 0) continue;
    const id = key.slice(9);
    if (!validId(id) || rows.some((row) => row.id === id)) continue;
    const meta = A.likes[key] || {};
    rows.unshift({ id, name: meta.title || id, note: meta.subtitle || '', photo: meta.image_url || '' });
    changed = true;
  }
  if (changed) {
    try { localStorage.setItem(WATCH_KEY, JSON.stringify(rows.slice(0, 50))); } catch { /* ignore */ }
    window.dispatchEvent(new CustomEvent('lets-watch-merged'));
  }
  return changed;
}

(function hookAccountWatch() {
  const A = window.LetsAuth;
  if (!A) return;
  const sync = () => mergeAccountWatch();
  A.on('ready', sync);
  A.on('auth', sync);
  A.on('likes', sync);
})();

export function workURL(id) {
  return 'work/' + encodeURIComponent(id) + '/';
}

export function workButton(work) {
  const button = element('button', work.buttonLabel || work.title, 'text-button');
  button.type = 'button';
  button.addEventListener('click', () => openWorkDialog(work, button));
  return button;
}

const workDialog = document.getElementById('work-dialog');
let workTrigger;
let workRequest = 0;
if (workDialog) {
  workDialog.querySelector('.close-dialog').addEventListener('click', () => workDialog.close());
  workDialog.addEventListener('close', () => workTrigger?.focus());
  workDialog.addEventListener('click', (event) => {
    if (event.target !== workDialog) return;
    const rect = workDialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) {
      workDialog.close();
    }
  });
}

export async function openWorkDialog(work, trigger) {
  const dialog = document.getElementById('work-dialog');
  const area = document.getElementById('work-content');
  if (!dialog || !area) return;
  workTrigger = trigger;
  const request = ++workRequest;
  const heading = element('h2', work.title);
  heading.id = 'work-title';
  area.replaceChildren(heading, element('p', '작품 정보를 불러오는 중입니다.', 'quiet'));
  if (!dialog.open) dialog.showModal();
  trigger?.blur();

  try {
    const data = await getJSON('data/works/' + encodeURIComponent(work.id) + '.json');
    if (request !== workRequest || !dialog.open) return;
    const credits = element('ul', null, 'line-list credits');
    for (const credit of data.credits) {
      const item = element('li');
      item.append(avatar(credit.name, credit.photo), link(credit.name, profileURL(credit.id)), element('span', credit.role, 'quiet'));
      credits.append(item);
    }
    area.replaceChildren(heading, element('p', [data.type, data.year, data.title_en].filter(Boolean).join(' · '), 'quiet'), credits);
    const source = sourceLink(data.source + ' 작품 원문', data.source_url);
    const footer = element('p');
    footer.append(link('작품 상세페이지', workURL(work.id), 'inline-link'));
    if (source) footer.append(' · ', source);
    area.append(footer);
  } catch {
    if (request === workRequest) area.replaceChildren(heading, element('p', '작품 정보를 불러오지 못했습니다. 닫고 다시 열어 주세요.'));
  }
}

/* ── Let's People account (private API) ─────────────────────────────
   Sign-in is a Let's People-only Google login checked against an allowlist
   on the private API. The session token lives in this browser only. */
const SESSION_KEY = 'lets-people.session.v1';
let sitePromise;
export function loadSite() {
  sitePromise ??= getJSON('data/site.json').catch((error) => {
    sitePromise = undefined;
    throw error;
  });
  return sitePromise;
}
async function privateApi() {
  try {
    const api = (await loadSite()).private_api;
    return typeof api === 'string' && api.startsWith('https://') ? api : '';
  } catch {
    return '';
  }
}
function readToken() {
  try { return localStorage.getItem(SESSION_KEY) || ''; } catch { return ''; }
}
function writeToken(value) {
  try {
    if (value) localStorage.setItem(SESSION_KEY, value);
    else localStorage.removeItem(SESSION_KEY);
  } catch { /* private mode: the session lasts for this page only */ }
}
let memoryToken = '';
let loginError = '';

/** Pick up the token or error the API put in the URL fragment after sign-in. */
export function consumeLoginFragment() {
  const hash = new URLSearchParams(location.hash.slice(1));
  if (!hash.has('lpt') && !hash.has('lpe')) return;
  if (hash.get('lpt')) {
    memoryToken = hash.get('lpt');
    writeToken(memoryToken);
  }
  loginError = hash.get('lpe') || '';
  history.replaceState(null, '', location.pathname + location.search);
}

export async function privateFetch(path, init = {}) {
  const api = await privateApi();
  const token = memoryToken || readToken();
  if (!api || !token) return null;
  const response = await fetch(api + path, { ...init, headers: { ...(init.headers || {}), Authorization: 'Bearer ' + token } });
  if (response.status === 401) {
    memoryToken = '';
    writeToken('');
    return null;
  }
  if (!response.ok) throw new Error('Private API ' + response.status);
  return response.json();
}

/** Render the sign-in control into the masthead; resolves to the signed-in email or ''. */
export async function renderAccount(container, onChange) {
  const api = await privateApi();
  if (!container || !api) return '';
  container.hidden = false;
  let email = '';
  try {
    email = (await privateFetch('/me'))?.email || '';
  } catch {
    email = '';
  }
  container.replaceChildren();
  if (email) {
    const who = element('span', email, 'account-email');
    const out = element('button', '로그아웃', 'account-button');
    out.type = 'button';
    out.addEventListener('click', async () => {
      try { await privateFetch('/logout', { method: 'POST' }); } catch { /* the token is dropped either way */ }
      memoryToken = '';
      writeToken('');
      renderAccount(container, onChange);
      onChange?.('');
    });
    const badge = element('span', null, 'account-badge');
    badge.append(icon('lock', 14), '전체 열람');
    container.append(badge, who, out);
  } else {
    const login = element('button', null, 'account-button primary-outline');
    login.type = 'button';
    // 머리말에는 통합 계정의 [로그인]이 이미 있다 — 이 버튼은 비공개 기록(전체 열람)용임을 이름으로 구분한다.
    login.setAttribute('aria-label', '전체 열람 로그인(비공개 기록)');
    login.append(icon('lock', 16), '전체 열람');
    login.addEventListener('click', () => {
      location.href = api + '/auth/google/start?' + new URLSearchParams({ ret: location.href.split('#')[0] });
    });
    container.append(login);
    if (loginError) {
      const msg = loginError === 'not_allowed' ? '이 계정은 열람 허용 목록에 없습니다.' : '로그인을 마치지 못했습니다. 다시 시도해 주세요.';
      container.append(element('span', msg, 'account-error'));
      loginError = '';
    }
  }
  return email;
}

const PROPERTY = {
  birth_date: 'P569', birth_places: 'P19', educations: 'P69', occupations: 'P106',
  primary_org: 'P108', awards: 'P166', father: 'P22', mother: 'P25', spouse: 'P26',
  positions: 'P39', party: 'P102', affiliations: 'P108', teams: 'P54', website: 'P856',
  sibling: 'P3373', child: 'P40'
};

/** "2022–2024", "2025–", "–2021"; empty when no year is known. */
export function periodText(start, end) {
  if (!start && !end) return '';
  return (start || '') + '–' + (end || '');
}

const SOURCE_KIND = {
  institution: '기관 기록', self: '본인 등록', secondary: '2차 자료', original: '수집 원천'
};

export function evidenceFor(person, field, value) {
  const verified = (person.field_evidence || []).filter((item) => item.field === field && (!item.value || item.value === value));
  if (verified.length) return verified;
  const url = person.source_url || person.wikipedia_url;
  if (!url) return [];
  const wikidata = url.startsWith('https://www.wikidata.org/wiki/');
  const property = wikidata && person.source === 'wikidata_sparql' && PROPERTY[field];
  return [{
    url: property ? url + '#' + property : url,
    publisher: wikidata ? '위키데이터' : '수집 원천 문서',
    kind: wikidata || url.includes('wikipedia.org') ? 'secondary' : 'original',
    observed_at: person.observed_at
  }];
}

export function correctionLink(person, field, value = '') {
  const url = new URL('https://github.com/pyw31337/people/issues/new');
  url.search = new URLSearchParams({
    title: '[정보 정정] ' + person.name + ' · ' + field,
    body: [
      '공개 인물 ID ' + person.id,
      '프로필 ' + canonicalProfileURL(person),
      '항목 ' + field,
      value ? '현재 표시 ' + value : '',
      '', '수정할 내용', '', '공개 원문 링크'
    ].join('\n')
  }).toString();
  return link('정정 요청', url.href, 'correction-link');
}

export function canonicalProfileURL(person) {
  const base = document.querySelector('meta[name=people-site-root]')?.content || 'https://pyw31337.github.io/people/';
  return new URL(person.static_profile ? 'person/' + person.id + '/' : profileURL(person.id), base).href;
}

/** ⓘ button whose text appears as a tooltip on hover, keyboard focus, or tap. */
export function infoTip(text, label = '설명') {
  const wrap = element('span', null, 'info-tip');
  const button = element('button', 'i', 'info-tip-btn');
  button.type = 'button';
  button.setAttribute('aria-label', label + ': ' + text);
  const bubble = element('span', text, 'info-tip-bubble');
  bubble.setAttribute('role', 'tooltip');
  button.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopPropagation();
    const open = !wrap.classList.contains('open');
    document.querySelectorAll('.info-tip.open').forEach((node) => node.classList.remove('open'));
    wrap.classList.toggle('open', open);
  });
  wrap.append(button, bubble);
  return wrap;
}
if (typeof document !== 'undefined') {
  document.addEventListener('click', () => document.querySelectorAll('.info-tip.open').forEach((node) => node.classList.remove('open')));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') document.querySelectorAll('.info-tip.open').forEach((node) => node.classList.remove('open'));
  });
}

export function evidenceBlock(person, label, value, records) {
  const details = element('details', null, 'field-evidence');
  const summary = element('summary', 'i', 'info-tip-btn');
  summary.title = records.length ? '근거 보기' : '근거 미등록';
  summary.setAttribute('aria-label', summary.title);
  details.append(summary);
  const list = element('ul', null, 'line-list');
  for (const entry of records) {
    const item = element('li');
    const source = sourceLink(entry.publisher + ' 원문', entry.url);
    if (source) item.append(source);
    const metadata = [
      SOURCE_KIND[entry.kind], entry.period,
      entry.checked_at && '확인일 ' + entry.checked_at,
      !entry.checked_at && entry.observed_at && '수집일 ' + String(entry.observed_at).slice(0, 10)
    ].filter(Boolean);
    if (metadata.length) item.append(element('span', metadata.join(' · '), 'quiet'));
    list.append(item);
  }
  if (records.length) details.append(list);
  details.append(correctionLink(person, label, value));
  return details;
}
