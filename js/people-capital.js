/* Capital — DART executive filings, with no invented valuation.
   The build publishes only company, role, basis date and receipt link, plus the
   profiles whose identity matched. Percentages and amounts are absent because
   they are not collected yet, and the page says so. */
import {
  avatar, bindPullDoc, consumeLoginFragment, element, getJSON, icon, infoTip, ldsDate, link, loadSite, profileURL, refreshBlur, renderAccount, rollNumbers, rollTo, skel, skelList, sourceLink
} from './people-common.js';

const byId = (id) => document.getElementById(id);
const num = (value) => Number(value || 0).toLocaleString('ko-KR');
const PAGE = 12;
const dOnly = (v) => (v ? ldsDate(v, { dateOnly: true }) : '');
let data = null;
let filtered = [];
let shown = PAGE;
let holders = [];
let holdShown = PAGE;
let holdingCompanies = [];
let companyShown = PAGE;

function won(value) {
  const amount = Number(value || 0);
  if (!amount) return '—';
  if (amount >= 1e12) {
    const jo = amount / 1e12;
    return (jo >= 10 ? Math.round(jo).toLocaleString('ko-KR') : jo.toFixed(1)) + '조 원';
  }
  if (amount >= 1e8) {
    const eok = amount / 1e8;
    return (eok >= 10 ? Math.round(eok).toLocaleString('ko-KR') : eok.toFixed(1)) + '억 원';
  }
  if (amount >= 1e4) return Math.round(amount / 1e4).toLocaleString('ko-KR') + '만 원';
  return num(amount) + '원';
}

function shares(value) {
  const amount = Number(value || 0);
  if (!amount) return '—';
  if (amount >= 1e8) return (amount / 1e8).toFixed(1) + '억 주';
  if (amount >= 1e4) return Math.round(amount / 1e4).toLocaleString('ko-KR') + '만 주';
  return num(amount) + '주';
}

function rate(value) {
  const amount = Number(value || 0);
  if (!amount) return '—';
  if (amount < 0.01) return '0.01% 미만';
  return amount.toFixed(2) + '%';
}

