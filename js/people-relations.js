/* Relations — a walkable atlas. The centre person, their typed nodes and the
   next people all come from published profile records; a DART disclosure adds
   co-executive nodes only when the identity was verified at build time. */
import {
  avatar, bindPullDoc, clusterMembers, flipOpen, groupMembers, consumeLoginFragment, element, getJSON, hydrateAvatars, icon, link, loadProfile, profileURL, renderAccount, rollNumbers, skel
} from './people-common.js';
import { GROUP_KINDS, SCHOOL_KINDS, TYPES, relationSummary, relationsOf, renderAtlas, renderDetail } from './people-atlas.js';
import { ROW, SearchIndex } from './people-search.js';

const byId = (id) => document.getElementById(id);
const TYPE_ORDER = ['career', 'elementary', 'middle', 'high', 'school', 'dept', 'cohort', 'training', 'parent_school', 'assembly', 'party', 'born', 'award', 'team', 'member', 'office', 'org', 'role', 'career_path', 'region', 'family', 'collab', 'work', 'capital'];
const state = { id: '', person: null, types: new Set(TYPE_ORDER), selected: '', extraNodes: [], peers: [] };
const index = new SearchIndex();
let capital = null;
let careers = null;
let searchToken = 0;
let nextToken = 0;

function currentNodes() {
  const nodes = [];
  const add = (node) => {
    if (!nodes.some((item) => item.type === node.type && item.label === node.label)) nodes.push(node);
  };
  for (const node of relationsOf(state.person)) add(node);
  for (const node of state.extraNodes) add(node);
  return nodes;
}

async function loadCapital() {
  if (capital !== null) return capital;
  capital = await getJSON('data/capital.json').catch(() => false);
  return capital;
}

async function loadCareers() {
  if (careers !== null) return careers;
  careers = await getJSON('data/careers.json').catch(() => false);
  return careers;
}

function careerRecord(person) {
  return (careers?.people || []).find((row) => row.id === person.id) || null;
}

function careerNodes(person) {
  const record = careerRecord(person);
  if (!record) return [];
  const nodes = [];
  for (const firm of record.firms || []) {
    const entry = (careers.firms || []).find((row) => row.name === firm);
    nodes.push({
      key: 'career:firm:' + firm, type: 'career', label: '법무법인 ' + firm,
      sub: `같은 로펌 ${entry ? entry.count.toLocaleString('ko-KR') : 0}명`, field: 'career', firm,
      evidence: [{ publisher: '한국어 위키백과 경력 항목', url: record.source, kind: 'institution' }]
    });
  }
  if (record.cohort) {
    nodes.push({
      key: 'career:cohort:' + record.cohort, type: 'training', label: record.cohort,
      sub: '같은 기수', field: 'career', cohort: record.cohort,
      evidence: [{ publisher: '한국어 위키백과 경력 항목', url: record.source, kind: 'institution' }]
    });
  }
  return nodes;
}

function capitalNodes(person) {
  if (!capital?.linked?.length) return [];
  const nodes = [];
  for (const record of capital.linked.filter((row) => row.id === person.id)) {
    const company = (capital.companies || []).find((row) => row.name === record.company);
    for (const peer of company?.people || []) {
      if (!peer.id || peer.id === person.id) continue;
      const key = 'capital:' + record.company + ':' + peer.id;
      if (nodes.some((node) => node.key === key)) continue;
      nodes.push({
        key, type: 'capital', label: peer.name, sub: record.company + ' · ' + peer.role, field: 'capital',
        evidence: [{ publisher: '금융감독원 전자공시', url: record.source_url, kind: 'institution', checked_at: record.basis_date }]
      });
    }
  }
  return nodes;
}

function paintCurrent(person) {
  const box = byId('rel-current');
  box.replaceChildren();
  const head = element('div', null, 'rel-person');
  head.append(avatar(person.name, person.photo_url, 'avatar rel-avatar', person.id));
  hydrateAvatars(head);
  const copy = element('div', null, 'rel-person-copy');
  copy.append(element('b', person.name), element('span', [person.category_kr, relationSummary(person)].filter(Boolean).join(' · '), 'quiet'));
  const record = careerRecord(person);
  if (record) {
    const line = [record.path, (record.firms || []).join(' · '), record.cohort].filter(Boolean).join(' · ');
    if (line) copy.append(element('span', line, 'rel-career-line'));
  }
  head.append(copy);
  const open = link(null, profileURL(person.id), 'rel-profile');
  open.append('프로필 전체 보기', icon('chevron', 12));
  box.append(head, open);
}

