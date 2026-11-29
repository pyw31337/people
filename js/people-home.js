import { element, getJSON, link, portrait, profileURL, workButton } from './people-common.js';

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
  copy.append(link(person.name, profileURL(person.id)));
  const category = site?.categories[person.category];
  copy.append(element('p', [category, person.context].filter(Boolean).join(' · '), 'secondary'));
  li.append(portrait(data), copy);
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
}

function featuredCard(p) {
  const node = link(null, profileURL(p.id), 'feature');
  const copy = element('div', null, 'feature-text');
  copy.append(element('span', site.categories[p.category]), element('h3', p.name), element('p', p.description, 'secondary'));
  node.append(portrait(p), copy);
  return node;
}

function showSite(meta) {
  site = meta;
  byId('scope').textContent = '검색 가능한 공개 프로필 ' + site.counts.profiles.toLocaleString('ko-KR') + '명';
  for (const [key, name] of Object.entries(site.categories)) {
    const a = link(name, '?category=' + key + '#results');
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
  if (!results.hidden) update(query.value, selected, false);
}

function localSearchLinks(event) {
  const a = event.target.closest('a');
  if (!a || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const url = new URL(a.href);
  event.preventDefault();
  const category = url.searchParams.get('category') || '';
  navigate(url.searchParams.get('q') || (category ? query.value.trim() : ''), category, true);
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
categories.addEventListener('click', localSearchLinks);
document.querySelector('.sample-links').addEventListener('click', localSearchLinks);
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
      const list = element('ul', null, 'simple-list');
      for (const row of group.slice(0, 5)) {
        const li = element('li');
        li.append(link(row.cluster, '?q=' + encodeURIComponent(row.cluster) + '#results'));
        list.append(li);
      }
      clusterList.append(element('h3', title), list);
    }
    clusterList.addEventListener('click', localSearchLinks);
    clusterList.dataset.ready = 'true';
  } catch {
    clusterList.textContent = '클러스터를 불러오지 못했습니다. 접었다가 다시 열어 주세요.';
  } finally {
    delete clusterList.dataset.loading;
  }
});

restore();
getJSON('data/site.json').then(showSite).catch(() => {
  byId('publication').textContent = '데이터 기준일을 확인할 수 없습니다.';
});