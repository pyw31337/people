/* Today — the newsroom band (A) plus the catalogue summary (D).
   Everything is read from data/today.json, data/site.json, data/spotlight.json and
   data/trending_people.json (counted 뉴스보드 archive mentions);
   no number is computed in the browser. */
import { avatar, bindPullDoc, consumeLoginFragment, element, getJSON, icon, infoTip, ldsDate, link, loadSite, profileURL, renderAccount, rollNumbers, shakeEl, skel } from './people-common.js';
import { renderSpotlight } from './people-spotlight.js';
import { exploreURL } from './people-weave.js';

const byId = (id) => document.getElementById(id);
const num = (value) => Number(value || 0).toLocaleString('ko-KR');

function kstStamp(value) { return ldsDate(value); }

/* Old shared links pointed at the directory on the home page (/#list, ?q=…#list).
   The directory now lives at people.html, so those links keep working. */
function redirectDirectoryHash() {
  const hash = location.hash.slice(1);
  if (hash !== 'list' && hash !== 'people') return false;
  location.replace('people.html' + location.search + '#list');
  return true;
}

function redirectFocus() {
  const params = new URLSearchParams(location.search);
  const focus = params.get('focus');
  if (!focus || !/^[a-zA-Z0-9_-]{1,90}$/.test(focus)) return false;
  location.replace('person.html?' + new URLSearchParams({ id: focus }) + '#atlas');
  return true;
}

function stemRow(stem, kind) {
  const li = element('li', null, 'stem');
  const query = kind === 'school' ? { edu: stem.name } : { birth: stem.name };
  const name = link(null, 'people.html?' + new URLSearchParams(query) + '#list', 'stem-name');
  name.append(element('b', stem.name), element('span', num(stem.count) + '명', 'num'));
  const people = element('span', null, 'stem-members');
  for (const member of (stem.members || []).slice(0, 4)) {
    const anchor = link(null, profileURL(member.id), 'stem-face');
    anchor.setAttribute('aria-label', member.name);
    anchor.append(avatar(member.name, member.photo, 'avatar'));
    people.append(anchor);
  }
  li.append(name, people);
  return li;
}

function renderStems(stems) {
  const schools = byId('today-schools');
  const regions = byId('today-regions');
  schools.replaceChildren(...(stems.schools || []).map((stem) => stemRow(stem, 'school')));
  regions.replaceChildren(...(stems.regions || []).map((stem) => stemRow(stem, 'region')));
  const total = (value, listed) => num(value) + '줄기' + (listed ? ` · 상위 ${num(listed)}개` : '');
  byId('school-total').textContent = total(stems.school_total, stems.school_listed);
  byId('region-total').textContent = total(stems.region_total, stems.region_listed);
}

function statCell(label, value, note, href) {
  const cell = element('div');
  const name = href ? link(label, href, 'stat-link') : element('span', label);
  if (note) name.append(' ', infoTip(note, label));
  const big = element('b', value, 'num');
  big.setAttribute('data-roll', String(value)); // §32-5 숫자 굴리기
  cell.append(big, name);
  return cell;
}

