import {
  atlasURL, clusterMembers, consumeLoginFragment, element, icon, link, loadProfile, portrait, privateFetch, profileURL,
  readWatch, renderAccount, searchURL, sourceLink, toggleWatch, validId, workButton
} from './people-common.js';
import { TYPES, relationsOf, renderAtlas } from './people-atlas.js';

const area = document.getElementById('profile');
const lookup = new URLSearchParams(location.search).get('id') || '';
const toggle = document.getElementById('scope-toggle');
const note = document.getElementById('scope-note');
let scope = 'all';
let current;
let signedIn = '';
let privateData = null; // { facts: { asset, crime, tax, family }, note } for the signed-in viewer

/* Disclosure tiers. The public build only carries open (P0) and limited (P1) facts. */
const TIER = { open: ['공개', 'tier-open'], limited: ['제한', 'tier-limited'], private: ['비공개', 'tier-private'] };
const showPrivate = () => Boolean(signedIn && scope === 'all' && privateData?.facts);

function matchNote(rows) {
  return rows.some((row) => row.match === 'name')
    ? element('p', '이름이 같은 기록을 연결했습니다. 동명이인일 수 있으니 출처와 함께 확인하세요.', 'private-warn') : null;
}

function privateBlock(title, rows, draw) {
  const block = element('div', null, 'private-block');
  const head = element('div', null, 'private-head');
  head.append(icon('lock', 16), element('h3', title), element('span', '비공개', 'tier tier-private'));
  block.append(head);
  for (const row of rows) block.append(draw(row));
  const warn = matchNote(rows);
  if (warn) block.append(warn);
  block.append(element('p', '출처 · ' + [...new Set(rows.map((r) => r.src).filter(Boolean))].join(' · '), 'quiet'));
  return block;
}

function assetRow(row) {
  const item = element('div', null, 'asset-row');
  const title = element('p', null, 'asset-title');
  title.append(element('strong', row.rel || '본인'), ' · ' + (row.year ? row.year + '년 신고' : '연도 미상'));
  if (row.refused) title.append(element('span', '고지거부' + (row.refuse_reason ? ' · ' + row.refuse_reason : ''), 'asset-refused'));
  item.append(title);
  if (row.assets?.length) {
    const list = element('ul', null, 'asset-list');
    for (const line of row.assets) list.append(element('li', line));
    item.append(list);
  }
  return item;
}

function plainRow(fields) {
  return (row) => {
    const dl = element('dl', null, 'detail-list');
    for (const [key, label] of fields) if (row[key]) dl.append(element('dt', label), element('dd', String(row[key])));
    return dl;
  };
}

function noteSection(person) {
  const box = section('s-note', '비공개 노트', '나만 보는 메모입니다. 서버에 암호화해 저장합니다.');
  box.classList.add('private-section');
  const label = element('label', '메모');
  label.htmlFor = 'private-note';
  const text = element('textarea');
  text.id = 'private-note';
  text.rows = 4;
  text.maxLength = 20000;
  text.placeholder = '이 인물에 대한 개인 메모';
  text.value = privateData?.note?.text || '';
  const tagLabel = element('label', '태그 (쉼표로 구분)');
  tagLabel.htmlFor = 'private-tags';
  const tags = element('input');
  tags.id = 'private-tags';
  tags.type = 'text';
  tags.value = (privateData?.note?.tags || []).join(', ');
  const save = element('button', '메모 저장', 'button primary');
  save.type = 'button';
  const status = element('span', '', 'quiet');
  status.setAttribute('role', 'status');
  save.addEventListener('click', async () => {
    save.disabled = true;
    status.textContent = '저장하는 중입니다.';
    try {
      const body = { text: text.value, tags: tags.value.split(',').map((t) => t.trim()).filter(Boolean) };
      const res = await privateFetch('/private/note?' + new URLSearchParams({ id: person.id }), {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
      });
      if (!res) throw new Error('signed out');
      privateData.note = res.deleted ? null : body;
      status.textContent = res.deleted ? '메모를 지웠습니다.' : '저장했습니다.';
    } catch {
      status.textContent = '저장하지 못했습니다. 로그인 상태를 확인하고 다시 눌러 주세요.';
    } finally {
      save.disabled = false;
    }
  });
  const actions = element('div', null, 'note-actions');
  actions.append(save, status);
  box.append(label, text, tagLabel, tags, actions);
  return box;
}
function tierTag(tier) {
  const [label, cls] = TIER[tier];
  return element('span', label, 'tier ' + cls);
}

