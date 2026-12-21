/* 사건 기록 — 판결이 확정된 중대 강력사건(공개)과 경찰·검찰 신상공개 피의자·피고인(로그인 전용).
   공개 자료: data/crime/cases.json (scripts/collect_crime.py → build_public_site.crime_report).
   로그인 자료: 렛츠피플 비공개 API /private/person?id=crime-disclosures-<연도> 등(sync_private_store.py 가 올린 것). */
import { avatar, bindPullDoc, btnDone, btnLoading, consumeLoginFragment, element, getJSON, icon, ldsDate, link, privateFetch, profileURL, refreshBlur, renderAccount, rollTo, skel, skelList, sourceLink } from './people-common.js';

const byId = (id) => document.getElementById(id);
const ymd = (d) => (d ? ldsDate(String(d).slice(0, 10), { dateOnly: true }) : '');
const firstYear = (c) => { const m = String(c.period || c.verdict?.date || '').match(/\d{4}/); return m ? Number(m[0]) : null; };
const SENT_TONE = (s) => (/사형/.test(s) ? 'death' : /무기/.test(s) ? 'life' : 'term');
const STAGE_TONE = { '확정': 'final', '2심': 'trial', '1심': 'trial', '재판중': 'trial', '수사중': 'probe', '확인 안 됨': 'unknown' };
let account = null;
/* 사건 유형 칩은 몇 갈래로 묶는다(카드에는 원래 유형을 그대로 쓴다). */
const GROUPS = [['연쇄살인', /연쇄/], ['강간살인', /강간/], ['강도살인', /강도/], ['유괴살인', /유괴/], ['방화', /방화/], ['테러', /테러/], ['살인·치사', /./]];
const group = (kind) => GROUPS.find(([, re]) => re.test(kind || ''))[0];

function src(label, url, cls = 'crime-src') {
  const a = sourceLink(label, url, cls);
  if (!a) return element('span', label, 'm-sub');
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  a.append(icon('external', 11));
  return a;
}

const SENT_FACET = (s) => (/사형/.test(s) ? '사형' : /무기/.test(s) ? '무기징역' : s ? '유기징역' : '');
const exploreHref = (k, g) => 'explore.html?' + new URLSearchParams({ k, g });

/* 사건 ↔ 인물 접점: 같은 유형·형량·시기의 확정 사건 가해자를 모아 보는 링크(피해자는 싣지 않는다) */
function ties(c) {
  const box = element('p', null, 'crime-ties');
  const v = c.verdict || {};
  const y = String(c.period || '').match(/\d{4}/);
  const rows = [['사건 유형', 'crime_kind', c.kind], ['확정 형량', 'crime_sentence', SENT_FACET(v.sentence || '') && '확정 형량 · ' + SENT_FACET(v.sentence || '')],
    ['사건 시기', 'crime_era', y && Math.floor(Number(y[0]) / 10) * 10 + '년대 사건']];
  box.append(element('span', '같은 접점', 'm-sub'));
  for (const [name, k, g] of rows) {
    if (!g) continue;
    const a = link(null, exploreHref(k, g), 'crime-tie');
    a.append(element('i', name), element('b', String(g).replace(/^확정 형량 · /, '')));
    box.append(a);
  }
  return box;
}

function personNode(p) {
  const wrap = element('span', null, 'crime-who');
  const name = p.pid ? link(p.name, profileURL(p.pid), 'crime-name') : element('b', p.name, 'crime-name');
  wrap.append(avatar(p.name, ''), name);
  const life = [p.birth, p.death].some(Boolean) ? (p.birth || '?') + '–' + (p.death || '') : '';
  if (life) wrap.append(element('span', life, 'm-sub num'));
  if (p.role && p.role !== '가해자') wrap.append(element('span', p.role, 'm-sub'));
  return wrap;
}

