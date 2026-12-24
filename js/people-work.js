import { filmRecord } from './people-film.js';
import { avatar, bindPullDoc, element, getJSON, hydrateAvatars, icon, link, monogram, profileURL, skel, sourceLink, workURL } from './people-common.js';

const main = document.getElementById('main');
const id = document.body.dataset.workId || new URLSearchParams(location.search).get('id');

const hostOf = (url) => {
  try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return ''; }
};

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

function metaBadges(work, film) {
  const release = work.release_date || (/^\d{4}-\d{2}-\d{2}$/.test(film?.release_date || '') ? film.release_date : '');
  const runtime = work.runtime || film?.runtime;
  const genres = (work.genres?.length ? work.genres : film?.genres) || [];
  const rows = [
    ['유형', work.type],
    ['제작연도', work.year],
    ['장르', genres.join(' · ')],
    ['상영시간', runtime ? runtime + '분' : ''],
    ['제작국가', (work.countries || []).join(' · ')],
    ['제작상태', work.production_status],
    ['국내 개봉일', release ? String(release).replace(/-/g, '.') : ''],
    ['감독', film?.directors?.join(' · ')],
    ['각본', film?.writers?.join(' · ')]
  ].filter(([, value]) => value);
  const list = element('ul', null, 'wk-facts');
  for (const [label, value] of rows) {
    const item = element('li', null, 'wk-fact');
    item.append(element('small', label), element('b', String(value)));
    list.append(item);
  }
  return list;
}

/* 포스터가 없을 때: 빈 상자 대신 제목과 유형을 얹은 필름 플레이스홀더 카드. */
function placeholderPoster(work) {
  const card = element('div', null, 'wk-ph-card');
  card.setAttribute('role', 'img');
  card.setAttribute('aria-label', work.title + ' 포스터 준비 중');
  const top = element('span', null, 'wk-ph-top');
  top.append(icon('film', 16), document.createTextNode([work.type, work.year].filter(Boolean).join(' · ') || '작품'));
  const art = element('div', null, 'wk-ph-art');
  art.append(element('b', work.title, 'wk-ph-title'));
  if (work.title_en && work.title_en !== work.title) art.append(element('span', work.title_en, 'wk-ph-en'));
  card.append(top, art, element('span', '포스터 준비 중', 'wk-ph-foot'));
  return card;
}

function peopleSection(credits) {
  const area = element('section', null, 'profile-section wk-people');
  area.append(sectionHead('렛츠피플 인물', credits.length + '명'));
  const grid = element('ul', null, 'wk-people-list');
  for (const row of credits) {
    const item = element('li', null, 'wk-person');
    const anchor = link(null, profileURL(row.id), 'wk-person-link');
    const copy = element('span', null, 'wk-person-copy');
    copy.append(element('b', row.name), element('small', row.role || '작품 참여', 'quiet'));
    anchor.append(avatar(row.name, row.photo, 'avatar wk-person-av', row.id), copy);
    item.append(anchor);
    if (row.confirmed_source) {
      const proof = sourceLink('출처', row.confirmed_source.url, 'wk-proof');
      if (proof) { proof.title = row.confirmed_source.title || '확인 출처'; item.append(proof); }
    }
    grid.append(item);
  }
  area.append(grid);
  hydrateAvatars(grid);
  return area;
}

/* 큰 작품(기생충 697명처럼 참여 기록이 수백 명)은 묶음마다 처음 24명만 펼치고 나머지는 더 보기 버튼으로 연다. */
const GROUP_PREVIEW = 24;