function shownBirth(value) {
  if (!value) return '';
  return scope === 'preview' ? value.slice(0, 4) + '년' : value;
}

function section(id, title, lede) {
  const node = element('section', null, 'profile-section');
  node.id = id;
  node.append(element('h2', title));
  if (lede) node.append(element('p', lede, 'section-lede'));
  return node;
}

function chips(items, href) {
  const list = element('ul', null, 'chip-list');
  for (const item of items) {
    const li = element('li');
    li.append(href ? link(item, href(item), 'chip-link') : element('span', item, 'chip-static'));
    list.append(li);
  }
  return list;
}

function memberChips(target, kind, names, person) {
  if (!names?.length) return;
  const status = element('p', '같은 ' + (kind === 'school' ? '학교' : '출생지') + ' 인물을 찾는 중입니다.', 'quiet');
  target.append(status);
  clusterMembers(kind, names, person.id).then(({ members, total }) => {
    if (!members.length) {
      status.textContent = '모아 둔 목록에 같은 ' + (kind === 'school' ? '학교' : '출생지') + ' 인물이 아직 없습니다.';
      return;
    }
    const list = element('ul', null, 'chip-list');
    for (const member of members.slice(0, 12)) {
      const li = element('li');
      li.append(link(member.name, profileURL(member.id), 'chip-link'));
      list.append(li);
    }
    status.replaceWith(list, element('p', '같은 ' + (kind === 'school' ? '학교' : '출생지') + ' 공개 인물 ' + total.toLocaleString('ko-KR') + '명 · 근거 위키데이터 ' + (kind === 'school' ? 'P69(학력)' : 'P19(출생지)'), 'quiet'));
  }).catch(() => {
    status.textContent = '관련 인물을 불러오지 못했습니다. 새로고침해 주세요.';
  });
}

function hero(person) {
  const wrap = element('section', null, 'profile-hero');
  wrap.setAttribute('aria-label', '요약');
  const copy = element('div', null, 'profile-copy');
  const h1 = element('h1', person.name);
  const latin = person.aliases?.find((name) => /^[A-Za-z]/.test(name));
  if (latin) h1.append(element('span', latin, 'name-alt'));
  copy.append(h1);
  if (person.description) copy.append(element('p', person.description, 'profile-line'));

  const facts = element('dl', null, 'hero-facts');
  const rows = [
    ['출생', shownBirth(person.birth_date), 'limited'], ['사망', person.death_date, 'open'],
    ['출생지', person.birth_places?.join(', '), 'open'], ['국적', person.country, 'open'],
    ['학력', person.educations?.join(', '), 'open'], ['소속', person.primary_org, 'open'],
    ['직책·역할', person.primary_role, 'open'], ['직업', person.occupations?.slice(0, 4).join(', '), 'open']
  ];
  for (const [label, value, tier] of rows) {
    if (!value) continue;
    const field = element('div');
    const dt = element('dt', label);
    dt.append(tierTag(tier));
    field.append(dt, element('dd', value));
    facts.append(field);
  }
  if (facts.children.length) copy.append(facts);

  const sources = element('div', null, 'hero-sources');
  for (const [label, url] of [['위키데이터', person.source_url], ['위키백과', person.wikipedia_url], ['위키인용집', person.wikiquote_url]]) {
    const a = sourceLink(label, url, 'source-link');
    if (a) {
      a.prepend(icon('external', 15));
      sources.append(a);
    }
  }
  if (sources.children.length) copy.append(sources);

  const side = element('div', null, 'profile-side');
  const figure = element('figure', null, 'profile-figure');
  if (person.photo_url) {
    figure.append(portrait(person, 'portrait portrait-xl'));
    const caption = element('figcaption', null, 'portrait-credit');
    const credit = person.photo_credit;
    const file = sourceLink('사진 원문', credit?.url || person.photo_url);
    if (file) caption.append(file);
    if (credit?.author) caption.append(' · ' + credit.author);
    if (credit?.license) caption.append(' · ' + credit.license);
    figure.append(caption);
  } else {
    const empty = element('div', null, 'portrait-empty');
    empty.append(icon('person', 64), element('span', '출처와 이용 조건이 확인된 사진이 아직 없습니다'));
    figure.append(empty);
  }
  const watched = readWatch().some((row) => row.id === person.id);
  const watch = element('button', null, 'button primary');
  watch.type = 'button';
  watch.setAttribute('aria-pressed', String(watched));
  watch.append(icon('star', 18), watched ? '관심 인물 해제' : '관심 인물 추가');
  watch.addEventListener('click', () => {
    const on = toggleWatch(person);
    watch.setAttribute('aria-pressed', String(on));
    watch.replaceChildren(icon('star', 18), on ? '관심 인물 해제' : '관심 인물 추가');
  });
  const atlas = link(null, atlasURL(person.id), 'button subtle');
  atlas.append(icon('target', 18), '아틀라스에서 보기');
  const actions = element('div', null, 'profile-actions');
  actions.append(watch, atlas);
  side.append(figure, actions);
  wrap.append(copy, side);
  return wrap;
}

