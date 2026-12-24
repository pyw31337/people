/* 메인 「다양한 관계로 엮어 보기」와 모아보기(explore.html)가 함께 쓰는 도우미.
   자료: data/explore.json(접점·기관·화제 인물 연결) · data/people_groups.json · data/people_clusters.json · data/careers.json.
   모든 숫자는 파일 값을 그대로 쓰고, 화면에서는 정렬·자르기만 한다. */
import { avatar, element, getJSON, link, profileURL } from './people-common.js';

export const KIND_LABEL = {
  training: '연수원', dept: '학과', cohort: '입학 동기', parent_school: '자녀 학교', assembly: '국회', party: '정당', born: '출생연도',
  award: '수상', team: '팀', member: '단체 회원', office: '직위', org: '기관', role: '역할', career_path: '경력 경로', work: '작품',
  school: '동문', region: '출신 지역',
  crime_role: '사건 기록', crime_kind: '사건 유형', crime_sentence: '확정 형량', crime_era: '사건 시기', crime_official: '사건 관여'
};
export const num = (value) => Number(value || 0).toLocaleString('ko-KR');

/** 묶음 하나의 모아보기 주소. kind: people_groups 종류 또는 school·region·type·ties */
export function exploreURL(kind, label) {
  return 'explore.html?' + new URLSearchParams({ k: kind, g: label });
}

let explorePromise;
export function loadExplore() {
  explorePromise ??= getJSON('data/explore.json').catch((error) => { explorePromise = undefined; throw error; });
  return explorePromise;
}

/* ── 사진: 렛츠피플 사진 색인(data/ph, 256조각)을 필요한 조각만 읽어 채운다 ── */
const photoShards = new Map();
async function shardOf(key) {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(key)));
  return String(parseInt([...bytes.slice(0, 3)].map((x) => x.toString(16).padStart(2, '0')).join(''), 16) % 256).padStart(3, '0');
}
export async function photoOf(id) {
  if (!/^wd-Q\d+$/.test(id)) return '';
  const key = 'wd:' + id.slice(3);
  try {
    const shard = await shardOf(key);
    if (!photoShards.has(shard)) photoShards.set(shard, getJSON('data/ph/' + shard + '.json').catch(() => ({})));
    return (await photoShards.get(shard))[key] || '';
  } catch { return ''; }
}

/** root 안의 [data-pid] 얼굴 틀에 사진을 채운다. */
export function fillPhotos(root) {
  for (const frame of root.querySelectorAll('[data-pid]:not([data-pdone])')) {
    frame.dataset.pdone = '1';
    photoOf(frame.dataset.pid).then((url) => {
      if (!url || !frame.isConnected) return;
      const img = element('img');
      img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
      img.addEventListener('error', () => img.remove(), { once: true });
      img.src = url;
      frame.append(img);
    });
  }
}

export function face(member, className = 'avatar') {
  const frame = avatar(member.name, '', className);
  frame.dataset.pid = member.id;
  return frame;
}

/** 얼굴 줄(최대 limit명) — 각 얼굴은 프로필로 이어진다. */
export function faces(members, limit = 5) {
  const row = element('span', null, 'wv-faces');
  for (const member of members.slice(0, limit)) {
    const anchor = link(null, profileURL(member.id), 'stem-face');
    anchor.setAttribute('aria-label', member.name);
    anchor.append(face(member));
    row.append(anchor);
  }
  return row;
}

export function nameLinks(members, limit = 4) {
  const box = element('span', null, 'wv-names');
  members.slice(0, limit).forEach((member, index) => {
    if (index) box.append(' · ');
    box.append(link(member.name, profileURL(member.id)));
  });
  return box;
}

/** 접점 칩 — 눌러서 그 묶음 모아보기로. */
export function groupChip(group) {
  const chip = group.kind === 'work'
    ? element('span', null, 'wv-chip')
    : link(null, exploreURL(group.kind, group.label), 'wv-chip');
  chip.append(element('i', KIND_LABEL[group.kind] || group.kind), element('b', group.label));
  if (group.kind !== 'work' && group.count) chip.append(element('em', num(group.count) + '명', 'num'));
  if (group.detail?.length) chip.append(element('em', group.detail.join(' · ')));
  return chip;
}
