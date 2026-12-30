import {
  element, directoryURL, evidenceBlock, evidenceFor, heartFor, icon, link, monogram, openWorkDialog, readWatch, searchURL, toggleWatch
} from './people-common.js';
import { UNKNOWN_NAME, displayName, formatList } from './people-format.js';

/* Relation types follow the LDS people ontology words. */
export const TYPES = {
  career: { label: '경력', rel: '소속·수상', mark: '경' },
  school: { label: '대학', rel: '학력', mark: '대' },
  elementary: { label: '초등학교', rel: '초등학교 출신', mark: '초' },
  middle: { label: '중학교', rel: '중학교 출신', mark: '중' },
  high: { label: '고등학교', rel: '고등학교 출신', mark: '고' },
  dept: { label: '학과', rel: '같은 학교·학과 출신', mark: '과' },
  cohort: { label: '학번·입학', rel: '같은 학교 같은 해 입학', mark: '번' },
  training: { label: '연수원', rel: '사법연수원 출신', mark: '연' },
  assembly: { label: '국회', rel: '국회의원 경력', mark: '국' },
  party: { label: '정당', rel: '정당 경력', mark: '정' },
  born: { label: '동갑', rel: '같은 해 출생', mark: '생' },
  award: { label: '같은 수상', rel: '같은 상 수상', mark: '상' },
  team: { label: '같은 팀', rel: '같은 팀 소속', mark: '팀' },
  member: { label: '단체 회원', rel: '같은 단체 회원', mark: '회' },
  office: { label: '같은 직위', rel: '같은 직위 역임', mark: '직' },
  org: { label: '같은 기관', rel: '같은 기관·회사·로펌 소속', mark: '기' },
  role: { label: '같은 역할', rel: '같은 직무·직책', mark: '역' },
  career_path: { label: '경력 경로', rel: '같은 경력 이동 경로', mark: '경' },
  parent_school: { label: '자녀 학교', rel: '공개 확인된 자녀 학교 접점', mark: '자' },
  collab: { label: '함께한 사람', rel: '같은 작품에 함께 참여', mark: '동' },
  region: { label: '출생지', rel: '출생지', mark: '지' },
  family: { label: '인척', rel: '가족', mark: '인' },
  work: { label: '작품', rel: '관련 작품', mark: '작' },
  capital: { label: '공시', rel: '공시 기록', mark: '공' }
};

/** 초·중·고·대학 — the school's own name decides the node type. */
export function schoolLevel(name) {
  const text = String(name || '').trim();
  if (/(초등학교|초)$/.test(text)) return 'elementary';
  if (/(중학교|중)$/.test(text)) return 'middle';
  if (/(고등학교|고)$/.test(text)) return 'high';
  return 'school';
}

export const GROUP_KINDS = ['dept', 'cohort', 'training', 'parent_school', 'assembly', 'party', 'born', 'award', 'team', 'member', 'office', 'org', 'role', 'career_path'];
export const SCHOOL_KINDS = ['school', 'elementary', 'middle', 'high'];

const FAMILY = { father: '부', mother: '모', spouse: '배우자' };
const MAX_NODES = 16;

