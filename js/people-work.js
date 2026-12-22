import { filmRecord } from './people-film.js';
import { bindPullDoc, element, getJSON, link, profileURL, rollTo, skel, sourceLink, workURL } from './people-common.js';

const main = document.getElementById('main');
const id = document.body.dataset.workId || new URLSearchParams(location.search).get('id');

function listSection(title, rows, build) {
  if (!rows.length) return;
  const area = element('section', null, 'profile-section');
  const list = element('ul', null, 'line-list');
  for (const row of rows) {
    const item = element('li');
    item.append(...build(row));
    list.append(item);
  }
  area.append(element('h2', title), list);
  main.append(area);
}

async function showWork(id) {
  if (!/^[a-z0-9][a-z0-9-]{0,79}$/.test(id)) throw new Error('Invalid work ID');
  const work = await getJSON('data/works/' + encodeURIComponent(id) + '.json');
  if (work.id !== id) throw new Error('Work ID mismatch');
  document.title = work.title + ' · 렛츠피플';
  const film = await filmRecord(id).catch(() => null);
  main.replaceChildren(link('작품 목록', 'work.html', 'inline-link'));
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
  }
  const titles = element('div', null, 'wk-titles');
  titles.append(element('h1', work.title));
  if (work.title_en && work.title_en !== work.title) titles.append(element('p', work.title_en, 'quiet'));
  if (film?.tagline) titles.append(element('p', '“' + film.tagline + '”', 'wk-tagline'));
  if (film?.overview) titles.append(element('p', film.overview, 'wk-overview'));
  head.append(titles);
  main.append(head);
  const facts = [
    ['유형', work.type], ['제작연도', work.year], ['국내 개봉일', work.release_date],
    ['장르', work.genres?.join(' · ')], ['제작국가', work.countries?.join(' · ')],
    ['상영시간', (work.runtime || film?.runtime) && (work.runtime || film.runtime) + '분'],
    ['감독', film?.directors?.join(' · ')], ['각본', film?.writers?.join(' · ')], ['제작상태', work.production_status]
  ];
  const details = element('dl', null, 'detail-list');
  for (const [label, value] of facts) {
    if (value) details.append(element('dt', label), element('dd', String(value)));
  }
  if (details.children.length) main.append(details);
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
      if (c.photo) { const im = new Image(); im.alt = ''; im.loading = 'lazy'; im.referrerPolicy = 'no-referrer'; im.src = c.photo; face.append(im); }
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
  listSection('렛츠피플 인물', work.credits, row => {
    const credit = [link(row.name, profileURL(row.id), 'inline-link'), element('span', ' · ' + row.role, 'quiet')];
    if (row.confirmed_source) {
      const proof = sourceLink(row.confirmed_source.title, row.confirmed_source.url);
      if (proof) credit.push(' · ', proof);
    }
    return credit;
  });
  listSection('참여 크레딧', work.credited_names || [], row => [
    element('span', row.name), element('span', ' · ' + row.role, 'quiet')
  ]);
  const refs = [{ title: work.source + ' 작품 원문', url: work.source_url }, ...(work.references || [])]
    .map(row => sourceLink(row.title, row.url)).filter(Boolean);
  listSection('원문', refs, ref => [ref]);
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
