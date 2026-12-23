import {
  atlasURL, avatar, bindPullDoc, btnDone, btnLoading, categoryClass, consumeLoginFragment, element, getJSON, heartFor, icon, infoTip, link, loadSite,
  monogram, profileURL, readWatch, refreshBlur, removeWatch, renderAccount, rollNumbers, rollTo, shakeEl, skelList, sourceLink, toggleWatch, ldsDate
} from './people-common.js';
import { ROW, SearchIndex } from './people-search.js';

const byId = (id) => document.getElementById(id);
const PAGE = 48;

const state = {
  q: '', categories: new Set(), birth: '', edu: '', org: '', orgYear: '', photo: false, details: false,
  sort: 'rank', view: 'list', page: 1
};

let site = null;
let facets = null;
let browse = [];
const index = new SearchIndex();
let searchKey = '';
let searchResult = null;
let loadToken = 0;
let recentUpdates = {};
const UPDATE_KEY = 'lets-people.updates.v1';

function updateArchive() {
  try {
    const rows = JSON.parse(localStorage.getItem(UPDATE_KEY) || '{}');
    return rows && typeof rows === 'object' ? rows : {};
  } catch {
    return {};
  }
}

async function loadUpdates() {
  try {
    recentUpdates = await getJSON('data/updates.json');
    renderFilters();
  } catch {
    /* Cached interest history remains available. */
  }
}

function watchUpdates(watched) {
  const archive = updateArchive();
  for (const { id } of watched) {
    const saved = Array.isArray(archive[id]) ? archive[id] : [];
    const unique = new Map(saved.map((item) => [item.url, item]));
    for (const item of recentUpdates[id] || []) {
      unique.set(item.url, { ...item, read: Boolean(unique.get(item.url)?.read) });
    }
    archive[id] = [...unique.values()].sort((a, b) => String(b.date).localeCompare(String(a.date))).slice(0, 12);
  }
  const retained = Object.fromEntries(watched.map(({ id }) => [id, archive[id]]));
  try { localStorage.setItem(UPDATE_KEY, JSON.stringify(retained)); } catch { /* storage unavailable */ }
  return retained;
}

function appendUpdates(group, watched) {
  const archive = watchUpdates(watched);
  const entries = watched.flatMap(({id, name}) => (archive[id] || []).map((item) => ({id, name, item})))
    .sort((a, b) => Number(a.item.read) - Number(b.item.read) || String(b.item.date).localeCompare(String(a.item.date)));
  const unseen = entries.filter(({ item }) => !item.read).length;
  const panel = element('details', null, 'watch-updates');
  panel.append(element('summary', unseen ? '업데이트 · 미확인 ' + unseen + '건' : '좋아요 인물 업데이트'));
  if (!entries.length) panel.append(element('p', '아직 연결된 공식 기록과 최근 보도가 없습니다.', 'rail-note'));
  const list = element('ul', null, 'line-list');
  for (const { id, name, item } of entries.slice(0, 16)) {
    const anchor = sourceLink(item.title, item.url);
    if (!anchor) continue;
    const entry = element('li');
    anchor.target = '_blank';
    anchor.rel = 'noopener';
    anchor.addEventListener('click', () => {
      if (item.read) return;
      item.read = true;
      const left = entries.filter(({ item }) => !item.read).length;
      panel.querySelector('summary').textContent = left ? '업데이트 · 미확인 ' + left + '건' : '좋아요 인물 업데이트';
      archive[id].find((record) => record.url === item.url).read = true;
      try { localStorage.setItem(UPDATE_KEY, JSON.stringify(archive)); } catch { /* storage unavailable */ }
    });
    entry.append(element('span', [name, item.type, item.source, item.date ? ldsDate(item.date, { dateOnly: true }) : ''].filter(Boolean).join(' · '), 'quiet'), anchor);
    list.append(entry);
  }
  panel.append(list);
  group.append(panel);
}

const query = byId('query');
const form = byId('search');
const results = byId('results');
const list = byId('list');
const countLine = byId('count-line');
const countNote = byId('count-note');
const more = byId('more');
const empty = byId('empty');
const loadNote = byId('load-note');
const picks = byId('picks');
const activeFilters = byId('active-filters');
const rail = byId('rail');
const sheetBody = byId('sheet-body');
const sheet = byId('sheet');

/* ── start ────────────────────────────────────────────── */

function redirectFocus() {
  const params = new URLSearchParams(location.search);
  const focus = params.get('focus');
  if (!focus || !/^[a-zA-Z0-9_-]{1,90}$/.test(focus)) return false;
  location.replace('person.html?' + new URLSearchParams({ id: focus }) + '#atlas');
  return true;
}

async function init() {
  if (redirectFocus()) return;
  consumeLoginFragment();
  renderAccount(byId('account'));
  bindChrome();
  restoreFromURL();
  /* §32-6 뼈대 먼저 보이기 — 목록을 불러오는 동안 행 뼈대를 먼저 보여 준다 */
  list.innerHTML = skelList(5);
  try {
    const [siteData, facetsData, browseData] = await Promise.all([
      loadSite(), getJSON('data/facets.json'), getJSON('data/browse.json')
    ]);
    site = siteData;
    facets = facetsData;
    browse = browseData;
    showScope();
    loadUpdates();
    loadStems();
    loadCareerBand();
    renderFilters();
    renderPicks();
    render();
    if (state.q) byId('directory')?.scrollIntoView();
  } catch {
    countLine.textContent = '목록을 불러오지 못했습니다';
    countNote.textContent = '';
    list.replaceChildren();
    load(loadNote, '데이터를 불러오지 못했습니다. 새로고침해 주세요.');
  }
}

