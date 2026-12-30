/* 렛츠피플 표시 계층 정제 — 화면에 내보내기 직전에만 정규화한다(원본 raw 불변).
   기준: pyw31337/lets docs/DATA_DISPLAY_STANDARD.md (§1 결측, §5 인물 슬롯) ·
   공용 SDK sdk/lets-format.js 와 같은 규칙을 people 화면용으로 옮긴 것.

   - 이름 자리에 내부 ID(pol:GF286398 · A3H7195R · 32269259 · Q123)가 오면
     대체할 한국어 이름(별칭)이 있을 때만 쓰고, 없으면 빈 값으로 돌려준다
     (화면은 UNKNOWN_NAME '이름 미확인' 또는 숨김).
   - 영문 위키 설명은 한국어 소개 자리에 넣지 않는다(koreanText / foreignText).
   - 직업·역할 목록의 구분자 `,` `;` `|` 와 공백 낀 `/` `·` 는 ` · ` 하나로.
     공백 없는 `·`(구·시·군의원, 사회·공공)와 `/`(IT/과학, 비상근/등기)는
     낱말 안의 연결 기호라 쪼개지 않는다.
   - 생년월일은 해석 가능한 것만 LDS 표기로: YYYY.MM.DD / YYYY.MM / YYYY년,
     해석할 수 없는 값(‘출생년월: 남’, ‘322’)은 숨긴다(일자를 지어내지 않는다). */

export const UNKNOWN_NAME = '이름 미확인';

/* 내부 ID가 이름 자리에 온 모양들 — data_validation.py CODE_NAME · IDENTIFIER_NAME 과 같은 규칙 + 숫자 코드 */
const ID_COLON = /^[A-Za-z]{2,6}:\S+$/;                  // pol:GF286398, wd:Q123
const ID_CODE = /^(?=.*\d)(?=.*[A-Z])[A-Z0-9]{6,12}$/;    // A3H7195R, UM51067K
const ID_DIGITS = /^\d{5,}$/;                             // 32269259, 05179989 (5자리 이상 숫자만 — '250'·'40'·'109' 같은 예명은 이름)
const ID_QID = /^(?:wd:)?Q\d+$/;                          // Q123, wd:Q123
const ID_TRAIL = /[:/]$/;                                 // '이름:' · '이름/'

export function isIdName(value) {
  const text = String(value ?? '').trim();
  if (!text) return false;
  return ID_COLON.test(text) || ID_CODE.test(text) || ID_DIGITS.test(text) || ID_QID.test(text) || ID_TRAIL.test(text);
}

const MISSING_EXACT = new Set(['', '-', '–', '—', '−', '.', '/', '없음', '미상', '미확인', '정보없음', '정보 없음',
  'n/a', 'na', 'null', 'undefined', 'none', '알수없음', '알 수 없음', '?', '??', 'unknown', '확인 불가', '확인 필요']);
const MISSING_RE = /^(?:정보\s*)?(?:없음|미상|미확인|확인\s*불가|확인\s*필요|알\s*수\s*없음|unknown|n\/?a|null|none)$/i;

export function isMissing(value) {
  if (value == null) return true;
  if (typeof value === 'number') return !Number.isFinite(value);
  if (Array.isArray(value)) return value.length === 0 || value.every(isMissing);
  const text = String(value).trim().toLowerCase();
  return MISSING_EXACT.has(text) || MISSING_RE.test(text);
}

/* HTML 엔티티·제로폭 문자·연속 공백 정리(문자열만 — DOM 에 넣을 때는 쓰는 쪽에서 esc) */
const ENTITIES = { amp: '&', nbsp: ' ', lt: '<', gt: '>', quot: '"', apos: "'", '#39': "'", middot: '·', hellip: '…' };
export function cleanText(value) {
  if (value == null) return '';
  let text = String(value).replace(/[\u200b-\u200f\u2060\ufeff]/g, '').replace(/\u00a0/g, ' ');
  text = text.replace(/&(#x?[0-9a-fA-F]+|[a-zA-Z]+);/g, (match, body) => {
    const lower = body.toLowerCase();
    if (lower[0] === '#') {
      const code = lower[1] === 'x' ? parseInt(lower.slice(2), 16) : parseInt(lower.slice(1), 10);
      if (Number.isFinite(code) && code > 0 && code <= 0x10ffff) { try { return String.fromCodePoint(code); } catch { return match; } }
      return match;
    }
    return Object.prototype.hasOwnProperty.call(ENTITIES, lower) ? ENTITIES[lower] : match;
  });
  return text.replace(/\s+/g, ' ').trim();
}

