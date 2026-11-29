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

export function atlasURL(id) {
  return 'index.html?' + new URLSearchParams({ focus: id }) + '#atlas';
}

export function searchURL(value) {
  return 'index.html?' + new URLSearchParams({ q: value }) + '#results';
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

/* Stroke icons drawn on a 24px grid (LDS: no emoji or glyph icons). */
const ICONS = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  star: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  person: '<circle cx="12" cy="8.5" r="4"/><path d="M4.5 20.5c1.4-3.9 4.2-5.8 7.5-5.8s6.1 1.9 7.5 5.8"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>'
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

export function portrait(profile, className = 'portrait') {
  const frame = element('div', null, className);
  const initial = element('span', Array.from(profile.name || '?')[0]);
  initial.setAttribute('aria-hidden', 'true');
  frame.append(initial);
  if (profile.photo_url) {
    const img = element('img');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.addEventListener('error', () => img.remove(), { once: true });
    img.src = profile.photo_url;
    frame.append(img);
  }
  return frame;
}

export async function getJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error('Request failed: ' + response.status);
  return response.json();
}

const shards = new Map();
let aliasPromise;

/** Resolve a profile ID (following legacy aliases) to { id, profile } or null. */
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
    aliasPromise ??= getJSON('data/profile-aliases.json').catch((error) => {
      aliasPromise = undefined;
      throw error;
    });
    const aliases = await aliasPromise;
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
  else rows.unshift({ id: person.id, name: person.name, note: person.description || person.category_kr || '' });
  try {
    localStorage.setItem(WATCH_KEY, JSON.stringify(rows));
  } catch {
    /* Storage can be unavailable (private mode); the button still reflects this page view. */
  }
  return index < 0;
}

export function workButton(work) {
  const button = element('button', work.title, 'text-button');
  button.type = 'button';
  button.addEventListener('click', () => openWork(work, button));
  return button;
}

const dialog = document.getElementById('work-dialog');
let workTrigger;
let workRequest = 0;
if (dialog) {
  dialog.querySelector('.close-dialog').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => workTrigger?.focus());
  dialog.addEventListener('click', (event) => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) {
      dialog.close();
    }
  });
}

async function openWork(work, trigger) {
  workTrigger = trigger;
  const request = ++workRequest;
  const area = document.getElementById('work-content');
  const heading = element('h2', work.title);
  heading.id = 'work-title';
  area.replaceChildren(heading, element('p', '작품 정보를 불러오는 중입니다.', 'quiet'));
  if (!dialog.open) dialog.showModal();

  try {
    const data = await getJSON('data/works/' + encodeURIComponent(work.id) + '.json');
    if (request !== workRequest || !dialog.open) return;
    const credits = element('ul', null, 'line-list');
    for (const credit of data.credits) {
      const item = element('li');
      item.append(link(credit.name, profileURL(credit.id)), ' · ' + credit.role);
      credits.append(item);
    }
    area.replaceChildren(heading, element('p', data.type + ' · ' + data.year + ' · ' + data.title_en, 'quiet'), credits);
    const source = sourceLink(data.source + ' 작품 원문', data.source_url);
    if (source) {
      const p = element('p');
      p.append(source);
      area.append(p);
    }
  } catch {
    if (request === workRequest) area.replaceChildren(heading, element('p', '작품 정보를 불러오지 못했습니다. 닫고 다시 열어 주세요.'));
  }
}