function load(node, text) {
  if (!node) return;
  node.textContent = text || '';
  node.hidden = !text;
}

function showScope() {
  const total = facets?.total ?? site?.counts?.profiles ?? 0;
  const date = site?.observed_at ? new Date(site.observed_at) : null;
  const stamp = date && Number.isFinite(date.valueOf())
    ? new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', year: 'numeric', month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }).format(date) : '';
  const scope = byId('scope');
  scope.replaceChildren();
  scope.append('이름이 확인된 공개 인물 ', element('b', total.toLocaleString('ko-KR')), '명');
  if (stamp) scope.append(' ', infoTip('인물 원장 기준 ' + stamp, '데이터 기준일'));
  const hero = byId('hero-count');
  if (hero && total) rollTo(hero, total.toLocaleString('ko-KR'));
}

/* §32-7 당기면 늘어나기 — 맨 위에서 당기면 최신 목록·집계를 다시 받아 그린다. */
async function refreshDirectory() {
  try {
    const [siteData, facetsData, browseData] = await Promise.all([
      loadSite(), getJSON('data/facets.json'), getJSON('data/browse.json')
    ]);
    site = siteData; facets = facetsData; browse = browseData;
    showScope();
    loadUpdates();
    renderFilters();
    renderPicks();
    render();
  } catch { /* 새로고침 실패는 기존 화면을 유지한다 */ }
}

/* ── filters ──────────────────────────────────────────── */

function checkOption(input, label, count) {
  const node = element('label', null, 'check');
  input.type = 'checkbox';
  input.value = label.value;
  input.dataset.filter = label.filter;
  input.checked = label.checked;
  const box = element('span', null, 'box');
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('width', '11'); svg.setAttribute('height', '11');
  svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor'); svg.setAttribute('stroke-width', '3.4');
  svg.setAttribute('stroke-linecap', 'round');
  svg.innerHTML = '<path d="m5 12 4 4 10-10"/>';
  box.append(svg);
  node.append(input, box, document.createTextNode(label.text));
  if (count != null) node.append(element('span', String(count), 'c'));
  return node;
}

function chipButton(value, label, pressed, count, attr) {
  const button = element('button', null, 'chip');
  button.type = 'button';
  button.setAttribute(attr, value);
  button.setAttribute('aria-pressed', String(pressed));
  button.append(label);
  if (count != null) button.append(element('span', String(count), 'c'));
  return button;
}