export const hasHangul = (value) => /[가-힣]/.test(String(value ?? ''));

/* 별칭 하나가 사람 이름처럼 보이는지 — 직업·역할 문구('제4대 국회의원', '음악 프로듀서')는 이름으로 쓰지 않는다 */
const NAME_ALIAS = /^(?:[가-힣]{2,5}|[가-힣]{1,5}(?:[ ·][가-힣]{1,5}){1,2})$/;
const NAME_HINT = /(?:의원|대표|교수|박사|작가|배우|가수|감독|선수|변호사|판사|검사|기자|연구원|활동가|정치인|공무원|장관|시장|군수|구청장|도지사|회장|사장|이사|위원|총리|대통령|프로듀서|작곡가|성우|모델|화가|디자이너|건축가|교사|목사|신부|의사|약사|간호사|학자|과학자|코치|연출가|기획자|개발자|엔지니어|성악가|무용가|사진작가|요리사|작사가|편곡가|아나운서|리포터|해설위원|번역가|통역사|변리사|회계사|세무사|정당인|사무총장|원내대표)$/;

function aliasName(value, exclude) {
  if (!NAME_ALIAS.test(value) || NAME_HINT.test(value)) return '';
  const key = value.replace(/\s+/g, ' ').toLowerCase();
  return (exclude || []).some((word) => cleanText(word).replace(/\s+/g, ' ').toLowerCase() === key) ? '' : value;
}

/* 이름 자리 표시값: ID가 아니면 그대로, ID면 대체 한국어 이름(별칭) 또는 ''(모름). */
export function displayName(name, aliases = [], exclude = []) {
  const text = cleanText(name);
  if (text && !isIdName(text) && !isMissing(text)) return text;
  const list = Array.isArray(aliases) ? aliases : [];
  for (const raw of list) {
    const value = cleanText(raw);
    if (!value || value === text || isIdName(value) || isMissing(value)) continue;
    const hit = aliasName(value, exclude);
    if (hit) return hit;
  }
  return '';
}

/* 사람 이름 자리에 반드시 글자가 있어야 할 때(상세 제목 등) — 없으면 '이름 미확인' */
export function personName(name, aliases = [], exclude = []) {
  return displayName(name, aliases, exclude) || UNKNOWN_NAME;
}

/* 목록 구분자 — 쉼표·세미콜론·파이프·줄바꿈과 '공백 낀' / · 만 쪼갠다.
   공백 없는 · 는 낱말 안 연결(구·시·군의원, 사회·공공), 공백 없는 / 는
   매체·부서 이름(IT/과학, 생활/문화)과 서술식 원문(1927/1928)이라 쪼개지 않는다. */
const LIST_SEP = /\s*[,;|]\s*|\s*[\r\n]+\s*|\s+[\/·]\s+/;

export function splitList(value, opts = {}) {
  const source = Array.isArray(value) ? value : [value];
  const out = [];
  const seen = new Set();
  for (const item of source) {
    if (item == null) continue;
    for (const part of String(item).split(LIST_SEP)) {
      const text = cleanText(part);
      if (!text || isMissing(text)) continue;
      if (opts.koreanOnly && !hasHangul(text)) continue;
      const key = text.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(text);
    }
  }
  return out;
}

export function formatList(value, opts = {}) {
  let items = splitList(value, opts);
  const max = opts.max > 0 ? opts.max : 0;
  if (max && items.length > max) items = [...items.slice(0, max), '외 ' + (items.length - max) + '개'];
  return items.join(' · ');
}

