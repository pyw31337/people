/* 메인 「접점 이야기」 — 사람을 나열하지 않고 관계마다 다른 모양으로 보여 준다.
   자료는 data/home.json 하나(scripts/home_stories.py가 원장에서 고른 값). 숫자와 문장은 받은 그대로 쓴다.
   인물 사진은 관계의 무게에 따라 크기를 달리하고(z1 > z2 > z3 > z4 > z5), 이름·요약은 늘 보인다. 누르면 상세 페이지로 간다. */
import { element, getJSON, ldsDate, link, monogram, profileURL } from './people-common.js';
import { exploreURL, num } from './people-weave.js';

const byId = (id) => document.getElementById(id);
const SVG = 'http://www.w3.org/2000/svg';
const WIDTH = { z1: 960, z2: 500, z3: 500, z4: 330, z5: 250, z6: 250, face: 120 };

export function photo(person, size, eager) {
  const frame = element('span', null, 'hs-ph');
  frame.append(element('span', monogram(person.name), 'hs-ini'));
  if (person.photo) {
    const img = element('img');
    img.alt = '';
    img.loading = eager ? 'eager' : 'lazy';
    img.decoding = 'async';
    img.referrerPolicy = 'no-referrer';
    img.addEventListener('error', () => img.remove(), { once: true });
    img.src = person.photo + '?width=' + WIDTH[size];
    frame.append(img);
  }
  return frame;
}

/** 인물: 사진 · 이름 · 역할 · 관계나 생년 한 줄 */
export function person(row, size, eager) {
  const a = link(null, profileURL(row.id), 'hs-p ' + size);
  const text = element('span', null, 'hs-tx');
  text.append(element('b', row.name, 'hs-nm'));
  if (row.role) text.append(element('span', row.role, 'hs-rl'));
  const fact = row.note || (row.facts || []).join(' · ');
  if (fact) text.append(element('span', fact, 'hs-fx num'));
  a.append(photo(row, size, eager), text);
  return a;
}

function story(data, className) {
  const box = element('section', null, 'hs-st ' + className);
  const head = element('header', null, 'hs-hd');
  head.append(element('p', data.type, 'hs-ty'));
  const title = element('h2');
  data.title.forEach((line, index) => {
    if (index) title.append(' ');
    title.append(element('span', line));
  });
  head.append(title);
  if (data.quote) {
    const quote = element('p', null, 'hs-q');
    quote.append(data.quote.url ? link(data.quote.text, data.quote.url) : data.quote.text);
    const anchor = quote.querySelector('a');
    if (anchor) { anchor.target = '_blank'; anchor.rel = 'noopener'; }
    head.append(quote);
  }
  if (data.text) head.append(element('p', data.text, 'hs-lede'));
  box.append(head);
  return box;
}

export function group(...nodes) {
  const box = element('div', null, nodes.shift());
  box.append(...nodes);
  return box;
}

const more = (row) => link(row.label, exploreURL(row.kind, row.group), 'hs-more');

