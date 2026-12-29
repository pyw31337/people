/* 인물 페이지의 '기록 타임라인'과 '발언 비교' 규칙(화면 없이 테스트할 수 있게 떼어 둔다: tests/test_chronicle.py).
   원칙: 모은 기록은 모두 세되, 같은 사건은 하나로 묶고, 하루에 두 건을 넘기지 않으며, 해마다 대표 기록을 고르게 보여 준다. */
const DAY = 86400000;
const plain = (text) => String(text || '').normalize('NFKC').replace(/<[^>]*>|&[a-z]+;/gi, ' ');
const EDGE = /(에게서|에서는|으로는|이라고|라고|에서|으로|부터|까지|에게|에는|이라|이나|은|는|이|가|을|를|의|에|로|과|와|도)$/;
const EMPTY = new Set('배우 영화 기자 인터뷰 종합 단독 포토 영상 사진 공식 오늘 이번 관련 대한 위해 통해 그리고 최고 진짜 정말 하는 있는 했다 한다'.split(' '));

export function tokens(title, name = '') {
  const text = plain(title).replace(/\[[^\]]*\]|\([^)]*\)/g, ' ').split(name || '\u0000').join(' ').toLowerCase();
  const out = new Set();
  for (const raw of text.match(/[가-힣]{2,}|[a-z0-9]{2,}|[一-龥]{1,}/g) || []) {
    const word = /[가-힣]/.test(raw) && raw.length > 2 ? raw.replace(EDGE, '') : raw;
    if (word.length > 1 && !EMPTY.has(word)) out.add(word);
  }
  return out;
}

const time = (day) => Date.parse(String(day).slice(0, 10) + 'T00:00:00Z');
/** 두 제목이 같은 사건인가. 가까운 날짜일수록 조금만 겹쳐도 같은 사건으로 본다. */
function same(a, b) {
  const gap = Math.abs(a.at - b.at) / DAY;
  if (gap > 21) return false;
  let common = 0;
  for (const word of a.words) if (b.words.has(word)) common += 1;
  const least = Math.min(a.words.size, b.words.size) || 1;
  if (!common) return false;
  if (common / least >= .6) return true;
  return gap <= 3 ? common >= 2 : common >= 3;
}

