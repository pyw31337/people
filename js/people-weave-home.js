/* 메인 v2 관계 섹션 3종: 뉴스 속 관계(큰 원형 사진) · 국내 인물 다중 접점(큰 2인 사진) · 같은 곳을 거친 사람들(4×4 큰 사진 갤러리) */
import { avatar, element, getJSON, link, profileURL } from './people-common.js';
import { exploreURL, face, fillPhotos, groupChip, KIND_LABEL, loadExplore, num } from './people-weave.js';

const byId = (id) => document.getElementById(id);
const KR_NAME_RE = /^[가-힣]{2,4}(\s*\([^)]+\))?$/;
const FOREIGN_GROUP_RE = /조선로동당|조선민주주의인민공화국|중국공산당|중국국민당|나치|바이마르|독일의 총리|독일 기독교|영국 총리|미국 상원|미합중국|미국의 대통령|미국의 부통령|프랑스 과학|콜레주 드 프랑스|Knight of the Garter|Blood Order|American Campaign|World War II/i;

function isKoreanTie(row) {
  const groups = row.groups || [];
  if (groups.some((g) => FOREIGN_GROUP_RE.test(g.label || ''))) return false;
  const krPeople = (row.people || []).filter((p) => KR_NAME_RE.test((p.name || '').trim()));
  return krPeople.length >= 2;
}

function makeFace(member, cls, directPhoto) {
  if (directPhoto) {
    const frame = avatar(member.name, directPhoto, cls);
    frame.dataset.pdone = '1';
    return frame;
  }
  return face(member, cls);
}

/* ── Section 2: 뉴스 속 인물들은 어디서 이어져 있을까 ── */
async function paintNews(data) {
  const rows = (data.news || []).filter((r) => (r.groups && r.groups.length) || (r.peers && r.peers.length));
  if (!rows.length) return;
  const trend = await getJSON('data/trending_people.json').catch(() => null);
  const trendMap = new Map((trend?.people || []).map((p) => [p.id, p]));
  const list = byId('weave-news-list');
  if (!list) return;

  // Build up to 4 visual bridge cards (2-column grid)
  const cards = [];
  const usedPairs = new Set();
  for (const row of rows) {
    if (cards.length >= 4) break;
    const t1 = trendMap.get(row.id) || {};
    const peer = (row.peers || []).find((p) => !usedPairs.has([row.id, p.id].sort().join(':'))) || null;
    let partner = null;
    let bridgeLabel = '';
    let bridgeSub = '';
    let groupObj = null;
    if (peer) {
      partner = { id: peer.id, name: peer.name };
      const labels = [...new Set((peer.groups || []).map((g) => g.label))];
      bridgeLabel = labels.slice(0, 2).join(' · ') || '공동 접점';
      bridgeSub = '오늘 함께 화제에 오른 인물';
      groupObj = peer.groups?.[0] || row.groups?.[0] || null;
    } else if (row.groups?.length && row.groups[0].members?.length) {
      groupObj = row.groups[0];
      partner = groupObj.members[0];
      bridgeLabel = groupObj.label;
      bridgeSub = (KIND_LABEL[groupObj.kind] || '공통 묶음') + ' · ' + num(groupObj.count) + '명';
    }
    if (!partner) continue;
    const pairKey = [row.id, partner.id].sort().join(':');
    if (usedPairs.has(pairKey)) continue;
    usedPairs.add(pairKey);
    const t2 = trendMap.get(partner.id) || {};

    const li = element('li', null, 'v2-s2-card');
    const stage = element('div', null, 'v2-s2-stage');

    const p1 = link(null, profileURL(row.id), 'v2-s2-person');
    p1.append(makeFace({ id: row.id, name: row.name }, 'v2-s2-face', t1.photo_url));
    p1.append(element('b', row.name));
    p1.append(element('span', t1.articles_7d ? num(t1.articles_7d) + '건 · ' + num(t1.outlets_7d) + '곳' : '오늘의 화제', 'num'));

    const bridge = element('div', null, 'v2-s2-bridge');
    bridge.append(element('span', bridgeLabel, 'v2-s2-pill'));
    bridge.append(element('div', null, 'v2-s2-line'));
    bridge.append(element('span', bridgeSub, 'v2-s2-sub'));

    const p2 = link(null, profileURL(partner.id), 'v2-s2-person');
    p2.append(makeFace(partner, 'v2-s2-face', t2.photo_url));
    p2.append(element('b', partner.name));
    p2.append(element('span', t2.articles_7d ? num(t2.articles_7d) + '건 · ' + num(t2.outlets_7d) + '곳' : (groupObj?.label || '연결 인물'), 'num'));

    stage.append(p1, bridge, p2);
    li.append(stage);

    const copy = element('div', null, 'v2-s2-copy');
    copy.append(element('h3', bridgeLabel + ' — ' + row.name + ' · ' + partner.name));
    const descText = t1.why
      ? '“' + t1.why + '” — ' + row.name + '과(와) ' + partner.name + '은(는) ' + bridgeLabel + ' 접점으로 이어집니다.'
      : row.name + '과(와) ' + partner.name + '은(는) ' + bridgeLabel + '으로 연결되어 있습니다.';
    copy.append(element('p', descText));
    li.append(copy);

    const foot = element('div', null, 'v2-s2-foot');
    const chips = element('div', null, 'weave-chips');
    for (const g of (row.groups || []).slice(0, 2)) chips.append(groupChip(g));
    foot.append(chips);
    const moreHref = groupObj && groupObj.kind !== 'work' ? exploreURL(groupObj.kind, groupObj.label) : profileURL(row.id);
    foot.append(link('관계 묶음 보기 →', moreHref, 'v2-more-link'));
    li.append(foot);

    cards.push(li);
  }

  if (!cards.length) return;
  list.replaceChildren(...cards);
  fillPhotos(list);
  byId('weave-news').hidden = false;
}