/* 재판 경과: 1심·2심·3심(대법원)·집행을 한 줄에 하나씩 세로로 쌓는다. 기록에 없는 단계는 '확인 안 됨'. */
function trialLine(s) {
  const li = element('li', null, 'trial-step');
  li.append(element('b', s.stage, 'trial-stage'));
  const bits = [s.court, s.date ? ymd(s.date) : ''].filter(Boolean).join(' · ');
  const body = element('span', null, 'trial-body');
  if (s.sentence || s.result) {
    if (s.sentence) body.append(element('strong', s.sentence, 'crime-sentence ' + SENT_TONE(s.sentence)));
    if (s.result) body.append(element('em', s.result, 'trial-result'));
  } else body.append(element('span', '확인 안 됨', 'trial-unknown'));
  li.append(body);
  if (bits) li.append(element('span', bits, 'm-sub num'));
  if (s.note) li.append(element('span', s.note, 'crime-note'));
  return li;
}

function trialBlock(c) {
  const tr = c.trial;
  if (!tr) return null;
  const box = element('div', null, 'crime-trial');
  const head = element('p', null, 'crime-trial-head');
  head.append(element('span', '재판 경과', 'm-sub'));
  const a = link(null, exploreHref('crime_shift', '재판 경과 · ' + tr.shift), 'crime-tie');
  if (tr.shift !== '단계 미확인') { a.append(element('b', tr.shift)); head.append(a); }
  else head.append(element('span', '심급별 형량 일부 확인 안 됨', 'trial-unknown'));
  box.append(head);
  const ol = element('ol', null, 'trial-steps');
  for (const s of tr.stages) ol.append(trialLine(s));
  box.append(ol);
  if (tr.news_check?.outlets?.length) box.append(element('p', '선고일·형량 보도 대조: ' + tr.news_check.outlets.join(' · '), 'm-sub'));
  return box;
}

function caseCard(c) {
  const li = element('li', null, 'crime-case');
  li.id = 'case-' + c.id;
  const top = element('div', null, 'crime-top');
  top.append(element('span', c.kind, 'crime-kind'));
  if (c.period) top.append(element('span', c.period, 'crime-period num'));
  li.append(top);
  const who = element('div', null, 'crime-people');
  for (const p of c.people || []) who.append(personNode(p));
  if ((c.people || []).length === 1 && c.name !== c.people[0].name) who.prepend(element('b', c.name, 'crime-title'));
  if ((c.people || []).length !== 1) who.prepend(element('b', c.name, 'crime-title'));
  li.append(who);
  li.append(element('p', c.summary, 'crime-summary'));
  const v = c.verdict || {};
  const verdict = element('div', null, 'crime-verdict');
  const chip = element('span', v.sentence, 'crime-sentence ' + SENT_TONE(v.sentence || ''));
  verdict.append(chip, element('span', '확정', 'crime-final'));
  const vt = [v.text, v.date ? ymd(v.date) : ''].filter(Boolean).join(' · ');
  if (vt) verdict.append(element('span', vt, 'm-sub num'));
  if (v.note) verdict.append(element('span', v.note, 'crime-note'));
  li.append(verdict);
  const tb = trialBlock(c);
  if (tb) li.append(tb);
  li.append(ties(c));
  const foot = element('p', null, 'crime-sources');
  foot.append(element('span', '출처', 'm-sub'));
  const seen = new Set();
  for (const s of [...(c.sources || []), v.source].filter(Boolean)) {
    if (seen.has(s.url)) continue;
    seen.add(s.url);
    foot.append(src(s.label, s.url));
  }
  li.append(foot);
  return li;
}