function paintSummary(site, today) {
  const counts = today.counts || {};
  const total = Number(counts.profiles || 0);
  if (!total) return;
  /* #total-people 은 스모크 검사가 정확한 숫자를 바로 읽는다 — 굴리지 않고 최종값을 바로 넣는다. */
  byId('total-people').textContent = num(total);
  byId('today-skel')?.remove();
  const stamp = kstStamp(site?.observed_at);
  const generated = kstStamp(today.generated_at);
  if (stamp) byId('summary-heading').append(' ',
    infoTip('인물 원장 기준 ' + stamp + (generated ? ' · 화면 생성 ' + generated : ''), '데이터 기준일')
  );
  const photos = Number(counts.photos || 0);
  const share = counts.photo_share != null ? Math.round(Number(counts.photo_share) * 1000) / 10 : 0;
  const relations = today.relations || {};
  const capital = today.capital || {};
  const TIE_NAMES = { school: '학연', career: '경력', region: '출생지', family: '인척', work: '작품', dept: '학과', cohort: '학번·입학', training: '연수원', parent_school: '모교 계열', assembly: '국회', party: '정당', born: '동갑' };
  const ties = Object.entries(relations.by_type || {}).filter(([k, v]) => TIE_NAMES[k] && Number(v) > 0).sort((a, b) => Number(b[1]) - Number(a[1]));
  const tieList = byId('tie-kinds');
  tieList.replaceChildren(...ties.map(([kind, count]) => {
    const li = element('li');
    const a = element('a', null);
    a.href = exploreURL('type', kind);
    a.append(element('span', TIE_NAMES[kind]), element('b', num(count), 'num'));
    li.append(a);
    return li;
  }));
  const stats = byId('today-stats');
  stats.replaceChildren(
    statCell('사진 보유', num(photos) + '명', `${share}% · 다음 수집 ${num(total - photos)}명`, 'people.html#list'),
    statCell('동문 줄기', num(today.stems?.school_total), '공개 프로필 기준 · 상위 ' + num(today.stems?.school_listed) + '개 표시', exploreURL('type', 'school')),
    statCell('지역 줄기', num(today.stems?.region_total), '출생지 기준 · 상위 ' + num(today.stems?.region_listed) + '개 표시', exploreURL('type', 'region')),
    statCell('관계 노드', num(relations.nodes), `${num(relations.people)}명에게서 확인`, 'relations.html'),
    statCell('공시 기업', num(capital.companies), '지분 보유 ' + num(capital.holding_companies) + '곳', 'orgs.html'),
    statCell('공시-프로필 연결', num(capital.linked_people) + '명', '신원이 일치한 경우만', 'capital.html')
  );
  const next = element('p', null, 'next-collect');
  next.append(element('b', '다음 수집'), infoTip(`사진 없는 ${num(total - photos)}명 · 동명이인 페이지`, '다음 수집'));
  byId('next-collect').replaceWith(next);
  byId('summary').hidden = false;
  rollNumbers(byId('summary'));
  byId('portal-people').textContent = num(total);
  byId('portal-relations').textContent = num(relations.nodes) + ' 노드';
  byId('portal-capital').textContent = num(capital.companies) + '곳';
}

/* ── 분석 인사이트: today.json이 이미 실어 보내는 집계(career·relations·capital)와
   facets.json의 분야 분포를 카드로 꺼낸다. 수치는 파일 값을 그대로 표시하고,
   정렬·비율 같은 표시용 계산만 브라우저에서 한다. 카드마다 근거가 없으면 그
   카드만 빠지고, 전부 없으면 섹션은 숨은 채로 남는다. */
const RELATION_LABELS = {
  school: '학연', born: '동갑', career: '경력', region: '출생지', family: '인척',
  assembly: '국회', party: '정당', team: '같은 팀', award: '수상', role: '같은 역할',
  member: '단체 회원', office: '같은 직위', org: '같은 기관', work: '작품',
  cohort: '학번·입학', career_path: '경력 경로', dept: '학과', training: '연수원',
  parent_school: '자녀 학교'
};

function insightCard({ kicker, title, href, headline, headlineLabel, rows, note }) {
  const card = element('article', null, 'insight-card');
  const head = element('h3', null, 'insight-title');
  head.append(link(title, href));
  if (note) head.append(' ', infoTip(note, title + ' 기준'));
  const big = element('p', null, 'insight-num num');
  const headNum = element('b', headline);
  headNum.setAttribute('data-roll', String(headline));
  big.append(headNum, element('span', headlineLabel));
  const list = element('ul', null, 'insight-rows');
  for (const [label, value, rowHref] of rows) {
    const li = element('li');
    li.append(rowHref ? link(label, rowHref, 'insight-row-name') : element('span', label, 'insight-row-name'),
      element('span', value, 'num'));
    list.append(li);
  }
  card.append(element('span', kicker, 'portal-kicker'), head, big, list);
  return card;
}

const topEntries = (obj, limit) => Object.entries(obj || {})
  .filter(([, value]) => Number(value) > 0)
  .sort((a, b) => Number(b[1]) - Number(a[1]))
  .slice(0, limit);