function stats(person) {
  const relations = relationsOf(person).length;
  const rows = [
    [relations, '공개 관계'], [person.educations?.length || 0, '학력'], [person.awards?.length || 0, '수상·서훈'],
    [person.works?.length || 0, '관련 작품'], [person.sitelinks || 0, '위키 언어판'],
    [[person.source_url, person.wikipedia_url, person.wikiquote_url, ...(person.references || []).map((r) => r.url)].filter(Boolean).length, '출처']
  ];
  const strip = element('section', null, 'stat-strip');
  strip.setAttribute('aria-label', '핵심 수치');
  for (const [value, label] of rows) {
    const item = element('div');
    item.append(element('strong', value.toLocaleString('ko-KR')), element('span', label));
    strip.append(item);
  }
  return strip;
}

function render(person) {
  current = person;
  document.title = person.name + ' · 렛츠피플';
  document.querySelector('meta[name=description]').content = person.description || person.name + '의 인물 기록';
  document.getElementById('crumb-field').textContent = person.category_kr || '인물';
  document.getElementById('crumb-name').textContent = person.name;

  const bio = section('s-bio', '이력');
  if (person.description) bio.append(element('p', person.description, 'prose'));
  const life = [person.birth_date && shownBirth(person.birth_date) + ' 출생', person.birth_places?.[0] && person.birth_places[0] + ' 출신',
    person.death_date && person.death_date + ' 사망'].filter(Boolean);
  if (life.length) bio.append(element('p', life.join(' · '), 'quiet'));

  const career = section('s-career', '경력', '직업, 소속과 수상 기록');
  const careerRows = element('dl', null, 'detail-list');
  for (const [label, value] of [['직책·역할', person.primary_role], ['소속', person.primary_org]]) {
    if (value) careerRows.append(element('dt', label), element('dd', value));
  }
  if (careerRows.children.length) career.append(careerRows);
  if (person.occupations?.length) career.append(element('h3', '직업'), chips(person.occupations));
  if (person.awards?.length) career.append(element('h3', '수상·서훈'), chips(person.awards));
  if (career.children.length === 2) career.append(element('p', '공개 원문으로 확인된 경력 기록이 아직 없습니다.', 'quiet'));

  const verification = section('s-verification', '재산 · 범죄 · 체납');
  const facts = showPrivate() ? privateData.facts : {};
  const privateCount = { asset: facts.asset?.length || 0, crime: facts.crime?.length || 0, tax: facts.tax?.length || 0 };
  if (showPrivate()) {
    if (facts.asset?.length) verification.append(privateBlock('재산 · 가족별 신고 내역', facts.asset, assetRow));
    if (facts.crime?.length) verification.append(privateBlock('범죄 · 사건 기록', facts.crime, plainRow([['category', '분류'], ['faction', '소속'], ['role', '역할'], ['summary', '내용']])));
    if (facts.tax?.length) verification.append(privateBlock('체납', facts.tax, plainRow([['category_kr', '구분'], ['delinquent_item', '세목'], ['delinquent_amount_fmt', '체납액'], ['overdue_period', '체납 기간'], ['jurisdiction', '관할'], ['due_date', '납기']])));
    if (!privateCount.asset && !privateCount.crime && !privateCount.tax) {
      verification.append(element('p', '비공개 원장에도 이 인물의 재산·범죄·체납 기록이 없습니다.', 'quiet'));
    }
  } else {
    const lock = element('p', null, 'verify-note');
    lock.append(icon('lock', 18), '이 프로필에서 공개 원문으로 확인된 재산·범죄·체납 정보는 미확인 상태입니다.');
    verification.append(lock, element('p', signedIn && scope === 'preview'
      ? '뉴스보드 미리보기에서는 비공개 등급을 숨깁니다.'
      : '비공개 등급 자료는 공개 배포에 포함하지 않습니다. 렛츠피플 계정으로 로그인하면 볼 수 있습니다.', 'quiet'));
  }

  const school = section('s-school', '학연');
  if (person.educations?.length) {
    school.append(chips(person.educations, searchURL));
    memberChips(school, 'school', person.educations, person);
  } else school.append(element('p', '학력 기록이 없습니다.', 'quiet'));

  const region = section('s-region', '지연');
  if (person.birth_places?.length) {
    region.append(chips(person.birth_places, searchURL));
    memberChips(region, 'region', person.birth_places, person);
  } else region.append(element('p', '출생지 기록이 없습니다.', 'quiet'));

  const family = section('s-family', '인척');
  const relatives = Object.entries({ father: '부', mother: '모', spouse: '배우자' })
    .flatMap(([key, label]) => (person.family?.[key] || []).map((name) => ({ label, name })));
  if (relatives.length) {
    const list = element('ul', null, 'people-list');
    for (const { label, name } of relatives) {
      const li = element('li');
      const copy = element('span', null, 'people-copy');
      copy.append(link(name, searchURL(name)), element('span', label, 'quiet'));
      li.append(portrait({ name }, 'portrait portrait-sm'), copy, tierTag('open'));
      list.append(li);
    }
    family.append(list, element('p', '위키데이터 가족 기록입니다. 이름이 같은 다른 인물이 있을 수 있어 프로필을 자동으로 연결하지 않습니다.', 'quiet'));
  } else family.append(element('p', '공개된 가족 기록이 없습니다.', 'quiet'));
  if (facts.family?.length) {
    family.append(privateBlock('가족 원장', facts.family, plainRow([['name', '이름'], ['sub', '관계'], ['role', '설명'], ['birth', '출생'], ['summary', '요약']])));
  }

  const map = section('s-atlas', '관계망');
  const mapHead = element('div', null, 'section-head-link');
  const atlasLink = link(null, atlasURL(person.id), 'inline-link');
  atlasLink.append('아틀라스에서 크게 보기', icon('arrow', 16));
  mapHead.append(atlasLink);
  const mini = element('div', null, 'atlas-graph atlas-mini');
  const state = { types: new Set(Object.keys(TYPES)), selected: '' };
  const draw = () => renderAtlas(mini, person, state, (key) => {
    state.selected = key;
    draw();
  });
  draw();
  map.append(mapHead, mini);

  const sections = [bio, career, verification, school, region, family, map];
  if (person.works?.length) {
    const works = section('s-works', '관련 작품');
    const list = element('ul', null, 'line-list');
    for (const work of person.works) {
      const li = element('li');
      li.append(workButton(work), ' · ' + work.role);
      list.append(li);
    }
    works.append(list);
    sections.splice(2, 0, works);
  }

  const sources = section('s-sources', '출처');
  const sourceList = element('ol', null, 'source-list');
  const newsURL = person.id.startsWith('wd-') && person.wikiquote_url
    ? 'https://pyw31337.github.io/news/person/?' + new URLSearchParams({ id: 'wd:' + person.id.slice(3) }) + '#s-q' : null;
  const seen = new Set();
  for (const [label, url] of [['위키데이터·원천 레코드', person.source_url], ['위키백과', person.wikipedia_url],
      ['위키인용집 어록', person.wikiquote_url], ['NewsBoard 발언 비교', newsURL],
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
  sources.append(sourceList.children.length ? sourceList : element('p', '연결된 원문이 없습니다.', 'quiet'));
  const meta = [];
  if (person.source) {
    const origin = person.source.startsWith('wikidata') ? '위키데이터' :
      { newsboard_people_bio: 'NewsBoard 인물 원장', elite_network: '기존 인물 원장', wikipedia_medical: '위키백과 의료인 목록' }[person.source];
    if (origin) meta.push('데이터 공급원 · ' + origin);
  }
  if (person.observed_at) {
    const date = new Date(person.observed_at);
    if (Number.isFinite(date.valueOf())) meta.push('확인일 · ' + new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeZone: 'Asia/Seoul' }).format(date));
  }
  if (meta.length) sources.append(element('p', meta.join(' · '), 'quiet'));
  sources.append(link('정보 정정 요청', 'https://github.com/pyw31337/people/issues/new', 'inline-link'));
  if (showPrivate()) sections.splice(sections.length - 1, 0, noteSection(person));
  sections.push(sources);

  /* Table of contents in the LDS people ontology order. */
  const nav = element('nav', null, 'profile-toc');
  nav.setAttribute('aria-label', '프로필 목차');
  const has = (id) => sections.some((s) => s.id === id);
  const toc = [
    ['이력', 's-bio', ''], ['경력', 's-career', String((person.occupations?.length || 0) + (person.awards?.length || 0) || '')],
    ['재산', 's-verification', showPrivate() ? String(privateCount.asset || '없음') : '미확인'], ['학연', 's-school', String(person.educations?.length || '')],
    ['지연', 's-region', String(person.birth_places?.length || '')], ['인척', 's-family', String(relatives.length + (facts.family?.length || 0) || '')],
    ['범죄', 's-verification', showPrivate() ? String(privateCount.crime || '없음') : '미확인'],
    ['체납', 's-verification', showPrivate() ? String(privateCount.tax || '없음') : '미확인'],
    ...(has('s-works') ? [['관련 작품', 's-works', String(person.works.length)]] : []),
    ...(has('s-note') ? [['비공개 노트', 's-note', privateData?.note ? '1' : '']] : []),
    ['관계망', 's-atlas', String(relationsOf(person).length || '')], ['출처', 's-sources', String(sourceList.children.length || '')]
  ];
  for (const [label, id, count] of toc) {
    const a = link(null, '#' + id, 'toc-link');
    a.append(element('span', label), element('span', count, 'toc-count'));
    if (count === '미확인' || count === '없음') a.classList.add('is-empty');
    nav.append(a);
  }
  const body = element('div', null, 'profile-body');
  const column = element('div', null, 'profile-sections');
  column.append(...sections);
  body.append(nav, column);

  area.replaceChildren(hero(person), stats(person), body);
  toggle.hidden = false;
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
}

