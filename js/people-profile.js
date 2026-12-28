import { renderNewsBlock } from './people-news.js';
import {
  avatar, canonicalProfileURL, categoryClass, clusterMembers, consumeLoginFragment, correctionLink,
  directoryURL, element, evidenceBlock, evidenceFor, getJSON, icon, infoTip, link,
  loadProfile, monogram, periodText, portrait, privateFetch, profileURL, readWatch, renderAccount, searchURL, sourceLink,
  toggleWatch, validId, workButton, workURL, ldsDate } from './people-common.js';
import { TYPES, relationsOf, renderAtlas, renderDetail } from './people-atlas.js';

const area = document.getElementById('profile');
const params = new URLSearchParams(location.search);
let lookup = document.body.dataset.profileId || params.get('id') || params.get('focus') || '';
// Legacy links use "wd:Q123" (or a bare QID); profile IDs use "wd-Q123".
if (/^(?:wd:)?Q\d+$/.test(lookup)) lookup = 'wd-' + lookup.replace(/^wd:/, '');
let person = null;
let signedIn = '';
let privateData = null;
const state = { types: new Set(Object.keys(TYPES)), selected: '' };
let graphEl;
let detailEl;

function section(id, title, lede) {
  const node = element('section', null, 'profile-section');
  node.id = id;
  const head = element('h2', title);
  head.tabIndex = -1;
  if (lede) head.append(' ', infoTip(lede, title));
  node.append(head);
  return node;
}

const historyKinds = {
  career: '경력·학력', works: '작품·수상', activity: '공식 활동', report: '공개 활동 보도',
  speech: '공식 연설문', quote: '발언 인용', research: '연구'
};
const historyFields = {
  positions: '직책', primary_role: '직책', primary_org: '소속', teams: '소속 팀',
  occupations: '직업', educations: '학력', degrees: '학위', awards: '수상', notable_works: '작품'
};

function historySection(person) {
  const summary = person.history;
  const block = section('s-timeline', '기록 타임라인',
    `기록 ${summary.count.toLocaleString('ko-KR')}건`);
  const controls = element('div', null, 'history-controls');
  const status = element('p', '', 'quiet');
  status.setAttribute('role', 'status');
  const list = element('ol', null, 'fact-list history-list');
  const more = element('button', '기록 더 보기', 'text-button');
  more.type = 'button';
  more.hidden = true;
  block.append(controls, status, list, more);
  let records = [];
  let shown = 12;
  let kind = 'all';

  function render() {
    list.replaceChildren();
    const selected = kind === 'all' ? records : records.filter(row => row.kind === kind);
    for (const row of selected.slice(0, shown)) {
      const item = element('li');
      const stamp = row.start || row.end ? [row.start || '시작일 미상', row.end || ''].join('–').replace(/–$/, '') : row.date;
      const label = [historyKinds[row.kind], historyFields[row.field], { published: '게시일', domestic_release: '국내 개봉일' }[row.date_role], row.primary_quote ? '공식 원문' : row.quote ? '기사 제목 인용' : '']
        .filter(Boolean).join(' · ');
      item.append(element('span', [stamp, label].join(' · '), 'quiet'), row.work_id ? link(row.title, workURL(row.work_id), 'inline-link') : element('strong', row.title));
      if (row.detail) item.append(element('span', row.detail));
      if (row.quote) item.append(element('blockquote', row.quote));
      const links = element('ul', null, 'history-sources');
      for (const source of row.sources) {
        const redirect = new URL(source.url).hostname === 'news.google.com';
        const a = sourceLink(source.publisher + (redirect ? ' · Google 뉴스 경유' : ''), source.url);
        if (a) {
          const li = element('li');
          li.append(a);
          links.append(li);
        }
      }
      item.append(links);
      list.append(item);
    }
    more.hidden = shown >= selected.length;
    status.textContent = `${selected.length}건 중 ${Math.min(shown, selected.length)}건 표시`;
  }

  more.addEventListener('click', () => {
    shown += 12;
    render();
  });

  async function load() {
    status.textContent = '기록을 불러오는 중입니다.';
    controls.replaceChildren();
    try {
      const payload = await getJSON('data/history/' + encodeURIComponent(person.id) + '.json');
      if (payload.id !== person.id || !Array.isArray(payload.records)) throw new Error('Invalid history');
      records = payload.records;
      for (const [key, title] of [['all', '전체'], ...Object.entries(historyKinds)]) {
        if (key !== 'all' && !records.some(row => row.kind === key)) continue;
        const control = element('button', title, 'text-button');
        control.type = 'button';
        control.setAttribute('aria-pressed', key === kind ? 'true' : 'false');
        control.addEventListener('click', () => {
          kind = key;
          shown = 12;
          for (const button of controls.children) button.setAttribute('aria-pressed', String(button === control));
          render();
        });
        controls.append(control);
      }
      render();
    } catch {
      status.textContent = '기록을 불러오지 못했습니다.';
      const retry = element('button', '다시 시도', 'text-button');
      retry.type = 'button';
      retry.addEventListener('click', load, { once: true });
      controls.append(retry);
    }
  }

  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        observer.disconnect();
        load();
      }
    }, { rootMargin: '200px' });
    observer.observe(block);
  } else {
    load();
  }
  return block;
}