function filterMarkup() {
  const wrap = document.createDocumentFragment();
  const total = facets?.total ?? 0;

  const categoryGroup = element('div', null, 'fgroup');
  const categoryHead = element('h2');
  categoryHead.append('분야');
  const reset = element('button', '초기화', 'reset-all');
  reset.type = 'button';
  categoryHead.append(reset);
  categoryGroup.append(categoryHead);
  for (const item of facets?.categories || []) {
    const input = document.createElement('input');
    categoryGroup.append(checkOption(input, {
      value: item.code, filter: 'category', text: item.kr, checked: state.categories.has(item.code)
    }, item.count.toLocaleString('ko-KR')));
  }
  wrap.append(categoryGroup);

  const birthGroup = element('div', null, 'fgroup');
  birthGroup.append(element('h2', '출생지'));
  const birthChips = element('div', null, 'chips');
  for (const item of (facets?.birthplaces || []).slice(0, 8)) {
    birthChips.append(chipButton(item.name, item.name, state.birth === item.name, item.count.toLocaleString('ko-KR'), 'data-birth'));
  }
  birthGroup.append(birthChips);
  wrap.append(birthGroup);

  const schoolGroup = element('div', null, 'fgroup');
  schoolGroup.append(element('h2', '학교'));
  const schoolChips = element('div', null, 'chips');
  for (const item of (facets?.schools || []).slice(0, 6)) {
    const label = item.name.replace(/대학교$/, '대').replace(/고등학교$/, '고');
    schoolChips.append(chipButton(item.name, label, state.edu === item.name, item.count.toLocaleString('ko-KR'), 'data-edu'));
  }
  schoolGroup.append(schoolChips);
  wrap.append(schoolGroup);

  const orgGroup = element('form', null, 'fgroup org-filter');
  orgGroup.noValidate = true; // §32-4 — 네이티브 검증 대신 직접 흔들어 알리고 문구를 남긴다
  orgGroup.append(element('h2', '소속 기관'));
  const org = element('input');
  org.type = 'search';
  org.value = state.org;
  org.maxLength = 120;
  org.setAttribute('aria-label', '소속 기관');
  const year = element('input');
  year.type = 'text';
  year.inputMode = 'numeric';
  year.pattern = '[0-9]{4}';
  year.maxLength = 4;
  year.placeholder = '재직 연도';
  year.setAttribute('aria-label', '재직 연도 확인된 기록');
  year.value = state.orgYear;
  const apply = element('button', '적용', 'btn');
  apply.type = 'submit';
  const yearError = element('span', '', 'org-year-error');
  yearError.setAttribute('role', 'alert');
  yearError.hidden = true;
  year.setAttribute('aria-describedby', 'org-year-error');
  yearError.id = 'org-year-error';
  orgGroup.append(org, year, apply, yearError);
  orgGroup.addEventListener('submit', (event) => {
    event.preventDefault();
    const yv = year.value.trim();
    if (yv && !/^\d{4}$/.test(yv)) {
      /* §32-4 흔들어 알리기 — 4자리 연도가 아니면 적용하지 않고 흔든다 */
      year.setAttribute('aria-invalid', 'true');
      yearError.textContent = '재직 연도는 숫자 4자리로 입력해 주세요.';
      yearError.hidden = false;
      shakeEl(year);
      year.focus();
      return;
    }
    year.removeAttribute('aria-invalid');
    yearError.hidden = true;
    state.org = org.value.trim();
    state.orgYear = yv;
    state.page = 1;
    renderFilters();
    syncURL();
    render();
  });
  wrap.append(orgGroup);

  const displayGroup = element('div', null, 'fgroup');
  displayGroup.append(element('h2', '표시'));
  const photoLabel = element('label', null, 'switch');
  const photoInput = document.createElement('input');
  photoInput.type = 'checkbox';
  photoInput.checked = state.photo;
  photoInput.dataset.filter = 'photo';
  photoLabel.append(photoInput, element('span', null, 'tr'), document.createTextNode('사진 있는 인물만'));
  displayGroup.append(photoLabel);
  const photos = facets?.photos || 0;
  displayGroup.append(element('p', `사진 보유 ${photos.toLocaleString('ko-KR')}명(${total ? Math.round(photos / total * 1000) / 10 : 0}%). 사진이 없으면 이름 첫 글자를 표시합니다.`, 'rail-note'));
  wrap.append(displayGroup);

  const watchGroup = element('div', null, 'fgroup');
  const watchHead = element('h2');
  const rows = readWatch();
  watchHead.append('♥ 좋아요 인물');
  if (rows.length) watchHead.append(element('span', rows.length + '명', 'c'));
  watchGroup.append(watchHead);
  const watchList = element('ul', null, 'watch-list');
  if (!rows.length) {
    watchGroup.append(element('p', '목록이나 프로필에서 ☆를 누르면 여기에 모입니다. 이 브라우저에만 저장됩니다.', 'rail-note'));
  } else {
    for (const row of rows) {
      const li = element('li');
      const wrapRow = element('div', null, 'watch-row');
      const open = link(null, profileURL(row.id), 'nm');
      open.append(avatar(row.name, row.photo), element('span', row.name, 'nmtext'));
      const remove = element('button', null, 'x');
      remove.type = 'button';
      remove.dataset.removeWatch = row.id;
      remove.setAttribute('aria-label', row.name + ' 좋아요에서 빼기');
      remove.append(icon('close', 14));
      wrapRow.append(open, remove);
      li.append(wrapRow);
      watchList.append(li);
    }
    watchGroup.append(watchList);
    appendUpdates(watchGroup, rows);
  }
  wrap.append(watchGroup);
  return wrap;
}

function renderFilters() {
  rail.replaceChildren(filterMarkup());
  sheetBody.replaceChildren(filterMarkup());
  paintFilterBadge();
  renderHeroChips();
}

function paintFilterBadge() {
  const badge = byId('filter-count');
  const count = state.categories.size + (state.birth ? 1 : 0) + (state.edu ? 1 : 0) + (state.org || state.orgYear ? 1 : 0) + (state.photo ? 1 : 0);
  badge.textContent = String(count);
  badge.hidden = count === 0;
}

function onFilterChange(event) {
  const target = event.target;
  if (target.matches('input[data-filter="category"]')) {
    if (target.checked) state.categories.add(target.value);
    else state.categories.delete(target.value);
  } else if (target.matches('input[data-filter="photo"]')) {
    state.photo = target.checked;
  } else return;
  state.page = 1;
  renderFilters();
  syncURL();
  render();
}

function onFilterClick(event) {
  const reset = event.target.closest('.reset-all');
  if (reset) { resetFilters(); return; }
  const birth = event.target.closest('[data-birth]');
  if (birth) {
    state.birth = state.birth === birth.dataset.birth ? '' : birth.dataset.birth;
    state.page = 1; renderFilters(); syncURL(); render(); return;
  }
  const edu = event.target.closest('[data-edu]');
  if (edu) {
    state.edu = state.edu === edu.dataset.edu ? '' : edu.dataset.edu;
    state.page = 1; renderFilters(); syncURL(); render(); return;
  }
  const removeWatchButton = event.target.closest('[data-remove-watch]');
  if (removeWatchButton) {
    removeWatch(removeWatchButton.dataset.removeWatch);
    renderFilters(); render(); return;
  }
  const remove = event.target.closest('[data-rm]');
  if (remove) {
    const kind = remove.dataset.rm;
    if (kind === 'birth') state.birth = '';
    else if (kind === 'edu') state.edu = '';
    else if (kind === 'org') { state.org = ''; state.orgYear = ''; }
    else if (kind === 'photo') state.photo = false;
    else if (kind.startsWith('cat:')) state.categories.delete(kind.slice(4));
    state.page = 1; renderFilters(); syncURL(); render(); return;
  }
  if (event.target.closest('.reset-inline')) { resetFilters(); }
}

function resetFilters() {
  state.categories.clear();
  state.birth = '';
  state.edu = '';
  state.org = '';
  state.orgYear = '';
  state.details = false;
  state.photo = false;
  state.page = 1;
  renderFilters();
  syncURL();
  render();
}