/* ── Section 6: 함께 겹치는 접점이 많은 사람들 (국내 인물 우선 + 큰 2인 사진) ── */
function paintTies(data) {
  const ties = data.ties || [];
  if (!ties.length) return;
  const tabs = byId('weave-ties-tabs');
  const list = byId('weave-ties-list');
  if (!tabs || !list) return;

  const levels = [
    { id: 'all', label: '전체', filter: () => true },
    { id: '3', label: '접점 3곳 이상', filter: (r) => r.strength >= 3 },
    { id: '2', label: '접점 2곳', filter: (r) => r.strength === 2 }
  ];

  const draw = (level) => {
    const matched = ties.filter(level.filter);
    const korean = matched.filter(isKoreanTie);
    const ordered = korean.length >= 2 ? [...korean, ...matched.filter((r) => !isKoreanTie(r))] : matched;
    const picked = ordered.slice(0, 4);

    list.replaceChildren(...picked.map((row) => {
      const people = row.people || [];
      const pair = people.filter((p) => KR_NAME_RE.test((p.name || '').trim())).slice(0, 2);
      const duo = pair.length >= 2 ? pair : people.slice(0, 2);
      const li = element('li', null, 'v2-kr-pair-card');

      const duoBox = element('div', null, 'v2-kr-duo');
      for (const m of duo) {
        const a = link(null, profileURL(m.id), 'v2-kr-duo-link');
        a.setAttribute('aria-label', m.name + ' 프로필 열기');
        a.append(face(m, 'v2-kr-duo-face'));
        duoBox.append(a);
      }

      const body = element('div', null, 'v2-kr-pair-body');
      const badgeTxt = '공통 접점 ' + row.strength + '곳' + (row.total > 2 ? ' · 총 ' + num(row.total) + '명' : '');
      body.append(element('span', badgeTxt, 'v2-chip is-blue'));
      const titleEl = element('h3', null, 'v2-kr-pair-title');
      duo.forEach((m, i) => {
        if (i) titleEl.append(' · ');
        titleEl.append(link(m.name, profileURL(m.id)));
      });
      if (row.total > 2) titleEl.append(element('span', ' 외 ' + num(row.total - 2) + '명', 'v2-kr-pair-etc'));
      body.append(titleEl);

      const labels = (row.groups || []).slice(0, 3).map((g) => g.label).join(', ');
      body.append(element('p', labels + ' 등 서로 다른 분야의 접점을 함께 공유합니다.', 'v2-kr-pair-sub'));

      const chips = element('div', null, 'v2-kr-tie-pills');
      for (const g of (row.groups || []).slice(0, 3)) chips.append(groupChip(g));
      body.append(chips);

      li.append(duoBox, body);
      return li;
    }));
    fillPhotos(list);
  };

  tabs.replaceChildren(...levels.map((level, index) => {
    const btn = element('button', level.label, 'wv-tab');
    btn.type = 'button';
    btn.setAttribute('aria-pressed', String(index === 0));
    btn.addEventListener('click', () => {
      for (const b of tabs.children) b.setAttribute('aria-pressed', String(b === btn));
      draw(level);
    });
    return btn;
  }));
  draw(levels[0]);
  byId('weave-ties').hidden = false;
}