function paintTypes(nodes) {
  const counts = {};
  for (const node of nodes) counts[node.type] = (counts[node.type] || 0) + 1;
  const box = byId('rel-types');
  box.replaceChildren();
  for (const type of TYPE_ORDER) {
    const button = element('button', null, 'rel-type t-' + type);
    button.type = 'button';
    button.dataset.type = type;
    button.setAttribute('aria-pressed', String(state.types.has(type)));
    button.append(element('i'), document.createTextNode(TYPES[type].label), element('span', String(counts[type] || 0), 'c num'));
    if (!counts[type]) button.disabled = true;
    button.addEventListener('click', () => {
      if (state.types.has(type)) state.types.delete(type);
      else state.types.add(type);
      state.selected = '';
      paint();
    });
    box.append(button);
  }
}

/* 동명이인은 이름만으로 구분되지 않는다(예: 연세대 동문인 정치인 조정식과 아나운서 조정식).
   같은 이름이 한 목록에 둘 이상이면 그 줄에만 직함·출생연도를 붙여 누구인지 가린다. */
const namesakeLabels = new Map();
async function explainNamesakes(nodes, token) {
  for (const { row, note } of nodes) {
    const label = namesakeLabels.get(row.id);
    if (label) { note.textContent = label; note.hidden = false; }
  }
  const pending = nodes.filter(({ row }) => row.twin && !namesakeLabels.has(row.id));
  if (!pending.length) return;
  await Promise.all(pending.map(async ({ row, anchor, note }) => {
    try {
      const found = await loadProfile(row.id);
      const person = found?.profile;
      if (!person) return;
      const roles = String(person.primary_role || person.category_kr || '').split(/[,/·]/).map((part) => part.trim()).filter(Boolean);
      const role = roles.length > 1 && person.occupations?.length ? person.occupations[person.occupations.length - 1] : (roles[0] || person.category_kr || '');
      const year = (person.birth_date || '').slice(0, 4);
      const label = [role, year ? year + '년생' : ''].filter(Boolean).join(' · ');
      if (!label) return;
      namesakeLabels.set(row.id, label);
      if (token !== nextToken || !anchor.isConnected) return;
      note.textContent = label;
      note.hidden = false;
    } catch {
      /* 이름 구분을 못 붙여도 목록은 그대로 둔다. */
    }
  }));
}

function nodeRows(rows, emptyText) {
  const list = byId('rel-next');
  list.replaceChildren();
  if (!rows.length) {
    byId('rel-next-note').textContent = emptyText;
    byId('rel-next-note').hidden = false;
    return;
  }
  byId('rel-next-note').hidden = true;
  const token = nextToken;
  const counts = new Map();
  for (const row of rows) counts.set(row.name, (counts.get(row.name) || 0) + 1);
  const nodes = [];
  for (const row of rows) {
    const li = element('li');
    const anchor = link(null, 'relations.html?' + new URLSearchParams({ id: row.id }), 'rel-next-person');
    const copy = element('span', null, 'rel-next-copy');
    const note = element('span', row.note || '', 'quiet rel-next-sub');
    note.hidden = !row.note;
    copy.append(element('span', row.name, 'nm'), note);
    const twin = counts.get(row.name) > 1;
    if (twin) anchor.dataset.twin = '1';
    anchor.append(avatar(row.name, row.photo, 'avatar', row.id), copy);
    li.append(anchor);
    list.append(li);
    nodes.push({ row: { ...row, twin }, anchor, note });
  }
  hydrateAvatars(list);
  explainNamesakes(nodes, token);
}