function factItems(person, field, label, values, href, note) {
  const list = element('ul', null, 'fact-list card-grid');
  for (const value of values) {
    const item = element('li', null, 'info-card');
    item.append(href ? link(value, href(value), 'inline-link card-title') : element('b', value, 'card-title'));
    const extra = note?.(value);
    if (extra) item.append(element('span', extra, 'card-sub'));
    item.append(evidenceBlock(person, label, value, evidenceFor(person, field, value)));
    list.append(item);
  }
  return list;
}

/** Dated career cards (positions, party, affiliations, teams): period small and gray, bold title, gray detail. */
function datedList(person, field, label, rows, pick) {
  const list = element('ul', null, 'fact-list dated-list card-grid');
  for (const row of rows) {
    const name = row[pick];
    const item = element('li', null, 'info-card');
    const period = periodText(row.start, row.end);
    if (period) item.append(element('span', period, 'card-period'));
    item.append(element('b', name, 'card-title'));
    if (row.detail) item.append(element('span', row.detail, 'card-sub'));
    item.append(evidenceBlock(person, label, name, evidenceFor(person, field, name)));
    list.append(item);
  }
  return list;
}

/** National Assembly record: terms, party, district, committees, legislative counts and the official career lines. */
function assemblySection(person) {
  const row = person.assembly;
  if (!row) return null;
  const block = section('s-assembly', '국회 약력', '열린국회정보(국회 공개 자료)에 기록된 의원 정보입니다.');
  const terms = (row.ages || []).length ? '제' + row.ages.join('·') + '대 국회의원' : '국회의원';
  const summary = [terms, row.district, row.party, row.reelect, row.current ? '현직' : ''].filter(Boolean).join(' · ');
  block.append(element('p', summary, 'prose'));
  const facts = element('dl', null, 'detail-list');
  const add = (label, value) => { if (value) facts.append(element('dt', label), element('dd', value)); };
  add('소속 위원회', row.committees);
  add('당적 변경', row.switches ? row.switches + '회' : '');
  const counts = [row.lead != null && '대표발의 ' + row.lead.toLocaleString('ko-KR') + '건', row.passed != null && '가결 ' + row.passed.toLocaleString('ko-KR') + '건',
    row.co != null && '공동발의 ' + row.co.toLocaleString('ko-KR') + '건', row.votes != null && '표결 ' + row.votes.toLocaleString('ko-KR') + '회'].filter(Boolean);
  add('의정활동', counts.join(' · '));
  if (facts.children.length) block.append(facts);
  if (row.terms?.length) {
    block.append(element('h3', '임기'));
    const list = element('ul', null, 'fact-list');
    for (const [age, party, district, kind] of row.terms) {
      list.append(element('li', ['제' + age + '대', kind, district, party].filter(Boolean).join(' · ')));
    }
    block.append(list);
  }
  if (row.career?.length) {
    // The official text marks its own headings with "●" (학력, 경력 …); each heading starts a new list.
    let list = null;
    for (const line of row.career) {
      if (line.startsWith('●')) {
        block.append(element('h3', line.replace(/^●\s*/, '')));
        list = null;
        continue;
      }
      if (!list) {
        if (block.lastElementChild?.tagName !== 'H3') block.append(element('h3', '약력'));
        list = element('ul', null, 'fact-list assembly-career');
        block.append(list);
      }
      list.append(element('li', line));
    }
  }
  if (row.election_22) {
    const e = row.election_22;
    block.append(element('h3', '제22대 국회의원선거'));
    block.append(element('p', [e.kind, e.district, e.party, e.share != null ? '득표율 ' + e.share.toFixed(2) + '%' : '',
      e.votes ? e.votes.toLocaleString('ko-KR') + '표' : ''].filter(Boolean).join(' · ') + ' (중앙선거관리위원회 당선인 정보)', 'prose'));
  }
  const simpleList = (title, rows, render) => {
    if (!rows?.length) return;
    block.append(element('h3', title));
    const list = element('ul', null, 'fact-list');
    for (const r of rows) list.append(element('li', render(r)));
    block.append(list);
  };
  simpleList('위원회 경력', row.committee_careers, (r) => [r.title, [r.start, r.end || '현재'].filter(Boolean).join(' ~ ')].join(' · '));
  simpleList('겸직 결정', row.concurrent_posts, (r) => [r.org, r.position, r.date, r.decision].filter(Boolean).join(' · '));
  simpleList('직무상 국외활동 신고', row.overseas_trips, (r) => ['제' + r.term + '대', r.period, r.destination, r.purpose, r.funded_by && '경비 ' + r.funded_by].filter(Boolean).join(' · '));
  const links = element('p');
  const official = sourceLink('열린국회정보 국회의원 정보', 'https://open.assembly.go.kr/portal/data/service/selectAPIServicePage.do/OOWY4R001216HX11439');
  if (official) links.append(official);
  if (row.homepage) {
    const home = sourceLink('의원 홈페이지', row.homepage);
    if (home) links.append(' · ', home);
  }
  for (const [key, label] of [['youtube', '유튜브'], ['blog', '블로그'], ['facebook', '페이스북'], ['x', 'X']]) {
    const url = row.sns?.[key];
    const a = url && sourceLink('의원 ' + label, url);
    if (a) links.append(' · ', a);
  }
  if (row.link?.basis?.length) block.append(element('p', '프로필 연결 근거 · ' + row.link.basis.join(', ') + ' (점수 ' + row.link.score + ')', 'quiet'));
  block.append(links, correctionLink(person, '국회 약력'));
  return block;
}

