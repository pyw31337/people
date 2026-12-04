/* Capital — DART executive filings, with no invented valuation.
   The build publishes only company, role, basis date and receipt link, plus the
   profiles whose identity matched. Percentages and amounts are absent because
   they are not collected yet, and the page says so. */
import {
  avatar, consumeLoginFragment, element, getJSON, icon, link, loadSite, profileURL, renderAccount, sourceLink
} from './people-common.js';

const byId = (id) => document.getElementById(id);
const num = (value) => Number(value || 0).toLocaleString('ko-KR');
const PAGE = 12;
let data = null;
let filtered = [];
let shown = PAGE;

function stamp(value) {
  const date = value ? new Date(value) : null;
  if (!date || !Number.isFinite(date.valueOf())) return '';
  return new Intl.DateTimeFormat('ko-KR', { dateStyle: 'long', timeZone: 'Asia/Seoul' }).format(date);
}

function roleLine(roles) {
  return (roles || []).map(([role, count]) => `${role} ${num(count)}`).join(' · ');
}

function companyRow(company) {
  const row = element('article', null, 'cap-row');
  const head = element('div', null, 'cap-co');
  head.append(element('h3', company.name), element('p', roleLine(company.roles), 'roleline'));
  const meta = element('div', null, 'cap-meta num');
  meta.append(element('b', num(company.records) + '건'), element('span', company.latest ? '최근 ' + company.latest : '기준일 미상'));
  const sources = element('div', null, 'cap-src');
  for (const source of (company.sources || []).slice(-1)) {
    const anchor = sourceLink('DART 원문' + (source.basis_date ? ' · ' + source.basis_date : ''), source.url, 'cap-source');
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
    item.append(element('span', [person.role, person.basis_date].filter(Boolean).join(' · '), 'quiet'));
    list.append(item);
  }
  details.append(summary, list);
  row.append(head, meta, sources, details);
  return row;
}

function paintList() {
  const list = byId('cap-list');
  list.replaceChildren(...filtered.slice(0, shown).map(companyRow));
  if (!filtered.length) list.append(element('p', '조건에 맞는 기업이나 임원이 없습니다.', 'quiet'));
  byId('cap-count').textContent = `${num(filtered.length)}곳 · 공시 ${num(filtered.reduce((sum, row) => sum + row.records, 0))}건`;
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
    div.append(element('b', value, 'num'), element('span', label));
    if (note) div.append(element('span', note, 'stat-note'));
    return div;
  };
  box.replaceChildren(
    cell(num(totals.companies) + '곳', '공시 기업', '임원 현황 보고서'),
    cell(num(totals.records), '공시 기록', '회사·연도·직책 행'),
    cell(num(totals.names) + '명', '공시에 오른 이름', '동명 포함'),
    cell(num(totals.linked_people) + '명', '프로필 연결', '신원 일치 ' + num(totals.linked_records) + '건')
  );
  byId('cap-method').textContent = [
    totals.basis_latest ? `최근 결산기준일 ${totals.basis_latest}` : '',
    '직책 분포 ' + (data.roles || []).slice(0, 5).map(([role, count]) => `${role} ${num(count)}`).join(' · '),
    data.method
  ].filter(Boolean).join(' · ');
  byId('cap-summary').hidden = false;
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
      li.append(source, element('span', row.basis_date, 'quiet num'));
    }
    list.append(li);
  }
}

function paintLegal() {
  const legal = data.legal || {};
  const box = byId('cap-legal');
  const first = element('div');
  first.append(element('b', num(legal.profiles), 'bignum-sm num'), element('span', '법조·사법 분야 공개 인물'));
  const second = element('div');
  second.append(element('b', num(legal.judges), 'bignum-sm num'), element('span', '판사·검사 경력이 기록된 사람'));
  const links = element('p', null, 'cap-legal-links');
  links.append(link('‘판사’로 찾기', 'people.html?' + new URLSearchParams({ q: '판사' }), 'inline-link'), ' · ',
    link('‘검사’로 찾기', 'people.html?' + new URLSearchParams({ q: '검사' }), 'inline-link'));
  box.append(first, second, links);
}

async function init() {
  consumeLoginFragment();
  renderAccount(byId('account'));
  try {
    const [site, capital] = await Promise.all([loadSite(), getJSON('data/capital.json')]);
    data = capital;
    filtered = data.companies;
    paintTotals();
    paintList();
    paintLinked();
    paintLegal();
    const counts = site?.counts || {};
    byId('publication').textContent = [
      stamp(site?.observed_at) ? '데이터 기준 ' + stamp(site.observed_at) : '',
      counts.profiles ? `공개 인물 ${num(counts.profiles)}명` : '',
      'DART 임원 현황 공시 원문 기준'
    ].filter(Boolean).join(' · ');
    byId('cap-query').addEventListener('input', applyFilter);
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
