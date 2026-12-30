// 렛츠피플 표시 정제 회귀 테스트 — node --test tests/test_people_format.mjs
// 기준: lets docs/DATA_DISPLAY_STANDARD.md (인물 슬롯 · 결측 숨김 · 목록 구분자 · LDS 날짜)
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  UNKNOWN_NAME, isIdName, isMissing, cleanText, displayName, personName, splitList, formatList,
  koreanText, foreignText, personRole, birthLabel, birthYear
} from '../js/people-format.js';

test('ID 이름 판별: 내부 코드는 이름이 아니다', () => {
  for (const id of ['pol:GF286398', 'A3H7195R', 'UM51067K', '44MAGNUMB', '32269259', '05179989', 'Q123', 'wd:Q123', '홍길동/', '홍길동:']) {
    assert.equal(isIdName(id), true, id);
  }
  for (const name of ['김철수', 'Hilary Duff', '250', '40', '109', '구·시·군의원', '제4대 국회의원', '']) {
    assert.equal(isIdName(name), false, name);
  }
});

test('이름: ID면 대체 한국어 이름을 쓰고, 없으면 빈 값 → 상세는 이름 미확인', () => {
  assert.equal(displayName('힐러리 더프', []), '힐러리 더프');
  assert.equal(displayName('32269259', ['김철수', '제4대 국회의원']), '김철수');
  assert.equal(displayName('32269259', ['제4대 국회의원'], ['제4대 국회의원']), '');
  assert.equal(displayName('A3H7195R', ['음악 프로듀서']), '');
  assert.equal(displayName('pol:GF286398', []), '');
  assert.equal(personName('pol:GF286398', []), UNKNOWN_NAME);
  assert.equal(personName('32269259', ['가가와 도요히코']), '가가와 도요히코');
});

test('목록 구분자: 쉼표·세미콜론·공백 낀 슬래시를 · 하나로 (낱말 안 · 와 / 는 보존)', () => {
  assert.equal(formatList('영화 배우, 영화 프로듀서'), '영화 배우 · 영화 프로듀서');
  assert.equal(formatList('정치인, 변호사'), '정치인 · 변호사');
  assert.equal(formatList('배우, 배우'), '배우');
  assert.equal(formatList(['가수, 배우', '배우']), '가수 · 배우');
  assert.equal(formatList('서울고법 부장판사 / 판사'), '서울고법 부장판사 · 판사');
  assert.equal(formatList('구·시·군의원'), '구·시·군의원');
  assert.equal(formatList('경기도 화성시라선거구 구·시·군의원'), '경기도 화성시라선거구 구·시·군의원');
  assert.equal(formatList('ZDNet Korea IT/과학 기자'), 'ZDNet Korea IT/과학 기자');
  assert.equal(formatList('의료인 · 의사'), '의료인 · 의사');
  assert.equal(formatList('가수 ; 작곡가 | 배우'), '가수 · 작곡가 · 배우');
  assert.equal(formatList('가수, 미상, 없음, N/A'), '가수');
  assert.equal(formatList('가수, 배우, 작곡가, 프로듀서', { max: 3 }), '가수 · 배우 · 작곡가 · 외 1개');
  assert.equal(formatList('가수, Singer', { koreanOnly: true }), '가수');
  assert.deepEqual(splitList(undefined), []);
});

test('영문 설명은 한국어 자리에 넣지 않는다', () => {
  assert.equal(koreanText('American actress (born 1987)'), '');
  assert.equal(foreignText('American actress (born 1987)'), 'American actress (born 1987)');
  assert.equal(koreanText('대한민국의 배우'), '대한민국의 배우');
  assert.equal(foreignText('대한민국의 배우'), '');
  assert.equal(koreanText('미상'), '');
});

test('역할 줄: 한국어 소개 우선, 영문이면 한국어 직업·역할로 대체, 없으면 숨김', () => {
  assert.equal(personRole('대한민국의 제20대 대통령', '대통령', ['정치인']), '대한민국의 제20대 대통령');
  assert.equal(personRole('American actress (born 1987)', '영화 배우, 영화 프로듀서', ['영화 배우']), '영화 배우 · 영화 프로듀서');
  assert.equal(personRole('South Korean cheerleader', '치어리더', ['치어리더']), '치어리더');
  assert.equal(personRole('South Korean singer', 'Singer', ['singer']), '');
  assert.equal(personRole('', '가수, 배우', []), '가수 · 배우');
});

test('생년월일: 해석 가능한 값만 YYYY.MM.DD / YYYY.MM / YYYY년, 나머지는 숨김', () => {
  assert.equal(birthLabel('1987-09-28'), '1987.09.28');
  assert.equal(birthLabel('1977.07'), '1977.07');
  assert.equal(birthLabel('1970년 01월'), '1970.01');
  assert.equal(birthLabel('출생년월: 1975.10'), '1975.10');
  assert.equal(birthLabel('1977.07.??'), '1977.07');
  assert.equal(birthLabel('1987'), '1987년');
  assert.equal(birthLabel('1987년'), '1987년');
  assert.equal(birthLabel('2016.12.29'), '2016.12.29');
  assert.equal(birthLabel('출생년월: 남'), '');
  assert.equal(birthLabel('322'), '');
  assert.equal(birthLabel('출생년월: 3'), '');
  assert.equal(birthLabel('N/A'), '');
  assert.equal(birthLabel(''), '');
  assert.equal(birthLabel(null), '');
  assert.equal(birthYear('1977.07'), '1977');
  assert.equal(birthYear('출생년월: 1975.10'), '1975');
  assert.equal(birthYear('1987-09-28'), '1987');
  assert.equal(birthYear('322'), '');
  assert.equal(birthYear('9999'), '');
});

test('문자열 정리: 엔티티·제로폭·공백·결측 판정', () => {
  assert.equal(cleanText('  동원F&amp;B  라이트\u200b  스탠다드 '), '동원F&B 라이트 스탠다드');
  assert.equal(isMissing('미상'), true);
  assert.equal(isMissing('확인 필요'), true);
  assert.equal(isMissing('-'), true);
  assert.equal(isMissing('가수'), false);
});