/** Turn one profile into typed relation nodes. Only fields present in the public profile are used. */
export function relationsOf(person) {
  const nodes = [];
  const add = (type, label, sub, extra = {}) => {
    if (label && !nodes.some((n) => n.type === type && n.label === label)) {
      nodes.push({ key: type + ':' + label, type, label, sub, ...extra });
    }
  };
  if (person.primary_org) add('career', person.primary_org, formatList(person.primary_role) || '소속', { field: 'primary_org' });
  const grouped = new Set((person.groups || []).filter(([kind]) => kind === 'award').map(([, label]) => label));
  for (const award of (person.awards || []).slice(0, 4)) if (!grouped.has(award)) add('career', award, '수상', { field: 'awards' });
  for (const school of (person.educations || []).slice(0, 6)) add(schoolLevel(school), school, '같은 학교 기록', { field: 'educations' });
  for (const [kind, label] of person.groups || []) add(kind, label, TYPES[kind]?.rel || '', { field: 'groups' });
  for (const place of (person.birth_places || []).slice(0, 2)) add('region', place, '같은 출생지 기록', { field: 'birth_places' });
  const KIN = { father: '부', mother: '모', spouse: '배우자', sibling: '형제자매', child: '자녀' };
  for (const row of person.relatives || []) if (row.id && row.name) add('family', row.name, KIN[row.kind] || '가족', { field: 'relatives', pid: row.id });
  for (const c of person.collaborators || []) add('collab', c.name, `${c.count}편 함께 · ${(c.titles || []).join(', ')}`, { field: 'collaborators', pid: c.id });
  for (const [key, label] of Object.entries(FAMILY)) {
    for (const name of person.family?.[key] || []) add('family', name, label, { field: key });
  }
  for (const work of person.works || []) add('work', work.title, work.role, { work, groupKey: work.id });
  return nodes;
}

export function relationSummary(person) {
  const counts = {};
  for (const node of relationsOf(person)) counts[node.type] = (counts[node.type] || 0) + 1;
  return Object.entries(counts).map(([type, count]) => TYPES[type].label + ' ' + count).join(' · ');
}

/* 중심 인물의 양옆에 나란히 세운다. 이름표가 서로 겹치지 않고, 가운데 줄일수록 바깥으로 물러나 둥글게 보인다. */
function layout(nodes) {
  const rows = Math.ceil(nodes.length / 2);
  return nodes.map((node, index) => {
    const row = Math.floor(index / 2);
    const y = (row + .5) / rows * 100;
    const inset = 14 + Math.abs(y - 50) / 50 * 12;
    return { ...node, x: index % 2 ? 100 - inset : inset, y };
  });
}

function exploreRelation(node) {
  if (SCHOOL_KINDS.includes(node.type)) return ['같은 학교 인물 찾기', directoryURL({ edu: node.label })];
  if (node.type === 'region') return ['같은 출생지 인물 찾기', directoryURL({ birth: node.label })];
  if (node.type === 'family') return ['같은 이름 인물 찾기', searchURL(node.label)];
  if (node.field === 'primary_org') return ['같은 소속 인물 찾기', directoryURL({ org: node.label })];
  return [];
}

/** Render the radial graph. Phones show the same nodes as a vertical list (CSS). */
export function renderAtlas(root, person, state, onSelect) {
  const extra = state.extraNodes || [];
  const merged = [...relationsOf(person)];
  for (const node of extra) {
    if (!merged.some((item) => item.type === node.type && item.label === node.label)) merged.push(node);
  }
  const visible = merged.filter((node) => state.types.has(node.type));
  const shown = layout(visible.slice(0, MAX_NODES));
  const svgNS = 'http://www.w3.org/2000/svg';

  const canvas = element('div', null, 'canvas');
  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('viewBox', '0 0 100 100');
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('class', 'edges');
  svg.setAttribute('aria-hidden', 'true');
  for (const node of shown) {
    const line = document.createElementNS(svgNS, 'line');
    line.setAttribute('x1', 50);
    line.setAttribute('y1', 50);
    line.setAttribute('x2', node.x);
    line.setAttribute('y2', node.y);
    line.setAttribute('stroke', 'currentColor');
    line.setAttribute('class', 't-' + node.type + (state.selected === node.key ? ' on' : ''));
    line.setAttribute('vector-effect', 'non-scaling-stroke');
    svg.append(line);
  }
  canvas.append(svg);

  const nodeButton = (node) => {
    const button = element('button', null, 'node t-' + node.type);
    button.type = 'button';
    button.setAttribute('aria-pressed', String(state.selected === node.key));
    button.dataset.key = node.key;
    const mark = element('span', node.type === 'family' ? monogram(node.label) : TYPES[node.type].mark, 'dot' + (node.type === 'family' ? ' mono' : ''));
    mark.setAttribute('aria-hidden', 'true');
    const copy = element('span', null, 't');
    copy.append(element('b', node.label), element('span', TYPES[node.type].label + ' · ' + node.sub));
    button.append(mark, copy);
    button.addEventListener('click', () => onSelect(node.key, button));
    return button;
  };

  const center = element('button', null, 'center-node');
  const pnm = displayName(person.name, person.aliases) || UNKNOWN_NAME;
  center.type = 'button';
  center.setAttribute('aria-pressed', String(!state.selected));
  center.setAttribute('aria-label', pnm + ' 중심으로');
  const ring = element('span', null, 'ring');
  if (person.photo_url) {
    const img = element('img');
    img.src = person.photo_url; img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
    img.addEventListener('error', () => {
      img.remove();
      ring.append(element('span', monogram(person.name)));
    }, { once: true });
    ring.append(img);
  } else {
    ring.append(element('span', monogram(person.name)));
  }
  center.append(ring, element('b', pnm), element('span', [person.category_kr, (person.birth_places || [])[0]].filter(Boolean).join(' · ')));
  center.addEventListener('click', () => onSelect(''));
  canvas.append(center);

  for (const node of shown) {
    const button = nodeButton(node);
    button.style.left = node.x + '%';
    button.style.top = node.y + '%';
    canvas.append(button);
  }
  root.replaceChildren(canvas);
  return { nodes: visible, hidden: Math.max(visible.length - MAX_NODES, 0) };
}

