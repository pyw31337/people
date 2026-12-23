/* The portal band on the directory home: today's most-reported people.
   Everything here is drawn from data/spotlight.json, which the build fills from
   the newsboard's live collection — no client-side ranking of its own. */
import { avatar, profileURL, element, getJSON, icon, infoTip, ldsDate, link, monogram } from './people-common.js';

const count = (value) => Number(value || 0).toLocaleString('ko-KR');
function clock(value) { return ldsDate(value); }
function stamp(value) { return ldsDate(value); }

function portrait(person) {
  const frame = element('span', null, 'face');
  frame.append(element('span', monogram(person.name), 'mono'));
  if (person.photo_url) {
    const img = element('img');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.setAttribute('data-lds-blur', '');
    img.src = person.photo_url;
    img.addEventListener('error', () => img.remove(), { once: true });
    frame.append(img);
  }
  return frame;
}

function spark(history, trendPerson, isFeature) {
  let values = [];
  let label = '';
  let latestLabel = '';
  if (trendPerson && Array.isArray(trendPerson.sparkline) && trendPerson.sparkline.filter((v) => v != null).length >= 3) {
    values = trendPerson.sparkline.map((v) => (v == null ? 0 : Number(v)));
    label = '최근 ' + values.length + '일 보도량 추이';
    latestLabel = count(values[values.length - 1]) + '건/일';
  } else if (Array.isArray(history) && history.length >= 3) {
    values = history.map((row) => Number(row[1]) || 0);
    label = '최근 ' + values.length + '일 화제도';
    latestLabel = count(values[values.length - 1]) + '건';
  } else {
    return null;
  }
  const top = Math.max(...values) || 1;
  const width = isFeature ? 320 : 200;
  const height = isFeature ? 54 : 36;
  const step = width / Math.max(values.length - 1, 1);
  const points = values.map((value, index) => {
    const x = (index * step).toFixed(1);
    const y = (height - 4 - (value / top) * (height - 10)).toFixed(1);
    return x + ',' + y;
  });
  const lastPt = points[points.length - 1].split(',');
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 ' + width + ' ' + height);
  svg.setAttribute('class', 'spark');
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');
  const area = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
  area.setAttribute('points', '0,' + height + ' ' + points.join(' ') + ' ' + width + ',' + height);
  area.setAttribute('class', 'spark-area');
  const line = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
  line.setAttribute('points', points.join(' '));
  line.setAttribute('class', 'spark-line');
  const dot = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  dot.setAttribute('cx', lastPt[0]);
  dot.setAttribute('cy', lastPt[1]);
  dot.setAttribute('r', isFeature ? '3.4' : '2.8');
  dot.setAttribute('class', 'spark-dot');
  svg.append(area, line, dot);
  const wrap = element('span', null, 'sparkwrap');
  const head = element('span', null, 'sparkhead');
  head.append(element('span', label, 'sparklabel'), element('b', latestLabel, 'sparkval num'));
  wrap.append(head, svg);
  return wrap;
}

function anchorFor(person, className) {
  const internal = Boolean(person.profile_id);
  const href = internal ? profileURL(person.profile_id) + '#s-news' : (person.why_url || person.external || '');
  const node = link(null, href, className);
  node.setAttribute('aria-label', [person.name, person.category_kr || '', internal ? '왜 지금 · 최신 보도 열기' : '관련 기사 열기'].filter(Boolean).join(' '));
  if (!internal) { node.target = '_blank'; node.rel = 'noopener'; }
  return node;
}

function goLabel(person) {
  const go = element('span', null, 'go');
  go.append(document.createTextNode(person.profile_id ? '왜 지금' : '기사'), icon(person.profile_id ? 'arrow' : 'external', 12));
  return go;
}

