/* 사건 이력 — 사회적 이슈 사건 한 건의 개요·당사자·기소·재판 경과를 한 화면에서 본다.
   자료: data/crime/issues.json. 확정 판결을 받은 사람만 이름을 적고, 피해자 이름·신상은 싣지 않는다.
   검사·판사·변호인·로펌은 출처(source)가 있는 항목(officials)만 보인다. */
import { element, getJSON, ldsDate, link, sourceLink, icon } from './people-common.js';

const byId = (id) => document.getElementById(id);
const ymd = (d) => (/^\d{4}-\d{2}-\d{2}/.test(d || '') ? ldsDate(String(d).slice(0, 10), { dateOnly: true }) : d || '');
const TONE = (s) => (/사형/.test(s) ? 'death' : /무기/.test(s) ? 'life' : 'term');
const LAW_BASE = 'https://pyw31337.github.io/law/';

function lawLink(kind, href, label, note) {
  const li = element('li', null, 'case-law-item');
  const a = element('a', label, 'lds-entity case-law-link');
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener';
  a.dataset.kind = kind;
  a.title = '렛츠로에서 보기 (새 탭)';
  li.append(a);
  if (note) li.append(element('span', note, 'm-sub case-law-note'));
  return li;
}

function renderLawRefs(refs) {
  if (!refs) return null;
  const statutes = (refs.statutes || []).filter((s) => /^\d{6}$/.test(String(s.id || '')));
  const precedents = (refs.precedents || []).filter((p) => /^(prec|detc|expc|decc)$/.test(String(p.t || '')) && /^\d+$/.test(String(p.id || '')) && /^\d{4}$/.test(String(p.y || '')));
  const query = String(refs.precedent_query || '').trim();
  if (!statutes.length && !precedents.length && !query) return null;

  const wrap = element('div', null, 'case-law-wrap');
  if (statutes.length) {
    const g = element('div', null, 'case-law-group');
    g.append(element('h3', '관련 법령', 'case-law-sub'));
    const ul = element('ul', null, 'case-law-list');
    for (const s of statutes) {
      const href = LAW_BASE + 'statutes.html?law=' + encodeURIComponent(s.id) + '&from=people';
      ul.append(lawLink('statute', href, s.name, s.article || ''));
    }
    g.append(ul);
    wrap.append(g);
  }
  if (precedents.length || query) {
    const g = element('div', null, 'case-law-group');
    g.append(element('h3', '관련 판례', 'case-law-sub'));
    const ul = element('ul', null, 'case-law-list');
    for (const p of precedents) {
      const href = LAW_BASE + 'cases.html?t=' + encodeURIComponent(p.t) + '&id=' + encodeURIComponent(p.id) + '&y=' + encodeURIComponent(p.y) + '&from=people';
      const label = p.label || [p.court, p.case_no].filter(Boolean).join(' ');
      const note = [p.court, p.case_no, p.y ? p.y + '년' : ''].filter(Boolean).join(' · ');
      ul.append(lawLink('precedent', href, label, note));
    }
    if (query) {
      const href = LAW_BASE + 'cases.html?q=' + encodeURIComponent(query) + '&from=people';
      ul.append(lawLink('precedent', href, '렛츠로에서 “' + query + '” 판례 더 찾기', '판례 검색'));
    }
    g.append(ul);
    wrap.append(g);
  }
  return wrap;
}

const ROLES = [['검사', '검사'], ['판사', '재판부(판사)'], ['변호인', '변호인'], ['로펌', '로펌'], ['담당', '사건 담당(수사·대표)']];

function src(label, url) {
  const a = sourceLink(label, url, 'crime-src');
  if (!a) return element('span', label, 'm-sub');
  a.target = '_blank'; a.rel = 'noopener noreferrer'; a.append(icon('external', 11));
  return a;
}

function step(s) {
  const li = element('li', null, 'trial-step');
  li.append(element('b', s.stage, 'trial-stage'));
  const body = element('span', null, 'trial-body');
  if (s.sentence || s.result) {
    if (s.sentence) body.append(element('strong', s.sentence, 'crime-sentence ' + TONE(s.sentence)));
    if (s.result) body.append(element('em', s.result, 'trial-result'));
  } else body.append(element('span', '확인 안 됨', 'trial-unknown'));
  li.append(body);
  const bits = [s.court, ymd(s.date)].filter(Boolean).join(' · ');
  if (bits) li.append(element('span', bits, 'm-sub num'));
  if (s.note) li.append(element('span', s.note, 'crime-note'));
  return li;
}

function fact(label, value) {
  const d = element('div', null, 'case-fact');
  d.append(element('dt', label), element('dd', value || '확인 안 됨'));
  return d;
}