/* 한국어만 — 영문 위키 설명이 한국어 소개 자리에 오지 않게 */
export function koreanText(value) {
  const text = cleanText(value);
  return text && !isMissing(text) && hasHangul(text) ? text : '';
}

/* 한국어가 아닌 원문 설명(영문 등) — 접기·원문 보조 영역에만 내보낸다 */
export function foreignText(value) {
  const text = cleanText(value);
  return text && !isMissing(text) && !hasHangul(text) ? text : '';
}

/* 목록·검색의 역할 줄: 한국어 소개가 우선, 영문 설명이면 한국어 직업·역할로 대체, 그것도 없으면 빈 값(줄 숨김). */
export function personRole(description, primaryRole, occupations, opts = {}) {
  const ko = koreanText(description);
  if (ko) return ko;
  const role = formatList(primaryRole, { ...opts, koreanOnly: true });
  if (role) return role;
  return formatList(occupations, { ...opts, koreanOnly: true });
}

/* ── 생년월일 ─────────────────────────────────────────────────────────────── */

const CURRENT_YEAR = () => new Date().getFullYear();
const pad2 = (n) => (n < 10 ? '0' : '') + n;

function validYmd(y, m, d) {
  if (!(y >= 1000 && y <= CURRENT_YEAR())) return false;
  if (m < 1 || m > 12) return false;
  if (d < 1 || d > 31) return false;
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

/* 생년월일 표시: YYYY.MM.DD / YYYY.MM / YYYY년. 해석할 수 없으면 ''(숨김 — 일자를 지어내지 않는다). */
export function birthLabel(value) {
  let text = cleanText(value);
  if (!text || isMissing(text)) return '';
  text = text.replace(/^(?:출생\s*(?:년월일|년월|연도|일)?|생년월일)\s*[:：]?\s*/, '').trim();
  if (!text || isMissing(text)) return '';
  if (/^\d{8}$/.test(text)) {  // 19770715
    const y = +text.slice(0, 4), m = +text.slice(4, 6), d = +text.slice(6, 8);
    if (validYmd(y, m, d)) return `${y}.${pad2(m)}.${pad2(d)}`;
  }
  let m = text.match(/^(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?/);
  if (m) {
    const y = +m[1], mo = +m[2], d = +m[3];
    const yearOk = y >= 1000 && y <= CURRENT_YEAR();
    if (!yearOk) return '';
    if (validYmd(y, mo, d)) return `${y}.${pad2(mo)}.${pad2(d)}`;
    if (mo >= 1 && mo <= 12) return `${y}.${pad2(mo)}`;   // 1977.07.?? — 일자를 지어내지 않고 월까지만
    return `${y}년`;
  }
  /* 연·월까지만 있는 값: 1977.07 · 1970.01(한국어 연·월 표기) · 출생년월: 1975.10 · 1977.07.?? */
  m = text.match(/^(\d{4})\s*[.\-/년]\s*(\d{1,2})/);
  if (m) {
    const y = +m[1], mo = +m[2];
    if (y < 1000 || y > CURRENT_YEAR()) return '';
    if (mo === 0) return `${y}년`;
    return mo >= 1 && mo <= 12 ? `${y}.${pad2(mo)}` : `${y}년`;
  }
  /* 연도만: 1987 · 1987년 */
  m = text.match(/^(\d{4})(?:\s*년)?/);
  if (m) {
    const y = +m[1];
    return y >= 1000 && y <= CURRENT_YEAR() ? `${y}년` : '';
  }
  return '';
}

/* 생년 연도만(4자리) — 목록의 'YYYY년생' 자리. 해석 불가면 ''. */
export function birthYear(value) {
  const text = cleanText(value);
  if (!text || isMissing(text)) return '';
  const m = text.match(/(?:^|\D)(1[0-9]{3}|20[0-9]{2})(?:\D|$)/);
  if (!m) return '';
  const y = +m[1];
  return y <= CURRENT_YEAR() ? String(y) : '';
}