function renderCases(data) {
  const cases = data?.cases || [];
  const kinds = new Map();
  for (const c of cases) { const k = group(c.kind); kinds.set(k, (kinds.get(k) || 0) + 1); }
  let kind = '';
  const chips = byId('crime-kinds');
  const mk = (label, value, n) => {
    const b = element('button', label, 'chip');
    b.type = 'button';
    b.setAttribute('aria-pressed', String(value === kind));
    if (n != null) b.append(element('span', String(n), 'c'));
    b.addEventListener('click', () => { kind = value; chips.querySelectorAll('.chip').forEach((x) => x.setAttribute('aria-pressed', String(x === b))); draw(); });
    return b;
  };
  chips.append(mk('전체', '', cases.length), ...[...kinds.entries()].sort((a, b) => b[1] - a[1]).map(([k, n]) => mk(k, k, n)));
  const linked = cases.filter((c) => (c.people || []).some((p) => p.pid)).length;
  rollTo(byId('cases-meta'), '확정 사건 ' + cases.length + '건 · 인물 프로필 연결 ' + linked + '건' +
    (data?.pending_count ? ' · 확정 확인을 기다리는 후보 ' + data.pending_count + '건(로그인 전용)' : ''));
  const list = byId('crime-list');
  const draw = () => {
    const q = byId('crime-query').value.trim();
    const sort = byId('crime-sort').value;
    let rows = cases.filter((c) => (!kind || group(c.kind) === kind) &&
      (!q || [c.name, c.summary, c.kind, ...(c.people || []).map((p) => p.name)].join(' ').includes(q)));
    rows = rows.slice().sort((a, b) => sort === 'name' ? a.name.localeCompare(b.name, 'ko')
      : ((firstYear(sort === 'old' ? a : b) ?? 0) - (firstYear(sort === 'old' ? b : a) ?? 0)) * 1);
    list.replaceChildren(...(rows.length ? rows.map(caseCard) : [element('li', '조건에 맞는 사건이 없습니다.', 'quiet')]));
    rollTo(byId('crime-count'), rows.length + '건');
    refreshBlur(list);
  };
  byId('crime-query').addEventListener('input', draw);
  byId('crime-sort').addEventListener('change', draw);
  draw();
  if (data?.updated) byId('crime-updated').textContent = '공개 자료 마지막 갱신 ' + ymd(data.updated) + ' · 매일 자동 수집(신상공개는 매일, 전체 재확인은 매월).';
}

function renderDecades(data) {
  const box = byId('crime-decades');
  const cases = (data?.cases || []).filter((c) => firstYear(c));
  if (!cases.length) { box.append(element('p', '시기 정보가 있는 사건이 없습니다.', 'quiet')); return; }
  const by = new Map();
  for (const c of cases) { const d = Math.floor(firstYear(c) / 10) * 10; (by.get(d) || by.set(d, []).get(d)).push(c); }
  const max = Math.max(...[...by.values()].map((v) => v.length));
  const ul = element('ul', null, 'crime-dec');
  for (const d of [...by.keys()].sort()) {
    const rows = by.get(d);
    const li = element('li');
    li.append(element('span', d + '년대', 'crime-dec-l num'));
    const bar = element('span', null, 'crime-dec-bar');
    bar.style.setProperty('--w', (rows.length / max * 100).toFixed(1) + '%');
    for (const tone of ['death', 'life', 'term']) {
      const n = rows.filter((c) => SENT_TONE(c.verdict?.sentence || '') === tone).length;
      if (!n) continue;
      const seg = element('i', null, tone);
      seg.style.flex = String(n);
      seg.title = { death: '사형', life: '무기징역', term: '유기징역' }[tone] + ' ' + n + '건';
      bar.append(seg);
    }
    li.append(bar, element('span', rows.length + '건', 'crime-dec-n num'));
    ul.append(li);
  }
  const legend = element('p', null, 'crime-legend');
  for (const [tone, label] of [['death', '사형'], ['life', '무기징역'], ['term', '유기징역']]) { const s = element('span', label); s.prepend(element('i', null, tone)); legend.append(s); }
  box.append(ul, legend);
}

/* ── 로그인 전용 ── */
function lockCard() {
  const c = element('div', null, 'crime-lock');
  const h = element('p', null, 'crime-lock-h');
  h.append(icon('lock', 16), ' 로그인한 렛츠피플 계정에만 보입니다');
  c.append(h, element('p', '경찰·검찰이 신상을 공개한 피의자·피고인의 이름, 공개일, 혐의, 공개 기관, 재판 단계(수사중·재판중·1심·2심·확정)와 출처 보도를 연도별로 모았습니다. 확정이 확인되지 않은 위키백과 등재 사건과 성범죄 유죄 기록도 이곳에 있습니다.', 'quiet'));
  if (window.LetsAuth?.login) {
    const b = element('button', '로그인하고 보기', 'chip crime-login');
    b.type = 'button';
    b.addEventListener('click', () => window.LetsAuth.login());
    c.append(b);
  }
  return c;
}

