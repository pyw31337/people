/* Today — the newsroom band (A) plus the catalogue summary (D).
   Everything is read from data/today.json, data/site.json, data/spotlight.json and
   data/trending_people.json (counted 뉴스보드 archive mentions);
   no number is computed in the browser. */
import { avatar, consumeLoginFragment, element, getJSON, icon, infoTip, link, loadSite, profileURL, renderAccount } from './people-common.js';
import { renderSpotlight } from './people-spotlight.js';

const byId = (id) => document.getElementById(id);
const num = (value) => Number(value || 0).toLocaleString('ko-KR');

function kstDate(value, style = 'long') {
  const date = value ? new Date(value) : null;
  if (!date || !Number.isFinite(date.valueOf())) return '';
  return new Intl.DateTimeFormat('ko-KR', { dateStyle: style, timeZone: 'Asia/Seoul' }).format(date);
}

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

function statCell(label, value, note) {
  const cell = element('div');
  const name = element('span', label);
  if (note) name.append(' ', infoTip(note, label));
  cell.append(element('b', value, 'num'), name);
  return cell;
}

function paintSummary(site, today) {
  const counts = today.counts || {};
  const total = Number(counts.profiles || 0);
  if (!total) return;
  byId('total-people').textContent = num(total);
  const stamp = kstDate(site?.observed_at);
  byId('total-note').replaceChildren(
    `같은 사람 중복 `, element('b', num(counts.merged)), `건을 합친 수입니다. `,
    `원장 ${num(counts.source_records)}건에서 이름이 확인된 사람만 남겼습니다.`,
    stamp ? ` · ${stamp} 기준` : ''
  );
  const photos = Number(counts.photos || 0);
  const share = counts.photo_share != null ? Math.round(Number(counts.photo_share) * 1000) / 10 : 0;
  const relations = today.relations || {};
  const capital = today.capital || {};
  const stats = byId('today-stats');
  stats.replaceChildren(
    statCell('사진 보유', num(photos) + '명', `${share}% · 다음 수집 ${num(total - photos)}명`),
    statCell('동문 줄기', num(today.stems?.school_total), '공개 프로필 기준 · 상위 ' + num(today.stems?.school_listed) + '개 표시'),
    statCell('지역 줄기', num(today.stems?.region_total), '출생지 기준 · 상위 ' + num(today.stems?.region_listed) + '개 표시'),
    statCell('관계 노드', num(relations.nodes), `${num(relations.people)}명에게서 확인`),
    statCell('공시 기업', num(capital.companies), '지분 보유 ' + num(capital.holding_companies) + '곳'),
    statCell('공시-프로필 연결', num(capital.linked_people) + '명', '신원이 일치한 경우만')
  );
  const next = element('p', null, 'next-collect');
  next.append(element('b', '다음 수집'), infoTip(`사진 없는 ${num(total - photos)}명 · 동명이인 페이지`, '다음 수집'));
  byId('next-collect').replaceWith(next);
  byId('summary').hidden = false;
  byId('portal-people').textContent = num(total);
  byId('portal-relations').textContent = num(relations.nodes) + ' 노드';
  byId('portal-capital').textContent = num(capital.companies) + '곳';
  const nav = byId('nav-date');
  if (stamp) nav.textContent = `데이터 ${stamp} 기준`;
}

