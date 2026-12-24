/* 메인 화면의 뼈대: 주소 이동, 검색, 바닥글 숫자. 본문은 people-stories.js, 인물 벽은 people-hero-wall.js 가 그린다. */
import { bindPullDoc, consumeLoginFragment, element, getJSON, ldsDate, loadSite, renderAccount, shakeEl } from './people-common.js';
import { paintStories } from './people-stories.js';

const byId = (id) => document.getElementById(id);
const num = (value) => Number(value || 0).toLocaleString('ko-KR');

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

function paintFooter(site, today) {
  const setTxt = (id, txt) => { const el = byId(id); if (el) el.textContent = txt; };
  const capital = today.capital || {};
  setTxt('portal-people', num(today.counts?.profiles));
  setTxt('portal-relations', num(today.relations?.nodes));
  setTxt('portal-capital', num(capital.holding_companies || capital.companies) + '곳');
  if (site?.counts?.works) setTxt('ef-works', num(site.counts.works) + '편');
  if (today.generated_at) setTxt('ef-pulse-date', ldsDate(today.generated_at.slice(0, 10), { dateOnly: true }) + ' 자동 수집 완료');
  try { if (today.generated_at) localStorage.setItem('people.lastData', today.generated_at); } catch { /* ignore */ }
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
  try { last = ldsDate(localStorage.getItem('people.lastData')); } catch { /* ignore */ }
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
  byId('today-date').textContent = ldsDate(new Date().toISOString(), { dateOnly: true });
  const extras = Promise.all([loadSite(), getJSON('data/today.json')]).then(([site, today]) => paintFooter(site, today)).catch(() => null);
  try {
    const home = await paintStories();
    for (const row of home.find.records) if (byId(row.id)) byId(row.id).textContent = row.note;
    byId('today-skel')?.remove();
    byId('stories').dataset.state = 'ready';
  } catch {
    showTodayError();
  }
  await extras;
}

init();
