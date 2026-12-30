import { UNKNOWN_NAME, displayName, personRole } from './people-format.js';

export function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

/* ── LDS v5.9 §32 마이크로인터랙션 ─────────────────────────────────────
   애니메이션 CSS/JS는 서비스에 복제하지 않고 공용 SDK(window.LDSMotion)만 부른다.
   SDK(lds-motion.js)는 lets-auth.js가 뒤늦게 싣기 때문에 whenMotion 재시도로 기다린다. */
export const motion = () => window.LDSMotion || window.LdsMotion || null;
const motionWaiters = [];
let motionTimer = 0;
export function whenMotion(fn) {
  const m = motion();
  if (m) { try { return fn(m); } catch (e) { /* SDK 오류는 화면을 막지 않는다 */ } return; }
  motionWaiters.push(fn);
  if (motionTimer) return;
  let tries = 0;
  motionTimer = setInterval(() => {
    const mm = motion();
    if (mm || ++tries > 100) {
      clearInterval(motionTimer); motionTimer = 0;
      if (!mm) { motionWaiters.length = 0; return; }
      motionWaiters.splice(0).forEach((f) => { try { f(mm); } catch (e) { /* noop */ } });
    }
  }, 60);
}
/* 32-1 하트 터뜨리기 — 좋아요가 새로 켜질 때만 부른다(끄기 클릭에서는 터뜨리지 않는다). */
export function heartFor(el, opts) {
  if (!el) return;
  whenMotion((m) => { if (m.heartBurst) m.heartBurst(el, opts || { size: 64 }); });
}
/* 32-2 그 자리에서 펼치기 — 누른 항목의 자리에서 상세·시트가 이어서 펼쳐진다. */
export function flipOpen(source, update, opts = {}) {
  const m = motion();
  if (m && m.expandInPlace && source && source.getBoundingClientRect) {
    try { return m.expandInPlace(source, update, opts); } catch (e) { /* SDK 오류 시 바로 연다 */ }
  }
  return Promise.resolve().then(update);
}
/* 32-5 숫자 굴리기 — [data-roll] 자리의 숫자를 0에서 목표값으로 굴린다. */
export function rollNumbers(root = document) {
  if (!root || !root.querySelectorAll) return;
  whenMotion((m) => {
    if (!m.rollNumber) return;
    root.querySelectorAll('[data-roll]').forEach((el) => {
      if (el.dataset.rolled) return;
      el.dataset.rolled = '1';
      const to = el.getAttribute('data-roll');
      if (to == null || to === '' || !/\d/.test(to)) return;
      el.textContent = '0';
      m.rollNumber(el, to);
    });
  });
}
/* 같은 자리의 숫자가 바뀔 때 — 이전 값에서 새 값으로 굴린다. */
export function rollTo(el, text) {
  if (!el) return;
  const value = String(text);
  whenMotion((m) => {
    if (!m.rollNumber) { el.textContent = value; return; }
    if (!el.__ldsRollInit) { el.__ldsRollInit = 1; el.textContent = '0'; }
    m.rollNumber(el, value);
  });
}
/* 32-6 뼈대 먼저 보이기 — 공용 .lds-skeleton 그룹 마크업 */
export function skel(rows = 4, opts = {}) {
  const parts = [];
  if (opts.title !== false) parts.push('<span class="lds-skeleton lds-skeleton--title" aria-hidden="true"></span>');
  if (opts.avatar) parts.push('<span class="lds-skeleton lds-skeleton--avatar" aria-hidden="true"></span>');
  if (opts.block) parts.push('<span class="lds-skeleton lds-skeleton--block" aria-hidden="true"></span>');
  for (let i = 0; i < rows; i++) parts.push('<span class="lds-skeleton lds-skeleton--text" aria-hidden="true"></span>');
  return '<div class="lds-skeleton-group" aria-busy="true" aria-label="불러오는 중">' + parts.join('') + '</div>';
}
export function skelList(rows = 4) {
  return Array.from({ length: rows }, () => '<li class="lds-skel-li" aria-hidden="true">' + skel(2, { title: false }) + '</li>').join('');
}
/* 32-7 당기면 늘어나기 — 문서 스크롤 맨 위에서 당기면 onRefresh() */
export function bindPullDoc(onRefresh, threshold = 64) {
  whenMotion((m) => {
    const el = document.documentElement;
    if (!el || !m.bindPull || el.__ldsPullBound) return;
    m.bindPull(el, { threshold, content: el, onRefresh });
  });
}
export function bindPullEl(el, onRefresh, threshold = 64) {
  if (!el) return;
  whenMotion((m) => {
    if (!m.bindPull || el.__ldsPullBound) return;
    el.classList.add('lds-pull__content');
    el.setAttribute('data-lds-pull', String(threshold));
    m.bindPull(el, { threshold, content: el, onRefresh });
  });
}
/* 32-4 흔들어 알리기 */
export function shakeEl(el) {
  if (el) whenMotion((m) => { if (m.shake) m.shake(el); });
}
/* 32-8 버튼 안 로딩 · 32-9 체크로 끝내기 */
export function btnLoading(btn, on) {
  if (btn) whenMotion((m) => { if (m.setButtonLoading) m.setButtonLoading(btn, !!on); });
}
export function btnDone(btn, opts) {
  if (btn) whenMotion((m) => { if (m.setButtonDone) m.setButtonDone(btn, opts || { resetAfter: 1600 }); });
}
export function btnReset(btn) {
  if (btn) whenMotion((m) => { if (m.setButtonDone && m.setButtonDone.reset) m.setButtonDone.reset(btn); });
}
export function refreshBlur(root = document) {
  whenMotion((m) => { if (m.blurImages) m.blurImages(root); });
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

/* 예전 64조각 별칭 지도(data/profile-aliases/NN.json)의 버킷 — 빌드의 bucket()과 같다. */
export function bucket(id) {
  return (Array.from(id).reduce((acc, char) => acc + char.codePointAt(0), 0) % 64).toString(16).padStart(2, '0');
}

/* 공개 프로필 조각 4096개(data/profiles/NNN.json): scripts/build_public_site.py::profile_shard 와
   같은 FNV-1a 32비트 해시를 쓴다. 64조각이면 한 조각이 1.4MB(압축 330KB)라 프로필 한 명을
   위해 수백 KB를 받았지만 4096조각은 20KB 안팎(압축 6~10KB)이라 느린 회선에서도 금방 받는다. */
export function profileShard(id) {
  let hash = 0x811c9dc5;
  for (const char of String(id)) hash = Math.imul(hash ^ char.codePointAt(0), 0x01000193) >>> 0;
  return (hash % 4096).toString(16).padStart(3, '0');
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
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  play: '<path d="M8 5.5v13l11-6.5-11-6.5z"/>',
  user: '<circle cx="12" cy="8.5" r="4"/><path d="M4.5 20.5c1.4-3.9 4.2-5.8 7.5-5.8s6.1 1.9 7.5 5.8"/>'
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

/* 위키데이터 ID의 사진 색인 키 — data/ph/NNN.json 은 `wd:Q…` 키를 쓴다. */
export function photoKey(id) {
  const value = String(id || '');
  if (/^wd-Q\d+$/.test(value)) return 'wd:' + value.slice(3);
  if (/^wd:Q\d+$/.test(value)) return value;
  if (/^Q\d+$/.test(value)) return 'wd:' + value;
  return '';
}

const photoShards = new Map();
const shardOf = async (value, n) => {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(value)));
  return parseInt([...bytes.slice(0, 3)].map((b) => b.toString(16).padStart(2, '0')).join(''), 16) % n;
};