function dartLink(receipt, label) {
  if (!receipt) return null;
  const anchor = link(label, 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=' + receipt, 'cap-source');
  anchor.target = '_blank';
  anchor.rel = 'noopener';
  anchor.append(icon('external', 12));
  return anchor;
}

// 회사 이름 왼쪽의 로고. 로고가 없거나 불러오지 못하면 이름 첫 글자 모노그램이 남는다.
function coLogo(name, logo, size, logo2) {
  const box = element('span', null, 'co-logo' + (size ? ' ' + size : ''));
  box.setAttribute('aria-hidden', 'true');
  box.append(element('span', (name || '?').trim().slice(0, 1), 'ini'));
  if (logo) {
    const img = element('img');
    img.src = logo;
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.referrerPolicy = 'no-referrer';
    // 주 이미지가 안 열리면 대체 이미지를, 그것도 안 되면 첫 글자 표시만 남긴다.
    img.addEventListener('error', () => {
      if (logo2 && img.src !== logo2) {
        img.src = logo2;
      } else {
        img.remove();
      }
    });
    box.append(img);
  }
  return box;
}

function coTitle(name, logo, logo2) {
  const h3 = element('h3', null, 'co-title');
  h3.append(coLogo(name, logo, '', logo2), element('span', name));
  return h3;
}

function roleLine(roles) {
  return (roles || []).map(([role, count]) => `${role} ${num(count)}`).join(' · ');
}

function companyRow(company) {
  const row = element('article', null, 'cap-row');
  const head = element('div', null, 'cap-co');
  head.append(coTitle(company.name, company.logo, company.logo2), element('p', roleLine(company.roles), 'roleline'));
  const corp = company.corporation || null;
  if (corp && corp.holders) {
    head.append(element('p',
      `지분 보유 ${num(corp.holders)}명 · 최대 지분율 ${rate(Math.max(...(corp.top || []).map((h) => h.rate), 0))}`,
      'cap-holdline'));
  }
  const meta = element('div', null, 'cap-meta num');
  meta.append(element('b', num(company.records) + '건'), element('span', company.latest ? '최근 ' + dOnly(company.latest) : '기준일 미상'));
  const sources = element('div', null, 'cap-src');
  for (const source of (company.sources || []).slice(-1)) {
    const anchor = sourceLink('DART 원문' + (source.basis_date ? ' · ' + dOnly(source.basis_date) : ''), source.url, 'cap-source');
    if (anchor) {
      anchor.target = '_blank';
      anchor.rel = 'noopener';
      anchor.append(icon('external', 12));
      sources.append(anchor);
    }
  }
  const details = element('details', null, 'cap-people');
  const summary = element('summary');
  summary.append(`명단 ${company.people.length}명`, element('span', '이름·직책 · 결산기준일', 'quiet'));
  const list = element('ul');
  for (const person of company.people) {
    const item = element('li');
    if (person.id) {
      const anchor = link(null, profileURL(person.id), 'cap-name');
      anchor.append(avatar(person.name, '', 'avatar'), element('b', person.name));
      item.append(anchor);
    } else {
      item.append(element('b', person.name, 'cap-name plain'));
    }
    item.append(element('span', [person.role, dOnly(person.basis_date)].filter(Boolean).join(' · '), 'quiet'));
    list.append(item);
  }
  details.append(summary, list);
  if (corp && (corp.top || []).length) {
    const holdBox = element('div', null, 'cap-holds');
    holdBox.append(element('p', `보유 보고 · 종가 ${corp.price_date ? dOnly(corp.price_date) : '기준일 미상'}`, 'cap-holds-head'));
    for (const holder of corp.top) {
      const line = element('div', null, 'cap-hold-line');
      if (holder.id) {
        const anchor = link(null, profileURL(holder.id), 'cap-name');
        anchor.append(avatar(holder.name, holder.photo, 'avatar'), element('b', holder.name));
        line.append(anchor);
      } else {
        line.append(element('b', holder.name, 'cap-name plain'));
      }
      line.append(element('span', [holder.role, rate(holder.rate), shares(holder.shares), won(holder.value)]
        .filter((value) => value && value !== '—').join(' · '), 'cap-hold-nums'));
      const source = dartLink(holder.receipt, '원문');
      if (source) line.append(source);
      holdBox.append(line);
    }
    details.append(holdBox);
  }
  row.append(head, meta, sources, details);
  return row;
}

function paintList() {
  const list = byId('cap-list');
  list.replaceChildren(...filtered.slice(0, shown).map(companyRow));
  if (!filtered.length) list.append(element('p', '조건에 맞는 기업이나 임원이 없습니다.', 'quiet'));
  rollTo(byId('cap-count'), `${num(filtered.length)}곳 · 공시 ${num(filtered.reduce((sum, row) => sum + row.records, 0))}건`);
  refreshBlur(list);
  const more = byId('cap-more');
  more.hidden = filtered.length <= shown;
  more.textContent = `기업 더 보기 (${num(Math.max(filtered.length - shown, 0))}곳)`;
}

function applyFilter() {
  const query = byId('cap-query').value.trim().toLowerCase();
  shown = PAGE;
  filtered = !query ? data.companies : data.companies.filter((company) =>
    company.name.toLowerCase().includes(query) ||
    company.people.some((person) => person.name.toLowerCase().includes(query))
  );
  paintList();
}

function paintTotals() {
  const totals = data.totals || {};
  const box = byId('cap-totals');
  const cell = (value, label, note) => {
    const div = element('div');
    const b = element('b', value, 'num');
    b.setAttribute('data-roll', String(value)); // §32-5 숫자 굴리기
    div.append(b, element('span', label));
    if (note) div.append(element('span', note, 'stat-note'));
    return div;
  };
  box.replaceChildren(
    cell(num(totals.companies) + '곳', '공시 기업', '임원 현황 보고서'),
    cell(num(totals.holding_companies) + '곳', '지분 보고 기업', '소유상황·대량보유'),
    cell(num(totals.holders) + '명', '지분 보유자', '보고서 기준'),
    cell(won(totals.value_krw), '평가액 합계', totals.price_date ? '상위 보유자 · 종가 ' + dOnly(totals.price_date) : '상위 보유자 기준')
  );
  rollNumbers(box);
  /* 직책 분포만 문장으로 남기고, 기준일·출처·평가 방식은 (i) 뒤로 옮긴다. */
  const roleLine = (data.roles || []).length
    ? '직책 분포 ' + data.roles.slice(0, 5).map(([role, count]) => `${role} ${num(count)}`).join(' · ')
    : '';
  byId('cap-method').textContent = roleLine;
  /* 데이터 기준·평가 방식 (i): 결산기준일·접수일 기준과 추정치라는 점을 함께 둔다. */
  const basis = totals.basis_latest ? `데이터 기준: 최근 결산기준일 ${dOnly(totals.basis_latest)}. ` : '';
  byId('cap-note').remove(); byId('capital-heading').append(' ', infoTip(
    basis + '임원 현황은 결산기준일, 보유 보고는 보고서 접수일 기준입니다. 오늘 기준의 실시간 지분이 아닙니다. ' +
    '지분율은 보고서의 보유비율, 평가액은 보유주식 수 × 마지막 체결가로 계산한 추정치이며, 공시된 금액이 아닙니다.',
    '지분 데이터 기준'
  ));
  byId('cap-summary').hidden = false;
}

function holderRow(row, index) {
  const item = element('li', null, 'cap-hold-row');
  item.append(element('span', String(index + 1).padStart(2, '0'), 'cap-hold-rank num'));
  const copy = element('div', null, 'cap-hold-copy');
  if (row.id) {
    const anchor = link(null, profileURL(row.id), 'cap-name');
    anchor.append(avatar(row.name, row.photo, 'avatar'), element('b', row.name));
    copy.append(anchor);
  } else {
    copy.append(element('b', row.name, 'cap-name plain'));
  }
  const org = element('span', null, 'cap-hold-org');
  if (row.company) org.append(coLogo(row.company, row.logo, 'sm', row.logo2));
  org.append(element('span', [row.company, row.role].filter(Boolean).join(' · ')));
  copy.append(org);
  const nums = element('div', null, 'cap-hold-stats num');
  nums.append(element('b', won(row.value), 'cap-value'), element('b', rate(row.rate), 'cap-rate'),
    element('span', shares(row.shares)));
  item.append(copy, nums);
  const source = dartLink(row.receipt, '원문');
  if (source) item.append(source);
  return item;
}

function paintHoldings() {
  const list = byId('cap-hold-top');
  const rows = holders.slice(0, holdShown);
  list.replaceChildren(...rows.map(holderRow));
  if (!rows.length) list.append(element('li', '조건에 맞는 지분 기록이 없습니다.', 'quiet'));
  rollTo(byId('hold-count'), `${num(holders.length)}명 · 평가액 ${won(holders.reduce((sum, row) => sum + row.value, 0))}`);
  refreshBlur(list);
  const more = byId('hold-more');
  more.hidden = holders.length <= holdShown;
  more.textContent = `지분 보유자 더 보기 (${num(Math.max(holders.length - holdShown, 0))}명)`;
}

function holdingCompanyRow(company) {
  const row = element('article', null, 'cap-row cap-holdco');
  const head = element('div', null, 'cap-co');
  head.append(coTitle(company.name, company.logo, company.logo2),
    element('p', [company.stock_code ? '종목 ' + company.stock_code : '',
      company.price ? '종가 ' + num(company.price) + '원' : ''].filter(Boolean).join(' · '), 'roleline'));
  const meta = element('div', null, 'cap-meta num');
  meta.append(element('b', num(company.holders) + '명'), element('span', '최대 ' + rate(company.max_rate)));
  const sources = element('div', null, 'cap-src');
  const first = (company.top || []).find((holder) => holder.receipt);
  const source = first ? dartLink(first.receipt, 'DART 원문' + (company.price_date ? ' · ' + dOnly(company.price_date) : '')) : null;
  if (source) sources.append(source);
  const details = element('details', null, 'cap-people');
  const summary = element('summary');
  summary.append(`상위 ${num((company.top || []).length)}명 보기`, element('span', '지분율 · 주식 수 · 평가액', 'quiet'));
  const list = element('ul');
  for (const holder of company.top || []) {
    const item = element('li');
    if (holder.id) {
      const anchor = link(null, profileURL(holder.id), 'cap-name');
      anchor.append(avatar(holder.name, holder.photo, 'avatar'), element('b', holder.name));
      item.append(anchor);
    } else {
      item.append(element('b', holder.name, 'cap-name plain'));
    }
    item.append(element('span', [holder.role, rate(holder.rate), shares(holder.shares), won(holder.value)]
      .filter((value) => value && value !== '—').join(' · '), 'quiet'));
    list.append(item);
  }
  details.append(summary, list);
  row.append(head, meta, sources, details);
  return row;
}

function paintHoldingCompanies() {
  const list = byId('cap-hold-companies');
  list.replaceChildren(...holdingCompanies.slice(0, companyShown).map(holdingCompanyRow));
  if (!holdingCompanies.length) list.append(element('p', '조건에 맞는 기업이 없습니다.', 'quiet'));
  const more = byId('hold-co-more');
  more.hidden = holdingCompanies.length <= companyShown;
  more.textContent = `기업 더 보기 (${num(Math.max(holdingCompanies.length - companyShown, 0))}곳)`;
}

function applyHoldingFilter() {
  const query = (byId('hold-query').value || '').trim().toLowerCase();
  holdShown = PAGE;
  companyShown = PAGE;
  const all = (data.holdings || {}).top || [];
  const allCompanies = (data.holdings || {}).companies || [];
  holders = !query ? all : all.filter((row) =>
    (row.name || '').toLowerCase().includes(query) || (row.company || '').toLowerCase().includes(query));
  holdingCompanies = !query ? allCompanies : allCompanies.filter((row) =>
    (row.name || '').toLowerCase().includes(query) ||
    (row.top || []).some((holder) => (holder.name || '').toLowerCase().includes(query)));
  paintHoldings();
  paintHoldingCompanies();
}

function paintLinked() {
  const list = byId('cap-linked');
  if (!data.linked.length) {
    list.append(element('li', '아직 프로필과 일치한 공시가 없습니다.', 'quiet'));
    return;
  }
  for (const row of data.linked) {
    const li = element('li', null, 'cap-person ' + 'c-' + (row.category || 'business'));
    const anchor = link(null, profileURL(row.id), 'cap-person-link');
    anchor.append(avatar(row.name, row.photo, 'avatar cap-avatar'));
    const copy = element('span', null, 'cap-person-copy');
    copy.append(element('b', row.name), element('span', [row.company, row.role].filter(Boolean).join(' · '), 'quiet'));
    anchor.append(copy);
    li.append(anchor);
    const source = sourceLink('DART 원문', row.source_url, 'cap-source');
    if (source) {
      source.target = '_blank';
      source.rel = 'noopener';
      li.append(source, element('span', dOnly(row.basis_date), 'quiet num'));
    }
    list.append(li);
  }
}

function paintLegal() {
  const legal = data.legal || {};
  const box = byId('cap-legal');
  if (!box) return;
  const first = element('div');
  first.append(element('b', num(legal.profiles), 'bignum-sm num'), element('span', '법조·사법 분야 공개 인물'));
  const second = element('div');
  second.append(element('b', num(legal.judges), 'bignum-sm num'), element('span', '판사·검사 경력이 기록된 사람'));
  const links = element('p', null, 'cap-legal-links');
  links.append(link('‘판사’로 찾기', 'people.html?' + new URLSearchParams({ q: '판사' }), 'inline-link'), ' · ',
    link('‘검사’로 찾기', 'people.html?' + new URLSearchParams({ q: '검사' }), 'inline-link'));
  box.append(first, second, links);
}

/* ── 전관·이동 경로 ─────────────────────────────────────────── */
let career = null;
let careerShown = 16;
const careerFilter = { path: '', firm: '', query: '' };
const PATHS = ['판사→로펌', '검사→로펌', '법무부→로펌', '법조→사외이사', '관료→사외이사', '법조→정계'];

function careerPeople() {
  if (!career) return [];
  const query = careerFilter.query.toLowerCase();
  return (career.people || []).filter((row) => {
    if (careerFilter.path && !(row.paths || []).includes(careerFilter.path)) return false;
    if (careerFilter.firm && !(row.firms || []).includes(careerFilter.firm)) return false;
    if (!query) return true;
    return [row.name, ...(row.firms || []), row.cohort, ...(row.corporate || []), row.path]
      .join(' ').toLowerCase().includes(query);
  });
}

function careerPersonRow(row) {
  const li = element('li', null, 'career-person');
  const anchor = link(null, profileURL(row.id), 'career-person-link');
  anchor.append(avatar(row.name, row.photo, 'avatar career-avatar'));
  const copy = element('span', null, 'career-copy');
  const head = element('span', null, 'career-head');
  head.append(element('b', row.name));
  if (row.cohort) head.append(element('em', row.cohort, 'career-cohort'));
  copy.append(head, element('span', [row.path, (row.firms || []).join(' · ')].filter(Boolean).join(' → '), 'career-line'));
  anchor.append(copy);
  li.append(anchor);
  if ((row.office || []).length || (row.corporate || []).length) {
    li.append(element('span', [...(row.office || []), ...(row.corporate || [])].join(' · '), 'career-extra'));
  }
  const source = sourceLink('근거', row.source, 'cap-source');
  if (source) {
    source.target = '_blank';
    source.rel = 'noopener';
    li.append(source);
  }
  return li;
}

function paintCareerList() {
  const list = byId('career-list');
  if (!list) return;
  const rows = careerPeople();
  list.replaceChildren(...rows.slice(0, careerShown).map(careerPersonRow));
  if (!rows.length) list.append(element('li', '조건에 맞는 이동 경로가 없습니다.', 'quiet'));
  byId('career-count').textContent = num(rows.length) + '명';
  const more = byId('career-more');
  more.hidden = rows.length <= careerShown;
  more.textContent = `더 보기 (${num(Math.max(rows.length - careerShown, 0))}명)`;
}

function paintCareerPaths() {
  const box = byId('career-paths');
  if (!box) return;
  box.replaceChildren();
  const counts = Object.fromEntries((career.paths || []).map((row) => [row.key, row.count]));
  for (const path of PATHS) {
    if (!counts[path]) continue;
    const button = element('button', null, 'chip');
    button.type = 'button';
    button.setAttribute('aria-pressed', String(careerFilter.path === path));
    button.append(document.createTextNode(path), element('span', num(counts[path] || 0), 'c'));
    button.disabled = !counts[path];
    button.addEventListener('click', () => {
      careerFilter.path = careerFilter.path === path ? '' : path;
      careerShown = 16;
      paintCareerPaths(); paintCareerFirms(); paintCareerList();
    });
    box.append(button);
  }
}

function paintCareerFirms() {
  const box = byId('career-firms');
  if (!box) return;
  box.replaceChildren();
  const firms = (career.firms || []).filter((row) => row.count >= 1).slice(0, 12);
  const max = Math.max(...firms.map((row) => row.count), 1);
  for (const firm of firms) {
    const row = element('button', null, 'career-firm');
    row.type = 'button';
    row.setAttribute('aria-pressed', String(careerFilter.firm === firm.name));
    const label = element('span', null, 'career-firm-name');
    label.append(element('b', firm.name), element('span', `${num(firm.count)}명 · 판사 ${num(firm.judge)} · 검사 ${num(firm.prosecutor)}`, 'quiet'));
    const bar = element('span', null, 'career-bar');
    bar.style.setProperty('--w', Math.round((firm.count / max) * 100) + '%');
    row.append(label, bar);
    row.addEventListener('click', () => {
      careerFilter.firm = careerFilter.firm === firm.name ? '' : firm.name;
      careerShown = 16;
      paintCareerFirms(); paintCareerList();
    });
    box.append(row);
  }
}

function paintCareerTotals() {
  const box = byId('career-totals');
  if (!box) return;
  const totals = career.totals || {};
  const withFirm = totals.people_with_firms ?? (career.people || []).filter((row) => (row.firms || []).length).length;
  const items = [
    [num(withFirm), '판·검사·법무부 출신 로펌 소속', '경력 항목에 소속을 밝힌 사람'],
    [num(totals.firm_linked), '로펌 소속 기록', `로펌 ${num(totals.firms)}곳`],
    [num(totals.corporate_linked), '기업 사외이사·감사 기록', `기업 ${num(totals.companies)}곳`],
    [num((totals.by_path || {})['법조→정계'] || 0), '법조 출신 정치인', '국회의원 경력이 함께 확인된 사람'],
  ];
  box.replaceChildren(...items.map(([value, label, note]) => {
    const cell = element('div');
    const b = element('b', value, 'num');
    b.setAttribute('data-roll', String(value));
    cell.append(b, element('span', label), element('span', note, 'stat-note'));
    return cell;
  }));
  rollNumbers(box);
}

function paintCareers() {
  if (!career) return;
  paintCareerTotals(); paintCareerPaths(); paintCareerFirms(); paintCareerList();
}

async function init() {
  consumeLoginFragment();
  renderAccount(byId('account'));
  /* §32-6 뼈대 먼저 보이기 */
  byId('cap-hold-top').innerHTML = skelList(4);
  byId('cap-hold-companies').innerHTML = skel(3, { title: false });
  byId('cap-list').innerHTML = skel(3, { title: false });
  /* §32-7 당기면 늘어나기 */
  bindPullDoc(() => location.reload());
  try {
    const [, capital, careers] = await Promise.all([
      loadSite(), getJSON('data/capital.json'), getJSON('data/careers.json').catch(() => null)
    ]);
    data = capital;
    filtered = data.companies;
    holders = (data.holdings || {}).top || [];
    holdingCompanies = (data.holdings || {}).companies || [];
    paintTotals();
    paintList();
    paintHoldings();
    paintHoldingCompanies();
    paintLinked();
    if (careers) {
      career = careers;
      const params = new URLSearchParams(location.search);
      careerFilter.firm = params.get('firm') || '';
      careerFilter.path = params.get('path') || '';
      const query = params.get('q') || '';
      if (query) { careerFilter.query = query; byId('career-query').value = query; }
      paintCareers();
      byId('career-query').addEventListener('input', (event) => {
        careerFilter.query = event.target.value.trim();
        careerShown = 16;
        paintCareerList();
      });
      byId('career-more').addEventListener('click', () => {
        careerShown += 24;
        paintCareerList();
      });
    }
    paintLegal();
    byId('cap-query').addEventListener('input', applyFilter);
    byId('hold-query').addEventListener('input', applyHoldingFilter);
    byId('hold-more').addEventListener('click', () => {
      holdShown += PAGE;
      paintHoldings();
    });
    byId('hold-co-more').addEventListener('click', () => {
      companyShown += PAGE;
      paintHoldingCompanies();
    });
    byId('cap-more').addEventListener('click', () => {
      shown += PAGE;
      paintList();
    });
  } catch {
    byId('cap-list').replaceChildren(element('p', '공시 데이터를 불러오지 못했습니다. 새로고침해 주세요.'));
    byId('cap-note').textContent = '공시 데이터를 불러오지 못했습니다.';
  }
}

init();
