/* Today — v2 Editorial Main Page.
   Dynamically wired to data/today.json, data/site.json, data/spotlight.json,
   data/trending_people.json, data/politics/*, data/capital_summary.json,
   data/careers.json, and data/crime/cases.json. */
import { avatar, bindPullDoc, consumeLoginFragment, element, getJSON, icon, infoTip, ldsDate, link, loadSite, monogram, profileURL, renderAccount, rollNumbers, shakeEl } from './people-common.js';
import { renderSpotlight } from './people-spotlight.js';
import { exploreURL } from './people-weave.js';

const byId = (id) => document.getElementById(id);
const num = (value) => Number(value || 0).toLocaleString('ko-KR');
const SVG = 'http://www.w3.org/2000/svg';

function svgNode(tag, attrs) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  return node;
}

function kstStamp(value) { return ldsDate(value); }
function shortDate(value) { return /^\d{4}-\d{2}-\d{2}/.test(value || '') ? ldsDate(value.slice(0, 10), { dateOnly: true }) : ''; }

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

function photoEl(name, url, cls) {
  const frame = element('span', null, cls || 'v2-photo-frame');
  frame.append(element('span', monogram(name), 'mono'));
  if (url) {
    const img = element('img');
    img.alt = name || '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.src = url;
    img.addEventListener('error', () => img.remove(), { once: true });
    frame.append(img);
  }
  return frame;
}

/* ── Section 1B: 오늘의 화제 인물 (5인 대형 사진 카드 + 카드별 관련 기사·이유 + 28일 추이 그래프) ── */
function trendSpark(series, dates, color) {
  const values = (series || []).map((value) => (value == null ? null : Number(value)));
  const top = Math.max(1, ...values.filter((value) => value != null));
  const width = 180;
  const height = 40;
  const step = width / Math.max(values.length - 1, 1);
  const stroke = color || '#1d4ed8';
  const svg = svgNode('svg', { viewBox: '0 0 ' + width + ' ' + height, class: 'trend-spark v2-spark-svg', preserveAspectRatio: 'none', role: 'img' });
  const known = values.map((value, index) => [index, value]).filter(([, value]) => value != null);
  const last = known[known.length - 1];
  svg.setAttribute('aria-label', '최근 ' + values.length + '일 일별 기사 언급 수, 마지막 ' + (dates[last?.[0]] || '') + ' ' + (last?.[1] ?? 0) + '건');
  const point = (index, value) => (index * step).toFixed(1) + ',' + (height - 4 - (value / top) * (height - 10)).toFixed(1);
  let run = [];
  let runFirstX = null;
  let runLastX = null;
  let previous = null;
  const flush = () => {
    if (run.length > 1) {
      const areaPts = runFirstX + ',' + height + ' ' + run.join(' ') + ' ' + runLastX + ',' + height;
      svg.append(svgNode('polygon', { points: areaPts, fill: stroke, 'fill-opacity': '0.12' }));
      svg.append(svgNode('polyline', { points: run.join(' '), class: 'trend-spark-line', stroke: stroke }));
    }
    run = []; runFirstX = null; runLastX = null;
  };
  values.forEach((value, index) => {
    if (value == null) return flush();
    if (previous && previous[0] !== index - 1) {
      svg.append(svgNode('polyline', { points: point(...previous) + ' ' + point(index, value), class: 'trend-spark-gap' }));
    }
    const pt = point(index, value);
    if (runFirstX == null) runFirstX = (index * step).toFixed(1);
    runLastX = (index * step).toFixed(1);
    run.push(pt);
    previous = [index, value];
  });
  flush();
  if (last) {
    svg.append(svgNode('circle', { cx: (last[0] * step).toFixed(1), cy: (height - 4 - (last[1] / top) * (height - 10)).toFixed(1), r: '3', class: 'trend-spark-dot', fill: stroke }));
  }
  return svg;
}

function changeMark(person) {
  const dir = person.change_dir;
  const mark = element('span', null, 'trend-change ' + (dir === 'up' || dir === 'new' ? 'is-up' : dir === 'down' ? 'is-down' : 'is-flat'));
  const rate = String(person.change_rate || '').replace(/^[+-]/, '');
  if (dir === 'up') mark.textContent = '▲' + rate;
  else if (dir === 'down') mark.textContent = '▼' + rate;
  else mark.textContent = rate || '신규';
  mark.setAttribute('aria-label', '직전 7일(' + num(person.articles_prev_7d) + '건) 대비 ' + (person.change_rate || '신규'));
  return mark;
}