/* ── stems: the school and region clusters on the directory head ── */

function stemRow(stem, kind) {
  const li = element('li', null, 'cluster-row');
  const button = element('button', null, 'cluster-name');
  button.type = 'button';
  button.append(element('b', stem.name), element('span', stem.count.toLocaleString('ko-KR') + '명', 'num'));
  button.addEventListener('click', () => {
    if (kind === 'school') state.edu = stem.name;
    else state.birth = stem.name;
    state.page = 1;
    renderFilters();
    syncURL(true);
    render();
    byId('directory')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  });
  const people = element('span', null, 'cluster-members');
  for (const member of (stem.members || []).slice(0, 4)) {
    const anchor = link(null, profileURL(member.id), 'cluster-face');
    anchor.setAttribute('aria-label', member.name + ' 프로필');
    anchor.append(avatar(member.name, member.photo, 'avatar'));
    people.append(anchor);
  }
  li.append(button, people);
  return li;
}

function renderStems(stems) {
  const schools = byId('school-clusters');
  const regions = byId('region-clusters');
  if (!schools || !regions) return;
  schools.replaceChildren(...(stems.schools || []).map((stem) => stemRow(stem, 'school')));
  regions.replaceChildren(...(stems.regions || []).map((stem) => stemRow(stem, 'region')));
  const total = (value, listed) => (value || 0).toLocaleString('ko-KR') + '줄기' + (listed ? ` · 상위 ${listed.toLocaleString('ko-KR')}개` : '');
  byId('school-total').textContent = total(stems.school_total, stems.school_listed);
  byId('region-total').textContent = total(stems.region_total, stems.region_listed);
  syncBands();
}

async function loadStems() {
  try {
    renderStems((await getJSON('data/today.json')).stems || {});
  } catch {
    /* The stems band is supplementary; the directory still works without it. */
  }
}

/* ── 이력(전관·로펌·기수) 밴드 ───────────────────────── */
let careerData = null;
const careerPick = { path: '' };

function careerBandPeople() {
  const rows = (careerData?.people || []).filter((row) => (row.firms || []).length);
  return careerPick.path ? rows.filter((row) => (row.paths || []).includes(careerPick.path)) : rows;
}

function renderCareerPeople() {
  const list = byId('career-band-people');
  list.replaceChildren();
  for (const row of careerBandPeople().slice(0, 12)) {
    const li = element('li', null, 'career-band-person');
    const anchor = link(null, profileURL(row.id), 'career-band-link');
    anchor.append(avatar(row.name, row.photo, 'avatar'));
    const copy = element('span', null, 'career-band-copy');
    copy.append(element('b', row.name), element('span', [row.path, (row.firms || []).join(' · '), row.cohort].filter(Boolean).join(' · '), 'quiet'));
    anchor.append(copy);
    li.append(anchor);
    list.append(li);
  }
  if (!list.children.length) list.append(element('li', '조건에 맞는 사람이 없습니다.', 'quiet'));
}

async function loadCareerBand() {
  try {
    careerData = await getJSON('data/careers.json').catch(() => null);
    if (!careerData) careerData = await new Promise((resolve) => setTimeout(resolve, 800)).then(() => getJSON('data/careers.json').catch(() => null));
    if (!careerData) return;
    const box = byId('career-band-paths');
    const counts = Object.fromEntries((careerData.paths || []).map((row) => [row.key, row.count]));
    for (const key of ['판사→로펌', '검사→로펌', '법무부→로펌', '법조→사외이사', '관료→사외이사', '법조→정계']) {
      if (!counts[key]) continue;
      const button = element('button', null, 'chip');
      button.type = 'button';
      button.setAttribute('aria-pressed', 'false');
      button.append(document.createTextNode(key), element('span', counts[key].toLocaleString('ko-KR'), 'c'));
      button.addEventListener('click', () => {
        careerPick.path = careerPick.path === key ? '' : key;
        for (const peer of box.querySelectorAll('button')) {
          peer.setAttribute('aria-pressed', String(peer === button && Boolean(careerPick.path)));
        }
        renderCareerPeople();
      });
      box.append(button);
    }
    renderCareerPeople();
    syncBands();
  } catch {
    /* 이력 밴드는 보조다. 자료가 없으면 디렉터리는 그대로 동작한다. */
  }
}

/* ── hero quick filters ──────────────────────────────── */

function renderHeroChips() {
  const box = byId('hero-cats');
  if (!box || !facets) return;
  box.replaceChildren();
  for (const item of facets.categories || []) {
    const button = element('button', null, 'herochip');
    button.type = 'button';
    button.setAttribute('aria-pressed', String(state.categories.has(item.code)));
    button.append(item.kr, element('span', item.count.toLocaleString('ko-KR'), 'num'));
    button.addEventListener('click', () => {
      if (state.categories.has(item.code)) state.categories.delete(item.code);
      else state.categories.add(item.code);
      state.page = 1;
      renderFilters();
      syncURL();
      render();
    });
    box.append(button);
  }
}

function renderPicks() {
  const items = site?.picks || [];
  if (!items.length) return;
  const holder = byId('picks-list');
  holder.replaceChildren();
  for (const person of items) {
    const li = element('li');
    const a = link(null, atlasURL(person.id), 'pick');
    const copy = element('span', null, 't');
    copy.append(element('b', person.name), element('span', [person.category_kr, person.role].filter(Boolean).join(' · ')));
    a.append(avatar(person.name, person.photo_url, 'ph'), copy);
    li.append(a);
    holder.append(li);
  }
}