function creditsSection(names) {
  const groups = creditGroups(names);
  if (!groups.length) return null;
  const total = groups.reduce((sum, group) => sum + group.people.length, 0);
  const area = element('section', null, 'profile-section wk-credits');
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

function sourceSection(work) {
  const rows = [{ title: work.source + ' 작품 원문', url: work.source_url }, ...(work.references || [])];
  const seen = new Set();
  const area = element('section', null, 'profile-section wk-refs');
  const grid = element('div', null, 'wk-ref-grid');
  for (const row of rows) {
    if (!row?.url || seen.has(row.url)) continue;
    let parsed;
    try { parsed = new URL(row.url); } catch { continue; }
    if (parsed.protocol !== 'https:') continue;
    seen.add(row.url);
    const anchor = element('a', null, 'wk-ref');
    anchor.href = parsed.href;
    anchor.target = '_blank';
    anchor.rel = 'noopener';
    const copy = element('span', null, 'wk-ref-t');
    copy.append(element('b', row.title || row.url), element('small', hostOf(row.url), 'quiet'));
    anchor.append(copy, icon('external', 14));
    grid.append(anchor);
  }
  if (!seen.size) return null;
  area.append(element('h2', '원문'), grid);
  return area;
}

async function showWork(id) {
  if (!/^[a-z0-9][a-z0-9-]{0,79}$/.test(id)) throw new Error('Invalid work ID');
  const work = await getJSON('data/works/' + encodeURIComponent(id) + '.json');
  if (work.id !== id) throw new Error('Work ID mismatch');
  document.title = work.title + ' · 렛츠피플';
  const film = await filmRecord(id).catch(() => null);
  main.replaceChildren(link('작품 목록', 'work.html', 'inline-link wk-back'));

  /* ── 히어로: 포스터(또는 플레이스홀더) + 제목·태그라인·시놉시스·메타 배지 ── */
  const head = element('div', null, 'wk-head');
  if (film?.poster) {
    const poster = new Image();
    poster.className = 'wk-poster';
    poster.alt = work.title + ' 포스터';
    poster.decoding = 'async';
    poster.referrerPolicy = 'no-referrer';
    poster.src = film.poster;
    const a = element('a', null, 'wk-poster-link');
    a.href = film.poster_large || film.poster; a.target = '_blank'; a.rel = 'noopener';
    a.append(poster);
    head.append(a);
  } else {
    head.append(placeholderPoster(work));
  }
  const titles = element('div', null, 'wk-titles');
  titles.append(element('h1', work.title));
  if (work.title_en && work.title_en !== work.title) titles.append(element('p', work.title_en, 'wk-en quiet'));
  if (film?.tagline) titles.append(element('p', '“' + film.tagline + '”', 'wk-tagline'));
  if (film?.overview) titles.append(element('p', film.overview, 'wk-overview'));
  titles.append(metaBadges(work, film));
  head.append(titles);
  main.append(head);

  if (film?.trailers?.length) {
    const area = element('section', null, 'profile-section');
    area.append(element('h2', '예고편'));
    const row = element('div', null, 'wk-trailers');
    for (const tr of film.trailers) {
      const box = element('button', null, 'wk-trailer');
      box.type = 'button';
      box.setAttribute('aria-label', tr.name + ' 재생');
      const thumb = new Image();
      thumb.alt = ''; thumb.loading = 'lazy'; thumb.referrerPolicy = 'no-referrer';
      thumb.src = `https://i.ytimg.com/vi/${encodeURIComponent(tr.key)}/hqdefault.jpg`;
      box.append(thumb, element('span', '▶ ' + tr.name));
      box.addEventListener('click', () => {
        const frame = document.createElement('iframe');
        frame.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(tr.key)}?autoplay=1&rel=0`;
        frame.allow = 'autoplay; encrypted-media; picture-in-picture'; frame.allowFullscreen = true; frame.title = tr.name;
        frame.className = 'wk-frame';
        box.replaceWith(frame);
      }, { once: true });
      row.append(box);
    }
    area.append(row);
    main.append(area);
  }

  if (film?.cast?.length) {
    const area = element('section', null, 'profile-section');
    area.append(element('h2', '출연진'));
    const row = element('ul', null, 'wk-cast');
    const known = new Map((work.credits || []).map((c) => [c.name, c]));
    for (const c of film.cast) {
      const li = element('li');
      const face = element('span', null, 'wk-face');
      if (c.photo) {
        const im = new Image(); im.alt = ''; im.loading = 'lazy'; im.referrerPolicy = 'no-referrer'; im.src = c.photo; face.append(im);
      } else {
        face.append(element('span', monogram(c.name), 'wk-face-ini'));
      }
      const own = known.get(c.name);
      li.append(face, own ? link(c.name, profileURL(own.id), 'inline-link') : element('b', c.name), element('span', c.character, 'quiet'));
      row.append(li);
    }
    area.append(row);
    main.append(area);
  }

  if (film?.stills?.length) {
    const area = element('section', null, 'profile-section');
    area.append(element('h2', '스틸컷'));
    const row = element('div', null, 'wk-stills');
    for (const s of film.stills) { const im = new Image(); im.alt = ''; im.loading = 'lazy'; im.referrerPolicy = 'no-referrer'; im.src = s; row.append(im); }
    area.append(row);
    main.append(area);
  }

  if (work.credits?.length) main.append(peopleSection(work.credits));
  const credits = creditsSection(work.credited_names);
  if (credits) main.append(credits);
  const sources = sourceSection(work);
  if (sources) main.append(sources);

  if (film) main.append(element('p', '줄거리·예고편·출연진·이미지는 컬처플로우가 TMDB에서 모은 자료입니다. 이 서비스는 TMDB API를 사용하지만 TMDB의 보증을 받지 않습니다.', 'quiet wk-src'));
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
  const list = element('ul', null, 'line-list');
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
      item.append(link(row.title, workURL(row.id), 'inline-link'),
        element('span', [row.year, row.type].filter(Boolean).map(value => ' · ' + value).join(''), 'quiet'));
      list.append(item);
    }
    status.textContent = matches.length.toLocaleString('ko-KR') + '편';
    more.hidden = matches.length <= limit;
  }
  search.addEventListener('input', () => { limit = 40; render(); });
  more.addEventListener('click', () => { limit += 40; render(); });
  main.replaceChildren(element('h1', '작품 찾기'), label, search, status, list, more);
  render();
}

/* §32-6 뼈대 먼저 보이기 · §32-7 당기면 늘어나기 */
if (main) main.innerHTML = skel(4);
bindPullDoc(() => location.reload());
(id ? showWork(id) : showCatalog()).catch(() => {
  main.replaceChildren(element('h1', '작품 정보를 불러오지 못했습니다'), link('작품 목록', 'work.html'));
});