function trendCard(person, rankNum, dates) {
  const li = element('li', null, 'trend-row v2-tcard');
  const imgWrap = link(null, profileURL(person.id) + '#s-news', 'v2-tcard-img-wrap');
  imgWrap.setAttribute('aria-label', person.name + ' 프로필 열기');
  imgWrap.append(photoEl(person.name, person.photo_url, 'v2-tcard-photo'));
  imgWrap.append(element('span', String(rankNum).padStart(2, '0') + ' · 지수 ' + person.trend_score, 'v2-tcard-pill num'));
  li.append(imgWrap);

  const body = element('div', null, 'v2-tcard-body');
  const top = element('div', null, 'v2-tcard-top');
  const nameLink = link(null, profileURL(person.id) + '#s-news', 'trend-who v2-tcard-name');
  nameLink.append(element('b', person.name));
  top.append(nameLink, changeMark(person));
  body.append(top);

  const roleText = [person.role || person.category_kr || ''].filter(Boolean).join(' · ');
  body.append(element('p', roleText, 'trend-role v2-tcard-role'));

  // CRITICAL: Every trending card visibly shows WHY they are trending today (related article + source)
  const whyText = person.why || (person.name + ' 최근 7일 기사 ' + num(person.articles_7d) + '건 보도');
  const whyHref = person.why_url || ('https://pyw31337.github.io/news/person.html?id=' + encodeURIComponent(person.id));
  const why = link(null, whyHref, 'trend-why v2-tcard-why');
  why.target = '_blank';
  why.rel = 'noopener';
  why.append(element('span', '“' + whyText + '”', 'trend-why-title v2-tcard-why-title'));
  const pressMeta = [person.why_press, shortDate(person.why_date)].filter(Boolean).join(' · ');
  if (pressMeta) why.append(element('span', pressMeta, 'v2-tcard-why-src'));
  body.append(why);

  const sparkBox = element('div', null, 'v2-tcard-spark');
  const sparkColor = person.change_dir === 'down' ? '#64748b' : '#1d4ed8';
  sparkBox.append(trendSpark(person.sparkline, dates, sparkColor));
  const meta = element('div', null, 'v2-tcard-meta num');
  meta.append(element('span', num(person.articles_7d) + '건'), element('span', num(person.outlets_7d) + '개 언론사'));
  sparkBox.append(meta);
  body.append(sparkBox);

  li.append(body);
  return li;
}

async function renderTrending(prefetched, spotLeadId) {
  const band = byId('trend');
  const data = prefetched || await getJSON('data/trending_people.json').catch(() => null);
  if (!data) return null;
  const people = data.people || [];
  if (!people.length) {
    byId('trend-sub').textContent = '최근 7일 동안 뉴스보드 이슈에 이름이 오른 인물이 아직 없습니다. 새 기사가 수집되면 여기에 표시됩니다.';
    band.hidden = false;
    return data;
  }
  const source = data.source || {};
  byId('trend-sub')?.remove();
  byId('trend-heading').append(' ', infoTip(shortDate(source.window_end) + ' 기준 최근 7일 동안 뉴스보드 이슈에 이름이 오른 기사 수로 줄을 세웠습니다. 화제도는 1위를 100으로 둔 비율이고, 증감은 직전 7일과 비교한 값입니다.', '화제도 기준'));

  // Show 5 featured cards first (skip #1 if already featured as #01 lead in #spot so we don't duplicate the same giant photo)
  const skipFirst = spotLeadId && people.length >= 6 && people[0].id === spotLeadId;
  const initialList = skipFirst ? people.slice(1, 6) : people.slice(0, 5);
  const startRank = skipFirst ? 2 : 1;
  const listEl = byId('trend-list');
  const renderItems = (items, offsetRank) => {
    listEl.replaceChildren(...items.map((person, idx) => trendCard(person, offsetRank + idx, data.dates || [])));
  };
  renderItems(initialList, startRank);

  const moreWrap = byId('trend-more-wrap');
  const moreBtn = byId('trend-more-btn');
  if (moreWrap && moreBtn && people.length > initialList.length) {
    let expanded = false;
    moreBtn.textContent = '화제 인물 전체 ' + num(people.length) + '명 보기';
    moreWrap.hidden = false;
    moreBtn.onclick = () => {
      expanded = !expanded;
      if (expanded) {
        renderItems(people, 1);
        moreBtn.textContent = '상위 5명만 보기';
      } else {
        renderItems(initialList, startRank);
        moreBtn.textContent = '화제 인물 전체 ' + num(people.length) + '명 보기';
      }
    };
  }

  const note = byId('trend-note');
  const gaps = (source.days_without_archive || []).length;
  const text = '뉴스보드 기사 언급 수 기준 · 측정 ' + kstStamp(data.measured_at) + ' · 그래프는 최근 ' + num((data.dates || []).length) + '일 일별 건수' + (gaps ? '(아카이브가 없는 ' + num(gaps) + '일은 점선)' : '');
  const sourceLink = link(source.label || '뉴스보드', source.url || 'https://pyw31337.github.io/news/', 'trend-note-link');
  sourceLink.target = '_blank';
  sourceLink.rel = 'noopener';
  note.replaceChildren(sourceLink, ' ', infoTip(text, '화제도 기준'));
  band.hidden = false;
  band.dataset.state = 'ready';
  return data;
}