/* ── list ─────────────────────────────────────────────── */

function rowFromBrowse(item) {
  return {
    id: item.id, name: item.name, category: item.category, category_kr: item.category_kr,
    role: item.role, edu: item.edu, birth: item.birth, photo: item.photo_url, rank: item.rank, year: item.year, org: item.org
  };
}

function rowFromIndex(row) {
  return {
    id: row[ROW.ID], name: row[ROW.NAME], category: row[ROW.CATEGORY], category_kr: site?.categories?.[row[ROW.CATEGORY]] || '',
    role: row[ROW.ROLE], edu: row[ROW.EDU], birth: row[ROW.BIRTH], photo: row[ROW.PHOTO], rank: row[ROW.RANK], year: row[ROW.YEAR], org: row[ROW.ORG]
  };
}

function searching() {
  return Boolean(state.q || state.categories.size || state.birth || state.edu || state.org || state.orgYear || state.photo || state.sort !== 'rank');
}

/* 검색 중에는 '줄기로 찾기'·'이력으로 찾기' 밴드를 접는다 — 그렇지 않으면
   검색 결과가 두 밴드 아래 페이지 맨 아래쪽에 밀려 스크롤을 많이 내려야 보인다.
   검색 조건이 사라지면 밴드는 다시 펼쳐진다. */
function syncBands() {
  const clusters = byId('clusters');
  if (clusters) clusters.hidden = searching() || !(byId('school-clusters').children.length || byId('region-clusters').children.length);
  const career = byId('career-band');
  if (career) career.hidden = searching() || !careerData;
}

let orgIndexPromise;

/* 검색어와 이름이 맞는 기업·단체를 인물 목록 위에 함께 보여 준다(기업·단체도 상단 검색에서 조회). */
async function renderOrgHits() {
  const strip = byId('org-hits');
  if (!strip) return;
  const q = state.q.trim();
  if (!q) {
    strip.hidden = true;
    strip.replaceChildren();
    return;
  }
  orgIndexPromise ??= getJSON('data/orgs/hits.json').catch(() => null);
  const data = await orgIndexPromise;
  if (!data) {
    strip.hidden = true;
    return;
  }
  const needle = q.replace(/\s+/g, '').toLowerCase();
  const hits = (data.orgs || []).filter((org) => org[1].replace(/\s+/g, '').toLowerCase().includes(needle)).slice(0, 6);
  if (!hits.length) {
    strip.hidden = true;
    strip.replaceChildren();
    return;
  }
  const fragment = document.createDocumentFragment();
  fragment.append(element('p', '기업·단체', 'org-hits-head'));
  for (const org of hits) {
    const a = link(null, 'org.html?' + new URLSearchParams({ id: org[0] }), 'org-hit');
    a.append(document.createTextNode(org[1]),
      element('small', [org[2], org[3] ? org[3] + '명' : ''].filter(Boolean).join(' · ')));
    fragment.append(a);
  }
  strip.replaceChildren(fragment);
  strip.hidden = false;
}

function render() {
  syncBands();
  picks.hidden = searching() || state.page !== 1;
  if (!searching()) setSearchLoading(false);
  renderOrgHits();
  const visible = renderList();
  byId('empty').hidden = visible === null || visible !== 0;
  renderSearchHint(visible);
  renderActiveFilters();
  paintFilterBadge();
}

/* 1단계: 검색 결과가 0명이면 결과 목록 맨 아래가 아니라 검색창 바로 아래에서 알려 주고, 다음 행동을 제안한다. */
function renderSearchHint(visible) {
  const box = byId('search-hint');
  if (!box) return;
  const q = state.q.trim();
  if (visible !== 0 || !searching()) { box.hidden = true; box.replaceChildren(); return; }
  const filtered = state.categories.size || state.birth || state.edu || state.org || state.orgYear || state.photo;
  box.replaceChildren(element('b', q ? `‘${q}’에 맞는 인물이 없습니다.` : '조건에 맞는 인물이 없습니다.'),
    document.createTextNode(' 성과 이름 사이를 띄우지 말고, 이름 일부나 학교·출생지로도 찾아보세요.'));
  const acts = element('span', null, 'search-hint-acts');
  const add = (label, fn) => { const b = element('button', label, 'search-hint-btn'); b.type = 'button'; b.addEventListener('click', fn); acts.append(b); };
  if (q && !state.details && searchResult?.canExpand) add('유사 이름·학력·경력까지 검색', () => { state.details = true; state.page = 1; syncURL(); render(); });
  if (filtered) add('필터 모두 해제', () => resetFilters());
  if (q) add('검색어 지우기', () => byId('clear-query').click());
  if (acts.children.length) box.append(acts);
  box.hidden = false;
}

function renderList() {
  if (!searching()) return renderBrowseList();
  return renderSearchList();
}

/* build_public_site.py adds this to the rank of every Korean profile, so rank alone tells the two sides apart. */
const KOREAN_FIRST = 100000;