function leadCard(person, index, trendMap) {
  const feature = index === 0;
  const tp = trendMap.get(person.profile_id) || trendMap.get(person.name) || null;
  const card = anchorFor(person, (feature ? 'lead lead-feature ' : 'lead lead-brief ') + 'c-' + (person.category || 'public'));
  const photo = element('span', null, 'lead-photo');
  photo.append(portrait(person), element('span', person.category_kr || '인물', 'fieldchip'));

  const body = element('span', null, 'lead-body');
  const topRow = element('span', null, 'lead-top-row');
  topRow.append(element('span', String(index + 1).padStart(2, '0') + ' · ' + (person.category_kr || '인물'), 'lead-rank'));
  if (tp) {
    const rate = String(tp.change_rate || '').replace(/^[+-]/, '');
    const delta = tp.change_dir === 'up' ? '▲' + rate : tp.change_dir === 'down' ? '▼' + rate : (tp.change_rate || '신규');
    topRow.append(element('span', '화제지수 ' + tp.trend_score + ' · ' + delta, 'lead-delta num'));
  }
  body.append(topRow);

  const head = element('span', null, 'lead-head');
  head.append(element('b', person.name), element('span', person.role || '', 'role'));
  const why = element('span', null, 'why');
  why.append(element('i', '왜 지금', 'why-tag'), document.createTextNode(' ' + (person.why || '')));
  body.append(head, why);

  const foot = element('span', null, 'lead-foot');
  const stats = element('span', null, 'stats num');
  stats.append(element('b', count(person.headlines)), ' 헤드라인 · ', element('b', count(person.outlets)), ' 언론사');
  if (tp && tp.articles_7d) stats.append(' · 최근 7일 ', element('b', count(tp.articles_7d)), '건');
  foot.append(stats, element('span', [person.press, clock(person.at)].filter(Boolean).join(' · '), 'press'), goLabel(person));
  body.append(foot);

  const line = spark(person.history, tp, feature);
  if (line) body.append(line);

  if ((person.tags || []).length) {
    const tags = element('span', null, 'tags');
    tags.replaceChildren(...person.tags.slice(0, feature ? 4 : 2).map((tag) => element('span', '# ' + tag, 'tag')));
    body.append(tags);
  }

  card.append(photo, body);
  const li = element('li', null, 'lead-item');
  li.append(card);
  return li;
}

function stripCard(person, index) {
  const card = anchorFor(person, 'mini ' + 'c-' + (person.category || 'public'));
  const copy = element('span', null, 'mini-copy');
  const top = element('span', null, 'mini-top');
  top.append(element('span', String(index + 1).padStart(2, '0'), 'ord'), element('b', person.name));
  copy.append(top, element('span', person.role || '', 'role'));
  copy.append(element('span', person.why || '', 'mini-why'));
  const meta = element('span', null, 'mini-meta');
  meta.append(element('b', count(person.headlines)), '건 · ', count(person.outlets), '곳');
  if (person.press) meta.append(' · ' + person.press);
  copy.append(meta);
  card.append(avatar(person.name, person.photo_url), copy);
  const li = element('li', null, 'mini-item');
  li.append(card);
  return li;
}

function fieldTabs(fields, panels, root) {
  const tabs = root.querySelector('#spot-tabs');
  const buttons = [];
  let current = 0;
  const select = (index, focus) => {
    current = index;
    buttons.forEach((button, position) => {
      const on = position === index;
      button.setAttribute('aria-selected', String(on));
      button.tabIndex = on ? 0 : -1;
      if (on && focus) button.focus();
    });
    [...panels.children].forEach((panel, position) => { panel.hidden = position !== index; });
  };
  fields.forEach((field, index) => {
    const button = element('button', null, 'tab');
    button.type = 'button';
    button.setAttribute('role', 'tab');
    button.id = 'spot-tab-' + field.code;
    button.setAttribute('aria-controls', 'spot-panel-' + field.code);
    button.append(document.createTextNode(field.kr), element('span', count(field.people.length), 'c'));
    button.addEventListener('click', () => select(index, false));
    button.addEventListener('keydown', (event) => {
      const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (step) { event.preventDefault(); select((index + step + fields.length) % fields.length, true); }
      else if (event.key === 'Home' || event.key === 'End') { event.preventDefault(); select(event.key === 'Home' ? 0 : fields.length - 1, true); }
    });
    buttons.push(button);
    tabs.append(button);
    const panel = element('div', null, 'panel');
    panel.setAttribute('role', 'tabpanel');
    panel.id = 'spot-panel-' + field.code;
    panel.setAttribute('aria-labelledby', button.id);
    const strip = element('ul', null, 'strip');
    strip.append(...field.people.map(stripCard));
    panel.append(strip);
    panels.append(panel);
  });
  select(0, false);
}