function render(issue) {
  document.title = issue.title + ' · 사건 이력 · 렛츠피플';
  const root = byId('case-root');
  const courts = [...new Set(issue.figures.flatMap((f) => f.stages.map((s) => s.court)).filter(Boolean))];
  const top = element('div', null, 'crime-top');
  top.append(element('span', issue.kind, 'crime-kind'), element('span', issue.date, 'crime-period num'), element('span', issue.status, 'issue-status'));
  const facts = element('dl', null, 'case-facts');
  facts.append(fact('발생', issue.date), fact('현재 상태', issue.status), fact('피해 규모', issue.victims),
    fact('수사·기소', issue.investigation), fact('재판 법원', courts.join(' · ')), fact('자료 기준', issue.as_of));

  // 당사자
  const parties = element('ul', null, 'case-parties');
  const row = (role, items) => {
    const li = element('li', null, 'case-party');
    li.append(element('b', role));
    const box = element('span', null, 'case-party-items');
    if (items.length) for (const x of items) box.append(x); else box.append(element('span', '공개 보도에서 이름을 확인하지 못해 비워 둡니다', 'trial-unknown'));
    li.append(box);
    return li;
  };
  parties.append(row('피해자', [element('span', issue.victims || '이름·신상은 싣지 않습니다')]));
  parties.append(row('가해자·피고인·기소 대상', issue.figures.map((f) => {
    const s = element('span', null, 'case-chip');
    s.append(element('b', f.name ? f.label + ' · ' + f.name : f.label));
    if (f.status) s.append(element('em', f.status, 'trial-result'));
    return s;
  })));
  for (const [key, label] of ROLES) {
    const items = (issue.officials || []).filter((o) => o.role === key).map((o) => {
      const s = element('span', null, 'case-chip');
      s.append(element('b', [o.name, o.org].filter(Boolean).join(' · ')));
      if (o.note) s.append(element('em', o.note, 'trial-result'));
      if (o.source?.url) s.append(src(o.source.label || '출처', o.source.url));
      return s;
    });
    parties.append(row(label, items));
  }

  // 전체 경과(날짜순)
  const events = issue.figures.flatMap((f) => f.stages.filter((s) => s.date || s.sentence || s.result).map((s) => ({ f, s })));
  events.sort((a, b) => String(a.s.date || '9').localeCompare(String(b.s.date || '9')));
  const flow = element('ol', null, 'trial-steps');
  for (const { f, s } of events) {
    const li = step(s);
    li.firstChild.textContent = s.stage + ' · ' + f.label;
    flow.append(li);
  }

  // 대상별 경과
  const per = element('div', null, 'case-figures');
  for (const f of issue.figures) {
    const box = element('div', null, 'crime-trial');
    const head = element('p', null, 'crime-trial-head');
    head.append(element('span', f.name ? f.label + ' · ' + f.name : f.label, 'issue-figure'));
    if (f.status) head.append(element('span', f.status, 'issue-status'));
    const ol = element('ol', null, 'trial-steps');
    for (const s of f.stages) ol.append(step(s));
    box.append(head, ol);
    if (f.note) box.append(element('p', f.note, 'crime-note'));
    per.append(box);
  }

  const foot = element('p', null, 'crime-sources');
  foot.append(element('span', '출처', 'm-sub'));
  for (const s of issue.sources || []) foot.append(src(s.label, s.url));
  if (issue.outlets?.length) foot.append(element('span', '보도 대조: ' + issue.outlets.join(' · '), 'm-sub'));

  const sec = (title, ...nodes) => { const s = element('section', null, 'case-sec'); s.append(element('h2', title), ...nodes); return s; };
  root.replaceChildren(top, element('h1', issue.title, 'hero-title'), element('p', issue.summary, 'cap-note'), facts,
    sec('당사자', parties, element('p', '이름은 확정 판결을 받은 사람만 적습니다. 검사·판사·변호인·로펌은 출처가 확인된 경우에만 보입니다.', 'pol-meta')),
    sec('전체 경과', flow), sec('대상별 재판 경과', per),
    ...(renderLawRefs(issue.law_refs) ? [sec('관련 법령·판례 (렛츠로)', renderLawRefs(issue.law_refs))] : []),
    ...(issue.note ? [sec('참고', element('p', issue.note, 'crime-note'))] : []), foot);
}

function renderIndex(issues, q) {
  const root = byId('case-root');
  const input = element('input');
  input.type = 'search'; input.placeholder = '사건 이름 · 지역 · 키워드 (예: 이태원, 오송)'; input.maxLength = 60; input.value = q || '';
  input.setAttribute('aria-label', '사건 검색');
  const list = element('ul', null, 'crime-list');
  const draw = () => {
    const v = input.value.trim().toLowerCase();
    const rows = issues.filter((i) => !v || (i.title + ' ' + (i.keywords || '') + ' ' + i.summary).toLowerCase().includes(v));
    list.replaceChildren(...(rows.length ? rows.map((i) => {
      const li = element('li', null, 'crime-case issue-card');
      const a = link(null, '?id=' + i.id);
      a.append(element('b', i.title, 'crime-title'));
      li.append(a, element('span', i.status, 'issue-status'), element('p', i.summary, 'crime-summary'));
      return li;
    }) : [element('li', '찾는 사건이 없습니다.', 'quiet')]));
  };
  input.addEventListener('input', draw);
  root.replaceChildren(element('p', '사건 이력', 'eyebrow'), element('h1', '사건 이력 찾기', 'hero-title'), input, list);
  draw();
}

async function start() {
  const data = await getJSON('data/crime/issues.json').catch(() => null);
  const issues = data?.issues || [];
  const params = new URLSearchParams(location.search);
  const issue = issues.find((i) => i.id === params.get('id'));
  if (issue) render(issue); else renderIndex(issues, params.get('q'));
}
start();