/** DART 정기보고서 임원 현황: 회사·직위·등기 여부·담당 업무·주요 경력(공시 원문 링크). */
function dartSection(person) {
  const rows = person.dart;
  if (!rows?.length) return null;
  const block = section('s-dart', '공시 임원 기록', '금융감독원 전자공시(DART) 정기보고서의 임원 현황입니다. 결산기준일 기준이며 출생은 연도만 둡니다.');
  const list = element('ul', null, 'fact-list');
  for (const r of rows) {
    const item = element('li');
    item.append(element('b', [r.company, r.role].filter(Boolean).join(' · ')),
      element('span', ' ' + [r.registered, r.fulltime, r.basis_date && r.basis_date + ' 기준', r.tenure_end && '임기 만료 ' + r.tenure_end].filter(Boolean).join(' · '), 'quiet'));
    if (r.duty) item.append(element('div', '담당 · ' + r.duty, 'quiet'));
    if (r.career) item.append(element('div', '주요 경력 · ' + r.career, 'quiet'));
    const a = r.url && sourceLink('공시 원문', r.url);
    if (a) item.append(' ', a);
    list.append(item);
  }
  block.append(list);
  const basis = rows[0].link?.basis;
  if (basis?.length) block.append(element('p', '프로필 연결 근거 · ' + basis.join(', '), 'quiet'));
  block.append(correctionLink(person, '공시 임원 기록'));
  return block;
}

/** 국회 인사청문회 대상 기록(열린국회정보 인사청문회). */
function hearingSection(person) {
  const rows = person.hearings;
  if (!rows?.length) return null;
  const block = section('s-hearing', '인사청문', '국회 인사청문 요청안과 처리 결과입니다(열린국회정보).');
  const list = element('ul', null, 'fact-list');
  for (const r of rows) {
    const item = element('li');
    item.append(element('b', r.title + ' 후보자'),
      element('span', ' ' + [r.committee, r.hearing && '청문 ' + r.hearing, r.decided && '처리 ' + r.decided, r.result].filter(Boolean).join(' · '), 'quiet'));
    const a = r.url && sourceLink('의안 원문', r.url);
    if (a) item.append(' ', a);
    list.append(item);
  }
  block.append(list, correctionLink(person, '인사청문'));
  return block;
}

/** Why-now news: headlines come from the NewsBoard bundle (loaded in the browser); the originals stay there. */
function newsSection(person) {
  const row = person.newsboard;
  if (!row) return null;
  const block = section('s-news', '왜 지금 뜨는가 · 최신 보도',
    '기사 제목과 링크는 뉴스보드가 수집한 것이며, 원문은 각 언론사에 있습니다. 출처 · 뉴스보드');
  const host = element('div', null, 'news-block');
  host.append(element('p', '뉴스를 불러오는 중입니다.', 'quiet'));
  block.append(host);
  renderNewsBlock(host, person, row).catch(() => {
    host.replaceChildren(element('p', '뉴스를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.', 'quiet'));
  });
  return block;
}

const RELATIVE_LABELS = { father: '부', mother: '모', spouse: '배우자', sibling: '형제자매', child: '자녀' };

const LEVELS = { full: '정보 충실', basic: '기본 정보', thin: '이름만 확인됨' };

/** Says plainly how much is known, what is missing, and how to add it (only for basic and thin profiles). */
function infoPanel(person) {
  const level = person.info_level;
  if (!level || level === 'full') return null;
  const missing = [
    ['사진', person.photo_url], ['출생연도', person.birth_date], ['학력', person.educations?.length],
    ['출생지', person.birth_places?.length], ['직위·소속', person.positions?.length || person.primary_org],
    ['공식 원문', person.field_evidence?.length || person.history?.count || person.references?.length]
  ].filter(([, value]) => !value).map(([name]) => name);
  const box = element('aside', null, 'info-panel info-' + level);
  box.setAttribute('aria-label', '정보 충실도');
  box.append(element('strong', LEVELS[level], 'info-chip'));
  const text = level === 'thin'
    ? '이름과 한 줄 소개만 확인된 항목입니다. 다른 인물과 구분할 근거가 부족해 검색 순위가 낮게 표시됩니다.'
    : '공개 원문으로 확인된 정보가 일부입니다.';
  box.append(element('span', text));
  if (missing.length) box.append(element('span', '아직 확인되지 않은 항목 · ' + missing.join(' · '), 'quiet'));
  box.append(correctionLink(person, '정보 제공'));
  return box;
}

function factBox(label, value) {
  const box = element('div', null, 'fact-box');
  box.append(element('dt', label));
  const data = element('dd', value || '미등록', value ? '' : 'na');
  box.append(data);
  return box;
}

