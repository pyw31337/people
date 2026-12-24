/* 작품 상세는 컬처플로우(작품·포스터의 수직 소유자)가 모으고 렛츠피플은 읽어서 보여준다.
   - 포스터 색인: https://pyw31337.github.io/culture/data/film-archive/posters.json  { base, sizes, p: { <작품 id>: "/경로.jpg" } }
   - 상세 샤드:   https://pyw31337.github.io/culture/data/film-archive/NN.json       { <작품 id>: 기록 }   NN = sha1(id) 앞 8자리 16진수 % 64
   기록에는 줄거리·예고편·출연진·스틸이 있고 평점·순위는 없다. 이미지는 TMDB 이미지 CDN 주소다(자체 WebP 보관은 컬처플로우 docs/FILM_ARCHIVE.md 2단계). */
const BASE = 'https://pyw31337.github.io/culture/data/film-archive/';
let posterIndex = null;
const shards = new Map();

async function getJson(url) {
  const response = await fetch(url, { credentials: 'omit' });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

export function posterMap() {
  posterIndex ||= getJson(BASE + 'posters.json').catch(() => null);
  return posterIndex;
}

export async function shardOf(id) {
  const digest = await crypto.subtle.digest('SHA-1', new TextEncoder().encode(id));
  const head = new Uint8Array(digest).slice(0, 4).reduce((n, b) => n * 256 + b, 0);
  return String(head % 64).padStart(2, '0');
}

export async function filmRecord(id) {
  const name = await shardOf(id);
  if (!shards.has(name)) shards.set(name, getJson(BASE + name + '.json').catch(() => ({})));
  return (await shards.get(name))[id] || null;
}

const plain = (text) => String(text || '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');

/* 상세 기록이 정말 이 작품인지 확인한다. 색인은 제목 검색으로 만들어져 이름만 비슷한 다른 영화가 섞여 있다(예: ‘챔피언’ → ‘보이카’).
   TMDB 번호를 알면 번호로, 모르면 제목이 같고 참여 인물이나 연도가 맞을 때만 쓴다. */
export function sameFilm(work, film) {
  if (!film) return false;
  if (work.identifiers?.tmdb) return String(film.tmdb) === String(work.identifiers.tmdb);
  const mine = [work.title, work.title_en].map(plain).filter(Boolean);
  const theirs = [film.title, film.original_title].map(plain).filter(Boolean);
  const staff = new Set([...(work.credits || []), ...(work.credited_names || [])].map((row) => plain(row.name)));
  const names = [...(film.cast || []).map((row) => row.name), ...(film.directors || []), ...(film.writers || [])].map(plain);
  const shared = names.filter((name) => staff.has(name)).length;
  if (!mine.some((title) => theirs.includes(title))) {
    return shared >= 2 && mine.some((a) => theirs.some((b) => a.length > 1 && b.length > 1 && (a.includes(b) || b.includes(a))));
  }
  if (shared) return true;
  if (staff.size >= 3 && names.filter((name) => /[가-힣]/.test(name)).length >= 3) return false;
  const year = Number(String(film.release || '').slice(0, 4));
  return Boolean(work.year && year && Math.abs(work.year - year) <= 1);
}

export const workIdFromHref = (href) => (/work\/([a-z0-9][a-z0-9-]{0,79})\/?(?:$|[?#])/.exec(href || '') || [])[1] || '';

/* 인물 페이지의 작품·크레딧 카드에 포스터를 붙인다(공용 person.js 가 제목·연도로 못 붙인 카드만). */
export async function fillWorkPosters(root = document) {
  let grid = null;
  for (let i = 0; i < 40 && !(grid = root.querySelector('#work-credits')); i++) await new Promise((r) => setTimeout(r, 250));
  if (!grid) return;
  await new Promise((r) => setTimeout(r, 1500));   // 공용 화면의 제목·연도 매칭이 먼저 끝나게 둔다
  const map = await posterMap();
  if (!map?.p) return;
  for (const card of grid.querySelectorAll('.wk-card')) {
    const art = card.querySelector('.wk-art');
    if (!art || art.querySelector('img')) continue;
    const path = map.p[workIdFromHref(card.getAttribute('href'))];
    if (!path) continue;
    const img = new Image();
    img.alt = (card.querySelector('.wk-t')?.textContent || '') + ' 포스터';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.referrerPolicy = 'no-referrer';
    img.src = map.base + map.sizes.thumb + path;
    img.addEventListener('load', () => art.replaceChildren(img));
  }
}
