/* 기업·단체 상세 — 소속 인물 타임라인과 사명·대표 변천(위키백과·DART 연계). */
import { avatar, bindPullDoc, element, getJSON, hydrateAvatars, link, monogram, profileURL, skel } from './people-common.js';

const app = document.getElementById('org-app');
const params = new URLSearchParams(location.search);
const id = params.get('id') || '';
const TYPE_LABEL = {
  agency: '소속사·제작사', broadcast: '방송·언론', company: '기업', public: '공공·기관', party: '정당',
  school: '학교', sports: '스포츠단체', law: '법무법인', hospital: '병원', group: '단체'
};
const EVENT_LABEL = { name: '사명·상호 변경', ceo: '대표 변경', logo: '로고 변경' };
const ASSET_BASE = 'https://pyw31337.github.io/asset/';
const ASSET_SYMBOL = /^[0-9A-Z]{6}\.(KS|KQ)$/;  // 국내 상장 종목 키 (예 005930.KS · 032800.KQ)

function period(row) {
  const years = [row.start, row.end].filter(Boolean);
  if (!years.length) return row.current ? '현 소속' : '';
  return years[0] + (row.end ? '–' + row.end : row.current ? '–현재' : '–');
}

function addFact(dl, label, value, href, blank) {
  if (!value) return;
  const dd = element('dd');
  if (href) {
    const a = link(value, href, 'inline-link');
    if (blank) { a.target = '_blank'; a.rel = 'noopener'; }
    dd.append(a);
  } else dd.textContent = value;
  dl.append(element('dt', label), dd);
}

const REL_LABEL = { subsidiary: '자회사', major_shareholder: '최대주주', major_shareholding: '최대주주로 있는 회사' };

function relNode(r) {
  const stake = typeof r.stake_pct === 'number' ? ' ' + r.stake_pct.toLocaleString('ko-KR', { maximumFractionDigits: 2 }) + '%' : '';
  const label = r.name + stake;
  if (r.id && /^org-[0-9a-f]{12}$/.test(r.id)) return link(label, 'org.html?id=' + encodeURIComponent(r.id), 'inline-link');
  return element('span', label);
}

function relationsSection(org) {
  const rows = (org.org_relations || []).filter((r) => r.kind !== 'parent');
  if (!rows.length) return null;
  const sec = element('section', null, 'org-section org-relations');
  sec.append(element('h2', '공시로 확인한 관계'));
  const dl = element('dl', null, 'org-facts');
  for (const kind of ['subsidiary', 'major_shareholder', 'major_shareholding']) {
    const items = rows.filter((r) => r.kind === kind);
    if (!items.length) continue;
    const dd = element('dd', null, 'org-rel-list');
    items.forEach((r, i) => {
      if (i) dd.append(document.createTextNode(', '));
      dd.append(relNode(r));
    });
    dl.append(element('dt', REL_LABEL[kind]), dd);
  }
  const bases = [...new Set((org.org_relations || []).map((r) => r.basis).filter(Boolean))];
  sec.append(dl);
  if (bases.length) {
    const note = element('ul', null, 'org-rel-basis');
    for (const b of bases) note.append(element('li', b));
    sec.append(note);
  }
  return sec;
}