const fetchKey = (id) => privateFetch('/private/person?' + new URLSearchParams({ id })).then((r) => r?.facts?.crime || []).catch(() => []);

function discRow(r) {
  const li = element('li', null, 'crime-disc');
  const top = element('div', null, 'crime-disc-top');
  top.append(element('b', r.name, 'crime-name'));
  if (r.age) top.append(element('span', r.age + '세(공개 당시 보도)', 'm-sub num'));
  const st = r.status || {};
  const stage = st.stage || '확인 안 됨';
  top.append(element('span', stage + (st.sentence ? ' · ' + st.sentence : ''), 'crime-stage ' + (STAGE_TONE[stage] || 'unknown')));
  li.append(top);
  const meta = element('p', null, 'crime-disc-meta');
  meta.append(element('span', '공개 ' + ymd(r.disclosed) + ' (보도 기준)', 'num'), element('span', '공개 기관 ' + (r.agency || '확인 안 됨')),
    element('span', '혐의 ' + ((r.charges || []).join(' · ') || '확인 안 됨')));
  li.append(meta);
  const foot = element('p', null, 'crime-sources');
  foot.append(element('span', '출처', 'm-sub'));
  for (const s of r.sources || []) foot.append(src(s.label, s.url));
  if (st.source) { foot.append(element('span', '재판 단계', 'm-sub')); foot.append(src(st.source.label, st.source.url)); }
  li.append(foot);
  return li;
}

async function renderDisclosed() {
  const body = byId('disc-body');
  if (!account) { body.replaceChildren(lockCard()); return; }
  body.replaceChildren(element('p', '비공개 기록을 불러오는 중…', 'quiet'));
  body.innerHTML = skel(3);
  const [index, unverified, sensitive] = await Promise.all([fetchKey('crime-disclosures-index'), fetchKey('crime-unverified'), fetchKey('crime-sensitive')]);
  const years = (index[0]?.years || []).filter((y) => y.count !== 0).map((y) => y.year).sort().reverse();
  body.replaceChildren();
  const note = element('p', '유죄 판결이 확정될 때까지는 무죄로 추정됩니다. 재판 단계와 형량은 보도 제목에서 자동으로 읽은 것이므로 출처 원문으로 확인해 주세요. 피해자 정보와 미성년자는 싣지 않습니다.', 'crime-presume');
  body.append(note);
  if (!years.length) body.append(element('p', '아직 올라온 신상공개 기록이 없습니다. 일일 수집이 끝나면 이곳에 연도별로 나타납니다.', 'quiet'));
  const yearsBox = element('div', null, 'crime-years');
  body.append(yearsBox);
  let shown = 0;
  const more = element('button', '이전 연도 더 보기', null);
  more.type = 'button';
  const moreWrap = element('p', null, 'cap-more');
  moreWrap.append(more);
  const loadNext = async () => {
    btnLoading(more, true); // §32-8 버튼 안 로딩
    const batch = years.slice(shown, shown + 2);
    shown += batch.length;
    let lists = [];
    try { lists = await Promise.all(batch.map((y) => fetchKey('crime-disclosures-' + y))); }
    finally { btnLoading(more, false); }
    batch.forEach((y, i) => {
      const rows = lists[i];
      if (!rows.length) return;
      const sec = element('section', null, 'crime-year');
      sec.append(element('h3', y + '년 · ' + rows.length + '명', 'num'));
      const ol = element('ol', null, 'crime-disc-list');
      rows.forEach((r) => ol.append(discRow(r)));
      sec.append(ol);
      yearsBox.append(sec);
    });
    if (shown >= years.length) {
      /* §32-9 체크로 끝내기 — 마지막 연도까지 불러온 것을 체크로 보여 주고 버튼을 감춘다 */
      btnDone(more, { resetAfter: 1400 });
      setTimeout(() => { more.hidden = true; }, 520);
    } else {
      more.hidden = false;
    }
    if (!more.hidden && !yearsBox.children.length) await loadNext();
  };
  more.addEventListener('click', loadNext);
  body.append(moreWrap);
  await loadNext();
  const side = (title, rows, label) => {
    if (!rows.length) return;
    const sec = element('section', null, 'crime-year');
    sec.append(element('h3', title + ' · ' + rows.length + '건', 'num'));
    const ol = element('ol', null, 'crime-disc-list');
    for (const r of rows) {
      const li = element('li', null, 'crime-disc');
      const top = element('div', null, 'crime-disc-top');
      top.append(element('b', r.name, 'crime-name'), element('span', label, 'crime-stage unknown'));
      li.append(top);
      if ((r.convictions || []).length) li.append(element('p', '유죄 판결 죄명(위키데이터) ' + r.convictions.join(' · '), 'crime-disc-meta'));
      const foot = element('p', null, 'crime-sources');
      if (r.wiki) foot.append(src('위키백과', r.wiki));
      if (r.qid) foot.append(src('위키데이터', 'https://www.wikidata.org/wiki/' + r.qid));
      li.append(foot);
      ol.append(li);
    }
    sec.append(ol);
    body.append(sec);
  };
  side('위키백과 등재 · 확정 여부 확인 안 됨', unverified, '확인 안 됨');
  side('성범죄 유죄 기록(위키데이터)', sensitive, '유죄 판결');
}