function paintInsights(today, facets) {
  const cards = [];
  const career = today.career || {};
  if (Number(career.people) > 0 && topEntries(career.by_path, 1).length) {
    cards.push(insightCard({
      kicker: '경력 경로',
      title: '판·검사 출신은 어디로 갔나',
      href: 'relations.html#rel-careers',
      headline: num(career.people) + '명',
      headlineLabel: '경력 이동이 확인된 법조 출신',
      rows: topEntries(career.by_path, 3).map(([path, count]) => [path, num(count) + '명', exploreURL('career_path', path)]),
      note: `이동한 로펌은 ${num(career.firms)}곳입니다. 한 사람이 여러 경로에 셀 수 있어 경로별 인원의 합은 전체 인원과 다릅니다.`
    }));
  }
  const relations = today.relations || {};
  if (Number(relations.nodes) > 0 && topEntries(relations.by_type, 1).length) {
    cards.push(insightCard({
      kicker: '관계 유형',
      title: '사람과 사람을 잇는 줄기',
      href: 'relations.html',
      headline: num(relations.nodes) + '개',
      headlineLabel: '확인된 관계 노드',
      rows: topEntries(relations.by_type, 4)
        .map(([kind, count]) => [RELATION_LABELS[kind] || kind, num(count) + '개', exploreURL('type', kind)]),
      note: `관계가 확인된 ${num(relations.people)}명에게서 센 노드입니다. 한 사람의 같은 학교·기관은 하나로 셉니다.`
    }));
  }
  const capital = today.capital || {};
  if (Number(capital.value_krw) > 0 && Number(capital.holders) > 0) {
    const trillion = (Number(capital.value_krw) / 1e12)
      .toLocaleString('ko-KR', { maximumFractionDigits: 1 });
    const linkedShare = Number(capital.names) > 0
      ? Math.round(Number(capital.linked_people) / Number(capital.names) * 1000) / 10 : 0;
    cards.push(insightCard({
      kicker: '지분 규모',
      title: '공시로 본 보유 지분',
      href: 'capital.html',
      headline: trillion + '조 원',
      headlineLabel: '기업별 상위 보유자 평가액 합계',
      rows: [
        ['보유 기업', num(capital.holding_companies) + '곳', 'capital.html'],
        ['보유자(기업별 합계)', num(capital.holders) + '명', 'capital.html'],
        ['종가 기준', longDate(capital.price_date) || '—']
      ],
      note: `평가액은 기업별 상위 보유자 ${num(capital.valued_holders)}명의 보유주식에 종가를 곱한 추정치의 합계로, 전체 보유자의 합이 아닙니다. 공시 임원 이름 ${num(capital.names)}개 중 프로필과 신원이 일치해 연결된 사람은 ${num(capital.linked_people)}명(${linkedShare}%)입니다${capital.dart_profiles ? '(기존 프로필 ' + num(capital.linked_existing) + '명 + 공시 임원 현황으로 새로 만든 등기임원 ' + num(capital.dart_profiles) + '명)' : ''}. 이름만으로는 잇지 않습니다.`
    }));
  }
  const categories = (facets?.categories || []).filter((row) => Number(row.count) > 0)
    .sort((a, b) => Number(b.count) - Number(a.count));
  if (categories.length && Number(facets.total) > 0) {
    const share = (count) => Math.round(Number(count) / Number(facets.total) * 1000) / 10 + '%';
    cards.push(insightCard({
      kicker: '분야 분포',
      title: '어떤 사람들이 모였나',
      href: 'people.html#list',
      headline: num(categories[0].count) + '명',
      headlineLabel: categories[0].kr + ' · 전체의 ' + share(categories[0].count),
      rows: categories.slice(0, 4).map((row) => [
        row.kr, num(row.count) + '명 · ' + share(row.count),
        'people.html?' + new URLSearchParams({ category: row.code }) + '#list'
      ]),
      note: `공개 프로필 ${num(facets.total)}명을 분야 하나로씩 분류한 값이라 분야별 인원의 합이 전체와 같습니다.`
    }));
  }
  if (!cards.length) return;
  byId('insight-grid').replaceChildren(...cards);
  rollNumbers(byId('insight-grid'));
  byId('insights').hidden = false;
}

function paintHero(site) {
  byId('today-date').textContent = ldsDate(new Date(), { dateOnly: true });
}

/* ── 오늘의 화제 인물: counted 뉴스보드 archive mentions, drawn as published ── */
const SVG = 'http://www.w3.org/2000/svg';

function svgNode(tag, attrs) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

