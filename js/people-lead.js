/* 메뉴 화면의 첫머리 — 화면마다 다른 모양으로 사람과 관계를 먼저 보여 준다.
   자료는 data/menus.json 하나(scripts/menu_pages.py). 숫자와 문장은 받은 그대로 쓴다.
   얼굴이 여럿인 묶음은 열 때마다 다른 사람이 앞에 나온다. */
import { element, getJSON, link, monogram } from './people-common.js';
import { exploreURL, num } from './people-weave.js';
import { group, person, photo, rotate } from './people-stories.js';

const at = { day: Math.floor((Date.now() + 32400000) / 86400000), n: Math.floor(Math.random() * 60) };
const turn = (rows, key = 0) => rotate(rows, at.day + key, at.n);
const workURL = (id) => 'work.html?' + new URLSearchParams({ id });
const won = (value) => value >= 1e12 ? (value / 1e12).toFixed(1) + '조원' : num(Math.round(value / 1e8)) + '억원';

/** 절: 제목 한 줄과 본문 */
function part(title, note, ...body) {
  const box = element('section', null, 'mn-part');
  const head = element('header', null, 'mn-hd');
  head.append(element('h2', title));
  if (note) head.append(element('p', note));
  box.append(head, ...body);
  return box;
}
const titled = (text, href, count) => {
  const h = element('h3');
  h.append(href ? link(text, href) : text);
  if (count) h.append(element('span', count, 'num'));
  return h;
};
/* 기업·단체 머리 — 조직은 항상 심볼 + 이름(LDS §18) */
const orgTitled = (org, href) => {
  const h = element('h3');
  const a = link(null, href);
  const mark = element('span', null, 'org-sym org-sym--lg');
  mark.setAttribute('aria-hidden', 'true');
  mark.append(element('span', monogram(org.name), 'ini'));
  if (org.logo) {
    const img = element('img');
    img.src = org.logo;
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.addEventListener('error', () => img.remove(), { once: true });
    mark.append(img);
  }
  a.append(mark, document.createTextNode(org.name));
  h.append(a, element('span', num(org.count) + '명', 'num'));
  return h;
};
function quote(row) {
  if (!row.quote) return [];
  const a = link(row.quote.text, row.quote.url, 'mn-q');
  a.target = '_blank'; a.rel = 'noopener';
  return [a];
}
const faces = (rows) => {
  const box = element('span', null, 'hs-fs');
  box.setAttribute('aria-hidden', 'true');
  box.append(...rows.map((p) => photo(p, 'face')));
  return box;
};