function sortRows(rows, ranked) {
  const ordered = [...rows];
  if (state.sort === 'name') {
    ordered.sort((a, b) => Number(b.rank >= KOREAN_FIRST) - Number(a.rank >= KOREAN_FIRST) || Number(/^[가-힣]/.test(b.name)) - Number(/^[가-힣]/.test(a.name)) || a.name.localeCompare(b.name, 'ko'));
  } else if (state.sort === 'photo') {
    ordered.sort((a, b) => (b.photo ? 1 : 0) - (a.photo ? 1 : 0) || b.score - a.score || b.rank - a.rank);
  } else {
    ordered.sort((a, b) => (b.score || 0) - (a.score || 0) || b.rank - a.rank || a.name.localeCompare(b.name, 'ko'));
  }
  return ordered;
}

function renderBrowseList() {
  const rows = browse.map(rowFromBrowse);
  const ordered = sortRows(rows);
  const shown = ordered.slice(0, state.page * PAGE);
  renderRows(shown);
  const total = facets?.total ?? ordered.length;
  rollTo(countLine, shown.length.toLocaleString('ko-KR') + '명');
  countNote.textContent = `추천 목록 ${ordered.length.toLocaleString('ko-KR')}명 중 · 전체 ${total.toLocaleString('ko-KR')}명`;
  const left = ordered.length - shown.length;
  more.hidden = left <= 0;
  more.textContent = `다음 인물 보기 (${Math.min(PAGE, Math.max(left, 0))}명)`;
  load(loadNote, left <= 0 ? '추천 목록을 모두 봤습니다. 이름이나 분야·출생지·학교로 전체 인물을 찾아보세요.' : '');
  return shown.length;
}

function renderSearchList() {
  const options = { ...state, categories: new Set(state.categories) };
  const key = JSON.stringify([state.q, [...state.categories].sort(), state.birth, state.edu, state.org, state.orgYear, state.photo, state.details]);
  if (key !== searchKey) {
    searchKey = key;
    searchResult = null;
    const token = ++loadToken;
    index.search(options, (items, canExpand, partial) => {
      if (token !== loadToken) return;
      searchResult = { items, canExpand, partial };
      render();
    }, () => token !== loadToken).catch(() => {
      if (token !== loadToken) return;
      searchResult = { items: searchResult?.items || [], error: true };
      render();
    });
  }
  if (!searchResult) {
    setSearchLoading(true);
    countLine.textContent = '검색 중';
    countNote.textContent = '';
    list.innerHTML = skelList(5);
    more.hidden = true;
    load(loadNote, '검색 목록을 불러오고 있습니다.');
    return null;
  }
  setSearchLoading(false);
  const rows = searchResult.items.map(({row, points}) => ({ ...rowFromIndex(row), score: Number(points) }));
  const ordered = sortRows(rows);
  const shown = ordered.slice(0, state.page * PAGE);
  renderRows(shown);
  const total = facets?.total ?? index.meta?.total ?? 0;
  rollTo(countLine, ordered.length.toLocaleString('ko-KR') + '명');
  countNote.textContent = `표시 중 · 전체 ${total.toLocaleString('ko-KR')}명`;
  more.hidden = ordered.length <= shown.length;
  more.textContent = `다음 인물 보기 (${Math.min(PAGE, Math.max(ordered.length - shown.length, 0))}명)`;
  load(loadNote, '');
  if (searchResult.error || searchResult.canExpand) {
    const button = element('button', searchResult.error ? '검색 다시 시도' : '유사 이름·학력·경력까지 검색', 'btn');
    button.type = 'button';
    button.addEventListener('click', () => {
      if (searchResult.error) searchKey = '';
      else {
        state.details = true;
        state.page = 1;
        syncURL();
      }
      render();
    });
    loadNote.replaceChildren(button);
    loadNote.hidden = false;
  } else if (searchResult.partial) {
    load(loadNote, '학력·출생지·경력도 검색하는 중입니다.');
  }
  return searchResult.error && !shown.length ? null : shown.length;
}

function renderRows(items) {
  const fragment = document.createDocumentFragment();
  const watched = new Set(readWatch().map((row) => row.id));
  for (const item of items) fragment.append(renderRow(item, watched));
  list.replaceChildren(fragment);
  refreshBlur(list);
}

/* §32-8 버튼 안 로딩 — 검색 색인을 받는 동안 찾기 버튼 안에서 스피너가 돈다. */
function setSearchLoading(on) {
  const btn = form?.querySelector('.gosearch-go');
  if (btn) btnLoading(btn, on);
}

/* 년생은 이름 우측(1행)에 따로 보이므로, 설명(2행)에 섞인 같은 출생연도 표기는 걷어낸다.
   예) '대한민국의 배우 (1994년 출생)' → '대한민국의 배우', '대한민국의 1996년생 배우' → '대한민국의 배우'.
   작고하신 분의 생몰 기간 '(1929–2015)'이나 다른 연도(수상·졸업 등)는 설명의 일부라 그대로 둔다. */
function stripBirthYear(role, year) {
  let text = String(role || '').trim();
  if (!text || !/^\d{3,4}$/.test(year)) return text;
  const y = year;
  text = text
    .replace(new RegExp('\\s*[\uFF08(]\\s*' + y + '\\s*\ub144?\\s*(?:\uc0dd|\ucd9c\uc0dd)?\\s*[~\uFF5E]?\\s*[\uFF09)]'), '')
    .replace(new RegExp('(?:^|\\s)' + y + '\\s*\ub144\uc5d0\\s*\ud0dc\uc5b4\ub09c\\s*'), ' ')
    .replace(new RegExp('(?:^|\\s)' + y + '\\s*\ub144\uc0dd(?=\\s|$)'), ' ')
    .replace(new RegExp('\\s*[\u00B7\u30FB]\\s*' + y + '\\s*\ub144\uc0dd\\s*$'), '')
    .replace(/\s{2,}/g, ' ')
    .replace(/^[\s\u00B7\u30FB,，]+|[\s\u00B7\u30FB,，]+$/g, '')
    .trim();
  return text;
}