/** The evidence bar under the graph. `onWatch` re-renders after a watchlist change. */
export function renderDetail(container, person, node, onWatch) {
  container.replaceChildren();
  if (!node) {
    const head = element('div', null, 'dh');
    const mark = element('span', null, 'k');
    mark.append(monogram(person.name));
    const copy = element('span', null, 'txtb');
    const pnm = displayName(person.name, person.aliases) || UNKNOWN_NAME;
    copy.append(element('b', pnm), element('span', [person.category_kr, relationSummary(person)].filter(Boolean).join(' · ')));
    head.append(mark, copy);
    const watched = readWatch().some((row) => row.id === person.id);
    const watch = element('button', null, 'go');
    watch.type = 'button';
    watch.setAttribute('aria-pressed', String(watched));
    watch.append(icon('star', 15), watched ? '좋아요 해제' : '좋아요');
    watch.addEventListener('click', () => {
      const on = toggleWatch(person);
      /* §32-1 하트 터부리기 — 켤 때만 */
      if (on) heartFor(watch, { size: 64 });
      onWatch?.();
    });
    container.append(head, watch);
    return;
  }

  const type = TYPES[node.type];
  const head = element('div', null, 'dh t-' + node.type);
  const mark = element('span', node.type === 'family' ? monogram(node.label) : type.mark, 'k' + (node.type === 'family' ? ' mono' : ''));
  mark.setAttribute('aria-hidden', 'true');
  const copy = element('span', null, 'txtb');
  copy.append(element('b', node.label), element('span', type.label + ' · ' + node.sub));
  head.append(mark, copy);

  const records = node.evidence || (node.work ? [{
    publisher: node.work.source, url: node.work.source_url, kind: 'institution'
  }] : evidenceFor(person, node.field, node.label));
  const text = element('div', null, 'rel');
  text.append(evidenceBlock(person, type.label, node.label, records));
  container.append(head, text);

  if (node.work) {
    const action = element('button', null, 'go');
    action.type = 'button';
    action.dataset.work = '1';
    action.append('작품 정보 보기', icon('chevron', 12));
    action.addEventListener('click', (event) => openWorkDialog(node.work, event.currentTarget));
    container.append(action);
  } else {
    const [label, url] = exploreRelation(node);
    if (url) {
      const action = link(null, url, 'go');
      action.append(label, icon('chevron', 12));
      container.append(action);
    }
  }
}
