import {
  atlasURL, clusterMembers, consumeLoginFragment, element, getJSON, icon, link, loadProfile, loadSite, portrait,
  profileURL, readWatch, renderAccount, searchURL, toggleWatch, validId, workButton
} from './people-common.js';
import { TYPES, relationsOf, renderAtlas } from './people-atlas.js';

const byId = (id) => document.getElementById(id);
const query = byId('query');
const form = byId('search');
const results = byId('results');
const heading = byId('result-heading');
const status = byId('search-status');
const matches = byId('matches');
const more = byId('more');
const categories = byId('category-links');
const pageSize = 24;
let site;
let worker;
let sequence = 0;
let selected = '';
let offset = 0;
let timer;

/* ── 검색 ─────────────────────────────────────────── */

function navigate(q, category, focus = true) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (category) params.set('category', category);
  const suffix = params.size ? '?' + params + '#results' : location.pathname;
  if (suffix !== location.search + location.hash) history.pushState(null, '', suffix);
  update(q, category, focus);
}

function update(q, category, focus, syncInput = true) {
  if (syncInput) query.value = q;
  selected = category;
  const active = Boolean(q || category);
  document.body.classList.toggle('is-searching', active);
  results.hidden = !active;
  byId('discovery').hidden = active;
  heading.textContent = category && site?.categories[category] ? site.categories[category] + ' 인물' : '인물 검색 결과';
  for (const item of categories.children) {
    if (item.dataset.category === category) item.setAttribute('aria-current', 'true');
    else item.removeAttribute('aria-current');
  }
  offset = 0;
  matches.replaceChildren();
  more.hidden = true;
  if (active) {
    runSearch();
    if (focus) heading.focus();
  } else {
    sequence++;
    if (focus) query.focus();
  }
}

function resultRow(person) {
  const li = element('li', null, 'result-row');
  const copy = element('div');
  const data = site?.featured.find((item) => item.id === person.id) || person;
  copy.append(link(person.name, profileURL(person.id), 'result-name'));
  const category = site?.categories[person.category];
  copy.append(element('p', [category, person.context].filter(Boolean).join(' · '), 'quiet'));
  const atlas = link(null, atlasURL(person.id), 'result-atlas');
  atlas.append('관계망', icon('arrow', 16));
  atlas.setAttribute('aria-label', person.name + ' 관계망 보기');
  li.append(portrait(data), copy, atlas);
  return li;
}

function runSearch() {
  if (!worker) {
    worker = new Worker(new URL('./people-search.js', import.meta.url), { type: 'module' });
    worker.addEventListener('error', () => {
      worker.terminate();
      worker = null;
      status.textContent = '검색을 시작하지 못했습니다. 다시 검색해 주세요.';
      more.disabled = false;
    });
    worker.addEventListener('message', ({ data }) => {
      if (data.id !== sequence) return;
      more.disabled = false;
      if (data.error) {
        status.textContent = '검색 목록을 불러오지 못했습니다. 다시 검색해 주세요.';
        return;
      }
      if (data.offset === 0) matches.replaceChildren();
      for (const person of data.items) matches.append(resultRow(person));
      offset = data.offset + data.items.length;
      more.hidden = offset >= data.total;
      status.textContent = data.total ? '검색 결과 ' + data.total.toLocaleString('ko-KR') + '명' : '검색 결과가 없습니다. 다른 이름이나 별칭을 입력해 보세요.';
    });
  }
  status.textContent = offset ? '다음 결과를 불러오는 중입니다.' : '공개 인물 목록을 검색하는 중입니다.';
  more.disabled = true;
  worker.postMessage({ id: ++sequence, query: query.value.trim(), category: selected, categoryLabels: site?.categories || {}, offset, size: pageSize });
}

function restore(focus = false) {
  const params = new URLSearchParams(location.search);
  update((params.get('q') || '').slice(0, 120), params.get('category') || '', focus);
  const target = params.get('focus');
  if (validId(target) && target !== atlas.id) focusPerson(target, false);
}