async function paintNext(node) {
  const token = ++nextToken;
  if (node?.pid) {
    byId('rel-next-count').textContent = '';
    nodeRows([{ id: node.pid, name: node.label, note: node.sub }], '');
    return;
  }
  if (node?.firm) {
    const entry = (careers?.firms || []).find((row) => row.name === node.firm);
    const rows = (entry?.people || []).filter((row) => row.id !== state.id)
      .map((row) => ({ id: row.id, name: row.name, photo: row.photo, note: [row.path, row.cohort].filter(Boolean).join(' · ') }));
    if (token !== nextToken) return;
    byId('rel-next-count').textContent = rows.length ? `${entry.count.toLocaleString('ko-KR')}명 중` : '';
    nodeRows(rows.slice(0, 14), '이 로펌에서 공개된 다른 사람이 없습니다.');
    return;
  }
  if (node?.cohort) {
    const rows = (careers?.people || []).filter((row) => row.cohort === node.cohort && row.id !== state.id)
      .map((row) => ({ id: row.id, name: row.name, photo: row.photo, note: (row.firms || []).join(' · ') }));
    if (token !== nextToken) return;
    byId('rel-next-count').textContent = rows.length ? `${rows.length.toLocaleString('ko-KR')}명` : '';
    nodeRows(rows.slice(0, 14), '이 기수에서 공개된 다른 사람이 없습니다.');
    return;
  }
  if (node?.type === 'work' && node.groupKey) {
    const { members, total } = await groupMembers('work', node.groupKey, state.id);
    if (token !== nextToken) return;
    byId('rel-next-count').textContent = total ? `${node.label} 참여 ${total.toLocaleString('ko-KR')}명 중` : '';
    nodeRows(members.slice(0, 14).map((member) => ({ ...member, note: node.label })), '이 작품에 공개된 다른 참여자가 없습니다.');
    return;
  }
  if (node && (SCHOOL_KINDS.includes(node.type) || node.type === 'region' || GROUP_KINDS.includes(node.type))) {
    const group = GROUP_KINDS.includes(node.type)
      ? await groupMembers(node.type, node.label, state.id)
      : await clusterMembers(node.type === 'region' ? 'region' : 'school', [node.label], state.id);
    if (token !== nextToken) return;
    const { members, total } = group;
    byId('rel-next-count').textContent = total ? `${node.label} ${total.toLocaleString('ko-KR')}명 중` : '';
    const summary = [];
    if (group.relation) summary.push(group.relation);
    if (group.periodCoverage && group.overlapPairs) {
      summary.push(`명시 기간 기준 동시 재직 쌍 ${group.overlapPairs.toLocaleString('ko-KR')}건`);
    }
    nodeRows(members.slice(0, 14).map((member) => ({ ...member, note: node.label })), '이 줄기에서 공개된 다른 인물이 없습니다.');
    const note = byId('rel-next-note');
    note.textContent = summary.join(' · ');
    note.hidden = !summary.length;
    return;
  }
  byId('rel-next-count').textContent = state.peers.length ? `${state.peers.length}명` : '';
  nodeRows(state.peers, '중심 인물의 학교·출생지에서 확인된 다른 공개 인물이 없습니다.');
}

function paint() {
  const person = state.person;
  if (!person) return;
  const nodes = currentNodes();
  paintCurrent(person);
  paintTypes(nodes);
  const result = renderAtlas(byId('atlas'), person, state, (key, src) => {
    /* §32-2 그 자리에서 펼치기 — 누른 노드에서 상세 카드가 이어서 펼쳐진다 */
    const select = () => { state.selected = key; paint(); };
    if (key && src) flipOpen(src, select, { target: '#rel-detail' });
    else select();
  });
  const selected = nodes.find((node) => node.key === state.selected) || null;
  const extra = result.nodes.length;
  const extraNum = element('b', String(extra));
  extraNum.setAttribute('data-roll', String(extra));
  byId('rel-counts').replaceChildren(
    extraNum, '개 관계',
    result.hidden ? ` · 화면에 ${Math.max(extra - result.hidden, 0)}개` : '',
    extra !== nodes.length ? ` · 전체 노드 ${nodes.length}개` : ''
  );
  rollNumbers(byId('rel-counts'));
  renderDetail(byId('rel-detail'), person, selected, paint);
  paintNext(selected);
}

async function show(id, push) {
  const found = await loadProfile(id);
  const error = byId('rel-error');
  if (!found) {
    error.hidden = false;
    error.replaceChildren(element('b', '인물을 찾을 수 없습니다'), link('인물 디렉터리로', 'people.html'));
    return;
  }
  error.hidden = true;
  state.id = found.id;
  state.person = found.profile;
  state.selected = '';
  const [extra, peers] = await Promise.all([
    Promise.all([loadCapital(), loadCareers()]).then(() => [...capitalNodes(state.person), ...careerNodes(state.person)]),
    Promise.all([
      clusterMembers('school', state.person.educations || [], state.id),
      clusterMembers('region', state.person.birth_places || [], state.id)
    ]).then(([school, region]) => {
      const rows = new Map();
      for (const member of [...school.members, ...region.members]) rows.set(member.id, member);
      return [...rows.values()].slice(0, 12);
    }).catch(() => [])
  ]);
  state.extraNodes = extra;
  state.peers = peers;
  if (push) history.replaceState(null, '', 'relations.html?' + new URLSearchParams({ id: state.id }));
  paint();
}