function facts(org) {
  const info = org.info || {};
  const dl = element('dl', null, 'org-facts');
  addFact(dl, '분류', TYPE_LABEL[org.type] || org.type_kr);
  addFact(dl, '업종', info.industry || info.kind);
  addFact(dl, '설립', [info.founded, info.founder && `창립자 ${info.founder}`].filter(Boolean).join(' · '));
  addFact(dl, '본사', info.hq);
  addFact(dl, '대표', info.ceo);
  const parents = (info.parent || []).filter((name) => name && name !== org.name && !['그룹', '그룹사'].includes(name));
  addFact(dl, '모기업', parents.join(', '));
  // 공시로 확인한 모회사(data/orgs/insurer_seeds.json → org_relations). 위키백과 모기업 칸이 비었을 때만 채운다.
  const relParents = (org.org_relations || []).filter((r) => r.kind === 'parent');
  if (!parents.length && relParents.length) {
    const dd = element('dd', null, 'org-rel-list');
    relParents.forEach((r, i) => {
      if (i) dd.append(document.createTextNode(', '));
      dd.append(relNode(r));
    });
    dl.append(element('dt', '모기업'), dd);
  }
  addFact(dl, '상장', [org.stock_code && `종목코드 ${org.stock_code}`, info.stock, info.listed].filter(Boolean).join(' · '),
    org.stock_code ? 'https://dart.fss.or.kr/dsae001/main.do?autoSearch=true&textCrpNm=' + encodeURIComponent(org.name) : '');
  if (ASSET_SYMBOL.test(org.asset_symbol || '')) {
    addFact(dl, '주가·시세', '렛츠에셋에서 시세 보기 ↗', ASSET_BASE + '#/s/' + encodeURIComponent(org.asset_symbol), true);
  }
  if (info.website && /^https?:\/\//.test(info.website)) addFact(dl, '웹사이트', info.website.replace(/^https?:\/\//, '').replace(/\/$/, ''), info.website);
  return dl.children.length ? dl : null;
}

function hero(org) {
  const box = element('header', null, 'org-hero');
  const mark = element('div', null, 'org-mark' + (org.logo_wide ? ' org-mark--wide' : ''));
  mark.append(element('span', monogram(org.name), 'ini'));
  if (org.logo) {
    const img = element('img');
    img.src = org.logo;
    img.alt = '';                       // LDS §18 — 심볼은 장식, 이름은 제목이 전달한다
    img.loading = 'eager';
    img.decoding = 'async';
    img.addEventListener('error', () => img.remove(), { once: true });
    mark.append(img);
  }
  const text = element('div', null, 'org-hero-text');
  text.append(element('p', TYPE_LABEL[org.type] || org.type_kr || '단체', 'eyebrow'));
  const h1 = element('h1', org.name, 'org-title');
  text.append(h1);
  if (org.aliases?.length) {
    text.append(element('p', '이전 이름·다른 표기: ' + org.aliases.slice(0, 6).join(' · '), 'org-alias'));
  }
  if (org.summary) text.append(element('p', org.summary, 'hero-sub'));
  const meta = [`소속 인물 ${org.member_count.toLocaleString('ko-KR')}명`];
  if (org.stock_code) meta.push(`DART 상장법인 ${org.stock_code}`);
  if (org.updated) meta.push(org.updated + ' 기준');
  text.append(element('p', meta.join(' · '), 'org-meta'));
  box.append(mark, text);
  return box;
}

function timeline(org) {
  const section = element('section', null, 'org-section');
  section.append(element('h2', '변천사', 'org-h2'));
  const rows = [
    ...(org.events || []).map((row) => ({ year: row.year, tag: EVENT_LABEL[row.kind] || '변화', text: row.text })),
    ...(org.history || []).map((row) => ({ year: row.year, tag: '연혁', text: row.text }))
  ].filter((row) => row.text);
  const seen = new Set();
  const unique = rows.filter((row) => {
    const key = (row.year || '') + row.text.slice(0, 60);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  }).sort((a, b) => String(a.year || '9999').localeCompare(String(b.year || '9999')));
  if (!unique.length) {
    section.append(element('p', org.dart
      ? 'DART 공시에 상장법인으로 등록된 곳입니다. 사명·대표 변경 이력은 공개 문서에서 확인되는 대로 채웁니다.'
      : '공개 문서에서 확인된 사명·대표 변경 기록이 아직 없습니다.', 'quiet'));
    return section;
  }
  const list = element('ol', null, 'org-timeline');
  for (const row of unique.slice(0, 40)) {
    const li = element('li');
    li.append(element('time', row.year || '', 'org-year'));
    const body = element('div', null, 'org-event');
    body.append(element('b', row.tag, 'org-tag'));
    body.append(element('p', row.text));
    li.append(body);
    list.append(li);
  }
  section.append(list);
  section.append(element('p', '위키백과 문서의 연혁·본문에서 읽은 문장입니다. 원문 표기는 문서에서 확인할 수 있습니다.', 'src-note'));
  return section;
}

function people(org) {
  const section = element('section', null, 'org-section');
  const head = element('h2', '소속 인물', 'org-h2');
  head.append(element('span', org.member_count.toLocaleString('ko-KR') + '명', 'org-h-count'));
  section.append(head);
  if (!org.members?.length) {
    section.append(element('p', '소속 인물 기록이 아직 없습니다.', 'quiet'));
    return section;
  }
  const list = element('ul', null, 'org-people');
  for (const row of org.members) {
    const li = element('li', null, 'org-person');
    li.append(element('span', period(row), 'org-period num'));
    const who = element('div', null, 'org-who');
    const head = element('div', null, 'org-who-head');
    /* 소속 인물은 항상 사진 + 이름(사진이 없으면 이름 첫 글자 배지) — 사진 색인으로 빈 사진도 채운다 */
    head.append(avatar(row.name, row.photo || '', 'avatar org-avatar', row.id));
    head.append(link(row.name, profileURL(row.id), 'org-person-name'));
    who.append(head);
    if (row.role) who.append(element('span', row.role, 'org-role'));
    li.append(who);
    list.append(li);
  }
  section.append(list);
  hydrateAvatars(list);
  if (org.truncated) {
    section.append(element('p', `지명도 순으로 ${org.members.length}명을 먼저 보여 줍니다. 전체 ${org.member_count.toLocaleString('ko-KR')}명이 기록되어 있습니다.`, 'quiet'));
  }
  return section;
}

function sources(org) {
  const section = element('section', null, 'org-section');
  section.append(element('h2', '출처', 'org-h2'));
  const list = element('ul', null, 'org-sources');
  const seen = new Set();
  const rows = [
    org.url && ['한국어 위키백과 — ' + (org.name || ''), org.url],
    org.dart && ['DART 전자공시 — ' + org.name, 'https://dart.fss.or.kr/dsae001/main.do?autoSearch=true&textCrpNm=' + encodeURIComponent(org.name)],
    ...(org.sources || []).slice(0, 3).map((url) => ['인물 기록 원문', url])
  ].filter(Boolean);
  for (const [title, url] of rows) {
    if (!url || seen.has(url)) continue;
    seen.add(url);
    const li = element('li');
    li.append(link(title, url, 'inline-link'));
    list.append(li);
  }
  if (list.children.length) section.append(list);
  section.append(element('p', '위키백과 문장은 CC BY-SA 4.0 조건으로 인용합니다. DART 연결은 상장법인 명단과 이름이 일치하는 경우에만 표시합니다.', 'src-note'));
  return section;
}

function render(org) {
  document.title = org.name + ' · 렛츠피플';
  const back = link('← 기업·단체 목록', 'orgs.html', 'org-back');
  const fragment = document.createDocumentFragment();
  fragment.append(back, hero(org));
  const info = facts(org);
  if (info) {
    const section = element('section', null, 'org-section');
    section.append(element('h2', '기업 정보', 'org-h2'), info);
    fragment.append(section);
  }
  const rels = relationsSection(org);
  if (rels) fragment.append(rels);
  fragment.append(timeline(org), people(org), sources(org));
  app.replaceChildren(fragment);
}

function fail(message) {
  app.replaceChildren(element('h1', '기업·단체를 찾을 수 없습니다', 'status-heading'),
    element('p', message || '주소의 조직 ID를 확인해 주세요.', 'quiet'),
    link('기업·단체 목록으로', 'orgs.html', 'inline-link'));
}

/* §32-6 뼈대 먼저 보이기 · §32-7 당기면 늘어나기 */
app.innerHTML = skel(4, { avatar: true });
bindPullDoc(() => location.reload());
if (!/^org-[0-9a-f]{12}$/.test(id)) {
  fail('주소에 조직 ID가 없습니다.');
} else {
  getJSON('data/orgs/' + encodeURIComponent(id) + '.json').then(render).catch(() => {
    fail('이 조직의 공개 기록을 아직 만들지 않았습니다.');
  });
}