/** Daily article counts; a day with no archive file is a gap in the line, not a zero. */
function trendSpark(series, dates) {
  const values = series.map((value) => (value == null ? null : Number(value)));
  const top = Math.max(1, ...values.filter((value) => value != null));
  const width = 112;
  const height = 28;
  const step = width / Math.max(values.length - 1, 1);
  const svg = svgNode('svg', { viewBox: `0 0 ${width} ${height}`, class: 'trend-spark', role: 'img' });
  const known = values.map((value, index) => [index, value]).filter(([, value]) => value != null);
  const last = known[known.length - 1];
  svg.setAttribute('aria-label', `최근 ${values.length}일 일별 기사 언급 수, 마지막 ${dates[last?.[0]] || ''} ${last?.[1] ?? 0}건`);
  const point = (index, value) => `${(index * step).toFixed(1)},${(height - 2 - (value / top) * (height - 5)).toFixed(1)}`;
  let run = [];
  let previous = null;
  const flush = () => {
    if (run.length > 1) svg.append(svgNode('polyline', { points: run.join(' '), class: 'trend-spark-line' }));
    run = [];
  };
  values.forEach((value, index) => {
    if (value == null) return flush();
    if (previous && previous[0] !== index - 1) {
      // days without an archive file: a dotted bridge, so the gap reads as "not measured"
      svg.append(svgNode('polyline', { points: point(...previous) + ' ' + point(index, value), class: 'trend-spark-gap' }));
    }
    run.push(point(index, value));
    previous = [index, value];
  });
  flush();
  if (last) {
    svg.append(svgNode('circle', { cx: (last[0] * step).toFixed(1), cy: (height - 2 - (last[1] / top) * (height - 5)).toFixed(1), r: 2.2, class: 'trend-spark-dot' }));
  }
  return svg;
}