function hero(person) {
  const wrap = element('div', null, 'hero');
  const card = element('div', null, 'who-card ' + categoryClass(person.category));

  const figure = element('div', null, 'who-photo');
  if (person.photo_url) {
    const img = element('img');
    img.src = person.photo_url;
    img.alt = person.name + ' 사진';
    img.decoding = 'async';
    img.addEventListener('error', () => {
      img.remove();
      figure.append(element('span', monogram(person.name), 'mono'));
    }, { once: true });
    figure.append(img);
  } else {
    figure.append(element('span', monogram(person.name), 'mono'));
  }

  const copy = element('div', null, 'who-copy');
  copy.append(element('span', person.category_kr || '인물', 'cat-chip'));
  const h1 = element('h1', person.name);
  const latin = (person.aliases || []).find((name) => /^[A-Za-z]/.test(name) && name.toLowerCase() !== person.name.toLowerCase());
  if (latin) h1.append(element('span', latin, 'name-alt'));
  copy.append(h1);
  if (person.description) copy.append(element('p', person.description, 'lede'));

  const actions = element('div', null, 'who-actions');
  const watched = readWatch().some((row) => row.id === person.id);
  const watch = element('button', null, 'btn primary');
  watch.type = 'button';
  watch.setAttribute('aria-pressed', String(watched));
  watch.append(icon('heart', 17), watched ? '좋아요 해제' : '좋아요');
  watch.addEventListener('click', () => {
    const on = toggleWatch(person);
    watch.setAttribute('aria-pressed', String(on));
    watch.replaceChildren(icon('heart', 17), on ? '좋아요 해제' : '좋아요');
    renderDetail(detailEl, person, selectedNode(), () => drawAtlas());
  });
  const category = link(null, directoryURL({ category: person.category }), 'btn');
  category.append(person.category_kr + ' 인물', icon('chevron', 13));
  const sources = link(null, location.pathname + location.search + '#s-sources', 'btn');
  sources.append('출처 보기');
  const share = element('button', '주소 복사', 'btn');
  share.type = 'button';
  share.addEventListener('click', async () => {
    const address = canonicalProfileURL(person);
    try {
      await navigator.clipboard.writeText(address);
      share.textContent = '주소 복사됨';
    } catch {
      window.prompt('프로필 주소를 복사하세요.', address);
    }
  });
  actions.append(watch, category, sources, share);
  copy.append(actions);

  card.append(figure, copy);

  const atlasCard = element('section', null, 'atlas-card');
  atlasCard.id = 'atlas';
  atlasCard.setAttribute('aria-label', person.name + '의 관계 지도');
  const bar = element('div', null, 'atlas-bar');
  const center = element('span', null, 'cb');
  center.append('중심 인물 ', element('b', person.name));
  const relations = element('span', null, 'cb');
  relations.id = 'atlas-meta';
  const source = element('span', null, 'cb');
  source.append('노드별 근거');
  const types = element('div', null, 'types');
  types.id = 'atlas-types';
  types.setAttribute('role', 'group');
  types.setAttribute('aria-label', '보여 줄 관계 유형');
  const nodeCounts = new Map();
  for (const node of relationsOf(person)) nodeCounts.set(node.type, (nodeCounts.get(node.type) || 0) + 1);
  for (const [key, type] of Object.entries(TYPES)) {
    if (!nodeCounts.get(key)) continue;
    const button = element('button', null, 'tchip t-' + key);
    button.type = 'button';
    button.dataset.type = key;
    button.setAttribute('aria-pressed', String(state.types.has(key)));
    button.append(element('i'), type.label);
    button.addEventListener('click', () => {
      if (state.types.has(key) && state.types.size > 1) state.types.delete(key);
      else state.types.add(key);
      if (state.selected && !state.types.has(state.selected.split(':')[0])) state.selected = '';
      button.setAttribute('aria-pressed', String(state.types.has(key)));
      drawAtlas();
    });
    types.append(button);
  }
  bar.append(center, relations, source, types);
  graphEl = element('div', null, 'atlas-graph');
  detailEl = element('div', null, 'atlas-detail');
  detailEl.setAttribute('aria-live', 'polite');
  atlasCard.append(bar, graphEl, detailEl);

  wrap.append(card, atlasCard);
  return wrap;
}

function factBand(person) {
  // A full-width key/value band under the hero: one ruled line above four
  // labelled values, no boxes. Long role lists get a whole column to breathe in.
  const facts = element('dl', null, 'fact-grid');
  facts.setAttribute('aria-label', '기본 정보');
  const birth = (person.birth_date || '').slice(0, 4);
  facts.append(
    factBox('출생', birth),
    factBox('출생지', (person.birth_places || []).join(', ')),
    factBox('학력', (person.educations || []).slice(0, 2).join(', ')),
    factBox('직업', (person.occupations || []).slice(0, 3).join(', ') || person.primary_role)
  );
  if (birth) {
    facts.firstElementChild.querySelector('dd').append(
      evidenceBlock(person, '출생연도', birth, evidenceFor(person, 'birth_date', birth)));
  }
  return facts;
}

function selectedNode() {
  return relationsOf(person).find((node) => node.key === state.selected);
}