function localLinks(event) {
  const a = event.target.closest('a');
  if (!a || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const url = new URL(a.href);
  if (url.pathname !== location.pathname && !url.pathname.endsWith('/index.html')) return;
  const target = url.searchParams.get('focus');
  event.preventDefault();
  if (target) {
    if (results.hidden === false) navigate('', '', false);
    history.pushState(null, '', '?' + new URLSearchParams({ focus: target }) + '#atlas');
    focusPerson(target, true);
    return;
  }
  const category = url.searchParams.get('category') || '';
  navigate(url.searchParams.get('q') || (category ? query.value.trim() : ''), category, true);
}

/* ── 관계망 ───────────────────────────────────────── */

const atlas = { id: '', person: null, selected: '', types: new Set(Object.keys(TYPES)), request: 0 };
const graph = byId('atlas-graph');
const panel = byId('atlas-panel');

function typeToggles() {
  const group = byId('atlas-types');
  group.replaceChildren();
  for (const [key, { label }] of Object.entries(TYPES)) {
    const button = element('button', label, 'chip t-' + key);
    button.type = 'button';
    button.setAttribute('aria-pressed', String(atlas.types.has(key)));
    button.addEventListener('click', () => {
      if (atlas.types.has(key) && atlas.types.size > 1) atlas.types.delete(key);
      else atlas.types.add(key);
      if (atlas.selected && !atlas.types.has(atlas.selected.split(':')[0])) atlas.selected = '';
      typeToggles();
      drawAtlas();
    });
    group.append(button);
  }
}

function drawAtlas() {
  const person = atlas.person;
  if (!person) return;
  const { nodes, hidden } = renderAtlas(graph, person, atlas, (key) => {
    atlas.selected = key;
    drawAtlas();
  });
  const total = relationsOf(person).length;
  byId('atlas-meta').textContent = '공개 관계 ' + total + '개' + (hidden ? ' · 그래프에는 ' + (nodes.length - hidden) + '개만 표시' : '');
  drawPanel(nodes.find((n) => n.key === atlas.selected));
}

function factList(rows) {
  const dl = element('dl', null, 'panel-facts');
  for (const [label, value] of rows) {
    if (!value) continue;
    dl.append(element('dt', label), element('dd', value));
  }
  return dl;
}

function drawPanel(node) {
  const person = atlas.person;
  const request = ++atlas.request;
  if (!node) {
    const head = element('div', null, 'panel-head');
    const names = element('div');
    names.append(element('strong', person.name, 'panel-name'), element('span', person.description || person.category_kr || '', 'quiet'));
    head.append(portrait(person, 'portrait portrait-md'), names);
    const watched = readWatch().some((row) => row.id === atlas.id);
    const watch = element('button', watched ? '관심 인물 해제' : '관심 인물 추가', 'button subtle');
    watch.type = 'button';
    watch.setAttribute('aria-pressed', String(watched));
    watch.addEventListener('click', () => {
      toggleWatch({ id: atlas.id, ...person });
      drawWatch();
      drawPanel();
    });
    const open = link(null, profileURL(atlas.id), 'button primary wide');
    open.append('전체 프로필 열기', icon('arrow', 16));
    const actions = element('div', null, 'panel-actions');
    actions.append(open, watch);
    panel.replaceChildren(head, factList([
      ['출생', person.birth_date], ['출생지', person.birth_places?.join(', ')], ['학력', person.educations?.slice(0, 2).join(', ')],
      ['직업', person.occupations?.slice(0, 3).join(', ')], ['소속', person.primary_org]
    ]), actions);
    return;
  }

  const head = element('div', null, 'panel-head');
  const mark = element('span', Array.from(node.label)[0], 'node-mark large t-' + node.type);
  mark.setAttribute('aria-hidden', 'true');
  const names = element('div');
  names.append(element('strong', node.label, 'panel-name'), element('span', TYPES[node.type].label + ' · ' + node.sub, 'quiet'));
  head.append(mark, names);
  const relation = element('div', null, 'panel-relation');
  relation.append(element('span', person.name + '과(와)의 관계', 'quiet'), element('strong', TYPES[node.type].label + ' · ' + node.sub),
    element('span', '근거 · ' + (person.source?.startsWith('wikidata') ? '위키데이터' : '인물 원장') + ' 프로필 기록', 'quiet'));
  const body = element('div', null, 'panel-body');
  panel.replaceChildren(head, relation, body);

  if (node.cluster) {
    body.append(element('p', '같은 ' + (node.cluster === 'school' ? '학교' : '출생지') + '의 공개 인물을 찾는 중입니다.', 'quiet'));
    clusterMembers(node.cluster, [node.label], atlas.id).then(({ members, total }) => {
      if (request !== atlas.request) return;
      body.replaceChildren();
      if (!members.length) {
        body.append(element('p', '모아 둔 목록에는 아직 같은 ' + (node.cluster === 'school' ? '학교' : '출생지') + ' 인물이 없습니다.', 'quiet'));
      } else {
        body.append(element('h3', '같은 ' + (node.cluster === 'school' ? '학교' : '출생지') + ' 인물 ' + Math.max(total - 1, members.length).toLocaleString('ko-KR') + '명'));
        const list = element('ul', null, 'member-list');
        for (const member of members.slice(0, 8)) {
          const li = element('li');
          li.append(link(member.name, profileURL(member.id)));
          const center = link(null, atlasURL(member.id), 'member-center');
          center.setAttribute('aria-label', member.name + '을(를) 관계망 중심으로');
          center.append(icon('target', 16), '중심으로');
          li.append(center);
          list.append(li);
        }
        body.append(list);
      }
      body.append(link(node.label + ' 검색하기', searchURL(node.label), 'panel-more'));
    }).catch(() => {
      if (request === atlas.request) body.replaceChildren(element('p', '관련 인물을 불러오지 못했습니다. 다른 항목을 눌렀다가 다시 눌러 주세요.'));
    });
  } else if (node.work) {
    body.append(workButton(node.work));
  } else {
    if (node.type === 'family') body.append(element('p', '이름이 같은 다른 인물이 있을 수 있어 프로필을 자동으로 연결하지 않습니다.', 'quiet'));
    body.append(link(node.label + ' 검색하기', searchURL(node.label), 'panel-more'));
  }
}

async function focusPerson(id, moveFocus) {
  const request = ++atlas.request;
  try {
    const found = await loadProfile(id);
    if (request !== atlas.request) return;
    if (!found) {
      graph.replaceChildren(element('p', '이 인물을 찾을 수 없습니다. 검색에서 다시 골라 주세요.', 'atlas-empty'));
      return;
    }
    atlas.id = found.id;
    atlas.person = found.profile;
    atlas.selected = '';
    byId('atlas-title').textContent = found.profile.name + '의 관계';
    drawAtlas();
    if (moveFocus) {
      byId('atlas').scrollIntoView({ block: 'start' });
      byId('atlas-title').focus({ preventScroll: true });
    }
  } catch {
    if (request === atlas.request) graph.replaceChildren(element('p', '관계망을 불러오지 못했습니다. 새로고침해 주세요.', 'atlas-empty'));
  }
}

function drawWatch() {
  const list = byId('watch-list');
  const rows = readWatch();
  byId('watch-count').textContent = rows.length ? rows.length + '명' : '';
  list.replaceChildren();
  const source = rows.length ? rows : (site?.featured || []).map((p) => ({ id: p.id, name: p.name, note: p.description, featured: true }));
  if (!rows.length) list.append(element('li', '프로필에서 관심 인물로 추가하면 여기에 모입니다. 우선 추천 인물부터 둘러보세요.', 'watch-empty'));
  for (const row of source.slice(0, 6)) {
    const li = element('li');
    const a = link(null, atlasURL(row.id), 'watch-row');
    const copy = element('span', null, 'watch-copy');
    copy.append(element('strong', row.name), element('span', (row.note || '').slice(0, 40), 'quiet'));
    a.append(portrait({ name: row.name, photo_url: site?.featured.find((p) => p.id === row.id)?.photo_url }, 'portrait portrait-sm'), copy, icon('chevron', 16));
    li.append(a);
    list.append(li);
  }
}

/* ── 사이트 메타 ─────────────────────────────────── */

function featuredCard(p) {
  const node = link(null, atlasURL(p.id), 'feature');
  const copy = element('div', null, 'feature-text');
  copy.append(element('span', site.categories[p.category], 'feature-field'), element('h3', p.name), element('p', p.description, 'quiet'));
  node.append(portrait(p), copy);
  return node;
}

function showSite(meta) {
  site = meta;
  const scope = byId('scope');
  scope.replaceChildren('공개 프로필 ');
  scope.append(element('strong', site.counts.profiles.toLocaleString('ko-KR') + '명'), '의 경력·학연·지연·인척을 출처와 함께 잇습니다. 원장 전체는 ',
    element('strong', site.counts.source_records.toLocaleString('ko-KR') + '명'), '입니다.');
  for (const [key, name] of Object.entries(site.categories)) {
    const a = link(name, '?category=' + key + '#results', 'pill');
    a.dataset.category = key;
    categories.append(a);
  }
  byId('featured').replaceChildren(...site.featured.map(featuredCard));
  for (const work of site.works) {
    const li = element('li');
    li.append(workButton(work), ' · ' + work.year);
    byId('works').append(li);
  }
  const date = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeZone: 'Asia/Seoul' }).format(new Date(site.observed_at));
  const publication = byId('publication');
  publication.replaceChildren('수집 기록 기준일 ' + date + ' · 공개 작품 ' + site.counts.works + '편 · 배포 ');
  publication.append(link(site.commit.slice(0, 7), 'https://github.com/pyw31337/people/commit/' + site.commit));
  drawWatch();
  if (!atlas.id) {
    const best = [...site.featured].sort((a, b) => relationsOf(b).length - relationsOf(a).length)[0];
    if (best) focusPerson(best.id, false);
  }
  if (!results.hidden) update(query.value, selected, false);
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  clearTimeout(timer);
  navigate(query.value.trim(), selected);
});
function scheduleSearch(event) {
  if (event.isComposing) return;
  clearTimeout(timer);
  timer = setTimeout(() => {
    const q = query.value.trim();
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (selected) params.set('category', selected);
    history.replaceState(null, '', params.size ? '?' + params : location.pathname);
    update(q, selected, false, false);
  }, 180);
}
query.addEventListener('input', scheduleSearch);
query.addEventListener('compositionend', scheduleSearch);
for (const area of [categories, document.querySelector('.sample-links'), matches, byId('featured'), byId('watch-list'), panel]) {
  area.addEventListener('click', localLinks);
}
byId('clear-search').addEventListener('click', () => navigate('', ''));
more.addEventListener('click', runSearch);
window.addEventListener('popstate', () => restore());