const DRAW = {
  film(data) {
    const box = story(data, 'hs-film');
    const lead = data.people.find((p) => p.id === data.lead) || data.people[0];
    const rest = data.people.filter((p) => p !== lead);
    box.prepend(group('hs-fp', person(lead, 'z1', true), group('hs-col', ...rest.map((p) => person(p, 'z3', true)))));
    const table = element('table', null, 'hs-mx');
    const head = element('tr');
    const corner = element('th');
    corner.append(element('span', '작품', 'sr-only'));
    head.append(corner, ...data.people.map((p) => element('th', p.name)));
    const thead = element('thead'); thead.append(head);
    const body = element('tbody');
    for (const row of data.rows) {
      const tr = element('tr', null, row.with.every(Boolean) ? 'all' : '');
      const name = element('td');
      name.append(link(row.title, 'work.html?' + new URLSearchParams({ id: row.id })));
      if (row.year) name.append(element('span', row.year, 'num'));
      tr.append(name, ...row.with.map((on, i) => {
        const cell = element('td');
        if (on) { cell.append(element('i'), element('span', data.people[i].name + ' 참여', 'sr-only')); }
        return cell;
      }));
      body.append(tr);
    }
    table.append(thead, body);
    box.append(table);
    return box;
  },
  news(data) {
    const box = story(data, 'hs-news');
    if (data.people.length === 2) box.append(group('hs-pair', person(data.people[0], 'z2'), person(data.people[1], 'z4')));
    else box.append(group('hs-rows', ...data.people.map((p) => person(p, 'z6'))));
    if (data.link) box.append(more(data.link));
    return box;
  },
  pair(data) {
    const box = story(data, 'hs-kin');
    box.append(group('hs-pair', person(data.people[0], 'z3'), person(data.people[1], 'z4')));
    return box;
  },
  overlap(data) {
    const box = story(data, 'hs-over');
    box.append(group('hs-pair', ...data.people.map((p) => person(p, 'z3'))));
    const list = element('ul', null, 'hs-ls');
    for (const row of data.groups) {
      const li = element('li');
      li.append(link(row.label, exploreURL(row.kind, row.group)), element('span', num(row.count) + '명', 'num'));
      list.append(li);
    }
    box.append(list);
    return box;
  },
  seat(data) {
    const box = story(data, 'hs-seat');
    const row = group('hs-row', ...data.people.map((p) => person(p, 'z4')));
    if (data.more > 0) {
      const rest = link(null, exploreURL(data.link.kind, data.link.group), 'hs-rest');
      rest.append(element('b', num(data.more) + '명', 'num'), element('span', '더 보기'));
      row.append(rest);
    }
    box.append(row);
    return box;
  },
  tree(data) {
    const box = story(data, 'hs-tree');
    box.append(group('hs-fam', group('hs-up', ...data.parents.map((p) => person(p, 'z5'))),
      group('hs-dn', ...data.people.map((p) => person(p, p.id === data.focus ? 'z3' : 'z4')))));
    return box;
  },
  career(data) {
    const box = story(data, 'hs-car');
    const top = Math.max(...data.rows.map((r) => r.count));
    const list = element('div', null, 'hs-mv');
    for (const row of data.rows) {
      const a = link(null, exploreURL('career_path', row.path));
      const faces = element('span', null, 'hs-fs');
      faces.append(...row.people.map((p) => photo(p, 'face')));
      faces.setAttribute('aria-hidden', 'true');
      const bar = element('span', null, 'hs-br');
      const fill = element('i');
      fill.style.width = (row.count / top * 100) + '%';
      bar.append(fill);
      a.append(element('b', row.path.replace('→', ' → ')), faces, bar, element('em', num(row.count) + '명', 'num'));
      list.append(a);
    }
    box.append(list, link('이동 경로가 확인된 ' + num(data.total) + '명 보기', 'relations.html#rel-careers', 'hs-more'));
    return box;
  },
};

/* ── 한 사람에서 이어지는 접점 ── */
function lines(map) {
  const svg = map.querySelector('svg');
  const base = map.getBoundingClientRect();
  const hub = map.querySelector('.hs-hub .hs-ph').getBoundingClientRect();
  svg.setAttribute('viewBox', `0 0 ${base.width} ${base.height}`);
  svg.replaceChildren();
  const blocks = [...map.querySelectorAll('.hs-bk')];
  blocks.forEach((block, index) => {
    const left = index % 2 === 0;
    const box = block.getBoundingClientRect();
    const mark = (block.querySelector('.hs-ph') || block.querySelector('li')).getBoundingClientRect();
    const items = [...block.querySelectorAll('.hs-p')];
    const edge = left ? (items.length ? items.at(-1).getBoundingClientRect().right : box.right) + 12 : box.left - 16;
    const y = mark.top + mark.height / 2 - base.top;
    const x = edge - base.left;
    const hx = (left ? hub.left : hub.right) - base.left;
    const hy = hub.top - base.top + hub.height * (index < 2 ? .3 : .72);
    const mid = (x + hx) / 2;
    const path = document.createElementNS(SVG, 'path');
    path.setAttribute('d', `M${x} ${y}C${mid} ${y} ${mid} ${hy} ${hx} ${hy}`);
    svg.append(path);
  });
}

function web(data) {
  const map = element('div', null, 'hs-map');
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('aria-hidden', 'true');
  const hub = group('hs-hub', person(data.person, 'hub', true));
  map.append(svg, hub);
  data.blocks.forEach((block, index) => {
    const box = element('div', null, 'hs-bk b' + index);
    const title = element('h3');
    title.append(block.link ? link(block.title, exploreURL(block.link.kind, block.link.group)) : block.title);
    box.append(title);
    if (block.people) box.append(group('hs-two', ...block.people.map((p, i) => person(p, i ? 'z5' : 'z4'))));
    if (block.lines) {
      const list = element('ul', null, 'hs-ls');
      for (const row of block.lines) {
        const li = element('li');
        li.append(row.id ? link(row.title, 'work.html?' + new URLSearchParams({ id: row.id })) : element('b', row.title), element('span', row.note, 'num'));
        list.append(li);
      }
      box.append(list);
    }
    map.append(box);
  });
  return map;
}
WIDTH.hub = 960;

function paintWebs(rows) {
  const section = byId('home-web');
  if (!rows?.length) return;
  const tabs = byId('home-web-tabs');
  const stage = byId('home-web-stage');
  const draw = (index) => {
    const map = web(rows[index]);
    stage.replaceChildren(map);
    [...tabs.children].forEach((node, i) => node.setAttribute('aria-pressed', String(i === index)));
    lines(map);
  };
  tabs.replaceChildren(...rows.map((row, index) => {
    const button = element('button', null, 'hs-tab');
    button.type = 'button';
    button.append(photo(row.person, 'face'), element('span', row.person.name));
    button.addEventListener('click', () => draw(index));
    return button;
  }));
  section.hidden = false;
  draw(0);
  new ResizeObserver(() => { const map = stage.querySelector('.hs-map'); if (map) lines(map); }).observe(stage);
}