function drawAtlas() {
  if (!person) return;
  const { nodes, hidden } = renderAtlas(graphEl, person, state, (key) => {
    state.selected = key;
    drawAtlas();
  });
  const meta = document.getElementById('atlas-meta');
  if (meta) {
    const total = relationsOf(person).length;
    meta.replaceChildren('공개 관계 ', element('b', String(total)), '개' + (hidden ? ' · 그래프 ' + nodes.length + '개' : ''));
  }
  renderDetail(detailEl, person, selectedNode(), () => drawAtlas());
}

function stats(person) {
  const rows = [
    [relationsOf(person).length, '공개 관계'], [(person.educations || []).length, '학력'],
    [(person.awards || []).length, '수상·서훈'],
    person.positions?.length ? [person.positions.length, '직위'] : [(person.works || []).length, '관련 작품'],
    [person.sitelinks || 0, '위키 언어판']
  ];
  const strip = element('div', null, 'stat-strip');
  strip.setAttribute('aria-label', '핵심 수치');
  for (const [value, label] of rows) {
    const item = element('div');
    item.append(element('strong', value.toLocaleString('ko-KR'), 'num'), element('span', label));
    strip.append(item);
  }
  return strip;
}

function memberChips(target, kind, names, who) {
  if (!names?.length) return;
  const status = element('p', '같은 ' + (kind === 'school' ? '학교' : '출생지') + ' 인물을 찾는 중입니다.', 'quiet');
  target.append(status);
  clusterMembers(kind, names, who.id).then(({ members, total }) => {
    if (!members.length) {
      status.replaceWith(link('같은 ' + (kind === 'school' ? '학교' : '출생지') + ' 인물 전체 보기',
        kind === 'school' ? directoryURL({ edu: names[0] }) : directoryURL({ birth: names[0] }), 'inline-link'));
      return;
    }
    const list = element('ul', null, 'people-list members');
    for (const member of members.slice(0, 8)) {
      const li = element('li');
      const copy = element('span', null, 'people-copy');
      copy.append(link(member.name, profileURL(member.id)), element('span', member.role || '', 'quiet'));
      li.append(avatar(member.name, member.photo, 'portrait'), copy);
      list.append(li);
    }
    const note = element('p', null, 'quiet');
    const group = kind === 'school' ? '학교 기록' : '출생지 기록';
    note.append(group + '이 같은 공개 인물 ' + total.toLocaleString('ko-KR') + '명');
    status.replaceWith(list, note);
  }).catch(() => {
    status.textContent = '관련 인물을 불러오지 못했습니다. 새로고침해 주세요.';
  });
}

function openActivity(row) {
  const dialog = document.getElementById('record-dialog');
  const content = document.getElementById('record-content');
  const heading = element('h2', row.title);
  heading.id = 'record-title';
  const summary = element('p', row.summary, 'prose');
  const status = element('p', [row.term, row.date, row.role, row.status, row.record_id && '의안 ' + row.record_id]
    .filter(Boolean).join(' · '));
  content.replaceChildren(heading, status);
  if (row.summary) content.append(summary);
  const official = sourceLink('국회 회의록 열기', row.url, 'source-link');
  if (official) content.append(official);
  content.append(element('p', 'ⓘ ' + row.publisher + ' · 확인일 ' + ldsDate(row.checked_at, { dateOnly: true }), 'quiet'));
  dialog.showModal();
}