/* 심급별 형량 추적: 처음 선고에서 확정까지 형량이 어떻게 바뀌었는지 */
function renderTrials(data) {
  const box = byId('trials-body');
  if (!box) return;
  const sum = data?.trial_summary || {};
  const cases = (data?.cases || []).filter((c) => c.trial);
  if (!cases.length) { box.closest('section').hidden = true; return; }
  const order = ['감형', '가중', '유지', '단계 미확인'];
  const tiles = element('div', null, 'trial-tiles');
  for (const k of order) {
    if (!sum[k]) continue;
    const tile = k === '단계 미확인' ? element('div', null, 'trial-tile') : link(null, exploreHref('crime_shift', '재판 경과 · ' + k), 'trial-tile');
    tile.append(element('b', String(sum[k]), 'num'), element('span', k === '단계 미확인' ? '일부 단계 확인 안 됨' : k));
    tiles.append(tile);
  }
  const moved = cases.filter((c) => ['감형', '가중'].includes(c.trial.shift));
  const list = element('ul', null, 'trial-moved');
  for (const c of moved) {
    const li = element('li');
    const a = link(null, '#case-' + c.id);
    a.append(element('b', c.name));
    li.append(a, element('span', c.trial.shift, 'trial-result'));
    const path = [...new Set(c.trial.stages.filter((s) => s.sentence && s.result !== '추가 선고').map((s) => s.sentence))].join(' → ');
    li.append(element('span', path, 'm-sub'));
    list.append(li);
  }
  box.replaceChildren(tiles, element('h3', '형량이 달라진 사건'), list,
    element('p', '위키백과 본문과 언론 보도에서 선고가 확인된 단계만 옮겼습니다. 적히지 않은 단계는 추측하지 않고 확인 안 됨으로 둡니다.', 'pol-meta'));
}

const KIND_TITLE = { career_path: '경력 경로', office: '직위', org: '기관', role: '역할', training: '연수원' };

/* 사회적 이슈 사건: 범인이 특정되지 않았거나 재판이 진행 중인 사건까지, 대상별 1심·2심·3심 경과를 쌓아 보여 준다. */
function issueCard(i) {
  const li = element('li', null, 'crime-case issue-card');
  li.id = 'issue-' + i.id;
  const top = element('div', null, 'crime-top');
  top.append(element('span', i.kind, 'crime-kind'), element('span', i.date, 'crime-period num'), element('span', i.status, 'issue-status'));
  const titleLink = link(null, 'case.html?id=' + i.id);
  titleLink.append(element('b', i.title, 'crime-title'));
  li.append(top, titleLink, element('p', i.summary, 'crime-summary'));
  for (const f of i.figures) {
    const box = element('div', null, 'crime-trial');
    const head = element('p', null, 'crime-trial-head');
    head.append(element('span', f.name ? f.label + ' · ' + f.name : f.label, 'issue-figure'));
    if (f.status) head.append(element('span', f.status, 'issue-status'));
    const ol = element('ol', null, 'trial-steps');
    for (const s of f.stages) ol.append(trialLine(s));
    box.append(head, ol);
    if (f.note) box.append(element('p', f.note, 'crime-note'));
    li.append(box);
  }
  if (i.note) li.append(element('p', i.note, 'crime-note'));
  li.append(link('사건 전체 이력 보기 →', 'case.html?id=' + i.id, 'weave-more'));
  const foot = element('p', null, 'crime-sources');
  foot.append(element('span', '출처', 'm-sub'));
  for (const s of i.sources || []) foot.append(src(s.label, s.url));
  if (i.outlets?.length) foot.append(element('span', '보도 대조: ' + i.outlets.join(' · '), 'm-sub'));
  foot.append(element('span', '기준: ' + i.as_of, 'm-sub'));
  li.append(foot);
  return li;
}

