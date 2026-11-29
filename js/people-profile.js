import { element, getJSON, link, portrait, profileURL, sourceLink, workButton } from './people-common.js';

const area = document.getElementById('profile');
const lookup = new URLSearchParams(location.search).get('id') || '';

function bucket(id) {
  return (Array.from(id).reduce((acc, char) => acc + char.codePointAt(0), 0) % 64).toString(16).padStart(2, '0');
}

const clusterURL = 'data/people_clusters.json';
let clusterPromise;

function searchURL(value) {
  return 'index.html?' + new URLSearchParams({ q: value }) + '#results';
}

function tags(items, searchable = false) {
  if (!items.length) return element('p', '미확인', 'secondary');
  const list = element('ul', null, 'tag-list');
  for (const item of items) {
    const li = element('li');
    li.append(searchable ? link(item, searchURL(item)) : item);
    list.append(li);
  }
  return list;
}

function section(id, title) {
  const node = element('section', null, 'profile-section');
  node.id = id;
  node.append(element('h2', title));
  return node;
}

function facts(profile) {
  const rows = [
    ['출생', profile.birth_date], ['사망', profile.death_date], ['국적', profile.country],
    ['소속', profile.primary_org], ['직책·역할', profile.primary_role], ['별칭', profile.aliases?.join(' · ')]
  ];
  const list = element('dl', null, 'facts');
  for (const [label, value] of rows) {
    if (!value && ['사망', '별칭'].includes(label)) continue;
    const field = element('div');
    field.append(element('dt', label), element('dd', value || '미확인'));
    list.append(field);
  }
  return list;
}

function addClusters(parent, person, key, property, title) {
  parent.append(element('h3', title), tags(person[property] || [], true));
  if (!person[property]?.length) return;

  const toggle = element('details');
  const label = property === 'educations' ? '동문 보기' : '동향 인물 보기';
  toggle.append(element('summary', label));
  const inner = element('div');
  toggle.append(inner);
  parent.append(toggle);

  toggle.addEventListener('toggle', async () => {
    if (!toggle.open || inner.dataset.loaded || inner.dataset.loading) return;
    inner.dataset.loading = '1';
    inner.textContent = '관련 인물을 불러오는 중입니다.';
    try {
      clusterPromise ??= getJSON(clusterURL).catch((error) => {
        clusterPromise = undefined;
        throw error;
      });
      const data = await clusterPromise;
      const byName = new Map(data[key].map((cluster) => [cluster.cluster, cluster]));
      const clusterMembers = new Map();
      for (const title of person[property]) {
        for (const member of byName.get(title)?.members || []) {
          if (member.id !== person.id) clusterMembers.set(member.id, member);
        }
      }
      inner.replaceChildren();
      if (clusterMembers.size) {
        const list = element('ul', null, 'tag-list');
        for (const member of [...clusterMembers.values()].slice(0, 12)) {
          const li = element('li');
          li.append(link(member.name, profileURL(member.id)));
          list.append(li);
        }
        inner.append(list);
      } else {
        inner.textContent = '연결된 프로필이 없습니다. 학교나 지역 이름으로 더 찾아볼 수 있습니다.';
      }
      inner.dataset.loaded = 'true';
    } catch {
      inner.textContent = '관련 인물을 불러오지 못했습니다. 접었다가 다시 열어 주세요.';
    } finally {
      delete inner.dataset.loading;
    }
  });
}

