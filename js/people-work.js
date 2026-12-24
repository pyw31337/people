/* 작품 페이지. 내용은 data/works/<id>.json(scripts/work_details.py)과 컬처플로우 작품 기록에서만 온다. 있는 것만 보여 주고 빈 칸은 만들지 않는다. */
import { filmRecord, sameFilm } from './people-film.js';
import { bindPullDoc, element, getJSON, ldsDate, link, profileURL, skel, sourceLink, workURL } from './people-common.js';
import { group, person } from './people-stories.js';

const main = document.getElementById('main');
const id = document.body.dataset.workId || new URLSearchParams(location.search).get('id');

const el = element;
const HANGUL = /[가-힣]/;
const roleText = (role) => [...new Set(String(role || '').split('·').map((part) => part.replace('시나리오(각본)', '각본').trim()).filter(Boolean))].join(' · ');
const listed = (values) => (values || []).filter(Boolean).join(' · ');

function area(title, className) {
  const box = el('section', null, 'wv-sec ' + (className || ''));
  if (title) box.append(el('h2', title));
  return box;
}

function image(src, className, alt = '') {
  const img = new Image();
  if (className) img.className = className;
  img.alt = alt; img.loading = 'lazy'; img.decoding = 'async'; img.referrerPolicy = 'no-referrer';
  img.src = src;
  return img;
}

function outside(text, url, className) {
  const a = sourceLink(text, url, className);
  if (a) { a.target = '_blank'; a.rel = 'noopener'; }
  return a;
}

/** 이름 묶음: 프로필이 있는 사람만 잇는다 */
function names(rows) {
  const box = el('span');
  rows.forEach((row, index) => {
    if (index) box.append(' · ');
    box.append(row.id ? link(row.name, profileURL(row.id)) : row.name);
  });
  return box;
}

/* ── 참여 크레딧 역할 묶음 ─────────────────────────────
   KOBIS 직책 문자열을 6개 묶음으로 나눈다. 앞에서부터 첫 일치를 쓰고, 어디에도 맞지 않으면 기타 스태프. */
const CREDIT_GROUPS = [
  { key: 'writing', label: '감독 · 각본', match: /(감독|각본|시나리오|스토리|각색|연출|극본)/ },
  { key: 'cast', label: '출연진', match: /^(배우|출연|카메오|조연|주연|성우)/ },
  { key: 'making', label: '제작 · 투자', match: /(제작|투자|기획|프로듀서|배급|제공|판권)/ },
  { key: 'design', label: '촬영 · 조명 · 미술 · 의상 · 분장', match: /(촬영|조명|미술|프로덕션|세트|소품|의상|분장|헤어|스타일)/ },
  { key: 'post', label: '편집 · 음악 · 사운드', match: /(편집|음악|사운드|음향|녹음|믹싱)/ },
  { key: 'crew', label: '기타 스태프', match: /.*/ }
];

/* 같은 이름이 여러 직책으로 적힌 줄은 한 카드로 합치고, 배우는 배역/번호만 보조 텍스트로 남긴다. */
function creditGroups(names) {
  const people = new Map();
  for (const row of names || []) {
    const name = String(row?.name || '').trim();
    const role = String(row?.role || '').trim();
    if (!name) continue;
    if (!people.has(name)) people.set(name, { name, roles: [] });
    const entry = people.get(name);
    if (role && !entry.roles.some((item) => item.text === role)) {
      entry.roles.push({ text: role, parts: role.split('·').map((part) => part.trim()).filter(Boolean) });
    }
  }
  const buckets = new Map(CREDIT_GROUPS.map((group) => [group.key, { ...group, people: [] }]));
  for (const person of people.values()) {
    const joined = person.roles.map((role) => role.text).join(' · ');
    const group = CREDIT_GROUPS.find((item) => item.match.test(joined));
    const detail = group.key === 'cast'
      ? [...new Set(person.roles.flatMap((role) => role.parts.slice(1)))].join(' · ')
      : [...new Set(person.roles.flatMap((role) => role.parts))].join(' · ');
    buckets.get(group.key).people.push({ name: person.name, detail });
  }
  return [...buckets.values()].filter((group) => group.people.length);
}

function sectionHead(title, count) {
  const head = element('div', null, 'wk-sec-head');
  head.append(element('h2', title));
  if (count) head.append(element('span', count, 'wk-count num'));
  return head;
}

/* 큰 작품(기생충 697명처럼 참여 기록이 수백 명)은 묶음마다 처음 24명만 펼치고 나머지는 더 보기 버튼으로 연다. */
const GROUP_PREVIEW = 24;