async function renderIssues() {
  const box = byId('issues-body');
  if (!box) return;
  const data = await getJSON('data/crime/issues.json').catch(() => null);
  const issues = data?.issues || [];
  if (!issues.length) { box.closest('section').hidden = true; return; }
  const groupOf = (s) => (/미제|시효/.test(s) ? '미제·시효 만료' : /진행/.test(s) ? '재판 진행 중' : '재판 종료');
  const names = ['전체', '재판 진행 중', '재판 종료', '미제·시효 만료'];
  let cur = '전체';
  const chips = element('div', null, 'chips');
  const list = element('ul', null, 'crime-list');
  const draw = () => {
    list.replaceChildren(...issues.filter((i) => cur === '전체' || groupOf(i.status) === cur).map(issueCard));
    chips.querySelectorAll('.chip').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.k === cur)));
  };
  for (const n of names) {
    const c = n === '전체' ? issues.length : issues.filter((i) => groupOf(i.status) === n).length;
    if (!c) continue;
    const b = element('button', n, 'chip');
    b.type = 'button'; b.dataset.k = n;
    b.append(element('span', String(c), 'c'));
    b.addEventListener('click', () => { cur = n; draw(); });
    chips.append(b);
  }
  box.replaceChildren(chips, list);
  draw();
}

/* 사법·수사 인물: 같은 직위·기관·경력으로 묶인 판사·검사·경찰·변호사·법무 인물(사건 관여자가 아니다) */
async function renderJustice() {
  const box = byId('justice-body');
  if (!box) return;
  const data = await getJSON('data/explore.json').catch(() => null);
  const justice = data?.crime?.justice || [];
  const officials = (data?.crime?.groups || []).filter((g) => g.kind === 'crime_official');
  const parts = [];
  for (const g of officials) parts.push([g.label, [{ kind: g.kind, label: g.label, count: g.count }]]);
  for (const j of justice) parts.push([j.title, j.groups]);
  if (!parts.length) { box.closest('section').hidden = true; return; }
  box.replaceChildren(...parts.map(([title, groups]) => {
    const card = element('div', null, 'crime-just');
    card.append(element('h3', title));
    const chips = element('div', null, 'ex-chips');
    for (const g of groups) {
      const a = link(null, exploreHref(g.kind, g.label), 'wv-chip');
      a.append(element('i', KIND_TITLE[g.kind] || '사건 관여'), element('b', g.label), element('em', g.count.toLocaleString('ko-KR') + '명', 'num'));
      chips.append(a);
    }
    card.append(chips);
    return card;
  }));
}

async function start() {
  consumeLoginFragment();
  /* §32-6 뼈대 먼저 보이기 */
  byId('crime-list').innerHTML = skelList(4);
  /* §32-7 당기면 늘어나기 */
  bindPullDoc(() => location.reload());
  const data = await getJSON('data/crime/cases.json').catch(() => null);
  const run = (fn, ...args) => { try { fn(...args); } catch (error) { console.error(error); window.__errors?.push(String(error)); } };
  run(renderCases, data);
  run(renderDecades, data);
  run(renderTrials, data);
  renderIssues().catch(() => {});
  renderJustice().catch(() => {});
  try { account = (await renderAccount(null, (next) => { account = next; renderDisclosed(); })) || ''; } catch { account = ''; }
  renderDisclosed().catch((error) => { console.error(error); byId('disc-body').textContent = '비공개 기록을 불러오지 못했습니다.'; });
}
start();