function suggestions(rows) {
  const list = byId('rel-results');
  list.replaceChildren();
  for (const row of rows) {
    const li = element('li');
    const button = element('button', null, 'rel-result');
    button.type = 'button';
    button.append(avatar(row[ROW.NAME], row[ROW.PHOTO], 'avatar', row[ROW.ID]), element('b', row[ROW.NAME]));
    const line = [row[ROW.ROLE], row[ROW.EDU], row[ROW.BIRTH]].filter(Boolean).join(' · ');
    if (line) button.append(element('span', line, 'quiet'));
    button.addEventListener('click', () => {
      byId('rel-query').value = '';
      list.replaceChildren();
      /* §32-2 그 자리에서 펼치기 — 누른 결과에서 관계도가 이어서 펼쳐진다 */
      flipOpen(button, () => show(row[ROW.ID], true), { target: '#atlas' });
    });
    li.append(button);
    list.append(li);
  }
  hydrateAvatars(list);
}

function bindSearch() {
  const input = byId('rel-query');
  let timer;
  input.addEventListener('input', () => {
    clearTimeout(timer);
    const query = input.value.trim();
    if (query.length < 1) {
      suggestions([]);
      return;
    }
    timer = setTimeout(async () => {
      const token = ++searchToken;
      try {
        await index.search(
          { q: query, categories: new Set(), birth: '', edu: '', org: '', orgYear: '', photo: false, details: false },
          (items) => { if (token === searchToken) suggestions(items.slice(0, 6).map((item) => item.row)); },
          () => token !== searchToken
        );
      } catch {
        if (token === searchToken) suggestions([]);
      }
    }, 160);
  });
  byId('rel-search').addEventListener('submit', (event) => event.preventDefault());
}

async function paintCareerBand() {
  try {
    if (!(await loadCareers())) return;
    const band = byId('rel-careers');
    if (!band) return;
    const paths = byId('rel-career-paths');
    const counts = Object.fromEntries((careers.paths || []).map((row) => [row.key, row.count]));
    for (const key of ['판사→로펌', '검사→로펌', '법무부→로펌', '법조→사외이사', '관료→사외이사', '법조→정계']) {
      if (!counts[key]) continue;
      const anchor = link(null, 'capital.html?' + new URLSearchParams({ path: key }), 'chip');
      anchor.append(document.createTextNode(key), element('span', counts[key].toLocaleString('ko-KR'), 'c'));
      paths.append(anchor);
    }
    const firms = byId('rel-career-firms');
    const max = Math.max(...(careers.firms || []).slice(0, 10).map((row) => row.count), 1);
    for (const firm of (careers.firms || []).slice(0, 10)) {
      const anchor = link(null, 'capital.html?' + new URLSearchParams({ firm: firm.name }), 'career-firm');
      const label = element('span', null, 'career-firm-name');
      label.append(element('b', firm.name),
        element('span', `${firm.count.toLocaleString('ko-KR')}명 · 판사 ${firm.judge} · 검사 ${firm.prosecutor}`, 'quiet'));
      const bar = element('span', null, 'career-bar');
      bar.style.setProperty('--w', Math.round((firm.count / max) * 100) + '%');
      anchor.append(label, bar);
      firms.append(anchor);
    }
    const cohorts = byId('rel-career-cohorts');
    cohorts.append(element('h4', '같은 기수', 'rel-career-head'));
    const list = element('div', null, 'chip-list');
    for (const cohort of (careers.cohorts || []).slice(0, 12)) {
      const anchor = link(null, 'capital.html?' + new URLSearchParams({ q: cohort.label }), 'chip-static');
      anchor.append(document.createTextNode(cohort.label), element('span', String(cohort.count), 'num'));
      list.append(anchor);
    }
    cohorts.append(list);
    band.hidden = false;
  } catch {
    /* 경력 이동 자료는 보조 밴드다. 없어도 아틀라스는 동작한다. */
  }
}

