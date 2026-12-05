/* Today — the newsroom band (A) plus the catalogue summary (D).
   Everything is read from data/today.json, data/site.json and data/spotlight.json;
   no number is computed in the browser. */
import { avatar, consumeLoginFragment, element, getJSON, infoTip, link, loadSite, profileURL, renderAccount } from './people-common.js';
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

async function init() {
  if (redirectDirectoryHash()) return;
  if (redirectFocus()) return;
  consumeLoginFragment();
  renderAccount(byId('account'));
  renderSpotlight();  // the newsroom band loads on its own
  try {
    const [site, today] = await Promise.all([loadSite(), getJSON('data/today.json')]);
    paintHero(site);
    paintSummary(site, today);
    renderStems(today.stems || {});
  } catch {
    // The newsroom band stays usable even when the catalogue summary cannot load.
    const publication = byId('publication');
    if (publication) publication.textContent = '데이터 기준 정보를 불러오지 못했습니다. 인물 디렉터리에서 직접 확인해 주세요.';
  }
}

init();