/* 사진이 비어 있는 아바타(관계 아틀라스의 동문·지역·그룹 목록처럼 사진 칸을 싣지 않은 목록)에
   렛츠피플 사진 색인(data/ph/NNN.json)의 사진을 런타임에 붙인다. 모노그램은 사진이 없거나
   불러오지 못했을 때 그대로 남는다. */
export async function hydrateAvatars(root = document) {
  const frames = [...root.querySelectorAll('[data-ph-id]')].filter((node) => !node.querySelector('img'));
  if (!frames.length) return;
  const groups = new Map();
  for (const frame of frames) {
    const shard = String(await shardOf(frame.dataset.phId, 256)).padStart(3, '0');
    if (!groups.has(shard)) groups.set(shard, []);
    groups.get(shard).push(frame);
  }
  await Promise.all([...groups].map(async ([number, list]) => {
    if (!photoShards.has(number)) {
      const pending = getJSON('data/ph/' + number + '.json').catch(() => {
        photoShards.delete(number);
        return null;
      });
      photoShards.set(number, pending);
    }
    const map = await photoShards.get(number);
    if (!map) return;
    for (const frame of list) {
      const url = map[frame.dataset.phId];
      if (!url || frame.querySelector('img')) continue;
      const img = element('img');
      img.alt = '';
      img.loading = 'lazy';
      img.decoding = 'async';
      img.referrerPolicy = 'no-referrer';
      img.setAttribute('data-lds-blur', '');
      img.addEventListener('error', () => img.remove(), { once: true });
      img.src = url;
      frame.append(img);
    }
  }));
}