export const LEAD = {
  /* 인물: 분야마다 지금 이름이 오르는 사람. 한 명은 크게, 셋은 작게 */
  people(data) {
    const grid = element('div', null, 'mn-fields');
    data.fields.forEach((field, i) => {
      const [lead, ...rest] = turn(field.people, i).slice(0, 4);
      const box = element('article', null, 'mn-field');
      box.append(titled(field.label, 'people.html?category=' + field.name + '#list', num(field.count) + '명'),
        group('mn-fr', person(lead, i % 3 ? 'z3' : 'z2', i < 2), group('mn-fs', ...quote(lead), ...rest.map((p) => person(p, 'z6')))));
      grid.append(box);
    });
    return [part('분야마다, 지금 이름이 오르는 사람', '최근 보도에 오른 사람부터 보여 줍니다.', grid)];
  },
  /* 관계: 끈의 종류마다 실제로 이어진 두 사람 */
  relations(data) {
    const grid = element('div', null, 'mn-ties');
    const used = new Set();
    data.ties.forEach((tie, i) => {
      const pairs = turn(tie.pairs, i);
      const pair = pairs.find((row) => row.people.every((p) => !used.has(p.id))) || pairs[0];
      pair.people.forEach((p) => used.add(p.id));
      const box = element('article', null, 'mn-tie');
      const what = element('p', null, 'mn-what');
      what.append(pair.link ? link(pair.label, exploreURL(pair.link.kind, pair.link.group)) : element('b', pair.label));
      if (pair.count) what.append(element('span', num(pair.count) + '명', 'num'));
      box.append(titled(tie.title, 'explore.html?' + new URLSearchParams({ k: 'type', g: tie.kind }), num(tie.total) + '건'),
        group('mn-two', ...pair.people.map((p, k) => person({ ...p, facts: [] }, i % 5 ? (k ? 'z5' : 'z4') : (k ? 'z4' : 'z3')))), what);
      grid.append(box);
    });
    return [part('사람을 잇는 여덟 가지 끈', '끈의 이름을 누르면 같은 끈으로 이어진 묶음이 모두 나옵니다.', grid)];
  },
  /* 작품: 함께 만든 사람들 */
  works(data) {
    const film = (row, size, eager) => {
      const [lead, ...rest] = row.people;
      const box = element('article', null, 'mn-film ' + size);
      const text = element('div', null, 'mn-ft');
      text.append(titled(row.title, workURL(row.id), String(row.year)), group('mn-fs', ...rest.map((p) => person(p, 'z6'))));
      box.append(person(lead, size === 'big' ? 'z2' : 'z3', eager), text);
      return box;
    };
    const past = turn(data.past).slice(0, 4);
    const pairs = element('ol', null, 'mn-pairs');
    for (const row of turn(data.pairs, 3).slice(0, 6).sort((a, b) => b.count - a.count)) {
      const li = element('li');
      li.append(group('mn-two', ...row.people.map((p, k) => person({ ...p, facts: [] }, k ? 'z5' : 'z4'))),
        group('mn-pt', element('b', row.count + '편', 'num'), element('span', row.titles.join(', '))));
      pairs.append(li);
    }
    const now = data.now.length ? [part('지금 이어지는 작품', '', group('mn-films', ...turn(data.now, 1).slice(0, 2).map((r, i) => film(r, i ? '' : 'big', true))))] : [];
    return [...now, part('이 작품에서 만난 사람들', '', group('mn-films', ...past.map((r) => film(r, '')))),
      part('자꾸 다시 만나는 두 사람', '참여 기록이 확인된 작품만 셌습니다.', pairs)];
  },
  /* 기업·기관: 그곳을 거친 얼굴 */
  orgs(data) {
    const seen = {};
    const rows = turn(data.orgs).filter((o) => (seen[o.type] = (seen[o.type] || 0) + 1) <= 2).slice(0, 4);
    const grid = element('div', null, 'mn-orgs');
    rows.forEach((org, i) => {
      const box = element('article', null, 'mn-org');
      const [lead, ...rest] = turn(org.people, i);
      box.append(orgTitled(org, 'org.html?' + new URLSearchParams({ id: org.id })),
        group('mn-row', person(lead, i % 2 ? 'z3' : 'z2', i < 2), ...rest.slice(0, i % 2 ? 3 : 2).map((p) => person(p, 'z4'))));
      grid.append(box);
    });
    return [part('이곳을 거친 얼굴', '이름을 누르면 누가 언제 있었는지 열립니다.', grid)];
  },
  /* 지분: 주식을 가진 사람과 그 가족 */
  capital(data) {
    const stock = (row, size, eager) => {
      const card = person({ ...row, facts: [], note: row.note || '' }, size, eager);
      const list = element('ul', null, 'mn-st');
      for (const h of row.holdings.slice(0, size === 'z2' ? 4 : 2)) {
        const li = element('li');
        li.append(element('b', h.company), element('span', h.rate + '%', 'num'));
        list.append(li);
      }
      return group('mn-own', card, element('p', won(row.value), 'mn-won num'), list);
    };
    const out = [part('회사를 가진 사람들', '최근 공시의 보유 주식을 종가로 셈한 값입니다. 대량보유 보고의 지분율에는 특별관계자의 몫이 들어 있을 수 있습니다.',
      group('mn-own-row', ...data.owners.slice(0, 6).map((r, i) => stock(r, i ? (i < 3 ? 'z3' : 'z4') : 'z2', i < 3))))];
    if (data.families.length) out.push(part('한집안의 주주', '', group('mn-orgs', ...data.families.map((f) =>
      group('mn-org mn-row', ...f.people.map((p, i) => stock(p, i ? 'z4' : 'z3')))))));
    return out;
  },
  /* 정치: 역대 대통령 한 줄, 의원끼리의 접점 */
  politics(data) {
    const [now, ...past] = data.presidents;
    const line = group('mn-pres', person(now, 'z2', true), group('mn-prow', ...past.map((p) => person({ ...p, role: '' }, 'z5'))));
    const ties = element('div', null, 'mn-ties');
    for (const tie of turn(data.ties).slice(0, 6)) {
      const box = element('article', null, 'mn-tie');
      box.append(element('p', tie.title, 'hs-ty'), titled(tie.label, exploreURL(tie.kind, tie.group), '의원 ' + num(tie.count) + '명'),
        group('mn-fs', ...tie.people.slice(0, 3).map((p) => person({ ...p, role: p.note, note: '', facts: [] }, 'z6'))));
      ties.append(box);
    }
    return [part('대통령, 이 자리를 거쳐 간 사람들', '', line), part('당은 달라도, 같은 곳에서 온 의원들', '지금 국회에 있는 의원 가운데 같은 학교와 기관을 거친 사람들입니다.', ties)];
  },
  /* 모아보기: 끈의 종류마다 큰 묶음 */
  explore(data) {
    return data.kinds.map((kind) => {
      const list = element('ul', null, 'mn-groups');
      for (const row of kind.groups) {
        const li = element('li');
        const a = link(null, exploreURL(row.kind, row.group));
        a.append(faces(row.people), element('b', row.label), element('span', num(row.count) + '명', 'num'));
        li.append(a, element('p', row.people.map((p) => p.name).join(' · ')));
        list.append(li);
      }
      const more = link('모두 보기', 'explore.html?' + new URLSearchParams({ k: 'type', g: kind.kind }), 'hs-more');
      return part(kind.title, '', list, more);
    });
  }
};

export async function paintLead(root, key) {
  const data = (await getJSON('data/menus.json'))[key];
  root.replaceChildren(...LEAD[key](data));
  root.dataset.state = 'ready';
}

const root = document.getElementById('lead');
if (root?.dataset.lead) paintLead(root, root.dataset.lead).catch(() => root.remove());
