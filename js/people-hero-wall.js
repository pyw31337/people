/* 홈 상단 인물 벽: 최근 28일 뉴스보드 보도에 이름이 오른 사람(data/hero_wall.json, scripts/build_trending_people.py가 센 값) 가운데
   방문마다 무작위로 골라 masonry로 깐다. 숫자 타일은 사이트에 실제로 있는 값만 쓴다(RULE #75). 사진은 프로필의 photo_url 그대로. */
import { getJSON, loadSite, profileURL, rollNumbers } from './people-common.js';
import { UNKNOWN_NAME, displayName, personRole } from './people-format.js';

const SHAPES = ['tall', 'sq', 'short', 'tall', 'arch', 'sq', 'tall', 'short'];
const CAT = { politics: '정치·행정', business: '기업·경제', legal: '법조·사법', culture: '문화·예술', sports: '스포츠', science: '학술·연구', medical: '의료·보건', public: '사회·공공' };

function shuffle(list) {
  const a = list.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

const big = (url) => String(url || '').replace(/width=\d+/, 'width=480');

function personCard(p, shape) {
  const a = document.createElement('a');
  a.className = 'hw-card hw-' + shape;
  a.href = profileURL(p.id);
  const nm = displayName(p.name, p.aliases) || UNKNOWN_NAME;
  const roleText = personRole(p.role, p.primary_role, p.occ, { max: 3 }) || p.category_kr || '';
  a.setAttribute('aria-label', `${nm} ${roleText}`.trim());
  const img = new Image();
  img.alt = '';
  img.loading = 'lazy';
  img.decoding = 'async';
  img.referrerPolicy = 'no-referrer';
  img.src = big(p.photo_url);
  img.addEventListener('error', () => a.remove());
  const spot = document.createElement('span');
  spot.className = 'hw-spot';
  const cap = document.createElement('span');
  cap.className = 'hw-cap';
  const name = document.createElement('b');
  name.textContent = nm;
  const role = document.createElement('span');
  role.textContent = roleText;
  const why = document.createElement('i');
  why.textContent = p.why ? '“' + p.why + '”' : '';
  const chip = document.createElement('em');
  chip.textContent = (p.category_kr || CAT[p.category] || '인물') + ' · 접점 보기 →';
  cap.append(name, role, why, chip);
  a.append(img, spot, cap);
  return a;
}

function tile(kind, value, label, href) {
  const a = document.createElement('a');
  a.className = 'hw-card hw-tile hw-' + kind;
  a.href = href;
  const n = document.createElement('b');
  n.className = 'num';
  n.dataset.roll = '';
  n.textContent = Number(value).toLocaleString('ko-KR');
  const s = document.createElement('small');
  s.textContent = label;
  a.append(n, s);
  return a;
}

function bindTouch(card, reduce) {
  const move = (event) => {
    const r = card.getBoundingClientRect();
    const x = (event.clientX - r.left) / r.width;
    const y = (event.clientY - r.top) / r.height;
    card.style.setProperty('--mx', x * 100 + '%');
    card.style.setProperty('--my', y * 100 + '%');
    if (!reduce) card.style.transform = `perspective(700px) rotateY(${(x - .5) * 14}deg) rotateX(${(.5 - y) * 14}deg) translateZ(14px) scale(1.035)`;
    card.classList.add('on');
  };
  const leave = () => { card.style.transform = ''; card.classList.remove('on'); };
  card.addEventListener('pointermove', move);
  card.addEventListener('pointerdown', move);
  card.addEventListener('pointerleave', leave);
  card.addEventListener('pointercancel', leave);
  card.addEventListener('pointerup', (event) => { if (event.pointerType !== 'mouse') setTimeout(leave, 400); });
}

export async function renderHeroWall() {
  const root = document.getElementById('hero-wall');
  if (!root) return;
  let data;
  try { data = await getJSON('data/hero_wall.json'); } catch { return; }
  const pool = (data.people || []).filter((p) => p.photo_url && p.id);
  if (pool.length < 8) return;
  const picked = shuffle(pool).slice(0, 26);
  const site = await loadSite().catch(() => null);
  const today = await getJSON('data/today.json').catch(() => null);
  const tiles = [];
  if (site?.counts?.profiles) tiles.push(['blue', site.counts.profiles, '검색할 수 있는 인물 프로필', 'people.html']);
  const nodes = today?.relations?.nodes;
  if (nodes) tiles.push(['paper', nodes, '관계로 이어진 사람과 기관', 'relations.html']);
  const works = site?.counts?.works || today?.counts?.works;
  if (works) tiles.push(['orange', works, '출연·감독으로 이어진 작품', 'work.html']);
  const cards = picked.map((p, i) => personCard(p, SHAPES[i % SHAPES.length]));
  tiles.forEach((t, i) => cards.splice(3 + i * 6, 0, tile(...t)));
  root.replaceChildren(...cards);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  cards.forEach((card) => bindTouch(card, reduce));
  const note = document.getElementById('hero-wall-note');
  if (note) note.textContent = `최근 28일 보도에 이름이 오른 ${pool.length}명 가운데 무작위 ${picked.length}명 · 새로 고칠 때마다 바뀝니다`;
  rollNumbers(root);
}

renderHeroWall();