/* ── Section 7: 같은 곳을 거친 사람들 (4×4 큰 사진 갤러리 카드) ── */
function paintShelves(data) {
  const shelves = (data.shelves || []).filter((s) => s.items?.length);
  if (!shelves.length) return;
  const tabs = byId('weave-shelf-tabs');
  const list = byId('weave-shelf-list');
  const lead = byId('weave-shelf-lead');
  if (!tabs || !list) return;

  const draw = (shelf) => {
    if (lead && shelf.title) lead.textContent = shelf.title + ' — 각 묶음을 대표하는 인물들의 사진으로 바로 살펴보고 전체 목록으로 이어집니다.';
    const items = (shelf.items || []).slice(0, 4);
    list.replaceChildren(...items.map((item) => {
      const li = element('li', null, 'v2-place-card');
      const head = element('div', null, 'v2-place-head');
      const left = element('div');
      left.append(element('span', KIND_LABEL[shelf.kind] || shelf.title || '묶음', 'v2-place-kicker'));
      left.append(element('h3', item.label));
      const cnt = link(num(item.count) + '명 전체 →', exploreURL(shelf.kind, item.label), 'v2-place-cnt num');
      head.append(left, cnt);
      li.append(head);

      const faces = element('div', null, 'v2-place-faces');
      for (const m of (item.members || []).slice(0, 4)) {
        const card = link(null, profileURL(m.id), 'v2-place-face');
        card.append(face(m, 'v2-place-face-img'));
        const cap = element('div', null, 'v2-place-face-cap');
        cap.append(element('b', m.name));
        if (m.note) cap.append(element('span', m.note));
        card.append(cap);
        faces.append(card);
      }
      li.append(faces);
      return li;
    }));
    fillPhotos(list);
  };

  tabs.replaceChildren(...shelves.map((shelf, index) => {
    const btn = element('button', KIND_LABEL[shelf.kind] || shelf.title, 'wv-tab');
    btn.type = 'button';
    btn.setAttribute('aria-pressed', String(index === 0));
    btn.addEventListener('click', () => {
      for (const b of tabs.children) b.setAttribute('aria-pressed', String(b === btn));
      draw(shelf);
    });
    return btn;
  }));
  draw(shelves[0]);
  byId('weave-shelves').hidden = false;
}

(async () => {
  try {
    const data = await loadExplore();
    paintTies(data);
    paintShelves(data);
    await paintNews(data);
  } catch { /* 보조 구역 — 자료가 없으면 숨은 채로 둔다 */ }
})();