function renderSections(person) {
  const body = element('div', null, 'profile-body');
  const sections = [];

  const bio = section('s-bio', '이력');
  const bioText = element('p', person.description || '공개 원문으로 확인된 소개 문장이 아직 없습니다.', 'prose');
  if (person.description) bioText.append(' ', evidenceBlock(person, '인물 소개', person.description,
    evidenceFor(person, 'description', person.description))); bio.append(bioText);
  const life = [
    person.birth_date && person.birth_date + ' 출생',
    person.death_date && person.death_date + ' 사망',
    person.country && person.country,
    person.photo_credit?.author && '사진 ' + person.photo_credit.author
  ].filter(Boolean);
  if (life.length) bio.append(element('p', life.join(' · '), 'quiet'));

  const career = section('s-career', '경력', '직업, 소속과 수상 기록');
  const rows = element('dl', null, 'detail-list');
  for (const [field, label] of [['primary_org', '소속'], ['primary_role', '직책·역할']]) {
    const value = person[field];
    if (value) {
      const item = element('dd', value);
      item.append(evidenceBlock(person, label, value, evidenceFor(person, field, value)));
      rows.append(element('dt', label), item);
    }
  }
  if (rows.children.length) career.append(rows);
  if (person.positions?.length) {
    career.append(element('h3', '직위·임기'));
    career.append(datedList(person, 'positions', '직위', person.positions, 'role'));
  }
  if (person.party?.length) {
    career.append(element('h3', '소속 정당'));
    career.append(datedList(person, 'party', '정당', person.party, 'name'));
  }
  if (person.affiliations?.length) {
    career.append(element('h3', '소속 이력'));
    career.append(datedList(person, 'affiliations', '소속', person.affiliations, 'org'));
  }
  if (person.teams?.length) {
    career.append(element('h3', '소속 팀'));
    career.append(datedList(person, 'teams', '팀', person.teams, 'name'));
  }
  if (person.website) {
    const site = sourceLink(new URL(person.website).hostname.replace(/^www\./, ''), person.website);
    if (site) career.append(element('h3', '공식 사이트'), site);
  }
  if (person.occupations?.length) {
    career.append(element('h3', '직업'));
    career.append(factItems(person, 'occupations', '직업', person.occupations));
  }
  if (person.awards?.length) {
    career.append(element('h3', '수상·서훈'));
    career.append(factItems(person, 'awards', '수상·서훈', person.awards));
  }
  if (career.children.length === 2) career.append(element('p', '공개 원문으로 확인된 경력 기록이 아직 없습니다.', 'quiet'));

  const works = section('s-works', '관련 작품');
  const workList = element('ul', null, 'line-list');
  for (const work of person.works || []) {
    const li = element('li');
    li.append(link(work.title, workURL(work.id), 'inline-link'),
      ' · ' + [work.year, work.role].filter(Boolean).join(' · '));
    li.append(workButton({ ...work, buttonLabel: '미리보기' }));
    li.append(evidenceBlock(person, '작품 크레딧', work.title, [{
      publisher: work.source, url: work.source_url, kind: 'institution'
    }]));
    workList.append(li);
  }
  if (workList.children.length) works.append(workList);
  if (person.notable_works?.length) {
    works.append(element('h3', '대표작'));
    const noted = element('ul', null, 'line-list');
    for (const row of person.notable_works) {
      noted.append(element('li', [row.title, row.year].filter(Boolean).join(' · ')));
    }
    works.append(noted, element('p', '위키데이터에 대표작으로 기록된 작품입니다.', 'quiet'));
  }

  const school = section('s-school', '학교 기록', '같은 학교에 등록된 이력으로 연결합니다. 재학 기간은 원문에서 확인할 수 있습니다.');
  if (person.educations?.length) {
    school.append(factItems(person, 'educations', '학력', person.educations, (name) => directoryURL({ edu: name }),
      (name) => periodText(...(person.edu_periods?.[name] || []))));
    memberChips(school, 'school', person.educations, person);
  } else school.append(element('p', '학력 기록이 없습니다.', 'quiet'));

  const region = section('s-region', '출생지 기록', '공개 기록에 기재된 출생지를 기준으로 연결합니다.');
  if (person.birth_places?.length) {
    region.append(factItems(person, 'birth_places', '출생지', person.birth_places, (name) => directoryURL({ birth: name })));
    memberChips(region, 'region', person.birth_places, person);
  } else region.append(element('p', '출생지 기록이 없습니다.', 'quiet'));

  const family = section('s-family', '인척');
  // Relatives that carry a Wikidata ID link straight to their own profile; name-only records stay a search.
  const relatives = person.relatives?.length
    ? person.relatives.map(({ kind, name, id }) => ({ field: kind, label: RELATIVE_LABELS[kind] || '가족', name, id }))
    : Object.entries({ father: '부', mother: '모', spouse: '배우자' })
      .flatMap(([key, label]) => (person.family?.[key] || []).map((name) => ({ field: key, label, name })));
  if (relatives.length) {
    const list = element('ul', null, 'people-list');
    for (const { field, label, name, id } of relatives) {
      const li = element('li');
      const copy = element('span', null, 'people-copy');
      copy.append(link(name, id ? profileURL(id) : searchURL(name)), element('span', label, 'quiet'),
        evidenceBlock(person, label, name, evidenceFor(person, field, name)));
      li.append(portrait({ name, id }), copy);
      list.append(li);
    }
    family.append(list, element('p', person.relatives?.length
      ? '위키데이터 가족 기록입니다. 위키데이터 ID로 확인된 가족은 프로필로 연결됩니다.'
      : '위키데이터 가족 기록입니다. 이름이 같은 다른 인물이 있을 수 있어 프로필을 자동으로 연결하지 않습니다.', 'quiet'));
  }

  const sources = section('s-sources', '출처');
  const sourceList = element('ol', null, 'source-list');
  const seen = new Set();
  const newsURL = person.newsboard
    ? 'https://pyw31337.github.io/news/person/?' + new URLSearchParams({ id: 'wd:' + person.id.slice(3) }) : null;
  for (const [label, url] of [['공식 사이트', person.website], ['위키데이터·원천 레코드', person.source_url], ['위키백과', person.wikipedia_url],
      ['위키인용집 어록', person.wikiquote_url], ['NewsBoard 인물 페이지', newsURL],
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
  const licences = new Map();
  for (const reference of person.references || []) {
    if (reference.license_url) licences.set(reference.license_url, reference.title);
  }
  for (const [url, title] of licences) {
    const label = title === 'UK Parliament'
      ? 'Contains Parliamentary information licensed under the Open Parliament Licence v3.0.'
      : title + ' 이용조건';
    const licence = sourceLink(label, url);
    if (licence) {
      const li = element('li');
      li.append(licence);
      sourceList.append(li);
    }
  }
  sources.append(sourceList.children.length ? sourceList : element('p', '연결된 원문이 없습니다.', 'quiet'));
  const meta = [];
  if (person.source) {
    const origin = person.source.startsWith('wikidata') ? '위키데이터' :
      { newsboard_people_bio: 'NewsBoard 인물 원장', elite_network: '기존 인물 원장', wikipedia_medical: '위키백과 의료인 목록',
        assembly_official: '열린국회정보 역대 국회의원 인적사항', assembly_hearing: '열린국회정보 인사청문회', dart_official: '금융감독원 전자공시(DART) 임원 현황' }[person.source];
    if (origin) meta.push('데이터 공급원 · ' + origin);
  }
  if (person.observed_at) {
    const date = new Date(person.observed_at);
    if (Number.isFinite(date.valueOf())) {
      meta.push('수집일 · ' + new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeZone: 'Asia/Seoul' }).format(date));
    }
  }
  if (meta.length) sources.append(element('p', meta.join(' · '), 'quiet'));
  const query = [person.name, person.primary_role || person.occupations?.[0]].filter(Boolean).join(' ');
  const searchLinks = element('p');
  for (const [title, url] of [
    ['구글 검색', 'https://www.google.com/search?' + new URLSearchParams({ q: query })],
    ['네이버 뉴스 검색', 'https://search.naver.com/search.naver?' + new URLSearchParams({ where: 'news', query })]
  ]) {
    if (searchLinks.childNodes.length) searchLinks.append(' · ');
    searchLinks.append(sourceLink(title, url));
  }
  sources.append(searchLinks);
  sources.append(correctionLink(person, '프로필'));
  sources.append(element('p', '공개 배포에는 재산·범죄·체납 같은 비공개 등급 자료가 포함되지 않습니다.', 'quiet'));

  const news = newsSection(person);
  sections.push(bio);
  if (news) sections.push(news);
  sections.push(career);
  const assembly = assemblySection(person);
  if (assembly) sections.push(assembly);
  const hearing = hearingSection(person);
  if (hearing) sections.push(hearing);
  const dart = dartSection(person);
  if (dart) sections.push(dart);
  if (person.history?.count) sections.push(historySection(person));
  if (person.activities?.length) {
    const activity = section('s-activity', '의정활동');
    const list = element('ul', null, 'fact-list');
    for (const row of [...person.activities].sort((a, b) => b.date.localeCompare(a.date))) {
      const item = element('li');
      const preview = element('button', row.title, 'text-button');
      preview.type = 'button';
      preview.addEventListener('click', () => openActivity(row));
      item.append(preview,
        element('span', [row.term, row.date, row.role, row.status, row.record_id && '의안 ' + row.record_id].filter(Boolean).join(' · '), 'quiet'),
        evidenceBlock(person, '의정활동', row.title, [{ ...row, kind: 'institution' }]));
      list.append(item);
    }
    activity.append(list);
    sections.push(activity);
  }
  if (workList.children.length || person.notable_works?.length) sections.push(works);
  if (person.educations?.length) sections.push(school);
  if (person.birth_places?.length) sections.push(region);
  if (relatives.length) sections.push(family);
  sections.push(sources);

  if (privateData?.facts) {
    sections.push(privateSection(person));
  }

  const nav = element('nav', null, 'section-nav');
  nav.setAttribute('aria-label', '프로필 목차');
  const names = { 's-bio': '이력', 's-career': '경력', 's-assembly': '국회 약력', 's-hearing': '인사청문', 's-dart': '공시 임원', 's-news': '뉴스', 's-timeline': '기록 타임라인', 's-activity': '의정활동',
    's-works': '작품', 's-school': '학연', 's-region': '지연', 's-family': '인척', 's-sources': '출처', 's-private': '비공개 원장' };
  const links = sections.filter((node) => names[node.id]).map((node) => [names[node.id], node.id]);
  links.splice(links.findIndex(([, id]) => id === 's-sources'), 0, ['관계 지도', 'atlas']);
  for (const [label, id] of links) {
    const a = link(label, location.pathname + location.search + '#' + id);
    a.addEventListener('click', (event) => {
      event.preventDefault();
      const target = document.getElementById(id);
      target?.scrollIntoView({ block: 'start', behavior: 'smooth' });
      if (target && target.tagName === 'SECTION') target.querySelector('h2')?.focus({ preventScroll: true });
    });
    nav.append(a);
  }

  body.append(nav, ...sections);
  return body;
}