function showNote() {
  for (const button of toggle.querySelectorAll('button')) button.setAttribute('aria-pressed', String(button.dataset.scope === scope));
  note.hidden = false;
  note.dataset.scope = scope;
  note.textContent = scope === 'preview'
    ? '뉴스보드 방문자에게 보일 화면입니다. 제한 항목은 가공되어(생년월일 → 연도) 나갑니다.'
    : signedIn
      ? '전체 보기입니다. ' + signedIn + ' 계정으로 비공개 등급까지 함께 보고 있습니다.'
      : '전체 보기입니다. 이 공개 배포에는 공개·제한 등급만 들어 있고, 비공개 등급은 렛츠피플 계정으로 로그인해야 보입니다.';
}

function setScope(next) {
  scope = next;
  showNote();
  if (current) {
    const y = scrollY;
    render(current);
    scrollTo(0, y);
  }
}
toggle.addEventListener('click', (event) => {
  const button = event.target.closest('button[data-scope]');
  if (button) setScope(button.dataset.scope);
});

async function loadPrivate(person) {
  privateData = null;
  if (!signedIn) return;
  try {
    privateData = await privateFetch('/private/person?' + new URLSearchParams({ id: person.id, name: person.name }));
  } catch {
    privateData = null;
  }
}

function rerender() {
  if (!current) return;
  const y = scrollY;
  render(current);
  showNote();
  scrollTo(0, y);
}

async function run() {
  consumeLoginFragment();
  const account = renderAccount(document.getElementById('account'), async (email) => {
    signedIn = email;
    privateData = null;
    rerender();
  });
  if (!validId(lookup)) {
    area.replaceChildren(element('h1', '인물을 선택해 주세요', 'status-heading'), link('인물 검색', 'index.html#search'));
    return;
  }
  try {
    const found = await loadProfile(lookup);
    if (!found) {
      area.replaceChildren(element('h1', '인물을 찾을 수 없습니다', 'status-heading'), link('인물 검색', 'index.html#search'));
      return;
    }
    if (found.id !== lookup) {
      const url = new URL(location.href);
      url.searchParams.set('id', found.id);
      history.replaceState(null, '', url);
    }
    render(found.profile);
    showNote();
    signedIn = await account;
    if (signedIn) {
      await loadPrivate(found.profile);
      rerender();
    }
  } catch {
    const retry = element('button', '다시 불러오기', 'button subtle');
    retry.type = 'button';
    retry.addEventListener('click', () => location.reload());
    area.replaceChildren(element('h1', '프로필을 불러오지 못했습니다', 'status-heading'), retry);
  }
}
run();
