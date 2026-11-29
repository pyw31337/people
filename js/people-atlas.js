import { element } from './people-common.js';

/* Relation types follow the LDS people ontology words. */
export const TYPES = {
  career: { label: '경력', rel: '소속·수상' },
  school: { label: '학연', rel: '학력' },
  region: { label: '지연', rel: '출생지' },
  family: { label: '인척', rel: '가족' },
  work: { label: '작품', rel: '관련 작품' }
};

const FAMILY = { father: '부', mother: '모', spouse: '배우자' };
const MAX_NODES = 12;

/** Turn one profile into typed relation nodes. Only fields present in the public profile are used. */
export function relationsOf(person) {
  const nodes = [];
  const add = (type, label, sub, extra = {}) => {
    if (label && !nodes.some((n) => n.type === type && n.label === label)) nodes.push({ key: type + ':' + label, type, label, sub, ...extra });
  };
  if (person.primary_org) add('career', person.primary_org, person.primary_role || '소속');
  for (const award of (person.awards || []).slice(0, 2)) add('career', award, '수상');
  for (const school of (person.educations || []).slice(0, 3)) add('school', school, '학력', { cluster: 'school' });
  for (const place of (person.birth_places || []).slice(0, 2)) add('region', place, '출생지', { cluster: 'region' });
  for (const [key, label] of Object.entries(FAMILY)) {
    for (const name of person.family?.[key] || []) add('family', name, label);
  }
  for (const work of person.works || []) add('work', work.title, work.role, { work });
  return nodes;
}

function layout(nodes) {
  const count = nodes.length;
  return nodes.map((node, i) => {
    const angle = -Math.PI / 2 + (i / Math.max(count, 1)) * Math.PI * 2;
    const ring = count > 8 && i % 2 ? 0.30 : 0.39;
    return { ...node, x: 50 + Math.cos(angle) * ring * 100, y: 50 + Math.sin(angle) * (ring + 0.02) * 100 };
  });
}

/**
 * Render the radial graph and an equivalent list (the list is what phones and
 * screen readers use). `state.types` limits node types; `state.selected` is a node key.
 */
export function renderAtlas(root, person, state, onSelect) {
  const visible = relationsOf(person).filter((n) => state.types.has(n.type));
  const shown = layout(visible.slice(0, MAX_NODES));

  const canvas = element('div', null, 'atlas-canvas');
  const svgNS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('viewBox', '0 0 100 100');
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');
  for (const node of shown) {
    const line = document.createElementNS(svgNS, 'line');
    line.setAttribute('x1', 50);
    line.setAttribute('y1', 50);
    line.setAttribute('x2', node.x);
    line.setAttribute('y2', node.y);
    line.setAttribute('class', 'edge t-' + node.type + (state.selected === node.key ? ' is-on' : ''));
    line.setAttribute('vector-effect', 'non-scaling-stroke');
    svg.append(line);
  }
  canvas.append(svg);

  const nodeButton = (node) => {
    const button = element('button', null, 'atlas-node t-' + node.type);
    button.type = 'button';
    button.setAttribute('aria-pressed', String(state.selected === node.key));
    const mark = element('span', Array.from(node.label)[0], 'node-mark');
    mark.setAttribute('aria-hidden', 'true');
    const copy = element('span', null, 'node-copy');
    copy.append(element('strong', node.label), element('span', TYPES[node.type].label + ' · ' + node.sub));
    button.append(mark, copy);
    button.addEventListener('click', () => onSelect(node.key));
    return button;
  };

  for (const node of shown) {
    const button = nodeButton(node);
    button.style.left = node.x + '%';
    button.style.top = node.y + '%';
    canvas.append(button);
  }
  const center = element('button', null, 'atlas-center');
  center.type = 'button';
  center.setAttribute('aria-pressed', String(!state.selected));
  center.append(element('strong', person.name), element('span', person.description ? person.description.slice(0, 24) : person.category_kr || ''));
  center.addEventListener('click', () => onSelect(''));
  canvas.append(center);

  const list = element('ul', null, 'atlas-list');
  list.setAttribute('aria-label', person.name + '의 관계 목록');
  for (const node of visible) {
    const li = element('li');
    li.append(nodeButton(node));
    list.append(li);
  }

  const empty = !visible.length
    ? element('p', '선택한 관계 유형에 해당하는 공개 기록이 없습니다. 위에서 다른 유형을 켜 보세요.', 'atlas-empty') : null;
  root.replaceChildren(...(empty ? [empty] : [canvas, list]));
  return { nodes: visible, hidden: Math.max(visible.length - MAX_NODES, 0) };
}
