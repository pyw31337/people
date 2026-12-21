/* 메인 「다양한 관계로 엮어 보기」 — data/explore.json(scripts/build_public_site.explore_report)을 그대로 그린다.
   접점이 겹치는 사람들 · 기관·단체·경력으로 묶인 사람들 · 렛츠뉴스 화제 인물과 엮어 읽기. 없는 묶음은 그 절만 숨긴다. */
import { element, getJSON, link, profileURL } from './people-common.js';
import { KIND_LABEL, exploreURL, faces, fillPhotos, groupChip, loadExplore, nameLinks, num } from './people-weave.js';

const byId = (id) => document.getElementById(id);
const NEWS_PERSON = (id) => 'https://pyw31337.github.io/news/person/?' + new URLSearchParams({ id: 'wd:' + id.replace(/^wd-/, '') });

function tabs(box, entries, draw) {
  box.replaceChildren();
  entries.forEach(([name, count], index) => {
    const button = element('button', null, 'chip');
    button.type = 'button';
    button.setAttribute('aria-pressed', String(index === 0));
    button.append(name, element('span', num(count), 'c'));
    button.addEventListener('click', () => {
      for (const peer of box.querySelectorAll('button')) peer.setAttribute('aria-pressed', String(peer === button));
      draw(index);
    });
    box.append(button);
  });
  draw(0);
}

function paintTies(data) {
  const all = data.ties || [];
  const sets = [['접점 3곳 이상', all.map((t, i) => [t, i]).filter(([t]) => t.strength >= 3)],
                ['접점 2곳 · 3명 이상', all.map((t, i) => [t, i]).filter(([t]) => t.strength === 2 && t.total >= 3)],
                ['접점 2곳 · 두 사람', all.map((t, i) => [t, i]).filter(([t]) => t.strength === 2 && t.total === 2)]].filter(([, rows]) => rows.length);
  if (!sets.length) return;
  const list = byId('weave-ties-list');
  tabs(byId('weave-ties-tabs'), sets.map(([name, rows]) => [name, rows.length]), (index) => {
    list.replaceChildren(...sets[index][1].map(([tie, at]) => {
      const li = element('li', null, 'weave-item');
      const head = element('div', null, 'weave-head');
      head.append(faces(tie.people, 4));
      const title = element('span');
      title.append(link(null, exploreURL('ties', String(at))));
      title.firstChild.append(element('b', tie.people.slice(0, 3).map((p) => p.name).join(' · ') + (tie.total > 3 ? ` 외 ${num(tie.total - 3)}명` : '')));
      head.append(title);
      const meta = element('p', `서로 다른 접점 ${tie.strength}곳을 함께 가진 ${num(tie.total)}명`, 'weave-meta');
      const chips = element('div', null, 'weave-chips');
      chips.append(...tie.groups.slice(0, 5).map(groupChip));
      li.append(head, meta, chips, link('이 묶음 모아보기 →', exploreURL('ties', String(at)), 'weave-more'));
      return li;
    }));
    fillPhotos(list);
  });
  byId('weave-ties').hidden = false;
}

function paintShelves(data) {
  const shelves = data.shelves || [];
  if (!shelves.length) return;
  const list = byId('weave-shelf-list');
  tabs(byId('weave-shelf-tabs'), shelves.map((s) => [s.title.replace(/로 묶인 사람들|사람들|를 거친|을 거친/g, '').trim() || s.title, s.items.length]), (index) => {
    const shelf = shelves[index];
    const lead = byId('weave-shelf-lead');
    if (lead) {
      lead.dataset.base = lead.dataset.base || lead.textContent;
      lead.textContent = shelf.key === 'crime'
        ? '판결이 확정된 사건 기록의 형량·유형 묶음과, 같은 직위·기관·경력으로 묶인 판사·검사·변호사·법무 인물입니다. 사건을 맡은 사람이 아니며, 피해자는 싣지 않습니다.'
        : lead.dataset.base;
    }
    list.replaceChildren(...shelf.items.map((item) => {
      const li = element('li', null, 'weave-item');
      const head = element('div', null, 'weave-head');
      head.append(faces(item.members, 4));
      const title = element('span');
      title.append(link(null, exploreURL(item.kind || shelf.kind, item.label)));
      title.firstChild.append(element('b', item.label));
      head.append(title);
      li.append(head,
        element('p', `${KIND_LABEL[item.kind || shelf.kind] || ''} · ${num(item.count)}명`, 'weave-meta'),
        nameLinks(item.members, 5),
        link(`${num(item.count)}명 모두 보기 →`, exploreURL(item.kind || shelf.kind, item.label), 'weave-more'));
      return li;
    }));
    fillPhotos(list);
  });
  byId('weave-shelves').hidden = false;
}

async function paintNews(data) {
  const rows = data.news || [];
  if (!rows.length) return;
  const trend = await getJSON('data/trending_people.json').catch(() => null);
  const why = new Map((trend?.people || []).map((p) => [p.id, p]));
  const list = byId('weave-news-list');
  list.replaceChildren(...rows.slice(0, 8).map((row) => {
    const t = why.get(row.id) || {};
    const li = element('li', null, 'weave-item');
    const head = element('div', null, 'weave-head');
    head.append(faces([{ id: row.id, name: row.name }], 1));
    const title = element('span');
    title.append(link(null, profileURL(row.id)));
    title.firstChild.append(element('b', row.name));
    head.append(title);
    li.append(head);
    if (t.why) {
      const p = element('p', null, 'weave-why');
      p.append(t.why_url ? link('“' + t.why + '”', t.why_url) : '“' + t.why + '”');
      if (t.why_press) p.append(' ', element('span', '· ' + t.why_press, 'weave-meta'));
      p.querySelector('a')?.setAttribute('target', '_blank');
      p.querySelector('a')?.setAttribute('rel', 'noopener noreferrer');
      li.append(p);
    }
    if (row.groups.length) {
      const chips = element('div', null, 'weave-chips');
      chips.append(...row.groups.map(groupChip));
      li.append(chips);
      const first = row.groups[0];
      li.append(nameLinks(first.members, 5));
    }
    if (row.peers.length) {
      const peers = element('div', null, 'weave-peers');
      for (const peer of row.peers.slice(0, 3)) {
        const line = element('span');
        line.append('오늘의 화제 ', link(peer.name, profileURL(peer.id)), ' — ' + [...new Set(peer.groups.map((g) => g.label))].join(' · ') + '으로 이어짐');
        peers.append(line);
      }
      li.append(peers);
    }
    const links = element('p', null, 'weave-links');
    links.append(link('프로필', profileURL(row.id)), link('렛츠뉴스 인물 페이지', NEWS_PERSON(row.id)));
    li.append(links);
    return li;
  }));
  fillPhotos(list);
  byId('weave-news').hidden = false;
}

(async () => {
  try {
    const data = await loadExplore();
    paintTies(data);
    paintShelves(data);
    await paintNews(data);
  } catch { /* 보조 구역 — 자료가 없으면 숨은 채로 둔다 */ }
})();