function changeMark(person) {
  const dir = person.change_dir;
  const mark = element('span', null, 'trend-change ' + (dir === 'up' || dir === 'new' ? 'is-up' : dir === 'down' ? 'is-down' : 'is-flat'));
  if (dir === 'up' || dir === 'down') {
    const svg = svgNode('svg', { viewBox: '0 0 12 12', width: 10, height: 10, 'aria-hidden': 'true', class: 'icon' });
    svg.append(svgNode('path', { d: dir === 'up' ? 'M6 10V2M2.5 5.5 6 2l3.5 3.5' : 'M6 2v8M2.5 6.5 6 10l3.5-3.5', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.6, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
    mark.append(svg);
  }
  mark.append(document.createTextNode(person.change_rate.replace(/^[+-]/, '')));
  mark.setAttribute('aria-label', `직전 7일(${num(person.articles_prev_7d)}건) 대비 ${person.change_rate}`);
  return mark;
}

function shortDate(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value || '') ? ldsDate(value, { dateOnly: true }) : '';
}

function longDate(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value || '') ? ldsDate(value, { dateOnly: true }) : '';
}

function trendRow(person, index, dates) {
  const li = element('li', null, 'trend-row');
  li.append(element('span', String(index + 1).padStart(2, '0'), 'trend-rank num'));
  const who = link(null, profileURL(person.id) + '#s-news', 'trend-who');
  who.append(avatar(person.name, person.photo_url, 'avatar trend-face'));
  const names = element('span', null, 'trend-names');
  names.append(element('b', person.name), element('span', [person.category_kr, person.role].filter(Boolean).join(' · '), 'trend-role'));
  who.append(names);

  const score = element('span', null, 'trend-score');
  const value = element('b', String(person.trend_score), 'num');
  value.setAttribute('data-roll', String(person.trend_score));
  value.setAttribute('aria-label', `화제도 ${person.trend_score}`);
  score.append(value, changeMark(person));

  const why = link(null, person.why_url, 'trend-why');
  why.target = '_blank';
  why.rel = 'noopener';
  why.append(element('span', person.why, 'trend-why-title'));
  const meta = element('span', null, 'trend-why-meta num');
  meta.append(`${num(person.articles_7d)}건 · ${num(person.outlets_7d)}개 언론사`,
    [person.why_press, shortDate(person.why_date)].filter(Boolean).length ? ' · ' + [person.why_press, shortDate(person.why_date)].filter(Boolean).join(' ') : '',
    icon('external', 11));
  why.append(meta);

  li.append(who, score, trendSpark(person.sparkline, dates), why);
  return li;
}

function stampKST(value) { return ldsDate(value); }

async function renderTrending() {
  const band = byId('trend');
  let data;
  try {
    data = await getJSON('data/trending_people.json');
  } catch {
    return;  // no measured file in this build: the band stays hidden
  }
  const people = data?.people || [];
  if (!people.length) {
    // 측정은 됐지만 7일 안에 이름이 오른 인물이 없을 때: 비어 있는 이유를 밝힌다.
    byId('trend-sub').textContent = '최근 7일 동안 뉴스보드 이슈에 이름이 오른 인물이 아직 없습니다. 새 기사가 수집되면 여기에 표시됩니다.';
    band.hidden = false;
    return;
  }
  const source = data.source || {};
  byId('trend-sub').remove(); byId('trend-heading').append(' ', infoTip(`${longDate(source.window_end)} 기준 최근 7일 동안 뉴스보드 이슈에 이름이 오른 기사 수로 줄을 세웠습니다. 화제도는 1위를 100으로 둔 비율이고, 증감은 직전 7일과 비교한 값입니다.`, '화제도 기준'));
  byId('trend-list').replaceChildren(...people.map((person, index) => trendRow(person, index, data.dates || [])));
  rollNumbers(byId('trend-list'));
  const note = byId('trend-note');
  const gaps = (source.days_without_archive || []).length;
  const text = `뉴스보드 기사 언급 수 기준 · 측정 ${stampKST(data.measured_at)} · 그래프는 최근 ${num((data.dates || []).length)}일 일별 건수` + (gaps ? `(아카이브가 없는 ${num(gaps)}일은 점선)` : '');
  const sourceLink = link(source.label || '뉴스보드', source.url || 'https://pyw31337.github.io/news/', 'trend-note-link');
  sourceLink.target = '_blank';
  sourceLink.rel = 'noopener';
  note.replaceChildren(sourceLink, ' ', infoTip(text, '화제도 기준'));
  band.hidden = false;
  band.dataset.state = 'ready';
}

async function init() {
  if (redirectDirectoryHash()) return;
  if (redirectFocus()) return;
  consumeLoginFragment();
  renderAccount(byId('account'));
  /* §32-6 뼈대 먼저 보이기 — 데이터가 오기 전에는 본문 상단(#today-skel)에 뼈대를 보여 줍니다.
     #summary·#today-stats 는 스모크 검사가 실제 값만 있는 상태로 기다리므로 미리 채우거나 열지 않는다. */
  /* §32-4 빈 검색어는 흔들어 알린다 */
  const todaySearch = byId('today-search');
  const todayQuery = byId('today-query');
  if (todaySearch && todayQuery) {
    todaySearch.addEventListener('submit', (event) => {
      if (todayQuery.value.trim()) return;
      event.preventDefault();
      shakeEl(todayQuery.closest('.gosearch') || todayQuery);
      todayQuery.focus();
    });
  }
  /* §32-7 당기면 늘어나기 — 맨 위에서 당기면 최신 자료로 새로고침 */
  bindPullDoc(() => location.reload());
  const bands = Promise.allSettled([renderSpotlight(), renderTrending()]);  // the newsroom band loads on its own
  bands.then(() => byId('today-skel')?.remove());
  try {
    const [site, today, facets] = await Promise.all([
      loadSite(), getJSON('data/today.json'), getJSON('data/facets.json').catch(() => null)
    ]);
    paintHero(site);
    paintSummary(site, today);
    try { paintInsights(today, facets); } catch { /* 인사이트 카드만 빠지고 나머지는 그대로 */ }
    renderStems(today.stems || {});
    try { if (today.generated_at) localStorage.setItem('people.lastData', today.generated_at); } catch { /* ignore */ }
  } catch {
    // The newsroom band stays usable even when the catalogue summary cannot load.
    await bands;
    const spot = byId('spot');
    const trend = byId('trend');
    if ((!spot || spot.hidden) && (!trend || trend.hidden)) showTodayError();
  }
}

/* 오늘 화면의 자료가 하나도 오지 않았을 때: 빈 화면 대신 이유·다시 시도·마지막 자료 시각 */
function showTodayError() {
  if (byId('today-error')) return;
  byId('today-skel')?.remove();
  const hero = document.querySelector('.today-hero');
  if (!hero) return;
  const box = element('section', null, 'band today-error');
  box.id = 'today-error';
  box.setAttribute('role', 'alert');
  const offline = typeof navigator !== 'undefined' && navigator.onLine === false;
  box.append(element('h2', '오늘의 인물 자료를 불러오지 못했습니다', 'today-error-title'));
  box.append(element('p', offline ? '인터넷 연결이 끊겨 있습니다. 연결을 확인한 뒤 다시 시도해 주세요.' : '일시적인 네트워크 문제일 수 있습니다. 잠시 후 다시 시도해 주세요. 이름 검색은 지금도 쓸 수 있습니다.', 'today-error-text'));
  let last = '';
  try { last = stampKST(localStorage.getItem('people.lastData')); } catch { /* ignore */ }
  if (last) box.append(element('p', `마지막으로 확인된 자료: ${last}`, 'today-error-text quiet'));
  const retry = element('button', '다시 시도', 'today-error-retry');
  retry.type = 'button';
  retry.addEventListener('click', () => location.reload());
  box.append(retry);
  hero.after(box);
}

init();