/* ── Section 5: 사람과 사람이 만나는 접점 시각화 ── */
function stemRow(stem, kind) {
  const li = element('li', null, 'stem');
  const query = kind === 'school' ? { edu: stem.name } : { birth: stem.name };
  const name = link(null, 'people.html?' + new URLSearchParams(query) + '#list', 'stem-name');
  name.append(element('b', stem.name), element('span', num(stem.count) + '명', 'num'));
  const people = element('span', null, 'stem-members');
  for (const member of (stem.members || []).slice(0, 3)) {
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
  const total = (value) => num(value) + '줄기';
  byId('school-total').textContent = total(stems.school_total);
  byId('region-total').textContent = total(stems.region_total);
}

function statCell(label, value, note, href, accent) {
  const cell = element('div', null, accent ? 'v2-kpi is-accent' : 'v2-kpi');
  const name = href ? link(label, href, 'stat-link v2-kpi-label') : element('span', label, 'v2-kpi-label');
  if (note) name.append(' ', infoTip(note, label));
  const big = element('b', value, 'num v2-kpi-val');
  big.setAttribute('data-roll', String(value));
  cell.append(name, big);
  return cell;
}

function paintSummary(site, today) {
  const counts = today.counts || {};
  const total = Number(counts.profiles || 0);
  if (!total) return;
  byId('total-people').textContent = num(total);
  byId('today-skel')?.remove();
  const stamp = kstStamp(site?.observed_at);
  const generated = kstStamp(today.generated_at);
  if (stamp) byId('summary-heading').append(' ', infoTip('인물 원장 기준 ' + stamp + (generated ? ' · 화면 생성 ' + generated : ''), '데이터 기준일'));
  const photos = Number(counts.photos || 0);
  const share = counts.photo_share != null ? Math.round(Number(counts.photo_share) * 1000) / 10 : 0;
  const relations = today.relations || {};
  const capital = today.capital || {};

  // 9-category horizontal proportional bar chart
  const TIE_NAMES = { school: '학연', career: '경력', born: '동갑', region: '출생지', family: '인척', assembly: '국회', work: '작품', party: '정당', cohort: '학번·입학', team: '같은 팀', award: '수상', org: '기관', office: '직위', member: '단체 회원' };
  const BAR_COLORS = ['#1d4ed8', '#2563eb', '#3b82f6', '#0f172a', '#1e293b', '#334155', '#475569', '#64748b', '#94a3b8'];
  const ties = Object.entries(relations.by_type || {}).filter(([k, v]) => TIE_NAMES[k] && Number(v) > 0).sort((a, b) => Number(b[1]) - Number(a[1])).slice(0, 9);
  const maxTie = ties.length ? Number(ties[0][1]) : 1;
  const tieList = byId('tie-kinds');
  tieList.replaceChildren(...ties.map(([kind, count], idx) => {
    const li = element('li', null, 'v2-tbar-item');
    const a = link(null, exploreURL('type', kind), 'v2-tbar-row');
    const pct = Math.max(6, Math.round((Number(count) / maxTie) * 1000) / 10);
    const track = element('span', null, 'v2-tbar-track');
    const fill = element('span', null, 'v2-tbar-fill');
    fill.style.width = pct + '%';
    fill.style.background = BAR_COLORS[idx % BAR_COLORS.length];
    track.append(fill);
    a.append(element('span', TIE_NAMES[kind], 'v2-tbar-label'), track, element('b', num(count), 'num v2-tbar-val'));
    li.append(a);
    return li;
  }));

  const stats = byId('today-stats');
  stats.replaceChildren(
    statCell('공개 인물 프로필', num(total) + '명', '공개 원장 기준', 'people.html#list', false),
    statCell('보유 인물 사진', num(photos) + '장', share + '% · 다음 수집 ' + num(total - photos) + '명', 'people.html#list', false),
    statCell('검증된 관계 노드', num(relations.nodes) + '개', num(relations.people) + '명에게서 확인', 'relations.html', true),
    statCell('동문 · 지역 줄기', num(today.stems?.school_total) + ' · ' + num(today.stems?.region_total), '동문 · 출생지 줄기 합계', exploreURL('type', 'school'), false)
  );

  const next = element('p', null, 'next-collect');
  next.append(element('b', '다음 수집'), ' ', infoTip('사진 없는 ' + num(total - photos) + '명 · 동명이인 페이지', '다음 수집'));
  byId('next-collect').replaceWith(next);
  byId('summary').hidden = false;
  rollNumbers(byId('summary'));

  // Footer live counters
  const setTxt = (id, txt) => { const el = byId(id); if (el) el.textContent = txt; };
  setTxt('portal-people', num(total));
  setTxt('portal-relations', num(relations.nodes));
  setTxt('portal-capital', num(capital.holding_companies || capital.companies) + '곳');
  if (site?.counts?.works) setTxt('ef-works', num(site.counts.works) + '편');
  if (capital.companies) setTxt('ef-capital', num(capital.companies) + '개사');
  if (today.generated_at) setTxt('ef-pulse-date', shortDate(today.generated_at) + ' 자동 수집 완료');
}

/* ── Section 3 & 4: Bento Radar + Question Cards ── */
function renderPollSvg(points) {
  const width = 320;
  const height = 92;
  const svg = svgNode('svg', { viewBox: '0 0 ' + width + ' ' + height, class: 'v2-poll-svg', role: 'img', 'aria-label': '최근 국정운영 긍정 평가 추이' });
  if (!points.length) return svg;
  const vals = points.map((p) => p.pos);
  const minV = Math.max(0, Math.min(...vals) - 8);
  const maxV = Math.min(100, Math.max(...vals) + 8);
  const span = Math.max(10, maxV - minV);
  const padX = 16;
  const stepX = (width - padX * 2) / Math.max(points.length - 1, 1);
  const coords = points.map((p, i) => {
    const x = padX + i * stepX;
    const y = 76 - ((p.pos - minV) / span) * 52;
    return { x, y, p };
  });
  const ptStr = coords.map((c) => c.x.toFixed(1) + ',' + c.y.toFixed(1)).join(' ');
  const areaStr = coords[0].x.toFixed(1) + ',84 ' + ptStr + ' ' + coords[coords.length - 1].x.toFixed(1) + ',84';
  svg.append(svgNode('polygon', { points: areaStr, fill: '#60a5fa', 'fill-opacity': '0.24' }));
  svg.append(svgNode('polyline', { points: ptStr, fill: 'none', stroke: '#60a5fa', 'stroke-width': '3', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
  const last = coords[coords.length - 1];
  svg.append(svgNode('circle', { cx: last.x.toFixed(1), cy: last.y.toFixed(1), r: '5', fill: '#ffffff', stroke: '#3b82f6', 'stroke-width': '3' }));
  const first = coords[0];
  const lbl1 = svgNode('text', { x: first.x.toFixed(1), y: '18', 'font-size': '11', fill: '#cbd5e1' });
  lbl1.textContent = first.p.dateLabel + ' (' + first.p.pos.toFixed(1) + '%)';
  const lbl2 = svgNode('text', { x: Math.max(150, last.x - 86).toFixed(1), y: '88', 'font-size': '11', 'font-weight': '700', fill: '#93c5fd' });
  lbl2.textContent = last.p.dateLabel + ' (' + last.p.pos.toFixed(1) + '%)';
  svg.append(lbl1, lbl2);
  return svg;
}

async function renderRadarAndQuestions(today) {
  const [sn, pres, orgPolls, capSum, careers, asm, crime] = await Promise.all([
    getJSON('data/politics/series/straightnews.json').catch(() => null),
    getJSON('data/politics/presidents.json').catch(() => null),
    getJSON('data/politics/orgpolls.json').catch(() => null),
    getJSON('data/capital_summary.json').catch(() => null),
    getJSON('data/careers.json').catch(() => null),
    getJSON('data/politics/assembly.json').catch(() => null),
    getJSON('data/crime/cases.json').catch(() => null),
  ]);

  const grid = byId('radar-bento-grid');
  if (!grid) return;
  const cards = [];
  const upd = byId('radar-updated');
  if (upd && today?.generated_at) upd.textContent = shortDate(today.generated_at) + ' 자동 수집 기준';

  // 1. Dark Navy Anchor: Politics & Polls (col-7)
  const rounds = (sn?.rounds || []).filter((r) => r.approval?.rows?.length);
  const recent6 = rounds.slice(-6).map((r) => {
    const tot = r.approval.rows.find((row) => row.group === 'total') || r.approval.rows[0];
    const pos = Number(tot.values[r.approval.pos] ?? 0);
    const neg = Number(tot.values[r.approval.neg] ?? 0);
    const d = (r.dates && r.dates[r.dates.length - 1]) || '';
    return { round: r.round, n: r.n, pos, neg, dateLabel: d ? d.slice(5).replace('-', '.') : '' };
  });
  const latestPoll = recent6[recent6.length - 1] || null;
  const prevPoll = recent6.length >= 2 ? recent6[recent6.length - 2] : null;

  // Same-period president comparison from presidents.json
  const presList = pres?.presidents || [];
  const curPres = presList[presList.length - 1] || null;
  const curQ = curPres?.quarters?.[curPres.quarters.length - 1] || null;
  let samePeriod = [];
  if (curQ) {
    samePeriod = presList.map((p) => {
      const match = (p.quarters || []).find((q) => q.year === curQ.year && q.q === curQ.q);
      return match ? { name: p.name, pos: Number(match.pos), isCurrent: p.name === curPres.name } : null;
    }).filter(Boolean).sort((a, b) => b.pos - a.pos);
  }

  if (latestPoll) {
    const c1 = element('article', null, 'v2-bcard is-dark v2-col-7');
    const topDiv = element('div');
    const kicker = element('div', null, 'v2-bkicker');
    kicker.append(element('span', '정치 · 여론 지금'), link('정치·여론 보기 →', 'politics.html', 'v2-more-link is-light'));
    const delta = prevPoll ? Math.round((latestPoll.pos - prevPoll.pos) * 10) / 10 : 0;
    const deltaTxt = delta > 0 ? '직전 대비 ' + delta.toFixed(1) + '%p 상승' : delta < 0 ? '직전 대비 ' + Math.abs(delta).toFixed(1) + '%p 하락' : '직전과 동일';
    topDiv.append(kicker, element('h3', '국정운영 긍정 ' + latestPoll.pos.toFixed(1) + '%, ' + deltaTxt, 'v2-btitle'));
    const split = element('div', null, 'v2-poll-split');
    const leftStat = element('div');
    const bigNum = element('div', null, 'v2-poll-big num');
    bigNum.append(document.createTextNode(latestPoll.pos.toFixed(1)), element('span', '%', 'v2-poll-pct'));
    const negLine = element('p', null, 'v2-poll-neg');
    negLine.append('부정 평가 ', element('b', latestPoll.neg.toFixed(1) + '%'), ' · 표본 ' + num(latestPoll.n) + '명');
    const orgMeta = element('p', (orgPolls?.orgs?.length ? num(orgPolls.orgs.length) + '개 조사기관 · ' + num(orgPolls.count || orgPolls.polls?.length) + '건 자동 파싱' : '중앙선관위 여론조사 자동 파싱'), 'v2-poll-sub');
    leftStat.append(bigNum, negLine, orgMeta);
    split.append(leftStat, renderPollSvg(recent6));
    topDiv.append(split);
    c1.append(topDiv);

    if (samePeriod.length) {
      const bot = element('div');
      bot.append(element('p', '역대 대통령 같은 시기(취임 ' + curQ.year + '년차 ' + curQ.q + '분기 · 한국갤럽)', 'v2-pres-caption'));
      const pgrid = element('div', null, 'v2-pres-grid num');
      const featured4 = [
        ...samePeriod.filter((p) => !p.isCurrent).slice(0, 2),
        ...samePeriod.filter((p) => p.isCurrent),
        ...samePeriod.filter((p) => !p.isCurrent).slice(-1)
      ].slice(0, 4);
      for (const p of featured4) {
        const cell = element('div', null, p.isCurrent ? 'v2-pres is-active' : 'v2-pres');
        cell.append(element('span', p.name + (p.isCurrent ? ' (현)' : '')), element('b', p.pos + '%'));
        pgrid.append(cell);
      }
      bot.append(pgrid);
      c1.append(bot);
    }
    cards.push(c1);
    const efPolls = byId('ef-polls');
    if (efPolls && orgPolls?.orgs?.length) efPolls.textContent = num(orgPolls.orgs.length) + '개 기관';
  }

  // 2. Capital Holdings (col-5)
  const capTotals = capSum?.totals || today?.capital || null;
  if (capTotals && Number(capTotals.value_krw) > 0) {
    const c2 = element('article', null, 'v2-bcard v2-col-5');
    const topDiv = element('div');
    const kicker = element('div', null, 'v2-bkicker');
    kicker.append(element('span', '공시 지분 · DART'), link('지분 전체 →', 'capital.html', 'v2-more-link'));
    const tril = (Number(capTotals.value_krw) / 1e12).toLocaleString('ko-KR', { maximumFractionDigits: 1 });
    topDiv.append(kicker, element('div', tril + '조 원', 'v2-cap-big num'));
    topDiv.append(element('p', num(capTotals.holding_companies) + '개 기업 · ' + num(capTotals.holders) + '명 상위 보유자 평가액 (' + (capTotals.price_date || '').slice(5).replace('-', '.') + ' 종가)', 'v2-bsub'));
    const bars = element('div', null, 'v2-cap-bars num');
    const topHolders = (capSum?.top || []).slice(0, 4);
    const maxVal = topHolders.length ? Number(topHolders[0].value || 1) : 1;
    const barColors = ['#1d4ed8', '#2563eb', '#3b82f6', '#64748b'];
    topHolders.forEach((h, i) => {
      const item = link(null, profileURL(h.id), 'v2-cap-row');
      const head = element('div', null, 'v2-cap-row-head');
      const left = element('span');
      left.append(element('b', h.name), ' · ' + h.company + ' (' + Number(h.rate || 0).toFixed(2) + '%)');
      const valT = (Number(h.value || 0) / 1e12).toFixed(2) + '조 원';
      head.append(left, element('b', valT));
      const track = element('div', null, 'v2-bar-track');
      const fill = element('div', null, 'v2-bar-fill');
      fill.style.width = Math.max(12, Math.round((Number(h.value || 0) / maxVal) * 100)) + '%';
      fill.style.background = barColors[i % barColors.length];
      track.append(fill);
      item.append(head, track);
      bars.append(item);
    });
    topDiv.append(bars);
    c2.append(topDiv, element('p', '공시 ' + num(capTotals.companies) + '개사 임원·최대주주 상세 · 프로필 ' + num(today?.capital?.linked_people || 0) + '명 연결', 'v2-bfoot-note'));
    cards.push(c2);
  }

  // 3. 전관 · 경력 이동 (col-4)
  if (careers?.totals?.people) {
    const c3 = element('article', null, 'v2-bcard v2-col-4');
    const topDiv = element('div');
    const kicker = element('div', null, 'v2-bkicker');
    kicker.append(element('span', '전관 · 경력 이동'), link('더 보기 →', 'relations.html#rel-careers', 'v2-more-link'));
    topDiv.append(kicker, element('h3', '판·검사 출신 ' + num(careers.totals.people) + '명', 'v2-btitle'));
    topDiv.append(element('p', num(careers.totals.firms) + '개 로펌 · ' + num(careers.totals.companies) + '개 기업 사외이사 추적', 'v2-bsub'));
    const topPaths = (careers.paths || []).slice(0, 3);
    const pathSum = topPaths.reduce((s, p) => s + Number(p.count || 0), 0) || 1;
    const segBar = element('div', null, 'v2-seg-bar');
    const segCols = ['#1d4ed8', '#0f172a', '#475569'];
    topPaths.forEach((p, i) => {
      const seg = element('div');
      seg.style.width = Math.round((Number(p.count || 0) / pathSum) * 100) + '%';
      seg.style.background = segCols[i % segCols.length];
      segBar.append(seg);
    });
    topDiv.append(segBar);
    const rows = element('div', null, 'v2-mini-rows num');
    for (const p of topPaths) {
      const r = link(null, exploreURL('career_path', p.key), 'v2-mini-row');
      r.append(element('span', p.key), element('b', num(p.count) + '명'));
      rows.append(r);
    }
    topDiv.append(rows);
    const foot = element('div', null, 'v2-bfoot-flex');
    const topFirmsTxt = (careers.firms || []).slice(0, 2).map((f) => f.name + ' ' + num(f.count)).join(' · ');
    foot.append(element('span', topFirmsTxt, 'v2-bfoot-note'));
    const avs = element('div', null, 'v2-avatars-overlap');
    const samplePeople = [];
    for (const f of (careers.firms || []).slice(0, 4)) {
      for (const p of (f.people || [])) {
        if (p.photo && !samplePeople.some((x) => x.id === p.id)) samplePeople.push(p);
        if (samplePeople.length >= 3) break;
      }
      if (samplePeople.length >= 3) break;
    }
    for (const p of samplePeople) avs.append(photoEl(p.name, p.photo, 'v2-ov-avatar'));
    foot.append(avs);
    c3.append(topDiv, foot);
    cards.push(c3);
    const efCar = byId('ef-careers');
    if (efCar) efCar.textContent = num(careers.totals.people) + '명';
  }

  // 4. 22대 국회 · 입법 (col-4)
  if (asm?.members?.length) {
    const c4 = element('article', null, 'v2-bcard v2-col-4');
    const kicker = element('div', null, 'v2-bkicker');
    kicker.append(element('span', '22대 국회 · 입법'), link(num(asm.count || asm.members.length) + '명 →', 'politics.html#assembly', 'v2-more-link'));
    c4.append(kicker, element('h3', '대표발의 상위 의원', 'v2-btitle'), element('p', '입법·표결·재산·득표율 프로필 연동', 'v2-bsub'));
    const top3 = [...asm.members].sort((a, b) => Number(b.bills?.lead || 0) - Number(a.bills?.lead || 0)).slice(0, 3);
    const list = element('div', null, 'v2-asm-list num');
    top3.forEach((m, i) => {
      const row = link(null, 'politics.html#assembly', 'v2-asm-row');
      const left = element('div', null, 'v2-asm-left');
      left.append(photoEl(m.name, m.photo, 'v2-asm-photo'));
      const info = element('div');
      info.append(element('b', m.name), element('span', m.party || '', 'v2-asm-party'));
      left.append(info);
      row.append(left, element('b', num(m.bills?.lead || 0) + '건', i === 0 ? 'v2-asm-cnt is-top' : 'v2-asm-cnt'));
      list.append(row);
    });
    c4.append(list);
    cards.push(c4);
    const efAsm = byId('ef-assembly');
    if (efAsm) efAsm.textContent = num(asm.count || asm.members.length) + '명';
  }

  // 5. Dark Slate: 판결 확정 중대 사건 (col-4)
  if (crime?.cases?.length) {
    const c5 = element('article', null, 'v2-bcard is-dark-slate v2-col-4');
    const topDiv = element('div');
    const kicker = element('div', null, 'v2-bkicker');
    kicker.append(element('span', '사건 기록 아카이브'), link('사건 보기 →', 'crime.html', 'v2-more-link is-light'));
    topDiv.append(kicker, element('h3', '판결 확정 중대 사건 ' + num(crime.cases.length) + '건', 'v2-btitle'));
    topDiv.append(element('p', '역사적으로 판결이 확정된 강력사건의 개요·확정 형량·공식 출처를 기록하고 관련 인물 프로필과 연결했습니다.', 'v2-dark-desc'));
    const lifeCount = crime.cases.filter((c) => /무기/.test(c.verdict?.sentence || '')).length;
    const deathCount = crime.cases.filter((c) => /사형/.test(c.verdict?.sentence || '')).length;
    const chips = element('div', null, 'v2-chip-row');
    if (lifeCount) chips.append(element('span', '무기징역 ' + num(lifeCount) + '건', 'v2-chip is-dark'));
    if (deathCount) chips.append(element('span', '사형 확정 ' + num(deathCount) + '건', 'v2-chip is-dark'));
    topDiv.append(chips);
    const foot = element('div', null, 'v2-dark-foot');
    foot.append(element('span', '신상공개 피의자 기록'), element('span', '로그인 전용', 'v2-chip is-dark'));
    c5.append(topDiv, foot);
    cards.push(c5);
    const efCrime = byId('ef-crime');
    if (efCrime) efCrime.textContent = num(crime.cases.length) + '건';
  }

  if (cards.length) {
    grid.replaceChildren(...cards);
    byId('radar-bento').hidden = false;
  }

  // ── Section 4: 숫자 대신, 궁금한 질문부터 눌러보세요 ──
  const qGrid = byId('questions-grid');
  if (!qGrid) return;
  const qCards = [];

  if (careers?.firms?.length) {
    const q1 = element('article', null, 'v2-qcard');
    const top = element('div');
    top.append(element('span', 'Q1 · 전관과 이사회', 'v2-qtag'));
    top.append(element('h3', '판·검사 출신은 어느 로펌·기업 이사회로 갔을까?', 'v2-qtitle'));
    const box = element('div', null, 'v2-qbox v2-qfaces');
    const picked = [];
    for (const f of careers.firms) {
      for (const p of (f.people || [])) {
        if (p.photo && !picked.some((x) => x.id === p.id)) picked.push({ ...p, org: f.name });
        if (picked.length >= 4) break;
      }
      if (picked.length >= 4) break;
    }
    for (const p of picked) {
      const item = link(null, profileURL(p.id), 'v2-qface');
      item.append(photoEl(p.name, p.photo, 'v2-qface-img'), element('b', p.name), element('span', p.org));
      box.append(item);
    }
    top.append(box);
    const foot = element('div', null, 'v2-qfoot');
    foot.append(element('span', num(careers.totals.firms) + '개 로펌 · ' + num(careers.totals.companies) + '개 상장사'), link('전관 이동 지도 열기 →', 'relations.html#rel-careers', 'v2-more-link'));
    q1.append(top, foot);
    qCards.push(q1);
  }

  if (samePeriod.length && curQ) {
    const q2 = element('article', null, 'v2-qcard');
    const top = element('div');
    top.append(element('span', 'Q2 · 역대 대통령 비교', 'v2-qtag'));
    top.append(element('h3', '역대 대통령, 취임 ' + curQ.year + '년차 ' + curQ.q + '분기 지지율은 어땠을까?', 'v2-qtitle'));
    const box = element('div', null, 'v2-qbox v2-qbars num');
    for (const p of samePeriod.slice(0, 5)) {
      const row = element('div', null, p.isCurrent ? 'v2-qbar-row is-current' : 'v2-qbar-row');
      const track = element('div', null, 'v2-bar-track');
      const fill = element('div', null, 'v2-bar-fill');
      fill.style.width = p.pos + '%';
      fill.style.background = p.isCurrent ? '#2563eb' : '#94a3b8';
      track.append(fill);
      row.append(element('span', p.name), track, element('b', p.pos + '%'));
      box.append(row);
    }
    top.append(box);
    const foot = element('div', null, 'v2-qfoot');
    foot.append(element('span', '한국갤럽 분기 동일 기준'), link('정치·여론 대시보드 →', 'politics.html', 'v2-more-link'));
    q2.append(top, foot);
    qCards.push(q2);
  }

  if (qCards.length) {
    qGrid.replaceChildren(...qCards);
    byId('questions-band').hidden = false;
  }
}

function paintHero() {
  byId('today-date').textContent = ldsDate(new Date().toISOString(), { dateOnly: true });
}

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
  try { last = kstStamp(localStorage.getItem('people.lastData')); } catch { /* ignore */ }
  if (last) box.append(element('p', '마지막으로 확인된 자료: ' + last, 'today-error-text quiet'));
  const retry = element('button', '다시 시도', 'today-error-retry');
  retry.type = 'button';
  retry.addEventListener('click', () => location.reload());
  box.append(retry);
  hero.after(box);
}

async function init() {
  if (redirectDirectoryHash()) return;
  if (redirectFocus()) return;
  consumeLoginFragment();
  renderAccount(byId('account'));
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
  bindPullDoc(() => location.reload());
  const trendPromise = getJSON('data/trending_people.json').catch(() => null);
  const trendData = await trendPromise;
  const spotData = await renderSpotlight(trendData).catch(() => null);
  const spotLeadId = spotData?.leads?.[0]?.profile_id || '';
  await renderTrending(trendData, spotLeadId).catch(() => null);
  byId('today-skel')?.remove();

  try {
    const [site, today] = await Promise.all([loadSite(), getJSON('data/today.json')]);
    paintHero();
    paintSummary(site, today);
    renderStems(today.stems || {});
    renderRadarAndQuestions(today).catch(() => null);
    try { if (today.generated_at) localStorage.setItem('people.lastData', today.generated_at); } catch { /* ignore */ }
  } catch {
    const spot = byId('spot');
    const trend = byId('trend');
    if ((!spot || spot.hidden) && (!trend || trend.hidden)) showTodayError();
  }
}

init();