/* ── private tier (signed-in viewers only) ─────────────── */

const TIER = '비공개';

function plainRow(fields) {
  return (row) => {
    const dl = element('dl', null, 'detail-list');
    for (const [key, label] of fields) if (row[key]) dl.append(element('dt', label), element('dd', String(row[key])));
    return dl;
  };
}

function privateSection(person) {
  const facts = privateData.facts || {};
  const block = section('s-private', '비공개 원장', '렛츠피플 계정으로 로그인한 본인에게만 표시됩니다.');
  const badge = element('span', TIER, 'tier');
  badge.style.cssText = 'font-size:12px;font-weight:800;color:#b45309;background:#fff7ed;border:1px solid #fed7aa;border-radius:999px;padding:2px 8px;justify-self:start';
  block.append(badge);
  const asset = facts.asset || [];
  const crime = facts.crime || [];
  const tax = facts.tax || [];
  const family = facts.family || [];
  if (asset.length) {
    block.append(element('h3', '재산 · 가족별 신고 내역'));
    for (const row of asset) {
      const dl = element('dl', null, 'detail-list');
      dl.append(element('dt', row.rel || '본인'), element('dd', [row.year ? row.year + '년 신고' : '연도 미상', ...(row.assets || [])].join(' · ')));
      block.append(dl);
    }
  }
  if (crime.length) {
    block.append(element('h3', '범죄 · 사건 기록'));
    for (const row of crime) block.append(plainRow([['category', '분류'], ['faction', '소속'], ['role', '역할'], ['summary', '내용']])(row));
  }
  if (tax.length) {
    block.append(element('h3', '체납'));
    for (const row of tax) block.append(plainRow([['category_kr', '구분'], ['delinquent_item', '세목'], ['delinquent_amount_fmt', '체납액'],
      ['overdue_period', '체납 기간'], ['jurisdiction', '관할'], ['due_date', '납기']])(row));
  }
  if (family.length) {
    block.append(element('h3', '가족 원장'));
    for (const row of family) block.append(plainRow([['name', '이름'], ['sub', '관계'], ['role', '설명'], ['birth', '출생'], ['summary', '요약']])(row));
  }
  const coverage = facts.coverage || [];
  for (const row of coverage) {
    const label = row.status === '조사완료'
      ? (row.result === '기록 있음' ? '조사완료 · 기록 있음' : '조사했으나 기록 없음')
      : (row.status || '미조사');
    block.append(element('p', '조사 상태 · ' + label
      + (row.surveyed_at ? ' · 조사일 ' + row.surveyed_at : '')
      + (row.note ? ' · ' + row.note : ''), 'quiet'));
  }
  if (!asset.length && !crime.length && !tax.length && !family.length && !coverage.length) {
    block.append(element('p', '미조사 · 비공개 원장 수집 범위에서 아직 조사하지 않았습니다.', 'quiet'));
  }
  const srcNames = [...new Set([...asset, ...crime, ...tax, ...family, ...coverage].map((row) => row.src).filter(Boolean))].join(' · ');
  if (srcNames) block.querySelector('h2').append(' ', infoTip('출처 · ' + srcNames, '출처'));
  return block;
}

