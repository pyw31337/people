/* Why-now news layer: reads the person's article bundle published by NewsBoard
   (data/p/x/NNN.json, 256 shards by SHA-1 of "wd:Q…") straight from the browser. */
import { element, infoTip, link } from './people-common.js';

const NEWS_ROOT = 'https://pyw31337.github.io/news/';
const num = (value) => Number(value || 0).toLocaleString('ko-KR');

async function shardOf(key, size = 256) {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(key)));
  return parseInt([...bytes.slice(0, 3)].map((x) => x.toString(16).padStart(2, '0')).join(''), 16) % size;
}

const cache = new Map();
export async function loadNewsBundle(personId) {
  if (!/^wd-Q\d+$/.test(personId || '')) return null;
  const key = 'wd:' + personId.slice(3);
  const slot = String(await shardOf(key)).padStart(3, '0');
  if (!cache.has(slot)) {
    cache.set(slot, fetch(`${NEWS_ROOT}data/p/x/${slot}.json`).then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    }));
  }
  return (await cache.get(slot))[key] || null;
}

const toArticle = (row) => (Array.isArray(row)
  ? { t: row[0] || '', title: row[1], url: row[2], press: row[3], img: row[4] || '' }
  : { t: row.t || '', title: row.title, url: row.url, press: row.press, img: row.img || '', desc: row.desc || '' });

function dedupe(rows) {
  const titles = new Set();
  const urls = new Set();
  return rows.map(toArticle)
    .filter((a) => a.url && a.title)
    .sort((a, b) => String(b.t).localeCompare(String(a.t)))
    .filter((a) => {
      const k = a.title.replace(/\s+/g, '').toLowerCase();
      if (titles.has(k) || urls.has(a.url)) return false;
      titles.add(k);
      urls.add(a.url);
      return true;
    });
}

function safeURL(value) {
  try {
    const url = new URL(value, NEWS_ROOT);
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : '';
  } catch { return ''; }
}

const dayKey = (t) => String(t || '').slice(0, 10);
const dayText = (key) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(key);
  return m ? `${m[1]}.${m[2]}.${m[3]}` : '날짜 미상';
};

function stat(label, value, note) {
  const cell = element('div');
  const name = element('span', label);
  if (note) name.append(' ', infoTip(note, label));
  cell.append(element('b', value, 'num'), name);
  return cell;
}

function card(article) {
  const href = safeURL(article.url);
  const node = element(href ? 'a' : 'div', null, 'news-card');
  if (href) { node.href = href; node.target = '_blank'; node.rel = 'noopener'; }
  const body = element('span', null, 'news-card-body');
  body.append(element('b', article.title, 'news-card-title'));
  if (article.desc) body.append(element('span', article.desc, 'news-card-desc'));
  body.append(element('span', [article.press, article.t && String(article.t).slice(11, 16)].filter(Boolean).join(' · '), 'news-card-meta'));
  node.append(body);
  const img = safeURL(article.img);
  if (img) {
    const thumb = element('img', null, 'news-card-thumb');
    thumb.src = img; thumb.alt = ''; thumb.loading = 'lazy'; thumb.referrerPolicy = 'no-referrer';
    thumb.addEventListener('error', () => thumb.remove());
    node.append(thumb);
  }
  return node;
}

/** Fills `host` with the rich why-now block; resolves false when the person has no bundled news. */
export async function renderNewsBlock(host, person, row) {
  const personURL = NEWS_ROOT + 'person/?' + new URLSearchParams({ id: 'wd:' + person.id.slice(3) });
  let bundle;
  try { bundle = await loadNewsBundle(person.id); } catch { bundle = null; }
  const ar = bundle?.ar;
  const articles = dedupe(ar?.last || []);
  host.replaceChildren();
  if (!articles.length) {
    host.append(element('p', row?.n
      ? `뉴스보드가 수집한 보도 ${num(row.n)}건이 있습니다. 아래 링크에서 전체를 볼 수 있습니다.`
      : '아직 수집된 보도가 없습니다.', 'prose'));
    host.append(link('뉴스보드 인물 페이지', personURL, 'btn'));
    return false;
  }
  const total = Math.max(ar.c || 0, row?.n || 0, articles.length);
  const week = articles.filter((a) => Date.now() - Date.parse(String(a.t).slice(0, 10)) < 7 * 864e5).length;
  const strip = element('div', null, 'news-stats');
  strip.append(
    stat('수집 보도', num(total) + '건'),
    stat('최근 7일', num(week) + '건', '수집된 기사 제목 기준입니다. 같은 제목과 같은 주소는 한 번만 셉니다.'),
    stat('언론사', num(ar.pc || row?.press || 0) + '곳'),
    stat('가장 최근', dayText(dayKey(articles[0].t)))
  );
  host.append(strip);

  const top = (ar.top || []).slice(0, 6);
  if (top.length) {
    const chips = element('p', null, 'news-press');
    for (const [name, count] of top) chips.append(element('span', `${name} ${num(count)}`, 'news-chip'));
    host.append(chips);
  }

  const feed = element('div', null, 'news-feed');
  host.append(feed);
  let shown = 0;
  const STEP = 15;
  const paint = () => {
    const next = articles.slice(shown, shown + STEP);
    const groups = new Map();
    for (const a of next) {
      const k = dayKey(a.t);
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(a);
    }
    for (const [k, list] of groups) {
      let day = feed.querySelector(`[data-day="${k}"]`);
      if (!day) {
        day = element('section', null, 'news-day');
        day.dataset.day = k;
        day.append(element('h3', dayText(k)), element('div', null, 'news-grid'));
        feed.append(day);
      }
      day.querySelector('.news-grid').append(...list.map(card));
    }
    shown += next.length;
    more.hidden = shown >= articles.length;
    more.textContent = `기사 더 보기 (${num(shown)} / ${num(articles.length)})`;
  };
  const more = element('button', '', 'btn news-more');
  more.type = 'button';
  more.addEventListener('click', paint);
  host.append(more);
  paint();
  return true;
}