/** 같은 사건을 다룬 기사들을 하나로 묶는다. 대표는 인물 이름이 앞에 있고 사진 기사가 아닌 것. */
export function stories(items, name = '') {
  const rows = items.filter((row) => row?.title && /^\d{4}-\d{2}-\d{2}/.test(row.d || ''))
    .map((row) => ({ ...row, d: row.d.slice(0, 10), at: time(row.d), words: tokens(row.title, name) }))
    .sort((a, b) => a.at - b.at);
  const groups = [];
  let live = [];
  for (const row of rows) {
    // 비슷한 제목이 꼬리를 물고 이어져 다른 사건까지 삼키지 않게, 첫 기사와 앞의 몇 건만 견준다
    live = live.filter((group) => row.at - group.rows[0].at <= 21 * DAY);
    const home = live.find((group) => group.rows.slice(0, 4).some((other) => same(row, other)));
    if (home) home.rows.push(row); else {
      const fresh = { rows: [row] };
      groups.push(fresh); live.push(fresh);
    }
  }
  return groups.map(({ rows: list }) => {
    /* 같은 사건 기사 중 원문 주소가 있는 기사를 대표로 고른다 — 제목과 원문 언론사가 어긋나지 않게 */
    const linked = list.filter((row) => /^https?:\/\//i.test(String(row.url || '')));
    const lead = (linked.length ? linked : list).slice().sort((a, b) => quality(b, name) - quality(a, name) || a.at - b.at)[0];
    const outlets = new Set(list.map((row) => row.press).filter(Boolean)).size;
    return { ...lead, count: list.length, outlets: Math.max(outlets, ...list.map((row) => row.heat || 0)), cat: lead.cat || '보도' };
  });
}

const WEIGHT = { 법적: 4, 수상: 4, 논란: 2.5, 정책: 1.8, 활동: 1.6, 발언: 1.2, 보도: .8 };
const LIGHT = /포토|화보|몸매|각선미|셀카|패션|공항|여신|미모|드레스|레드카펫|볼륨|뒤태|클로즈업|인증샷|\bN샷|스타\s?샷|운세|주가|특징주/;
function quality(row, name) {
  const at = name ? row.title.indexOf(name) : -1;
  return (at >= 0 ? 2 : 0) + (at >= 0 && at < 12 ? 1 : 0) - (LIGHT.test(row.title) ? 3 : 0) + (row.url ? .5 : 0) + (row.words.size > 3 ? .5 : 0);
}

/** 작품 제목은 흔한 낱말일 수 있어 앞뒤가 따옴표로 묶인 것만 그 작품으로 본다. */
function named(title) {
  return new RegExp('[‘\'“"<《「]' + String(title).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '[’\'”">》」]');
}

/** 해마다 대표 기록을 고른다: 같은 달·같은 날에 몰리지 않게 퍼뜨린다. rest 는 '더 보기'용(하루 두 건까지). */
export function chronicle(items, { name = '', works = [], perYear = 3, latest = 6 } = {}) {
  const titles = works.map((work) => String(work || '')).filter((title) => title.length > 1).map(named);
  const byYear = new Map();
  for (const row of items) {
    const year = String(row?.d || '').slice(0, 4);
    if (/^\d{4}$/.test(year)) byYear.set(year, (byYear.get(year) || 0) + 1);
  }
  const years = new Map([...byYear].map(([year, total]) => [year, { year, total, list: [] }]));
  for (const story of stories(items, name)) {
    story.score = (WEIGHT[story.cat] || .8) + 1.6 * Math.log2(1 + story.outlets) + quality(story, name)
      + (titles.some((title) => title.test(story.title)) ? 1.5 : 0);
    years.get(story.d.slice(0, 4))?.list.push(story);
  }
  const order = [...years.values()].sort((a, b) => b.year.localeCompare(a.year));
  return order.map(({ year, total, list }, index) => {
    const quota = index ? perYear : latest;
    const ranked = list.slice().sort((a, b) => b.score - a.score);
    const picked = [];
    for (const limit of [1, 2, 31]) for (const row of ranked) {
      if (picked.length >= quota || picked.includes(row)) continue;
      const month = picked.filter((other) => other.d.slice(0, 7) === row.d.slice(0, 7));
      if (month.length < limit && !month.some((other) => other.d === row.d)) picked.push(row);
    }
    const perDay = new Map(picked.map((row) => [row.d, 1]));
    const rest = [];
    for (const row of ranked) {
      if (picked.includes(row) || (perDay.get(row.d) || 0) >= 2) continue;
      perDay.set(row.d, (perDay.get(row.d) || 0) + 1);
      rest.push(row);
    }
    const late = (a, b) => b.d.localeCompare(a.d);
    return { year, total, stories: list.length, picked: picked.sort(late), rest: rest.sort(late) };
  });
}

/* ── 발언 비교 ──
   낱말이 반복된다고 주제가 되지는 않는다('진짜', '영화', '사랑'). 분야별로 뜻이 있는 주제와, 실제로 함께한 작품·사람만 묶는다. */
const THEMES = {
  politics: [
    ['지방자치·도시행정·복지', 'building-bank', /성남|경기도|서울시|도지사|복지|청사|예산|기본소득|신속통합/],
    ['부동산·도시개발·교통', 'home', /부동산|아파트|재건축|대장동|백현동|종부세|GTX|기후동행카드|재개발|토지/],
    ['사법·검찰', 'scale', /검찰|기소|재판|사법|수사|특검|헌재|법원|처벌|선고|선거법/],
    ['국정·권력구조', 'flag', /대통령|개헌|청와대|용산|대권|국정/],
    ['정당·의회·정치개혁', 'users', /국민의힘|민주당|조국혁신당|국회|원내대표|전당대회|패스트트랙|공천/],
    ['경제·민생·재정', 'trending-up', /경제|민생|물가|추경|재정|지역화폐|금리|일자리/],
    ['외교·안보', 'flag', /외교|안보|북한|북핵|한미|한일|국방|사드|통일/]
  ],
  culture: [
    ['연기와 배역을 대하는 태도', 'movie', /연기(?!금)|배역|캐릭터|몰입|대본|촬영장|감정선|(?:배우|가수|감독)로서/],
    ['작품을 고르는 기준', 'movie', /시나리오|출연(?:을|한)? ?(?:결정|이유|제안|거절)|작품 ?선택|도전|캐스팅|차기작/],
    ['수상과 영화제', 'trophy', /수상|트로피|칸|오스카|아카데미|청룡|백상|대종상|영화제|시상식|(?:주연|조연|대|작품|감독)상|후보/],
    ['흥행과 관객', 'trending-up', /흥행|관객|시청률|천만|박스오피스|차트/],
    ['결혼과 가족', 'users', /결혼|남편|아내|육아|엄마|아빠|부모|아이(?!돌)|딸|아들|가족/],
    ['나이와 경력', 'history', /나이|세월|데뷔|은퇴|\d{2}대(?:에|가|의|는)|\d+년 ?(?:차|만)|늙/],
    ['노래와 무대', 'message-circle', /앨범|신곡|콘서트|무대|작곡|가사|팬들/]
  ],
  sports: [
    ['승부와 기록', 'trophy', /우승|승리|결승|기록|금메달|패배|득점|홈런/], ['부상과 재활', 'history', /부상|재활|수술|복귀|통증/],
    ['대표팀', 'flag', /대표팀|태극마크|올림픽|월드컵|아시안게임/], ['이적과 은퇴', 'history', /이적|은퇴|계약|FA|데뷔/]
  ],
  business: [
    ['사업 방향과 투자', 'trending-up', /투자|신사업|미래|성장|전략|인수|합병|진출/], ['기술과 제품', 'history', /기술|AI|반도체|배터리|신제품|플랫폼|혁신/],
    ['조직과 노사', 'users', /노조|직원|채용|조직|임직원|파업|문화/], ['지배구조와 책임', 'scale', /지배구조|주주|승계|상속|재판|사과|책임/]
  ],
  common: [
    ['연구와 교육', 'school', /연구|논문|학생|교육|대학|과학/], ['사회와 제도', 'scale', /제도|법원|판결|사회|인권|복지|의료/], ['삶과 가족', 'users', /결혼|가족|부모|아이(?!돌)|인생/]
  ]
};
export function field(kind = '') {
  if (/정치|행정|국회/.test(kind)) return 'politics';
  if (/문화|예술|연예|방송|영화|음악/.test(kind)) return 'culture';
  if (/스포츠|체육/.test(kind)) return 'sports';
  return /기업|경제|경영/.test(kind) ? 'business' : 'common';
}

/** 같은 말을 여러 매체가 옮긴 것은 한 번만. */
export function distinctQuotes(quotes) {
  const kept = [];
  for (const row of quotes.slice().sort((a, b) => a.d.localeCompare(b.d))) {
    const words = tokens(row.quote);
    const at = time(row.d);
    const twin = kept.some((other) => {
      if (Math.abs(at - other.at) > 30 * DAY) return false;
      let common = 0;
      for (const word of words) if (other.words.has(word)) common += 1;
      return other.row.quote === row.quote || common >= 2 && common / Math.min(words.size, other.words.size) >= .5;
    });
    if (!twin) kept.push({ row, words, at });
  }
  return kept.map((item) => item.row);
}

export function agendas(quotes, { kind = '', name = '', works = [], people = [], limit = 6 } = {}) {
  const rows = distinctQuotes(quotes.filter((row) => row?.quote && row.d));
  const make = (term, icon, type, test) => {
    const items = rows.filter(test);
    const years = [...new Set(items.map((row) => row.d.slice(0, 4)))].sort();
    return { term, icon, type, items, years, span: years.length ? `${years[0]}년 ~ ${years.at(-1)}년 (${years.length}개 연도)` : '' };
  };
  const enough = (row) => row.items.length >= 3 && row.years.length >= 2;
  const themes = THEMES[field(kind)].map(([term, icon, rx]) => make(term, icon, 'theme', (row) => rx.test(row.quote) || (field(kind) === 'politics' && rx.test(row.title || ''))));
  // 작품 제목은 흔한 낱말일 수 있어 따옴표로 적힌 것만 센다
  const byWork = [...new Set(works)].filter((title) => String(title).length > 1).map((title) => make(`작품 ‘${title}’`, 'movie', 'work',
    (row) => { const rx = named(title); return rx.test(row.title || '') || rx.test(row.quote); }));
  const byPerson = [...new Set(people)].filter((other) => String(other).length >= 3 && other !== name)
    .map((other) => make(`${other}에 대하여`, 'users', 'person', (row) => row.quote.includes(other)));
  const out = [];
  const size = (a, b) => b.items.length - a.items.length || b.years.length - a.years.length;
  for (const row of [...themes.filter(enough).sort(size), ...[...byWork, ...byPerson].filter(enough).sort(size)]) {
    const repeated = out.some((other) => row.items.filter((item) => other.items.includes(item)).length / row.items.length > .7);
    if (!repeated && out.length < limit) out.push(row);
  }
  return out;
}

/* ── 작품·크레딧 ── 렛츠피플 원장·TMDB·KMDb 의 같은 작품을 한 줄로 모은다. */
const workTitle = (title) => plain(title).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
const ROLE = { 출연: '배우', '시나리오(각본)': '각본', 연출: '감독' };
const roles = (text) => String(text || '').split(/\s*[·,]\s*/).map((role) => ROLE[role] || role).filter(Boolean);
export function mergeWorks(lists) {
  const out = [];
  for (const work of lists.flat()) {
    const key = workTitle(work.title);
    if (!key) continue;
    const year = Number(work.year) || null;
    const twin = out.find((row) => row.key === key && (!row.year || !year || Math.abs(row.year - year) <= 2));
    if (!twin) { out.push({ key, title: work.title, year, roles: new Set(roles(work.role)), url: work.url || '', source: new Set([work.source].filter(Boolean)) }); continue; }
    twin.year ||= year; twin.url ||= work.url || '';
    roles(work.role).forEach((role) => twin.roles.add(role));
    if (work.source) twin.source.add(work.source);
  }
  return out.map((row) => ({ title: row.title, year: row.year, url: row.url, source: [...row.source],
    role: [...row.roles].filter((role) => role !== '대표작' || row.roles.size === 1).join(' · ') }))
    .sort((a, b) => (b.year || 0) - (a.year || 0));
}

/* ── 경력 흐름 ── 위키백과 경력·학력·수상, 소속사, 소속 단체를 한 모양으로 모은다. 같은 내용을 가리는 일은 화면(person.js)의 careerKey 가 한다. */
const stamp = (year, month) => (year ? year + (month ? '.' + Number(month) : '') : '');
const range = (from, to, open) => (from || to ? [from, to || (open ? '현재' : '')].filter(Boolean).join('~') : '');
/** '1979~1983년 서울대학교' · '1989년 ~ 2002년 : KBS' · '피아트 (1955년~1959년)' → {d, label} */
export function dated(line) {
  const text = plain(line).replace(/\s+/g, ' ').trim();
  const Y = '(\\d{4})년?(?:\\s*(\\d{1,2})월)?(?:\\s*\\d{1,2}일)?', TO = '\\s*[~∼–-]\\s*';
  let m = text.match(new RegExp(`^${Y}${TO}(?:${Y}|(현재))?\\s*[:：]?\\s*(\\D.*)$`));
  if (m) return { d: range(stamp(m[1], m[2]), stamp(m[3], m[4]), true), label: m[6] };
  m = text.match(/^(\d{4})년(?:\s*(\d{1,2})월)?(?:\s*\d{1,2}일)?\s*[:：]?\s*(\D.*)$/);
  if (m) return { d: stamp(m[1], m[2]), label: m[3] };
  m = text.match(new RegExp(`^(.+?)\\s*\\(${Y}(?:${TO}(?:${Y}|(현재))?)?\\)$`));
  if (m) return { d: /[~∼–-]/.test(text.slice(m[1].length)) ? range(stamp(m[2], m[3]), stamp(m[4], m[5]), true) : stamp(m[2], m[3]), label: m[1] };
  return { d: '', label: text };
}
export function careerBook(person) {
  const wiki = person.wiki || {}, lists = wiki.x || {}, rows = [];
  const add = (kind, label, d = '', more = {}) => { if (label) rows.push({ kind, label, d, source: '위키백과', ...more }); };
  const span = (row) => range(row.start && String(row.start), row.end && String(row.end), false);
  if (person.career_timeline?.length) {
    for (const row of person.career_timeline) {
      const own = row.start ? { d: range(stamp(row.start, row.start_month), stamp(row.end, row.end_month), row.open), label: row.label } : dated(row.label);
      add('경력', own.label, own.d);
    }
  } else for (const line of lists.career || []) { const row = dated(line); add('경력', row.label, row.d); }
  for (const line of lists.edu || []) { const row = dated(line); add('학력', row.label, row.d); }
  for (const line of lists.award || []) { const row = dated(line); add('수상', row.label, row.d); }
  for (const line of lists.work || []) { const row = dated(line); add('저서·작품', row.label, row.d); }
  for (const row of person.agencies || []) add('소속사', row.name, span(row), { note: row.current ? '현 소속' : '', org: person.org_links?.[row.name] });
  for (const field of ['member_of', 'record_labels']) for (const row of person[field] || []) {
    const name = typeof row === 'string' ? row : row.name;
    add(field === 'member_of' ? '소속 단체' : '음반사', name, typeof row === 'string' ? '' : span(row), { source: '위키데이터', org: person.org_links?.[name] });
  }
  return { intro: wiki.s || '', url: wiki.url || '', rows, estimated: person.edu_estimated || [] };
}
