/* 모아보기 — 한 묶음(경력 경로·기관·직위·정당·학과·동문·출신 지역·접점 묶음)에 속한 사람을 한곳에 모은다.
   자료는 모두 공개 산출물: data/people_groups.json · data/people_clusters.json · data/careers.json · data/explore.json. */
import { element, getJSON, link, loadClusters, profileURL, renderAccount, consumeLoginFragment } from './people-common.js';
import { KIND_LABEL, exploreURL, face, fillPhotos, groupChip, loadExplore, num, photoOf } from './people-weave.js';
import { person } from './people-stories.js';

const byId = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const kind = params.get('k') || '';
const label = params.get('g') || '';
const PAGE = 120;
let groupsData = null;
const loadGroups = () => (groupsData ??= getJSON('data/people_groups.json'));

function setHead({ eyebrow, title, note, crumb }) {
  byId('ex-eyebrow').replaceChildren(element('span', null, 'dot'), eyebrow);
  byId('ex-heading').textContent = title;
  byId('ex-kind').textContent = crumb || eyebrow;
  byId('ex-note').textContent = note || '';
  document.title = title + ' · 모아보기 · 렛츠피플';
}

function memberList(members, extra = {}) {
  const list = element('ul', null, 'ex-grid');
  const draw = (from, to) => {
    for (const member of members.slice(from, to)) {
      const li = element('li', null, 'ex-card');
      li.append(face(member, 'avatar'));
      const copy = element('span', null, 'ex-copy');
      copy.append(link(null, profileURL(member.id)));
      copy.firstChild.append(element('b', member.name));
      const sub = [extra[member.id], /^근거 수준/.test(member.note || '') ? '' : member.note].filter(Boolean).join(' · ');
      if (sub) copy.append(element('span', sub, 'ex-sub'));
      li.append(copy);
      list.append(li);
    }
    fillPhotos(list);
  };
  draw(0, PAGE);
  const wrap = element('div');
  wrap.append(list);
  if (members.length > PAGE) {
    let shown = PAGE;
    const more = element('button', null, 'chip ex-more');
    more.type = 'button';
    const sync = () => { more.textContent = `더 보기 (${num(Math.min(PAGE, members.length - shown))}명 · 남은 ${num(members.length - shown)}명)`; more.hidden = shown >= members.length; };
    more.addEventListener('click', () => { draw(shown, shown + PAGE); shown += PAGE; sync(); });
    sync();
    wrap.append(more);
  }
  return wrap;
}

/* 이 사람들이 함께 속한 다른 접점 — 묶음 전체를 훑어 2명 이상 겹치는 곳을 센다 */
async function relatedChips(ids, selfKey) {
  const data = await loadGroups();
  const idSet = new Set(ids);
  const rows = [];
  for (const [groupKind, groups] of Object.entries(data.kinds || {})) {
    if (groupKind === 'born' || groupKind === 'work') continue;
    for (const row of groups) {
      if (`${groupKind}\u0000${row.group}` === selfKey) continue;
      let hit = 0;
      for (const member of row.members) if (idSet.has(member.id)) hit += 1;
      if (hit >= 2 && hit >= Math.min(ids.length, 3)) rows.push({ kind: groupKind, label: row.group, count: row.count, hit });
    }
  }
  rows.sort((a, b) => b.hit / ids.length - a.hit / ids.length || b.hit - a.hit);
  const top = rows.slice(0, 18);
  if (!top.length) return;
  const box = byId('ex-chips');
  box.replaceChildren(...top.map((row) => {
    const chip = groupChip({ kind: row.kind, label: row.label, count: row.count });
    chip.append(element('em', `이 묶음 ${num(row.hit)}명 겹침`, 'num'));
    return chip;
  }));
  byId('ex-rel-note').textContent = `이 묶음 ${num(ids.length)}명 중 ${num(Math.min(ids.length, 3))}명 이상이 함께 속한 묶음입니다. 눌러서 다시 모아 봅니다.`;
  byId('ex-related').hidden = false;
}

async function showGroup() {
  let row;
  if (kind.startsWith('crime_')) {
    row = ((await loadExplore()).crime?.groups || []).find((item) => item.kind === kind && item.label === label);
  } else {
    row = ((await loadGroups()).kinds?.[kind] || []).find((item) => item.group === label);
  }
  if (!row) return notFound();
  const kindName = KIND_LABEL[kind] || kind;
  let extra = {};
  if (kind === 'career_path') {
    const careers = await getJSON('data/careers.json').catch(() => null);
    for (const person of careers?.people || []) {
      extra[person.id] = [(person.firms || []).join('·'), person.cohort].filter(Boolean).join(' · ');
    }
  }
  setHead({
    eyebrow: kindName, title: label, crumb: kindName,
    note: kind.startsWith('crime_')
      ? `${num(row.count)}명 — 판결이 확정된 사건 기록(사건 기록 화면)에서 이어진 사람입니다. 피해자는 싣지 않습니다.`
      : `${num(row.count)}명${row.relation ? ' · ' + row.relation : ''} — 이 묶음에 확인된 사람입니다. 이름을 누르면 프로필로 이어집니다.`
  });
  byId('ex-body').replaceChildren(memberList(row.members, extra));
  if (!kind.startsWith('crime_')) front(row.members).catch(() => {});
  relatedChips(row.members.map((m) => m.id), `${kind}\u0000${label}`).catch(() => {});
}