export async function renderSpotlight(trendingData) {
  const root = document.getElementById('spot');
  if (!root) return null;
  let data;
  try { data = await getJSON('data/spotlight.json'); } catch { return null; }
  if (!data || !Array.isArray(data.leads) || !data.leads.length) {
    const meta = root.querySelector('#spot-meta');
    if (meta) meta.textContent = '오늘 수집된 스포트라이트가 아직 없습니다. 뉴스 수집이 끝나면 여기에 표시됩니다. 인물 이름으로 바로 검색할 수도 있습니다.';
    root.hidden = false;
    return null;
  }
  const trendMap = new Map();
  for (const p of (trendingData?.people || [])) {
    if (p.id) trendMap.set(p.id, p);
    if (p.name) trendMap.set(p.name, p);
  }
  const news = data.news || {};
  const collected = new Date(news.updated_at || news.date || '');
  const dateKey = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul' });
  const dated = Number.isFinite(collected.valueOf());
  const now = new Date();
  const fresh = dated && !data.stale && dateKey.format(collected) === dateKey.format(now);
  const meta = root.querySelector('#spot-meta');
  const lines = [];
  root.querySelector('#spot-heading').textContent = fresh ? '오늘 가장 많이 언급된 인물' : '최근 보도 인물';
  const kicker = root.querySelector('#spot-kicker');
  if (kicker && !fresh) kicker.textContent = '스포트라이트 보관본';
  if (news.headlines) {
    const counted = element('span', null, 'counted');
    counted.append(fresh ? '오늘 헤드라인 ' : '수집분 헤드라인 ', element('b', count(news.headlines)), '건에서 이름이 확인된 ', element('b', count(data.people) + '명'));
    lines.push(counted);
  }
  if (dated) {
    const hours = Math.max(0, Math.floor((now - collected) / 3600000));
    const elapsed = hours >= 24 ? Math.floor(hours / 24) + '일 전' : hours ? hours + '시간 전' : '1시간 이내';
    const when = element('span', null, 'when');
    when.append(element('b', stamp(news.updated_at || news.date)), ' 수집 · ' + elapsed);
    if (data.stale) when.append(element('span', ' · 마지막 저장본', 'stale'));
    lines.push(when);
  }
  meta.replaceChildren(...lines);
  root.querySelector('#spot-leads').replaceChildren(...data.leads.map((person, index) => leadCard(person, index, trendMap)));
  const panels = root.querySelector('#spot-panels');
  panels.replaceChildren();
  const fields = (data.fields || []).filter((field) => field.people && field.people.length);
  const fieldbar = root.querySelector('.fieldbar');
  if (fields.length) fieldTabs(fields, panels, root);
  else if (fieldbar) fieldbar.hidden = true;
  const note = root.querySelector('#spot-note');
  const home = news.url || 'https://pyw31337.github.io/news/';
  const out = document.createDocumentFragment();
  const source = link(news.label || '렛츠뉴스', home, 'note-link');
  source.target = '_blank';
  source.rel = 'noopener';
  const explain = document.createElement('span');
  explain.className = 'note-text';
  explain.append(infoTip('‘왜 지금’은 수집된 기사 제목입니다. 분야별 목록은 헤드라인 수에 매체 수의 두 배를 더한 값으로 정렬합니다. 대표 카드에는 서로 다른 분야와 이슈를 우선 표시합니다. 출처 · ' + (news.label || '렛츠뉴스'), '왜 지금'));
  out.append(source, ' ', explain, icon('external', 11));
  note.replaceChildren(out);
  root.hidden = false;
  root.dataset.state = 'ready';
  return data;
}