function paintHero(site) {
  const today = new Date();
  const label = new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', weekday: 'long', timeZone: 'Asia/Seoul' }).format(today);
  byId('today-date').textContent = label;
  /* 데이터 신선도 배너: 기준일은 data/site.json 의 observed_at 필드.
     저장소 자체 SLA가 없어 7일(일주일)을 오래됨 기준으로 쓴다. */
  const fresh = byId('data-fresh');
  if (fresh) {
    const observed = site?.observed_at ? new Date(site.observed_at) : null;
    if (observed && Number.isFinite(observed.valueOf())) {
      const days = Math.max(0, Math.floor((Date.now() - observed.getTime()) / 86400000));
      fresh.textContent = `데이터 기준 ${kstDate(site.observed_at)} · ${days === 0 ? '오늘 기준 최신 자료입니다' : days + '일 전 자료입니다'}` +
        (days > 7 ? ' · 오래된 데이터입니다. 수집이 지연되고 있으니 잠시 후 다시 확인해 주세요.' : '');
    } else {
      fresh.textContent = '데이터 기준일을 확인할 수 없습니다. 잠시 후 다시 확인해 주세요.';
    }
  }
  const publication = byId('publication');
  const counts = site?.counts || {};
  const merged = Number(counts.identity_merged || 0) + Number(counts.merged_duplicates || 0);
  publication.textContent = [
    kstDate(site?.observed_at) ? '데이터 기준 ' + kstDate(site.observed_at) : '',
    counts.source_records ? `원장 ${num(counts.source_records)}건` : '',
    merged ? `같은 사람 중복 ${num(merged)}건 병합` : '',
    counts.unlabeled_withheld ? `이름 미확인 ${num(counts.unlabeled_withheld)}건 비공개` : ''
  ].filter(Boolean).join(' · ');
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
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '');
  return match ? `${Number(match[2])}.${Number(match[3])}` : '';
}

function longDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '');
  return match ? `${Number(match[2])}월 ${Number(match[3])}일` : '';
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

function stampKST(value) {
  const date = value ? new Date(value) : null;
  if (!date || !Number.isFinite(date.valueOf())) return '';
  return new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }).format(date);
}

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
  byId('trend-sub').textContent = `${longDate(source.window_end)} 기준 최근 7일 동안 뉴스보드 이슈에 이름이 오른 기사 수로 줄을 세웠습니다. 화제도는 1위를 100으로 둔 비율이고, 증감은 직전 7일과 비교한 값입니다.`;
  byId('trend-list').replaceChildren(...people.map((person, index) => trendRow(person, index, data.dates || [])));
  const note = byId('trend-note');
  const gaps = (source.days_without_archive || []).length;
  const text = `ⓘ 뉴스보드 기사 언급 수 기준 · 측정 ${stampKST(data.measured_at)} · 그래프는 최근 ${num((data.dates || []).length)}일 일별 건수` + (gaps ? `(아카이브가 없는 ${num(gaps)}일은 점선)` : '');
  const sourceLink = link(source.label || '뉴스보드', source.url || 'https://pyw31337.github.io/news/', 'trend-note-link');
  sourceLink.target = '_blank';
  sourceLink.rel = 'noopener';
  note.replaceChildren(element('span', text), ' · ', sourceLink);
  band.hidden = false;
  band.dataset.state = 'ready';
}

async function init() {
  if (redirectDirectoryHash()) return;
  if (redirectFocus()) return;
  consumeLoginFragment();
  renderAccount(byId('account'));
  const bands = Promise.allSettled([renderSpotlight(), renderTrending()]);  // the newsroom band loads on its own
  try {
    const [site, today] = await Promise.all([loadSite(), getJSON('data/today.json')]);
    paintHero(site);
    paintSummary(site, today);
    renderStems(today.stems || {});
    try { if (today.generated_at) localStorage.setItem('people.lastData', today.generated_at); } catch { /* ignore */ }
  } catch {
    // The newsroom band stays usable even when the catalogue summary cannot load.
    const publication = byId('publication');
    if (publication) publication.textContent = '데이터 기준 정보를 불러오지 못했습니다. 인물 디렉터리에서 직접 확인해 주세요.';
    const fresh = byId('data-fresh');
    if (fresh) fresh.textContent = '데이터 기준 정보를 불러오지 못했습니다. 인물 디렉터리에서 직접 확인해 주세요.';
    await bands;
    const spot = byId('spot');
    const trend = byId('trend');
    if ((!spot || spot.hidden) && (!trend || trend.hidden)) showTodayError();
  }
}

/* 오늘 화면의 자료가 하나도 오지 않았을 때: 빈 화면 대신 이유·다시 시도·마지막 자료 시각 */
function showTodayError() {
  if (byId('today-error')) return;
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