async function showCluster() {
  const data = await loadClusters();
  const rows = data[kind === 'school' ? 'alumni_clusters' : 'regional_clusters'] || [];
  const row = rows.find((item) => item.cluster === label);
  if (!row) return notFound();
  const kindName = kind === 'school' ? '동문' : '출신 지역';
  setHead({ eyebrow: kindName, title: label, crumb: kindName, note: `${num(row.count)}명 중 프로필이 공개된 ${num(row.members.length)}명입니다.` });
  byId('ex-body').replaceChildren(memberList(row.members));
  front(row.members).catch(() => {});
  relatedChips(row.members.map((m) => m.id), '').catch(() => {});
}

const TYPE_SOURCE = { school: 'alumni', region: 'regional' };
const TYPE_ALIAS = { career: 'org' }; // 관계 유형 ‘경력’은 같은 기관을 거친 묶음
async function showType() {
  const name = KIND_LABEL[label] || label;
  setHead({ eyebrow: '관계 유형', title: `${name}으로 이어진 묶음`, crumb: '관계 유형', note: '묶음이 큰 순서입니다. 눌러서 그 묶음의 사람들을 모아 봅니다.' });
  let rows = [];
  if (TYPE_SOURCE[label]) {
    const data = await loadClusters();
    rows = (data[TYPE_SOURCE[label] + '_clusters'] || []).map((c) => ({ href: exploreURL(label, c.cluster), label: c.cluster, count: c.count }));
  } else {
    const data = await loadGroups();
    const source = TYPE_ALIAS[label] || label;
    rows = (data.kinds?.[source] || []).filter(() => source !== 'work').map((c) => ({ href: exploreURL(source, c.group), label: c.group, count: c.count }));
  }
  if (!rows.length) return notFound('이 관계 유형은 묶음 목록이 없습니다. 관계 화면에서 이어 읽어 주세요.', 'relations.html');
  rows.sort((a, b) => b.count - a.count);
  const list = element('ol', null, 'ex-rows');
  for (const row of rows.slice(0, 200)) {
    const li = element('li');
    li.append(link(row.label, row.href), element('span', num(row.count) + '명', 'num'));
    list.append(li);
  }
  byId('ex-body').replaceChildren(list);
  if (rows.length > 200) byId('ex-note').textContent += ` 상위 200개만 보입니다(전체 ${num(rows.length)}개).`;
}

async function showTies() {
  const data = await loadExplore();
  const tie = data.ties?.[Number(label)];
  if (!tie) return notFound();
  setHead({
    eyebrow: `접점 ${tie.strength}곳`, title: tie.people.slice(0, 4).map((p) => p.name).join(' · ') + (tie.total > 4 ? ` 외 ${num(tie.total - 4)}명` : ''),
    crumb: '함께 겹치는 접점', note: `서로 다른 종류의 접점 ${tie.strength}곳을 함께 가진 ${num(tie.total)}명입니다.`
  });
  const chips = element('div', null, 'ex-chips');
  chips.append(...tie.groups.map(groupChip));
  const wrap = element('div');
  wrap.append(chips, memberList(tie.people));
  byId('ex-body').replaceChildren(wrap);
}

/* 묶음을 고르지 않고 들어온 첫 화면 */
async function showHub() {
  setHead({ eyebrow: '모아보기', title: '무엇으로 이어진 사람들인가', crumb: '모아보기', note: '' });
  byId('ex-note').remove();
  byId('ex-body').className = 'mn';
  const { paintLead } = await import('./people-lead.js');
  await paintLead(byId('ex-body'), 'explore');
}

/* 앞자리 다섯은 사진으로: 사진이 확인된 사람만 크고 작게 */
async function front(members) {
  const rows = [];
  for (const member of members.slice(0, 30)) {
    const url = await photoOf(member.id);
    if (url) rows.push({ id: member.id, name: member.name, role: /^근거 수준/.test(member.note || '') ? '' : member.note || '', photo: url.replace(/\?width=\d+$/, '') });
    if (rows.length === 5) break;
  }
  if (rows.length < 3) return;
  const box = element('div', null, 'ex-front');
  box.append(...rows.map((row, i) => person(row, ['z2', 'z3', 'z4', 'z3', 'z4'][i], true)));
  byId('ex-body').prepend(box);
}

function notFound(message = '찾는 묶음이 없습니다. 자료가 갱신되면서 이름이 바뀌었을 수 있습니다.', href = './') {
  setHead({ eyebrow: '모아보기', title: '묶음을 찾지 못했습니다', crumb: '모아보기', note: message });
  const back = element('p');
  back.append(link(href === './' ? '오늘 화면으로 돌아가기' : '관계 화면으로 이어 읽기', href));
  byId('ex-body').replaceChildren(back);
}

async function main() {
  consumeLoginFragment();
  renderAccount(null).catch(() => {});
  if (kind === 'cat') { location.replace('people.html?' + new URLSearchParams({ category: label }) + '#list'); return; }
  try {
    if (kind === 'type') await showType();
    else if (kind === 'ties') await showTies();
    else if (kind === 'school' || kind === 'region') await showCluster();
    else if (kind) await showGroup();
    else await showHub();
  } catch {
    notFound('자료를 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요.');
  }
}
main();