/* Every place a person is named shows this badge beside the name: the photo when
   the collection has one, otherwise the name's first letter as a monogram.
   personId 를 주면 사진이 없을 때 사진 색인으로 나중에 채운다(hydrateAvatars). */
export function avatar(name, photoURL, className = 'avatar', personId = '') {
  const frame = element('span', null, className);
  frame.setAttribute('aria-hidden', 'true');
  frame.append(element('span', monogram(name), 'ini'));
  const key = photoURL ? '' : photoKey(personId);
  if (key) frame.dataset.phId = key;
  if (photoURL) {
    const img = element('img');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.setAttribute('data-lds-blur', ''); // §32-10 흐림에서 선명하게
    img.addEventListener('error', () => img.remove(), { once: true });
    img.src = photoURL;
    frame.append(img);
  }
  return frame;
}

export function portrait(profile, className = 'portrait') {
  return avatar(profile.name, profile.photo_url, className);
}

export async function getJSON(path, options = {}) {
  // 12초 제한 — 응답이 없으면 끝나지 않는 '불러오는 중' 대신 오류 안내로 넘어간다.
  // options.timeout(ms) · options.retries(연결 오류·5xx만 같은 주소로 다시 시도) · options.retryDelay(ms)
  const timeout = options.timeout ?? 12000;
  const retries = options.retries ?? 0;
  const retryDelay = options.retryDelay ?? 400;
  let lastError;
  for (let attempt = 0; attempt <= retries; attempt++) {
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeout) : 0;
    try {
      const response = await fetch(path, controller ? { signal: controller.signal } : undefined);
      if (!response.ok) {
        const error = new Error('Request failed: ' + response.status);
        error.status = response.status;
        throw error;
      }
      return await response.json();
    } catch (error) {
      lastError = error;
      if (error?.status && error.status < 500) break;  // 없는 주소(404)는 다시 시도하지 않는다
      if (attempt < retries) await new Promise((resolve) => setTimeout(resolve, retryDelay * (attempt + 1)));
    } finally {
      clearTimeout(timer);
    }
  }
  throw lastError;
}

const shards = new Map();
const aliasShards = new Map();