function render(person) {
  document.title = person.name + ' · 렛츠피플';
  document.querySelector('meta[name=description]').content = person.description || person.name + '의 인물 기록';
  const copy = element('div', null, 'profile-copy');
  const label = person.category_kr || '인물';
  copy.append(element('p', label, 'secondary'), element('h1', person.name));
  if (person.description) copy.append(element('p', person.description, 'profile-description'));

  const info = element('div', null, 'profile-hero');
  const figure = element('figure');
  figure.append(portrait(person));
  const credit = person.photo_credit;
  if (person.photo_url) {
    const caption = element('figcaption', null, 'portrait-credit');
    const file = sourceLink('사진 원문', credit?.url || person.photo_url);
    if (file) caption.append(file);
    if (credit?.author) caption.append(' · ' + credit.author);
    if (credit?.license) caption.append(' · ' + credit.license);
    figure.append(caption);
  }
  info.append(copy, figure);

  const bio = section('s-bio', '이력');
  bio.append(facts(person));
  const career = section('s-career', '경력');
  career.append(element('h3', '직업·역할'), tags(person.occupations || []), element('h3', '수상·서훈'), tags(person.awards || []));
  const relations = section('s-relations', '학연·지연');
  addClusters(relations, person, 'alumni_clusters', 'educations', '학력');
  addClusters(relations, person, 'regional_clusters', 'birth_places', '출생지');
  const family = section('s-family', '인척');
  const relationships = (Object.entries({ father: '부', mother: '모', spouse: '배우자' }))
    .flatMap(([key, label]) => (person.family?.[key] || []).map((name) => label + ' · ' + name));
  family.append(tags(relationships));

  const verified = section('s-verification', '재산·범죄·체납');
  verified.append(element('p', '이 프로필에서 공개 원문으로 확인된 재산·범죄·체납 정보는 미확인 상태입니다.', 'secondary'));

  const sources = section('s-sources', '출처');
  const sourceList = element('ul', null, 'simple-list');
  const newsURL = person.id.startsWith('wd-') && person.wikiquote_url
    ? 'https://pyw31337.github.io/news/person/?' + new URLSearchParams({ id: 'wd:' + person.id.slice(3) }) + '#s-q' : null;
  const seen = new Set();
  for (const [label, url] of [['위키데이터·원천 레코드', person.source_url], ['위키백과', person.wikipedia_url],
      ['위키인용집 어록', person.wikiquote_url], ['NewsBoard 발언 탐색', newsURL],
      ...(person.references || []).map(({ title, url }) => [title, url])]) {
    if (!url || seen.has(url)) continue;
    seen.add(url);
    const source = sourceLink(label, url);
    if (source) {
      const li = element('li');
      li.append(source);
      sourceList.append(li);
    }
  }
  if (person.source) {
    const origin = person.source.startsWith('wikidata') ? '위키데이터' :
      { newsboard_people_bio: 'NewsBoard 인물 원장', elite_network: '기존 인물 원장', wikipedia_medical: '위키백과 의료인 목록' }[person.source];
    if (origin) sources.append(element('p', '데이터 공급원 · ' + origin, 'secondary'));
  }
  if (person.observed_at) {
    const date = new Date(person.observed_at);
    if (Number.isFinite(date.valueOf())) sources.append(element('p', '확인일 · ' + new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeZone: 'Asia/Seoul' }).format(date), 'secondary'));
  }
  sources.append(sourceList.children.length ? sourceList : element('p', '연결된 원문이 없습니다.', 'secondary'));
  sources.append(link('정보 정정 요청', 'https://github.com/pyw31337/people/issues/new'));

  const sections = [bio, career, relations, family, verified, sources];
  if (person.works?.length) {
    const works = section('s-works', '관련 작품');
    const list = element('ul', null, 'simple-list');
    for (const work of person.works) {
      const li = element('li');
      li.append(workButton(work), ' · ' + work.role);
      list.append(li);
    }
    works.append(list);
    sections.splice(2, 0, works);
  }
  const nav = element('nav', null, 'profile-nav');
  nav.setAttribute('aria-label', '프로필 목차');
  for (const node of sections) nav.append(link(node.firstChild.textContent, '#' + node.id));
  area.replaceChildren(info, nav, ...sections);
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
}

async function run() {
  if (!/^[a-zA-Z0-9_-]{1,90}$/.test(lookup)) {
    area.replaceChildren(element('h1', '인물을 선택해 주세요', 'status-heading'), link('인물 검색', 'index.html#search'));
    return;
  }

  try {
    let id = lookup;
    let shard = await getJSON('data/profiles/' + bucket(id) + '.json');
    if (!Object.hasOwn(shard.profiles, id)) {
      const aliases = await getJSON('data/profile-aliases.json');
      if (Object.hasOwn(aliases, id)) {
        id = aliases[id];
        shard = await getJSON('data/profiles/' + bucket(id) + '.json');
        const url = new URL(location.href);
        url.searchParams.set('id', id);
        history.replaceState(null, '', url);
      }
    }
    if (Object.hasOwn(shard.profiles, id)) render(shard.profiles[id]);
    else area.replaceChildren(element('h1', '인물을 찾을 수 없습니다', 'status-heading'), link('인물 검색', 'index.html#search'));
  } catch {
    const retry = element('button', '다시 불러오기', 'button subtle');
    retry.type = 'button';
    retry.addEventListener('click', () => location.reload());
    area.replaceChildren(element('h1', '프로필을 불러오지 못했습니다', 'status-heading'), retry);
  }
}
run();