function creditsSection(names) {
  const groups = creditGroups(names);
  if (!groups.length) return null;
  const total = groups.reduce((sum, group) => sum + group.people.length, 0);
  const area = element('section', null, 'wv-sec wk-credits');
  area.append(sectionHead('참여 크레딧', total + '명'));
  const wrap = element('div', null, 'wk-groups');
  for (const group of groups) {
    const block = element('section', null, 'wk-group');
    block.dataset.group = group.key;
    const head = element('h3', null, 'wk-group-head');
    head.append(document.createTextNode(group.label), element('span', group.people.length + '명', 'quiet num'));
    const grid = element('ul', null, 'wk-cards');
    const draw = (people) => {
      grid.replaceChildren(...people.map((person) => {
        const item = element('li', null, 'wk-credit-card');
        item.append(element('b', person.name));
        if (person.detail) item.append(element('small', person.detail, 'quiet'));
        return item;
      }));
    };
    draw(group.people.slice(0, GROUP_PREVIEW));
    block.append(head, grid);
    if (group.people.length > GROUP_PREVIEW) {
      const more = element('button', `나머지 ${(group.people.length - GROUP_PREVIEW).toLocaleString('ko-KR')}명 더 보기`, 'text-button wk-group-more');
      more.type = 'button';
      more.addEventListener('click', () => { draw(group.people); more.remove(); }, { once: true });
      block.append(more);
    }
    wrap.append(block);
  }
  area.append(wrap);
  return area;
}

function card(credit, character) {
  // '기택 역 · 배우' 처럼 섞여 적힌 배역은 역할과 나눠 보여 준다
  const parts = roleText(credit.role).split(' · ');
  const played = parts.filter((part) => / 역$/.test(part));
  const jobs = parts.filter((part) => !played.includes(part));
  const url = credit.photo ? String(credit.photo).replace(/\?width=\d+$/, '') : '';
  return { id: credit.id, name: credit.name, photo: url, role: jobs.join(' · ') || '배우',
    note: character && HANGUL.test(character) ? character + ' 역' : played.length ? played.join(' · ') : credit.born ? credit.born + '년생' : '' };
}

function head(work, film, people) {
  const box = el('header', null, 'wv-head');
  const text = el('div', null, 'wv-tx');
  text.append(link('작품', 'work.html', 'wv-up'), el('h1', work.title));
  const other = work.title_en || (film && film.original_title !== work.title ? film.original_title : '');
  if (other && other !== work.title) text.append(el('p', other, 'wv-en'));
  const runtime = work.runtime || film?.runtime;
  const genres = work.genres?.length ? work.genres : film?.genres;
  const meta = [work.year && work.year + '년', listed(genres), listed(work.countries), runtime && Number(runtime) ? runtime + '분' : '',
    work.production_status && work.production_status !== '개봉' ? work.production_status : ''].filter(Boolean);
  if (meta.length) text.append(el('p', meta.join('  /  '), 'wv-meta num'));
  const plot = film?.overview;
  if (film?.tagline) text.append(el('p', film.tagline, 'wv-tag'));
  if (plot) text.append(el('p', plot, 'wv-plot'));
  if (work.intro && (!plot || !work.intro.text.startsWith(plot.slice(0, 20)))) text.append(el('p', work.intro.text, plot ? 'wv-intro' : 'wv-plot'));
  const art = el('div', null, 'wv-art');
  if (film?.poster) {
    const a = el('a', null, 'wv-poster');
    a.href = film.poster_large || film.poster; a.target = '_blank'; a.rel = 'noopener';
    const img = image(film.poster, '', work.title + ' 포스터');
    img.loading = 'eager';
    a.append(img);
    art.append(a);
  } else {
    // 포스터가 없으면 이 작품의 사람이 얼굴이 된다
    // 네 명이면 둘씩 나눠, 한 명만 아래에 홀로 남지 않게 한다
    const faces = people.filter((row) => row.photo).slice(0, people.length === 4 ? 2 : 3);
    if (!faces.length) { box.classList.add('bare'); box.append(text); return box; }
    const lead = faces.find((row) => row.role.includes('배우')) || faces[0];
    const rest = faces.filter((row) => row !== lead);
    art.classList.add('faces');
    box.shown = faces;
    art.append(person(lead, rest.length ? 'z2' : 'z1', true));
    if (rest.length) art.append(group('hs-col', ...rest.map((row) => person(row, 'z4', true))));
  }
  box.append(art, text);
  return box;
}