async function paintStems() {
  try {
    const today = await getJSON('data/today.json');
    const stems = today.stems || {};
    const draw = (target, rows, kind) => {
      const list = byId(target);
      for (const stem of rows || []) {
        const li = element('li', null, 'stem');
        const name = link(null, 'relations.html?' + new URLSearchParams({ id: (stem.members?.[0] || {}).id || '', name: stem.name }), 'stem-name');
        name.append(element('b', stem.name), element('span', stem.count.toLocaleString('ko-KR') + '명', 'num'));
        const people = element('span', null, 'stem-members');
        for (const member of (stem.members || []).slice(0, 4)) {
          const anchor = link(null, 'relations.html?' + new URLSearchParams({ id: member.id }), 'stem-face');
          anchor.setAttribute('aria-label', member.name);
          anchor.append(avatar(member.name, member.photo, 'avatar', member.id));
          people.append(anchor);
        }
        li.append(name, people);
        list.append(li);
      }
      const total = byId(kind === 'school' ? 'rel-school-total' : 'rel-region-total');
      if (total) {
        const listed = kind === 'school' ? stems.school_listed : stems.region_listed;
        total.textContent = ((kind === 'school' ? stems.school_total : stems.region_total) || 0).toLocaleString('ko-KR') +
          '줄기' + (listed ? ` · 상위 ${listed.toLocaleString('ko-KR')}개` : '');
      }
    };
    draw('rel-schools', stems.schools, 'school');
    draw('rel-regions', stems.regions, 'region');
    byId('rel-stems').hidden = false;
    hydrateAvatars(byId('rel-stems'));
  } catch {
    /* The stems band is supplementary; the atlas still works without it. */
  }
}

async function paintToday() {
  try {
    const band = await getJSON('data/spotlight.json');
    const leads = (band?.leads || []).filter((lead) => lead.profile_id).slice(0, 3);
    const box = byId('rel-today');
    if (!leads.length) {
      box.closest('.rel-block').hidden = true;
      return;
    }
    for (const lead of leads) {
      const anchor = link(null, 'relations.html?' + new URLSearchParams({ id: lead.profile_id }), 'rel-today-person');
      anchor.append(avatar(lead.name, lead.photo_url, 'avatar', lead.profile_id), element('b', lead.name),
        element('span', [lead.category_kr, lead.headlines ? lead.headlines.toLocaleString('ko-KR') + '건' : ''].filter(Boolean).join(' · '), 'quiet'));
      box.append(anchor);
    }
    hydrateAvatars(box);
  } catch {
    byId('rel-today').closest('.rel-block').hidden = true;
  }
}

async function paintStats() {
  try {
    const today = await getJSON('data/today.json');
    const relations = today.relations || {};
    const roll = (n) => { const b = element('b', Number(n || 0).toLocaleString('ko-KR')); b.setAttribute('data-roll', b.textContent); return b; };
    byId('rel-stats').replaceChildren(
      '공개 인물 ', roll(today.counts?.profiles), '명 · 관계 노드 ',
      roll(relations.nodes), '개 · ',
      '학연 줄기 ', roll(today.stems?.school_total), ' · 지역 줄기 ',
      roll(today.stems?.region_total)
    );
    rollNumbers(byId('rel-stats'));
  } catch {
    byId('rel-stats').textContent = '';
  }
}

async function init() {
  consumeLoginFragment();
  renderAccount(byId('account'));
  /* §32-6 뼈대 먼저 보이기 */
  byId('atlas').innerHTML = `<div class="atlas-skel">${skel(4, { avatar: true })}</div>`;
  byId('rel-detail').innerHTML = skel(2);
  bindSearch();
  paintStats();
  paintStems();
  paintCareerBand();
  paintToday();
  /* §32-7 당기면 늘어나기 — 맨 위에서 당기면 지금 인물의 관계를 다시 그린다 */
  bindPullDoc(() => { if (state.id) show(state.id, false); });
  const params = new URLSearchParams(location.search);
  const requested = params.get('id');
  const start = /^[a-zA-Z0-9_-]{1,90}$/.test(requested || '') ? requested : 'wd-Q495980';
  await show(start, false);
  window.addEventListener('popstate', () => {
    const next = new URLSearchParams(location.search).get('id');
    if (next) show(next, false);
  });
}

init();