function renderRow(item, watched) {
  const li = element('li', null, 'row ' + categoryClass(item.category));
  const photo = link(null, profileURL(item.id), 'photo');
  photo.setAttribute('aria-hidden', 'true');
  photo.tabIndex = -1;
  photo.append(element('span', monogram(item.name)));
  if (item.photo) {
    const img = element('img');
    img.src = item.photo; img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
    img.setAttribute('data-lds-blur', ''); // §32-10
    img.addEventListener('error', () => img.remove(), { once: true });
    photo.append(img);
  }
  const who = element('div', null, 'who');
  const nameLine = element('span', null, 'nm-line');
  const name = link(item.name, profileURL(item.id), 'nm');
  nameLine.append(name);
  const birthYear = String(item.year || '').trim();
  if (/^\d{3,4}$/.test(birthYear)) nameLine.append(element('span', birthYear + '년생', 'born'));
  who.append(nameLine);
  const identity = [stripBirthYear(item.role, birthYear), item.org].map((v) => String(v || '').trim()).filter(Boolean);
  if (identity.length) who.append(element('span', [...new Set(identity)].join(' · '), 'role'));
  const category = element('span', item.category_kr || '인물', 'cat');
  const edu = element('span', item.edu || '학력 미등록', 'meta edu' + (item.edu ? '' : ' na'));
  const birth = element('span', item.birth || '출생지 미등록', 'meta birth' + (item.birth ? '' : ' na'));
  const act = element('div', null, 'act');
  const atlas = link(null, atlasURL(item.id), 'go');
  atlas.setAttribute('aria-label', item.name + ' 관계 지도 보기');
  atlas.append(document.createTextNode('관계 '), element('span', '지도', 'lbl'), icon('chevron', 12));
  const star = element('button', null, 'star');
  star.type = 'button';
  star.dataset.watch = item.id;
  const on = watched.has(item.id);
  star.setAttribute('aria-pressed', String(on));
  star.setAttribute('aria-label', item.name + (on ? ' 좋아요 해제' : ' 좋아요'));
  star.append(icon('star', 17));
  star.addEventListener('click', () => {
    const now = toggleWatch({ id: item.id, name: item.name, description: item.role, photo: item.photo });
    star.setAttribute('aria-pressed', String(now));
    star.setAttribute('aria-label', item.name + (now ? ' 좋아요 해제' : ' 좋아요'));
    if (now) heartFor(star, { size: 64 }); // §32-1 하트 터부리기 — 켤 때만
    renderFilters();
  });
  act.append(atlas, star);
  li.append(photo, who, category, edu, birth, act);
  return li;
}

function renderActiveFilters() {
  const chips = [];
  for (const code of state.categories) {
    const chip = element('span', null, 'af');
    chip.append(site?.categories?.[code] || code, removeButton('cat:' + code, (site?.categories?.[code] || code) + ' 해제'));
    chips.push(chip);
  }
  if (state.birth) {
    const chip = element('span', null, 'af');
    chip.append('출생지 ' + state.birth, removeButton('birth', '출생지 해제'));
    chips.push(chip);
  }
  if (state.edu) {
    const chip = element('span', null, 'af');
    chip.append('학교 ' + state.edu, removeButton('edu', '학교 해제'));
    chips.push(chip);
  }
  if (state.org || state.orgYear) {
    const chip = element('span', null, 'af');
    chip.append([state.org && '소속 ' + state.org, state.orgYear && state.orgYear + '년 재직 기록'].filter(Boolean).join(' · '),
      removeButton('org', '소속 기관과 재직 연도 해제'));
    chips.push(chip);
  }
  if (state.photo) {
    const chip = element('span', null, 'af');
    chip.append('사진 있음', removeButton('photo', '사진 필터 해제'));
    chips.push(chip);
  }
  if (chips.length) {
    const reset = element('button', '모두 지우기', 'reset');
    reset.type = 'button';
    reset.addEventListener('click', resetFilters);
    chips.push(reset);
  }
  activeFilters.replaceChildren(...chips);
}

function removeButton(kind, label) {
  const button = element('button', null);
  button.type = 'button';
  button.dataset.rm = kind;
  button.setAttribute('aria-label', label);
  button.append('✕');
  return button;
}

/* ── url ──────────────────────────────────────────────── */

function syncURL(push = false) {
  const params = new URLSearchParams();
  if (state.q) params.set('q', state.q);
  if (state.categories.size) params.set('category', [...state.categories].join(','));
  if (state.birth) params.set('birth', state.birth);
  if (state.edu) params.set('edu', state.edu);
  if (state.org) params.set('org', state.org);
  if (state.orgYear) params.set('orgYear', state.orgYear);
  if (state.q && state.details) params.set('scope', 'details');
  if (state.photo) params.set('photo', '1');
  if (state.sort !== 'rank') params.set('sort', state.sort);
  if (state.view !== 'list') params.set('view', state.view);
  const url = location.pathname + (params.toString() ? '?' + params.toString() : '') + location.hash;
  if (push) history.pushState(null, '', url);
  else history.replaceState(null, '', url);
}

