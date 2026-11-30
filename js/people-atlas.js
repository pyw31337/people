import {
  element, directoryURL, icon, link, monogram, readWatch, searchURL, sourceLink, toggleWatch
} from './people-common.js';

/* Relation types follow the LDS people ontology words. */
export const TYPES = {
  career: { label: '경력', rel: '소속·수상', mark: '경' },
  school: { label: '학연', rel: '학력', mark: '학' },
  region: { label: '지연', rel: '출생지', mark: '지' },
  family: { label: '인척', rel: '가족', mark: '인' },
  work: { label: '작품', rel: '관련 작품', mark: '작' }
};

const FAMILY = { father: '부', mother: '모', spouse: '배우자' };
const MAX_NODES = 10;

/** Turn one profile into typed relation nodes. Only fields present in the public profile are used. */
export function relationsOf(person) {
  const nodes = [];
  const add = (type, label, sub, extra = {}) => {
    if (label && !nodes.some((n) => n.type === type && n.label === label)) {
      nodes.push({ key: type + ':' + label, type, label, sub, ...extra });
    }
  };
  if (person.primary_org) add('career', person.primary_org, person.primary_role || '소속');
  for (const award of (person.awards || []).slice(0, 4)) add('career', award, '수상');
  for (const school of (person.educations || []).slice(0, 3)) add('school', school, '학력');
  for (const place of (person.birth_places || []).slice(0, 2)) add('region', place, '출생지');
  for (const [key, label] of Object.entries(FAMILY)) {
    for (const name of person.family?.[key] || []) add('family', name, label);
  }
  for (const work of person.works || []) add('work', work.title, work.role, { work });
  return nodes;
}

export function relationSummary(person) {
  const counts = {};
  for (const node of relationsOf(person)) counts[node.type] = (counts[node.type] || 0) + 1;
  return Object.entries(counts).map(([type, count]) => TYPES[type].label + ' ' + count).join(' · ');
}

function layout(nodes) {
  const count = nodes.length;
  return nodes.map((node, index) => {
    const angle = -Math.PI / 2 + (index / Math.max(count, 1)) * Math.PI * 2;
    const ring = count > 6 && index % 2 ? 0.24 : 0.32;
    return {
      ...node,
      x: Math.min(82, Math.max(18, 50 + Math.cos(angle) * ring * 100)),
      y: Math.min(84, Math.max(16, 50 + Math.sin(angle) * (ring * 0.92) * 100))
    };
  });
}

/** Evidence lines for one relation node, with the public source it comes from. */
export function evidenceOf(node, person) {
  const wikidata = person.source_url;
  if (node.type === 'career') {
    return {
      source: '위키데이터 ' + (node.sub === '수상' ? '수상 기록' : '소속·직업 기록'),
      url: wikidata, urlLabel: '위키데이터 원문'
    };
  }
  if (node.type === 'school') {
    return {
      source: '위키데이터 학력(P69)', url: directoryURL({ edu: node.label }),
      urlLabel: '같은 학교 인물 찾기', internal: true
    };
  }
  if (node.type === 'region') {
    return {
      source: '위키데이터 출생지(P19)', url: directoryURL({ birth: node.label }),
      urlLabel: '같은 지역 인물 찾기', internal: true
    };
  }
  if (node.type === 'family') {
    return {
      source: '위키데이터 가족 관계(P22·P25·P26)', url: searchURL(node.label),
      urlLabel: '같은 이름 인물 찾기', internal: true
    };
  }
  return {
    source: '작품 크레딧 · ' + (person.name + ' ' + node.sub), url: wikidata,
    urlLabel: '위키데이터 원문'
  };
}

let workRequest = 0;