function matrix(work) {
  const data = work.together;
  const box = area(`이 사람들이 함께한 다른 작품 ${data.total}편`, 'wv-tg');
  const table = el('table', null, 'hs-mx');
  const top = el('tr'); const corner = el('th');
  corner.append(el('span', '작품', 'sr-only'));
  top.append(corner, ...data.people.map((row) => el('th', row.name)));
  const thead = el('thead'); thead.append(top);
  const body = el('tbody');
  for (const row of data.rows) {
    const tr = el('tr', null, data.people.length > 2 && row.with.every(Boolean) ? 'all' : '');
    const name = el('td');
    name.append(link(row.title, workURL(row.id)));
    if (row.year) name.append(el('span', row.year, 'num'));
    tr.append(name, ...row.with.map((on, i) => {
      const cell = el('td');
      if (on) cell.append(el('i'), el('span', data.people[i].name + ' 참여', 'sr-only'));
      return cell;
    }));
    body.append(tr);
  }
  table.append(thead, body);
  box.append(table);
  return box;
}

function trailers(film) {
  const box = area('예고편');
  const row = el('div', null, 'wk-trailers');
  for (const tr of film.trailers) {
    const button = el('button', null, 'wk-trailer');
    button.type = 'button';
    button.setAttribute('aria-label', tr.name + ' 재생');
    button.append(image(`https://i.ytimg.com/vi/${encodeURIComponent(tr.key)}/hqdefault.jpg`));
    const cell = group('wv-tr', button, el('p', tr.name));
    button.addEventListener('click', () => {
      const frame = document.createElement('iframe');
      frame.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(tr.key)}?autoplay=1&rel=0`;
      frame.allow = 'autoplay; encrypted-media; picture-in-picture'; frame.allowFullscreen = true; frame.title = tr.name;
      frame.className = 'wk-frame';
      button.replaceWith(frame);
    }, { once: true });
    row.append(cell);
  }
  box.append(row);
  return box;
}

function rows(list) {
  const ul = el('ul', null, 'hs-ls');
  for (const [left, right] of list) {
    const li = el('li');
    li.append(left);
    if (right) li.append(typeof right === 'string' ? el('span', right, 'num') : right);
    ul.append(li);
  }
  return ul;
}

async function showWork(id) {
  if (!/^[a-z0-9][a-z0-9-]{0,79}$/.test(id)) throw new Error('Invalid work ID');
  const [work, record] = await Promise.all([getJSON('data/works/' + encodeURIComponent(id) + '.json'), filmRecord(id).catch(() => null)]);
  if (work.id !== id) throw new Error('Work ID mismatch');
  const film = sameFilm(work, record) ? record : null;
  document.title = work.title + ' · 렛츠피플';
  const parts = new Map((film?.cast || []).filter((c) => c.character).map((c) => [c.name, c.character]));
  const people = work.credits.map((credit) => card(credit, parts.get(credit.name)));
  main.classList.add('wv');
  const top = head(work, film, people);
  main.replaceChildren(top);

  // 머리에 이미 크게 나온 사람은 되풀이하지 않는다
  const shown = top.shown || [];
  const cast = people.filter((row) => !shown.includes(row));
  if (cast.length) {
    const box = area(shown.length ? '함께한 사람' : people.length > 1 ? '만든 사람, 나온 사람' : '이 작품의 인물');
    const list = el('div', null, 'wv-people');
    cast.slice(0, 12).forEach((row, index) => list.append(person(row, index < 2 && !shown.length ? 'z3' : 'z4')));
    box.append(list);
    if (cast.length > 12) box.append(group('wv-names', ...cast.slice(12).map((row) => link(row.name, profileURL(row.id)))));
    main.append(box);
  }
  if (work.together?.rows?.length) main.append(matrix(work));
  if (work.honours?.length) {
    const box = area('수상과 후보');
    box.append(rows(work.honours.map((row) => {
      const left = el('b', row.award);
      const right = el('span', null, 'num');
      if (row.who.length) right.append(names(row.who), ' · ');
      right.append(el('em', row.won ? '수상' : '후보', row.won ? 'won' : ''), row.year ? ' ' + row.year : '');
      return [left, right];
    })));
    main.append(box);
  }
  if (work.news?.length) {
    const box = area('이 작품을 다룬 보도');
    box.append(rows(work.news.map((row) => [outside(row.title, row.url), listed([row.press, row.date && ldsDate(row.date, { dateOnly: true })])])
      .filter(([a]) => a)));
    main.append(box);
  }
  if (film?.trailers?.length) main.append(trailers(film));
  if (film?.stills?.length) {
    const box = area('스틸컷');
    box.append(group('wk-stills', ...film.stills.map((src) => image(src))));
    main.append(box);
  }

  const facts = [
    [work.release_label || '국내 개봉일', work.release_date && ldsDate(work.release_date, { dateOnly: true })],
    ...(work.crew || []).map((row) => [row.label, names(row.people)]),
    ...(work.crew ? [] : [['각본', listed(film?.writers)]]),
    ...(work.about || []).map((row) => [row.label, listed(row.values)])
  ].filter(([, value]) => value);
  const known = new Set(work.credits.map((row) => row.name));
  const extra = [...work.credited_names || [], ...(film?.cast || []).map((c) => ({ name: c.name, role: '배우' }))]
    .filter((row) => !known.has(row.name) && known.add(row.name));
  const credits = creditsSection(extra);
  if (facts.length) {
    const box = area('작품 정보');
    const dl = el('dl', null, 'wv-facts');
    for (const [label, value] of facts) {
      const dd = el('dd'); dd.append(value);
      dl.append(el('dt', label), dd);
    }
    box.append(dl);
    main.append(box);
  }
  if (credits) main.append(credits);
  if (work.others?.length) {
    const box = area('이어서 볼 작품');
    const grid = el('div', null, 'wv-others');
    for (const row of work.others) {
      const cell = el('div');
      const title = el('h3');
      title.append(link(row.name, profileURL(row.id)), el('span', `다른 작품 ${row.total}편`, 'num'));
      cell.append(title, rows(row.works.map((item) => [link(item.title, workURL(item.id)), listed([item.role, item.year])])));
      grid.append(cell);
    }
    box.append(grid);
    main.append(box);
  }
  const src = el('p', null, 'hs-src');
  src.append('ⓘ ');
  const refs = [{ title: work.source, url: work.source_url }, ...(work.intro ? [{ title: '한국어 위키백과(CC BY-SA)', url: work.intro.url }] : []), ...(work.references || [])];
  refs.map((row) => outside(row.title, row.url)).filter(Boolean).forEach((a, index) => src.append(index ? ' · ' : '', a));
  if (film) src.append(' · 포스터·줄거리·예고편은 컬처플로우가 TMDB에서 모은 자료입니다. 이 서비스는 TMDB API를 사용하지만 TMDB의 보증을 받지 않습니다.');
  main.append(src);
}

async function showCatalog() {
  const works = await getJSON('data/works/catalog.json');
  const search = element('input');
  search.type = 'search';
  search.placeholder = '한글명·영문명';
  search.id = 'work-search';
  const label = element('label', '작품 검색');
  label.htmlFor = search.id;
  const status = element('p', '', 'quiet');
  status.setAttribute('role', 'status');
  const list = element('ul', null, 'wk-list');
  const more = element('button', '작품 더 보기', 'text-button');
  more.type = 'button';
  let limit = 40;
  function render() {
    const query = search.value.trim().normalize('NFKC').toLowerCase();
    const matches = works.filter(row => !query || [row.title, row.title_en].some(value =>
      value?.normalize('NFKC').toLowerCase().includes(query)));
    list.replaceChildren();
    for (const row of matches.slice(0, limit)) {
      const item = element('li');
      const a = link(null, workURL(row.id));
      a.append(element('span', row.year || '', 'num'), element('b', row.title), element('span', row.credits_count ? '인물 ' + row.credits_count + '명' : row.type || '', 'num'));
      item.append(a);
      list.append(item);
    }
    status.textContent = query ? matches.length.toLocaleString('ko-KR') + '편' : '';
    more.hidden = matches.length <= limit;
  }
  search.addEventListener('input', () => { limit = 40; render(); });
  more.addEventListener('click', () => { limit += 40; render(); });
  const head = element('section', null, 'band hero-band');
  head.append(element('h1', '작품에서 만난 사람들', 'hero-title'));
  const lead = element('div', null, 'mn');
  lead.id = 'lead';
  const find = element('section', null, 'mn-part mn');
  find.id = 'find';
  find.append(element('h2', works.length.toLocaleString('ko-KR') + '편 가운데 찾기'), label, search, status, list, more);
  label.className = 'sr-only';
  search.className = 'wk-search';
  main.classList.remove('work-page');
  main.replaceChildren(head, lead, find);
  document.title = '작품 · 렛츠피플';
  render();
  import('./people-lead.js').then((m) => m.paintLead(lead, 'works')).catch(() => lead.remove());
}

/* §32-6 뼈대 먼저 보이기 · §32-7 당기면 늘어나기 */
if (main) main.innerHTML = skel(4);
bindPullDoc(() => location.reload());
(id ? showWork(id) : showCatalog()).catch(() => {
  main.replaceChildren(element('h1', '작품 정보를 불러오지 못했습니다'), link('작품 목록', 'work.html'));
});