function restoreFromURL() {
  const params = new URLSearchParams(location.search);
  state.q = (params.get('q') || '').slice(0, 120);
  query.value = state.q;
  form.classList.toggle('has-value', Boolean(state.q));
  state.categories = new Set((params.get('category') || '').split(',').filter(Boolean));
  state.birth = params.get('birth') || '';
  state.edu = (params.get('edu') || '').slice(0, 120);
  state.org = (params.get('org') || '').slice(0, 120);
  state.orgYear = /^\d{4}$/.test(params.get('orgYear') || '') ? params.get('orgYear') : '';
  state.details = params.get('scope') === 'details';
  state.photo = params.get('photo') === '1';
  state.sort = ['rank', 'name', 'photo'].includes(params.get('sort')) ? params.get('sort') : 'rank';
  state.view = params.get('view') === 'grid' ? 'grid' : 'list';
  results.dataset.view = state.view;
  for (const button of document.querySelectorAll('.viewtoggle button')) {
    button.setAttribute('aria-pressed', String(button.dataset.view === state.view));
  }
  paintSort();
}

/* ── chrome events ────────────────────────────────────── */

function paintSort() {
  const label = { rank: '추천순', name: '이름 가나다순', photo: '사진 있는 인물 먼저' }[state.sort];
  const button = byId('sort-btn');
  button.firstChild.textContent = label + ' ';
  for (const item of byId('sort-menu').querySelectorAll('button')) {
    item.setAttribute('aria-checked', String(item.dataset.sort === state.sort));
  }
}

function bindChrome() {
  let timer;
  let composing = false;
  const schedule = () => {
    if (composing) return;
    clearTimeout(timer);
    timer = setTimeout(() => {
      state.q = query.value.trim().slice(0, 120);
      state.details = false;
      form.classList.toggle('has-value', Boolean(query.value));
      state.page = 1;
      syncURL();
      render();
    }, 70);
  };
  query.addEventListener('compositionstart', () => { composing = true; });
  query.addEventListener('compositionend', () => { composing = false; schedule(); });
  query.addEventListener('input', schedule);
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    clearTimeout(timer);
    if (!query.value.trim()) {
      /* §32-4 흔들어 알리기 — 빈 검색어 */
      shakeEl(form.querySelector('.gosearch') || query);
      query.focus();
      return;
    }
    state.q = query.value.trim().slice(0, 120);
    state.details = false;
    state.page = 1;
    syncURL(true);
    render();
    byId('directory')?.scrollIntoView({ block: 'start' });
    byId('result-heading').focus({ preventScroll: true });
  });
  byId('clear-query').addEventListener('click', () => {
    query.value = '';
    state.q = '';
    state.details = false;
    form.classList.remove('has-value');
    state.page = 1;
    syncURL();
    render();
    query.focus();
  });

  document.querySelector('.viewtoggle').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-view]');
    if (!button) return;
    state.view = button.dataset.view;
    results.dataset.view = state.view;
    for (const item of document.querySelectorAll('.viewtoggle button')) {
      item.setAttribute('aria-pressed', String(item === button));
    }
    syncURL();
  });

  const sortButton = byId('sort-btn');
  const sortMenu = byId('sort-menu');
  const closeSort = () => {
    sortMenu.classList.remove('open');
    sortButton.setAttribute('aria-expanded', 'false');
  };
  sortButton.addEventListener('click', () => {
    const open = sortMenu.classList.toggle('open');
    sortButton.setAttribute('aria-expanded', String(open));
  });
  sortMenu.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-sort]');
    if (!button) return;
    state.sort = button.dataset.sort;
    state.page = 1;
    paintSort();
    closeSort();
    syncURL();
    render();
  });
  document.addEventListener('click', (event) => {
    if (!sortMenu.contains(event.target) && !sortButton.contains(event.target)) closeSort();
  });

  rail.addEventListener('change', onFilterChange);
  rail.addEventListener('click', onFilterClick);
  sheetBody.addEventListener('change', onFilterChange);
  sheetBody.addEventListener('click', onFilterClick);
  activeFilters.addEventListener('click', onFilterClick);

  more.addEventListener('click', () => { state.page += 1; render(); });

  const openSheet = () => {
    sheet.classList.add('open');
    byId('filter-open').setAttribute('aria-expanded', 'true');
    document.body.style.overflow = 'hidden';
    sheet.querySelector('.sheet-head button')?.focus();
  };
  const closeSheet = () => {
    sheet.classList.remove('open');
    byId('filter-open').setAttribute('aria-expanded', 'false');
    document.body.style.overflow = '';
  };
  byId('filter-open').addEventListener('click', openSheet);
  const applyFilters = byId('apply-filters');
  applyFilters.addEventListener('click', () => {
    /* §32-9 체크로 끝내기 — 적용을 마쳤다는 체크를 보여 주고 시트를 닫는다 */
    btnDone(applyFilters, { resetAfter: 1400 });
    setTimeout(closeSheet, 380);
  });
  sheet.addEventListener('click', (event) => {
    if (event.target.hasAttribute('data-close')) closeSheet();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    closeSort();
    closeSheet();
  });

  window.addEventListener('popstate', () => {
    restoreFromURL();
    state.page = 1;
    renderFilters();
    render();
  });

  /* §32-7 당기면 늘어나기 — 맨 위에서 당기면 목록·집계를 다시 받아 그린다 */
  bindPullDoc(refreshDirectory);
}

init();