/* ── page ─────────────────────────────────────────────── */

function render(next) {
  person = next;
  state.selected = '';
  document.title = person.name + ' · 렛츠피플';
  const description = document.querySelector('meta[name=description]');
  if (description) description.content = person.description || person.name + '의 인물 기록';
  const canonical = canonicalProfileURL(person);
  document.querySelector('link[rel=canonical]')?.setAttribute('href', canonical);
  for (const [key, value] of [['title', document.title], ['description', description?.content], ['url', canonical]]) {
    document.querySelector('meta[property="og:' + key + '"]')?.setAttribute('content', value || '');
  }
  const field = document.getElementById('crumb-field');
  const crumb = document.getElementById('crumb-name');
  if (field) field.replaceChildren(link(person.category_kr || '인물', directoryURL({ category: person.category })));
  if (crumb) crumb.textContent = person.name;

  const holder = element('div');
  holder.append(hero(person), factBand(person), ...[infoPanel(person)].filter(Boolean), stats(person), renderSections(person));
  area.replaceChildren(holder);
  drawAtlas();
  if (location.hash) {
    const target = document.getElementById(location.hash.slice(1));
    target?.scrollIntoView({ block: 'start' });
  }
}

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
  if (!person) return;
  const y = scrollY;
  render(person);
  scrollTo(0, y);
}

function bindSearch() {
  const form = document.getElementById('search');
  const input = document.getElementById('query');
  form?.addEventListener('submit', (event) => {
    event.preventDefault();
    const value = input.value.trim().slice(0, 120);
    location.href = 'people.html' + (value ? '?q=' + encodeURIComponent(value) : '') + '#list';
  });
  input?.addEventListener('input', () => form.classList.toggle('has-value', Boolean(input.value)));
  document.getElementById('clear-query')?.addEventListener('click', () => {
    input.value = '';
    form.classList.remove('has-value');
    input.focus();
  });
}

async function run() {
  bindSearch();
  consumeLoginFragment();
  const account = renderAccount(document.getElementById('account'), async (email) => {
    signedIn = email;
    privateData = null;
    await loadPrivate(person || {});
    rerender();
  });
  if (!validId(lookup)) {
    area.replaceChildren(element('h1', '인물을 선택해 주세요', 'status-heading'), link('인물 찾기', 'people.html'));
    return;
  }
  try {
    const found = await loadProfile(lookup);
    if (!found) {
      area.replaceChildren(element('h1', '인물을 찾을 수 없습니다', 'status-heading'), link('인물 찾기', 'people.html'));
      return;
    }
    if (found.id !== lookup) {
      const url = new URL(location.href);
      url.searchParams.delete('focus');
      url.searchParams.set('id', found.id);
      history.replaceState(null, '', url);
    }
    render(found.profile);
    signedIn = await account;
    if (signedIn) {
      await loadPrivate(found.profile);
      rerender();
    }
  } catch {
    const retry = element('button', '다시 불러오기', 'btn retry');
    retry.type = 'button';
    retry.addEventListener('click', () => location.reload());
    area.replaceChildren(element('h1', '프로필을 불러오지 못했습니다', 'status-heading'), retry);
  }
}

run();