/* ── 찾기 ── */
function paintFind(data) {
  const block = (title, rows) => {
    const box = element('div');
    box.append(element('h3', title));
    const list = element('ul', null, 'hs-ls');
    for (const [label, href, note] of rows) {
      const li = element('li');
      li.append(link(label, href), element('span', note, 'num'));
      list.append(li);
    }
    box.append(list);
    return box;
  };
  byId('home-find-title').textContent = num(data.total) + '명 가운데 찾기';
  byId('home-find-grid').replaceChildren(
    block('같은 학교', data.schools.map((r) => [r.name, exploreURL('school', r.name), num(r.count) + '명'])),
    block('분야', data.fields.slice(0, 6).map((r) => [r.name, exploreURL('cat', r.name), num(r.count) + '명'])),
    block('기록', data.records.map((r) => [r.label, r.href, r.note])));
  byId('home-find').hidden = false;
}

/* ── 내 인물: 이 기기와 계정에 하트로 담은 사람 ── */
function paintMine() {
  let rows = [];
  try { rows = JSON.parse(localStorage.getItem('lets-people.watch.v1') || '[]').filter((r) => r && r.id && r.name); } catch { rows = []; }
  const auth = window.LetsAuth;
  for (const [key, meta] of Object.entries(auth?.likes || {})) {
    const id = key.startsWith('people:p:') ? key.slice(9) : '';
    if (id && meta && !rows.some((r) => r.id === id)) rows.unshift({ id, name: meta.title || id, note: meta.subtitle || '', photo: meta.image_url || '' });
  }
  const list = byId('home-mine-list');
  list.replaceChildren(...rows.slice(0, 6).map((r) => {
    const a = link(null, profileURL(r.id), 'hs-p z6');
    const text = element('span', null, 'hs-tx');
    text.append(element('b', r.name, 'hs-nm'));
    if (r.note) text.append(element('span', r.note, 'hs-fx'));
    const url = String(r.photo || '');
    a.append(photo({ name: r.name, photo: url.startsWith('https://commons.wikimedia.org/wiki/Special:FilePath/') ? url.replace(/\?width=\d+$/, '') : '' }, 'z6'), text);
    return a;
  }));
  list.hidden = !rows.length;
  byId('home-mine-text').textContent = rows.length ? '하트로 담은 인물입니다.' : '인물 페이지에서 하트를 누르면 여기에 모입니다. 로그인하면 다른 기기에서도 이어집니다.';
  byId('home-mine-go').textContent = auth?.user ? '마이페이지' : '로그인';
}

export async function paintStories() {
  const data = await getJSON('data/home.json');
  const has = (kind) => data.stories.filter((s) => s.kind === kind);
  const [film] = has('film'), [seat] = has('seat'), [career] = has('career');
  const news = has('news'), linked = news.filter((s) => s.link), loose = news.filter((s) => !s.link);
  const row = (className, items) => {
    const nodes = items.filter(Boolean).map((s) => DRAW[s.kind](s));
    return nodes.length ? group('hs-g ' + className + (nodes.length === 1 ? ' one' : ''), ...nodes) : null;
  };
  const band = seat ? group('hs-band', DRAW.seat(seat)) : null;
  byId('stories').replaceChildren(...[
    film && DRAW.film(film), row('r2', [linked[0], career]), band,
    row('r3', [has('tree')[0], has('overlap')[0]]), row('r3', [has('pair')[0], loose[0], linked[1]].slice(0, 3)),
  ].filter(Boolean));
  const LABEL = { school: '학교', career: '경력', family: '가족', assembly: '국회', work: '작품', team: '팀' };
  byId('home-kinds').append(...Object.entries(data.kinds).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]).map(([kind, n]) => {
    const a = link(LABEL[kind], exploreURL('type', kind));
    a.append(element('span', num(n), 'num'));
    return a;
  }));
  paintWebs(data.webs);
  paintFind(data.find);
  if (data.window_end) byId('home-note').textContent = `ⓘ ${data.source} · ${ldsDate(data.window_end, { dateOnly: true })}까지 28일 보도에 오른 인물의 접점을 원장에서 골랐습니다.`;
  paintMine();
  byId('home-mine').hidden = false;
  document.addEventListener('lets:likes', paintMine);
  const hook = () => window.LetsAuth?.on?.('auth', paintMine);
  if (window.LetsAuth) hook(); else window.addEventListener('load', hook, { once: true });
  return data;
}
