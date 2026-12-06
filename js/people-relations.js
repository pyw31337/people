/* Relations — a walkable atlas. The centre person, their typed nodes and the
   next people all come from published profile records; a DART disclosure adds
   co-executive nodes only when the identity was verified at build time. */
import {
  avatar, clusterMembers, groupMembers, consumeLoginFragment, element, getJSON, icon, link, loadProfile, profileURL, renderAccount
} from './people-common.js';
import { GROUP_KINDS, SCHOOL_KINDS, TYPES, relationSummary, relationsOf, renderAtlas, renderDetail } from './people-atlas.js';
import { ROW, SearchIndex } from './people-search.js';

const byId = (id) => document.getElementById(id);
const TYPE_ORDER = ['career', 'elementary', 'middle', 'high', 'school', 'dept', 'cohort', 'training', 'assembly', 'party', 'born', 'award', 'team', 'member', 'office', 'region', 'family', 'collab', 'work', 'capital'];
const state = { id: '', person: null, types: new Set(TYPE_ORDER), selected: '', extraNodes: [], peers: [] };
const index = new SearchIndex();
let capital = null;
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
  head.append(avatar(person.name, person.photo_url, 'avatar rel-avatar'));
  const copy = element('div', null, 'rel-person-copy');
  copy.append(element('b', person.name), element('span', [person.category_kr, relationSummary(person)].filter(Boolean).join(' · '), 'quiet'));
  head.append(copy);
  const open = link(null, profileURL(person.id), 'rel-profile');
  open.append('프로필 전체 보기', icon('chevron', 12));
  const swap = element('p', null, 'rel-hint');
  swap.append('다른 사람을 중심에 두려면 위에서 이름을 찾으세요.');
  box.append(head, open, swap);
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

function nodeRows(rows, emptyText) {
  const list = byId('rel-next');
  list.replaceChildren();
  if (!rows.length) {
    byId('rel-next-note').textContent = emptyText;
    byId('rel-next-note').hidden = false;
    return;
  }
  byId('rel-next-note').hidden = true;
  for (const row of rows) {
    const li = element('li');
    const anchor = link(null, 'relations.html?' + new URLSearchParams({ id: row.id }), 'rel-next-person');
    anchor.append(avatar(row.name, row.photo, 'avatar'), element('span', row.name, 'nm'));
    if (row.note) anchor.append(element('span', row.note, 'quiet'));
    li.append(anchor);
    list.append(li);
  }
}

async function paintNext(node) {
  const token = ++nextToken;
  if (node?.pid) {
    byId('rel-next-count').textContent = '';
    nodeRows([{ id: node.pid, name: node.label, note: node.sub }], '');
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
    const { members, total } = GROUP_KINDS.includes(node.type)
      ? await groupMembers(node.type, node.label, state.id)
      : await clusterMembers(node.type === 'region' ? 'region' : 'school', [node.label], state.id);
    if (token !== nextToken) return;
    byId('rel-next-count').textContent = total ? `${node.label} ${total.toLocaleString('ko-KR')}명 중` : '';
    nodeRows(members.slice(0, 14).map((member) => ({ ...member, note: node.label })), '이 줄기에서 공개된 다른 인물이 없습니다.');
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
  const result = renderAtlas(byId('atlas'), person, state, (key) => {
    state.selected = key;
    paint();
  });
  const selected = nodes.find((node) => node.key === state.selected) || null;
  const extra = result.nodes.length;
  byId('rel-counts').replaceChildren(
    element('b', String(extra)), '개 관계',
    result.hidden ? ` · 화면에 ${Math.max(extra - result.hidden, 0)}개` : '',
    extra !== nodes.length ? ` · 전체 노드 ${nodes.length}개` : ''
  );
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
    loadCapital().then(() => capitalNodes(state.person)),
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
    button.append(avatar(row[ROW.NAME], row[ROW.PHOTO], 'avatar'), element('b', row[ROW.NAME]));
    const line = [row[ROW.ROLE], row[ROW.EDU], row[ROW.BIRTH]].filter(Boolean).join(' · ');
    if (line) button.append(element('span', line, 'quiet'));
    button.addEventListener('click', () => {
      byId('rel-query').value = '';
      list.replaceChildren();
      show(row[ROW.ID], true);
    });
    li.append(button);
    list.append(li);
  }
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
          anchor.append(avatar(member.name, member.photo, 'avatar'));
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
      anchor.append(avatar(lead.name, lead.photo_url, 'avatar'), element('b', lead.name),
        element('span', [lead.category_kr, lead.headlines ? lead.headlines.toLocaleString('ko-KR') + '건' : ''].filter(Boolean).join(' · '), 'quiet'));
      box.append(anchor);
    }
  } catch {
    byId('rel-today').closest('.rel-block').hidden = true;
  }
}

async function paintStats() {
  try {
    const today = await getJSON('data/today.json');
    const relations = today.relations || {};
    byId('rel-stats').replaceChildren(
      '공개 인물 ', element('b', Number(today.counts?.profiles || 0).toLocaleString('ko-KR')), '명 · 관계 노드 ',
      element('b', Number(relations.nodes || 0).toLocaleString('ko-KR')), '개 · ',
      '학연 줄기 ', element('b', Number(today.stems?.school_total || 0).toLocaleString('ko-KR')), ' · 지역 줄기 ',
      element('b', Number(today.stems?.region_total || 0).toLocaleString('ko-KR'))
    );
  } catch {
    byId('rel-stats').textContent = '';
  }
}

async function init() {
  consumeLoginFragment();
  renderAccount(byId('account'));
  bindSearch();
  paintStats();
  paintStems();
  paintToday();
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
