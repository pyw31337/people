/* 기업·단체 디렉터리 — 인물 소속 기록에서 만든 조직 색인(data/orgs/index.json)을 읽는다. */
import { bindPullDoc, element, getJSON, infoTip, ldsDate, link, monogram, normalize, rollTo, shakeEl, skelList } from './people-common.js';

const byId = (id) => document.getElementById(id);
const PAGE = 60;
const state = { q: '', type: '', page: 1 };
let data = null;

const TYPE_LABEL = {
  agency: '소속사·제작사', broadcast: '방송·언론', company: '기업', public: '공공·기관', party: '정당',
  school: '학교', sports: '스포츠단체', law: '법무법인', hospital: '병원', group: '단체'
};

const squash = (value) => normalize(value).replace(/\s+/g, '');

function orgURL(id) {
  return 'org.html?' + new URLSearchParams({ id });
}

function matches(org) {
  if (state.type && org.type !== state.type) return false;
  if (!state.q) return true;
  const needle = squash(state.q);
  return squash(org.name).includes(needle) || squash(org.aka || '').includes(needle)
    || squash(org.summary || '').includes(needle)
    || String(org.stock_code || '').includes(needle);
}

let typesExpanded = false;
function renderTypes() {
  const wrap = byId('org-types');
  const counts = data.types || {};
  const chips = [['', '전체'], ...Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .map(([type]) => [type, TYPE_LABEL[type] || type])];
  /* LDS §23.1·§23.4 — 칩에 개수는 쓰지 않고, 8개를 넘으면 주요 항목만 보이고 나머지는 더 보기로 접는다 */
  const LIMIT = 8;
  let visible = typesExpanded ? chips : chips.slice(0, LIMIT);
  if (!typesExpanded && state.type && !visible.some(([t]) => t === state.type)) {
    visible = [...visible, chips.find(([t]) => t === state.type)].filter(Boolean);
  }
  wrap.replaceChildren();
  const totalOrgs = Object.values(counts).reduce((a, b) => a + (Number(b) || 0), 0);
  for (const [type, label] of visible) {
    const chip = element('button', null, 'chip');
    chip.type = 'button';
    chip.dataset.type = type;
    chip.dataset.count = String(type ? (counts[type] || 0) : totalOrgs);
    chip.setAttribute('aria-pressed', String(state.type === type));
    chip.append(document.createTextNode(label));
    chip.addEventListener('click', () => {
      state.type = state.type === type && type ? '' : type;
      state.page = 1;
      syncURL();
      render();
    });
    wrap.append(chip);
  }
  if (chips.length > LIMIT) {
    const more = element('button', typesExpanded ? '접기' : `더 보기 (${chips.length - LIMIT})`, 'chip chip-more');
    more.type = 'button';
    more.setAttribute('aria-expanded', String(typesExpanded));
    more.addEventListener('click', () => { typesExpanded = !typesExpanded; renderTypes(); });
    wrap.append(more);
  }
}

function renderList() {
  const list = byId('org-list');
  const rows = (data.orgs || []).filter(matches);
  const shown = rows.slice(0, state.page * PAGE);
  list.replaceChildren();
  for (const org of shown) {
    const li = element('li', null, 'org-row');
    const logo = link(null, orgURL(org.id), 'org-logo');
    logo.setAttribute('aria-hidden', 'true');
    logo.tabIndex = -1;
    logo.append(element('span', monogram(org.name), 'ini'));
    if (org.logo) {
      const img = element('img');
      img.src = org.logo;
      img.alt = '';
      img.loading = 'lazy';
      img.decoding = 'async';
      img.addEventListener('error', () => img.remove(), { once: true });
      logo.append(img);
    }
    const body = element('div', null, 'org-body');
    body.append(link(org.name, orgURL(org.id), 'org-name'));
    const meta = [TYPE_LABEL[org.type] || org.type_kr || '단체', org.count ? `소속 인물 ${org.count.toLocaleString('ko-KR')}명` : '',
      org.stock_code ? `DART ${org.stock_code}` : ''].filter(Boolean).join(' · ');
    body.append(element('span', meta, 'org-sub'));
    if (org.summary) body.append(element('p', org.summary, 'org-sum'));
    li.append(logo, body);
    list.append(li);
  }
  byId('org-empty').hidden = rows.length > 0;
  rollTo(byId('org-count'), (data.total || 0).toLocaleString('ko-KR'));
  byId('org-note').textContent = state.q || state.type
    ? `${rows.length.toLocaleString('ko-KR')}곳이 조건에 맞습니다 · 전체 ${(data.total || 0).toLocaleString('ko-KR')}곳`
    : `전체 ${(data.total || 0).toLocaleString('ko-KR')}곳 · 소속 인물 수가 많은 순`;
  const more = byId('org-more');
  more.hidden = rows.length <= shown.length;
  more.textContent = `더 보기 (${Math.min(PAGE, rows.length - shown.length)}곳)`;
}

function render() {
  if (!data) return;
  renderTypes();
  renderList();
  const q = byId('org-query');
  q.value = state.q;
  byId('org-search').classList.toggle('has-value', Boolean(state.q));
}

function syncURL() {
  const params = new URLSearchParams();
  if (state.q) params.set('q', state.q);
  if (state.type) params.set('type', state.type);
  const query = params.toString();
  history.replaceState(null, '', 'orgs.html' + (query ? '?' + query : ''));
}

function start() {
  const params = new URLSearchParams(location.search);
  state.q = params.get('q') || '';
  state.type = params.get('type') || '';
  const input = byId('org-query');
  let timer = 0;
  input.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      state.q = input.value.trim();
      state.page = 1;
      syncURL();
      renderList();
    }, 120);
  });
  byId('org-search').addEventListener('submit', (event) => {
    event.preventDefault();
    if (!input.value.trim() && !state.q) {
      /* §32-4 흔들어 알리기 — 빈 검색어 */
      shakeEl(byId('org-search'));
      input.focus();
      return;
    }
    state.q = input.value.trim();
    state.page = 1;
    syncURL();
    renderList();
  });
  byId('clear-org-query').addEventListener('click', () => {
    input.value = '';
    state.q = '';
    state.page = 1;
    syncURL();
    renderList();
    input.focus();
  });
  byId('org-more').addEventListener('click', () => {
    state.page += 1;
    renderList();
  });

  /* §32-6 뼈대 먼저 보이기 · §32-7 당기면 늘어나기 */
  byId('org-list').innerHTML = skelList(4);
  bindPullDoc(() => location.reload());
  getJSON('data/orgs/index.json').then((rows) => {
    data = rows;
    byId('org-scope').remove(); byId('orgs-heading').append(' ', infoTip(
      rows.updated ? '데이터 기준 ' + ldsDate(rows.updated, { dateOnly: true }) : '데이터 기준일을 확인할 수 없습니다.', '데이터 기준일'));
    render();
  }).catch(() => {
    byId('org-scope').textContent = '기업·단체 목록을 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요.';
  });
}

start();