/** Resolve a profile ID (following legacy/merged aliases) to { id, profile } or null. */
export async function loadProfile(lookup) {
  if (!validId(lookup)) return null;
  const shard = async (id) => {
    const key = profileShard(id);
    if (!shards.has(key)) {
      // 느린 회선에서 조각 하나가 늦어도 '없는 인물'로 끝나지 않게 15초를 두고 한 번 더 시도한다.
      shards.set(key, getJSON('data/profiles/' + key + '.json', { timeout: 15000, retries: 1 }).catch((error) => {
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

/* LDS §27 — 화면에 보이는 날짜·시각은 2026.12.19 () 형식. 공통 lds-date.js(window.LdsDate)를 우선 쓰고,
   아직 로드되지 않았으면 같은 규칙을 그대로 계산한다. dateOnly:true 면 시각 없이 날짜만. */
export function ldsDate(value, opts) {
  if (value == null || value === '') return '';
  const o = opts || {};
  const LD = window.LdsDate;
  if (LD) {
    if (o.dateOnly) return LD.dateOnly(value);
    if (o.short) return LD.short(value);
    return LD.format(value);
  }
  const m = String(value).match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return String(value);
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return `${m[1]}.${m[2]}.${m[3]} (${'일월화수목금토'[d.getUTCDay()]})`;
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
    id: person.id, name: displayName(person.name, person.aliases) || UNKNOWN_NAME,
    note: personRole(person.description, person.primary_role, person.occupations) || person.category_kr || '',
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
   남긴다. 마이페이지와 다른 기기가 같은 목록을 이어받는다. 취향(추천해요·별로예요)은 따로 표시한다. */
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
      item.append(avatar(credit.name, credit.photo, 'avatar', credit.id), link(credit.name, profileURL(credit.id)), element('span', credit.role, 'quiet'));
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

/* 원장 전체 규모(로그인 불필요, 사람별 정보 없음). 실패하면 null. */
export async function privateStats() {
  try {
    const api = await privateApi();
    if (!api) return null;
    const response = await fetch(api + '/private/stats');
    return response.ok ? await response.json() : null;
  } catch { return null; }
}

export async function privateFetch(path, init = {}) {
  const api = await privateApi();
  const token = (window.LetsAuth && window.LetsAuth.token) || memoryToken || readToken();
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

/* 로그인은 렛츠 통합 계정(머리말의 로그인·마이페이지) 하나뿐이다. 로그인한 사람은 비공개 기록까지 함께 본다.
   이 함수는 화면을 그리지 않고, 로그인한 이메일(허용된 계정이면)을 돌려주고 로그인 상태가 바뀌면 onChange를 부른다. */
export async function renderAccount(container, onChange) {
  const api = await privateApi();
  if (!api) return '';
  let last = null;
  const check = async () => {
    try { return (await privateFetch('/me'))?.email || ''; } catch { return ''; }
  };
  const email = await check();
  last = email;
  const A = window.LetsAuth;
  if (A?.on && onChange) {
    A.on('auth', async () => {
      const next = await check();
      if (next !== last) { last = next; onChange(next); }
    });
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
  /* 클래식 스크립트(assets/nbp/person.js)에서도 같은 헬퍼를 쓰게 한다 */
  window.PeopleMotion = {
    motion, whenMotion, heartFor, flipOpen, rollNumbers, rollTo, skel, skelList,
    bindPullDoc, bindPullEl, shakeEl, btnLoading, btnDone, btnReset, refreshBlur
  };
  /* 통합 로그인 좋아요 버튼([data-lets-like] + data-lds-heart)은 lets-auth.js의 캡처 처리기가
     전파를 멈추므로, 그 전에 공용 하트 버스트를 터뜨린다. 이미 켜진 좋아요를 끄는 클릭·로그아웃은 건넌다. */
  document.addEventListener('click', (event) => {
    const hb = event.target && event.target.closest ? event.target.closest('[data-lds-heart][data-lets-like]') : null;
    if (!hb || hb.getAttribute('aria-pressed') === 'true') return;
    if (window.LetsAuth && !window.LetsAuth.token) return;
    heartFor(hb, { size: 64 });
  }, true);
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
      entry.checked_at && '확인일 ' + ldsDate(entry.checked_at, { dateOnly: true }),
      !entry.checked_at && entry.observed_at && '수집일 ' + ldsDate(String(entry.observed_at).slice(0, 10), { dateOnly: true })
    ].filter(Boolean);
    if (metadata.length) item.append(element('span', metadata.join(' · '), 'quiet'));
    list.append(item);
  }
  if (records.length) details.append(list);
  details.append(correctionLink(person, label, value));
  return details;
}