const clusterButton = byId('open-clusters');
const clusterList = byId('cluster-list');
clusterButton.addEventListener('click', async () => {
  clusterList.hidden = !clusterList.hidden;
  clusterButton.setAttribute('aria-expanded', String(!clusterList.hidden));
  if (clusterList.hidden || clusterList.dataset.ready || clusterList.dataset.loading) return;
  clusterList.dataset.loading = 'true';
  clusterList.textContent = '클러스터를 불러오는 중입니다.';
  try {
    const data = await getJSON('data/people_clusters.json');
    clusterList.replaceChildren();
    for (const [title, group] of [['학교', data.alumni_clusters], ['출생 지역', data.regional_clusters]]) {
      const list = element('ul', null, 'line-list');
      for (const row of group.slice(0, 5)) {
        const li = element('li');
        li.append(link(row.cluster, '?q=' + encodeURIComponent(row.cluster) + '#results'), ' · ' + row.count.toLocaleString('ko-KR') + '명');
        list.append(li);
      }
      clusterList.append(element('h3', title), list);
    }
    clusterList.addEventListener('click', localLinks);
    clusterList.dataset.ready = 'true';
  } catch {
    clusterList.textContent = '클러스터를 불러오지 못했습니다. 접었다가 다시 열어 주세요.';
  } finally {
    delete clusterList.dataset.loading;
  }
});

consumeLoginFragment();
typeToggles();
restore();
renderAccount(byId('account'));
loadSite().then(showSite).catch(() => {
  byId('publication').textContent = '데이터 기준일을 확인할 수 없습니다.';
  graph.replaceChildren(element('p', '공개 데이터를 불러오지 못했습니다. 새로고침해 주세요.', 'atlas-empty'));
});