/** Render the radial graph. Phones show the same nodes as a vertical list (CSS). */
export function renderAtlas(root, person, state, onSelect) {
  const visible = relationsOf(person).filter((node) => state.types.has(node.type));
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
    const mark = element('span', TYPES[node.type].mark, 'dot');
    mark.setAttribute('aria-hidden', 'true');
    const copy = element('span', null, 't');
    copy.append(element('b', node.label), element('span', TYPES[node.type].label + ' · ' + node.sub));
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

  const center = element('button', null, 'center-node');
  center.type = 'button';
  center.setAttribute('aria-pressed', String(!state.selected));
  center.setAttribute('aria-label', person.name + ' 중심으로');
  const ring = element('span', null, 'ring');
  ring.append(element('span', monogram(person.name)));
  if (person.photo_url) {
    const img = element('img');
    img.src = person.photo_url; img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
    img.addEventListener('error', () => img.remove(), { once: true });
    ring.append(img);
  }
  center.append(ring, element('b', person.name), element('span', [person.category_kr, (person.birth_places || [])[0]].filter(Boolean).join(' · ')));
  const total = relationsOf(person).length;
  center.append(element('span', total + '개 관계', 'badge'));
  center.addEventListener('click', () => onSelect(''));
  canvas.append(center);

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
    copy.append(element('b', person.name), element('span', [person.category_kr, relationSummary(person)].filter(Boolean).join(' · ')));
    head.append(mark, copy);
    const text = element('p', null, 'rel');
    text.append('그래프에서 관계를 고르면 ', element('b', '근거와 원문'), '을 확인할 수 있습니다.');
    const watched = readWatch().some((row) => row.id === person.id);
    const watch = element('button', null, 'go');
    watch.type = 'button';
    watch.setAttribute('aria-pressed', String(watched));
    watch.append(icon('star', 15), watched ? '관심 인물 해제' : '관심 인물 추가');
    watch.addEventListener('click', () => {
      toggleWatch(person);
      onWatch?.();
    });
    container.append(head, text, watch);
    return;
  }

  const type = TYPES[node.type];
  const head = element('div', null, 'dh t-' + node.type);
  const mark = element('span', null, 'k');
  mark.append(type.mark);
  const copy = element('span', null, 'txtb');
  copy.append(element('b', node.label), element('span', type.label + ' · ' + node.sub));
  head.append(mark, copy);

  const evidence = evidenceOf(node, person);
  const text = element('p', null, 'rel');
  text.append('근거 · ', element('b', evidence.source));

  let action;
  if (node.work) {
    action = element('button', null, 'go');
    action.type = 'button';
    action.dataset.work = '1';
    action.append('작품 정보 보기', icon('chevron', 12));
    action.addEventListener('click', (event) => openWork(node.work, event.currentTarget, container));
  } else if (evidence.url && evidence.internal) {
    action = link(null, evidence.url, 'go');
    action.append(evidence.urlLabel, icon('chevron', 12));
  } else if (evidence.url && evidence.url.startsWith('https://')) {
    action = link(null, evidence.url, 'go');
    action.target = '_blank';
    action.rel = 'noopener';
    action.append(evidence.urlLabel, icon('external', 13));
  }
  container.append(head, text);
  if (action) container.append(action);
}

async function openWork(work, trigger, container) {
  const dialog = document.getElementById('work-dialog');
  const area = document.getElementById('work-content');
  if (!dialog || !area) return;
  const request = ++workRequest;
  const heading = element('h2', work.title);
  heading.id = 'work-title';
  area.replaceChildren(heading, element('p', '작품 정보를 불러오는 중입니다.', 'quiet'));
  if (!dialog.open) dialog.showModal();
  trigger?.blur();
  try {
    const response = await fetch('data/works/' + encodeURIComponent(work.id) + '.json');
    if (!response.ok) throw new Error('work');
    const data = await response.json();
    if (request !== workRequest) return;
    const credits = element('ul', null, 'line-list');
    for (const credit of data.credits) {
      const item = element('li');
      item.append(link(credit.name, 'person.html?' + new URLSearchParams({ id: credit.id })), ' · ' + credit.role);
      credits.append(item);
    }
    area.replaceChildren(heading, element('p', data.type + ' · ' + data.year + ' · ' + data.title_en, 'quiet'), credits);
    const source = sourceLink(data.source + ' 작품 원문', data.source_url);
    if (source) {
      const p = element('p');
      p.append(source);
      area.append(p);
    }
  } catch {
    if (request === workRequest) area.replaceChildren(heading, element('p', '작품 정보를 불러오지 못했습니다. 닫고 다시 열어 주세요.'));
  } finally {
    container?.querySelector('[data-work]')?.focus();
  }
}
