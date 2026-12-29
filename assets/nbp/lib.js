/* 렛츠뉴스 인물·엔티티 디자인 시스템(v2) 공통 모듈: 실제 데이터 → 컴포넌트(HTML 문자열). 문서: docs/design-system.md 「인물 페이지 v2」
   컴포넌트 클래스: .sh(섹션 헤더) .facts(사실 목록) .stat(수치) .tl(연대기) .era(생애 단계) .bars/.stack/.spark(차트)
   .pchip(인물 칩) .arow(기사 행) .acard(썸네일 기사) .quote(발언) .exp(펼치기) .seg(세그먼트 필터) */
const NB = (() => {
  /* 원본 메타데이터에 남은 HTML 중점·공백 엔티티는 화면에 그대로 내보내지 않는다.
     UI 구분자는 마크업에서만 별도로 만든다. */
  const cleanText = s => String(s ?? '').replace(/&(middot|#183|#x0*B7);/gi, ' ').replace(/&(nbsp|#160);/gi, ' ').replace(/\s{2,}/g, ' ').trim();
  const esc = s => cleanText(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const ic = (n, on) => `<svg class="ic" aria-hidden="true"><use href="#i-${n}${on ? '-f' : ''}"/></svg>`;
  const num = n => Number(n).toLocaleString('ko-KR');
  const won = k => { /* 천원 → 'n억 n,nnn만 원' */
    const man = Math.round(k / 10), eok = Math.floor(man / 10000), rest = man % 10000;
    return ((eok ? eok + '억' : '') + (rest ? ' ' + num(rest) + '만' : '')).trim() + ' 원';
  };
  const eok1 = k => (k / 100000).toFixed(1).replace(/\.0$/, '') + '억';
  const dot = s => String(s || '').replace(/~/g, '–').replace(/-/g, '.');
  const md = t => { const d = String(t || '').slice(0, 10).split('-'); return d.length < 3 ? '' : `${+d[1]}.${+d[2]}`; };
  const DOW = '일월화수목금토';
  /* LDS §27: 2026.12.16 (수) — 요일은 실제 날짜로 계산 */
  const ymd = t => { const s = String(t).slice(0, 10), m = s.match(/^(\d{4})-(\d{2})-(\d{2})$/); return m ? `${m[1]}.${m[2]}.${m[3]} (${DOW[new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).getUTCDay()]})` : s.replace(/-/g, '.'); };
  const dayLabel = t => { const d = new Date(String(t || '').slice(0, 10) + 'T00:00:00+09:00'); if (isNaN(d)) return '날짜 미상'; return ymd(String(t).slice(0, 10)); };
  const titleClean = s => String(s).replace(/\s+-\s+[^-]{2,30}$/, '').trim();

  /* 생애 이벤트 분류 */
  const EVG = { birth: '성장', edu: '학업', career: '경력', military: '병역', ruling: '법조', business: '시민사회', election: '선거', office: '공직' };
  const EVI = { birth: 'user', edu: 'school', career: 'briefcase', military: 'shield', ruling: 'gavel', business: 'building-community', election: 'checkbox', office: 'building-bank' };
  const FILTERS = [
    ['전체', () => true],
    ['성장·학업', e => ['birth', 'edu', 'military'].includes(e.typ) || e.stage === '출생·성장' || e.stage === '학업'],
    ['경력·활동', e => ['career', 'ruling', 'business', 'work', 'team', 'mem', 'emp'].includes(e.typ) && !['출생·성장', '정치 활동'].includes(e.stage)],
    ['선거·공직', e => ['election', 'office', 'pos', 'party'].includes(e.typ) || e.stage === '정치 활동'],
  ];
  const ERAS = [];
  const yearOf = e => { const m = String(e.d).match(/\d{4}/); return m ? +m[0] : 1964; };

  /* ── 컴포넌트 ── */
  const sh = (title, opt = {}) => { const head = `${opt.icon ? ic(opt.icon) : ''}<span>${esc(title)}</span>${opt.count != null ? `<span class="sh-n">${esc(opt.count)}</span>` : ''}`; return `<header class="sh"><h2 class="sh-t">${opt.href ? `<a class="lk sh-lk" href="${esc(opt.href)}">${head}</a>` : head}</h2>${opt.aside ? `<div class="sh-a">${opt.aside}</div>` : ''}</header>`; };
  const facts = rows => `<dl class="facts">${rows.map(([k, v, icon]) => `<div class="facts-r"><dt>${icon ? ic(icon) : ''}${esc(k)}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
  const stat = (label, value, unit = '', sub = '', extra = '', href = '') => { const plain = String(value == null ? '' : value).trim(); const rollable = /^[\d,]+(?:\.\d+)?(?:억|만|조)?$/.test(plain); const inner = `<div class="stat-l">${esc(label)}</div><div class="stat-v">${rollable ? `<span data-roll="${esc(plain)}">0</span>` : esc(value)}<small>${esc(unit)}</small></div>${sub ? `<div class="stat-s">${sub}</div>` : ''}${extra}`; return href ? `<a class="stat stat--link" href="${esc(href)}" aria-label="${esc(label)} ${esc(plain)}${esc(unit)} 목록 보기">${inner}</a>` : `<div class="stat">${inner}</div>`; };
  const exp = (label, count, body, open = false, id = '') => `<div class="exp${open ? ' is-open' : ''}"${id ? ` id="${id}"` : ''}><button class="exp-b" type="button" aria-expanded="${open}"><span>${esc(label)}</span>${count != null ? `<span class="exp-n">${esc(count)}</span>` : ''}${ic('chevron-down')}</button><div class="exp-c"${open ? '' : ' hidden'}>${body}</div></div>`;
  const seg = (name, items, cur = 0) => `<div class="seg" role="tablist" data-seg="${name}">${items.map((t, i) => `<button type="button" role="tab" class="seg-i${i === cur ? ' is-on' : ''}" aria-selected="${i === cur}" data-i="${i}">${esc(t[0] ?? t)}${t[1] != null ? `<span class="seg-n">${t[1]}</span>` : ''}</button>`).join('')}</div>`;
  const pchip = (p, sub = '', href = p.href, customTip = null) => {
    const tag = href ? 'a' : 'span';
    const isHtml = customTip && (customTip.startsWith('<') || customTip.includes('class='));
    let tipAttr = '';
    if (isHtml) {
      tipAttr = ` data-tip="${esc(customTip)}" data-tip-html="1"`;
    } else if (customTip) {
      tipAttr = ` data-tip="${esc(customTip)}"`;
    } else if (sub && sub !== p.name) {
      tipAttr = ` data-tip="${esc(sub)}"`;
    }
    return `<${tag} class="pchip"${href ? ` href="${esc(href)}"` : ''}${tipAttr}>${p.photo ? `<img src="${esc(p.photo)}" alt="" loading="lazy" width="32" height="32" data-lds-blur>` : `<span class="pchip-av">${ic('user')}</span>`}<span class="pchip-t"><b>${esc(p.name)}</b>${sub ? `<small>${esc(sub)}</small>` : ''}</span></${tag}>`;
  };
  /* 행에는 제목이 이미 보인다. 실제 수집한 요약이 있을 때만 미리보기를
     띄워 같은 제목을 말풍선에 되풀이하지 않는다. */
  const articleTip = a => {
    const summary = cleanText(a.desc || '');
    return summary ? [summary, [a.press, ymd(a.t || a.d)].filter(Boolean).join(' · ')].filter(Boolean).join('\n') : '';
  };
  const arow = a => {
    const title = titleClean(a.title), tip = articleTip(a);
    return `<a class="arow${a.img ? ' has-thumb' : ''}" href="${esc(a.url)}" target="_blank" rel="noopener"${tip ? ` data-tip="${esc(tip)}"` : ''}${a.img ? ` data-thumb="${esc(a.img)}"` : ''}><time>${esc(md(a.t))}</time>${a.img ? `<img class="arow-img" src="${esc(a.img)}" alt="" loading="lazy" decoding="async" data-lds-blur>` : ''}<span class="arow-t">${esc(title)}</span><span class="arow-p">${esc(a.press)}</span></a>`;
  };
  const BASE = (document.querySelector('meta[name=nb-base]') || {}).content || '../';
  const href = { p: id => `${BASE}person/?id=${encodeURIComponent(id)}`, g: k => `${BASE}e/?k=${encodeURIComponent(k)}`, e: k => `${BASE}e/?k=${encodeURIComponent(k)}` };
  /* 압축 JSON(.json.gz) 읽기: 화면이 직접 풂 */
  const gz = async url => { const r = await fetch(url); if (!r.ok) throw new Error(r.status); if (!('DecompressionStream' in window)) throw new Error('no gzip'); return JSON.parse(await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).text()); };
  const shard = async (s, n) => { const b = new Uint8Array(await crypto.subtle.digest('SHA-1', new TextEncoder().encode(s))); return parseInt([...b.slice(0, 3)].map(x => x.toString(16).padStart(2, '0')).join(''), 16) % n; };
  const RAW = 'https://raw.githubusercontent.com/pyw31337/news/';
  const acard = a => `<a class="acard" href="${esc(a.url)}" target="_blank" rel="noopener"><span class="acard-img"><img src="${esc(a.img)}" alt="" loading="lazy" decoding="async" data-lds-blur><span class="acard-play" aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M8 5v14l11-7z"/></svg></span></span><span class="acard-t">${esc(titleClean(a.title))}</span><span class="acard-m"><span class="acard-src">${esc(a.press)}</span><time>${esc(ymd(a.t))}</time></span></a>`;
  const quote = q => {
    const evidence = [q.press, ymd(q.d)].filter(Boolean).join(' · '), tip = [q.quote, evidence].filter(Boolean).join('\n');
    return `<figure class="quote${q.hot ? ' is-hot' : ''}"${q.heat ? ` data-heat="${q.heat}"` : ''}${tip ? ` data-tip="${esc(tip)}"` : ''}><blockquote>${q.hot ? `<span class="quote-hot">${ic('flame')}화제 ${q.heat}</span>` : ''}${esc(q.quote)}</blockquote><figcaption>${q.url ? `<a href="${esc(q.url)}" target="_blank" rel="noopener" class="quote-src">${esc(evidence || '원문 보기')}${ic('external-link')}</a>` : esc(evidence)}</figcaption></figure>`;
  };
  const tlItem = e => `<li class="tl-i" data-typ="${esc(e.typ)}"${e.url ? ` data-tip="${esc([e.title, e.desc, e.src].filter(Boolean).join('\n'))}"` : ''}><span class="tl-d">${esc(dot(e.d))}</span><span class="tl-dot">${ic(EVI[e.typ] || 'calendar')}</span><div class="tl-b">${e.url ? `<a class="tl-t" href="${esc(e.url)}" target="_blank" rel="noopener">${esc(e.title)}</a>` : `<b class="tl-t">${esc(e.title)}</b>`}<p class="tl-x">${esc(e.desc)}</p>${e.src ? (e.url ? `<a class="tl-s" href="${esc(e.url)}" target="_blank" rel="noopener" data-tip="${esc(e.src)}">${ic('info-circle')}<span class="sr-only">출처</span></a>` : `<span class="tl-s" data-tip="${esc(e.src)}">${ic('info-circle')}<span class="sr-only">출처</span></span>`) : ''}</div></li>`;
  const tl = evs => `<ol class="tl">${evs.map(tlItem).join('')}</ol>`;
  /* 생애 단계: eras=[{y,name,role,href,now,n}] — 데이터에서 만든 구간만 */
  const era = (eras, mode = 'auto') => `<ol class="era era--${mode}" style="--era-cols:${Math.min(7, eras.length)}">${eras.map(r => `<li class="era-i${r.now ? ' is-now' : ''}"><span class="era-y">${esc(r.y)}</span>${r.href ? `<a class="era-n" href="${esc(r.href)}">${esc(r.name)}</a>` : `<b class="era-n">${esc(r.name)}</b>`}${r.role ? `<span class="era-r">${esc(r.role)}</span>` : ''}${r.n ? `<span class="era-c" aria-hidden="true">${'<i></i>'.repeat(Math.min(12, r.n))}</span>` : ''}</li>`).join('')}</ol>`;

  /* 날짜별 기사 묶음 */
  const agroup = (list, cnt = {}) => { const g = {}; list.forEach(a => (g[(a.t || '').slice(0, 10)] ||= []).push(a)); return Object.keys(g).sort().reverse().map(d => `<div class="aday"><div class="aday-h">${dayLabel(d)}<small>${cnt[d] ?? g[d].length}건</small></div><div class="alist">${g[d].map(arow).join('')}</div></div>`).join(''); };
  /* 막대(HTML): items=[[label,value,cls?]] — 라벨은 HTML이라 폭이 바뀌어도 글자 크기 유지 */
  const hbars = (items, opt = {}) => { const max = Math.max(...items.map(x => x[1]), 1); return `<ul class="hbars">${items.map(([l, v, c]) => `<li class="hbars-i ${c || ''}" tabindex="0" data-tip="${esc(`${l}\n${opt.fmt ? opt.fmt(v) : num(v)}`)}"><span class="hbars-l">${esc(l)}</span><span class="hbars-tr"><span class="hbars-f" style="width:${(v / max * 100).toFixed(1)}%"></span></span><span class="hbars-v">${opt.fmt ? opt.fmt(v) : num(v)}</span></li>`).join('')}</ul>`; };
  /* 세로 막대(연도별): 라벨 간격은 CSS가 폭에 따라 솎아 냄 */
  const vbars = (items, opt = {}) => { const max = Math.max(...items.map(x => x[1]), 1); return `<div class="vbars ${opt.cls || ''}" style="--n:${items.length}">${items.map(([l, v, hi]) => `<div class="vbars-i${hi ? ' is-hi' : ''}" tabindex="0" role="img" aria-label="${esc(`${l}, ${v}건`)}" data-tip="${esc(`${l}\n${v}건`)}"><span class="vbars-f" style="height:${Math.max(2, v / max * 100).toFixed(1)}%"></span>${l ? `<span class="vbars-l">${esc(l)}</span>` : ''}</div>`).join('')}</div>`; };
  /* 누적 막대: parts=[[label,value,cls]] */
  const stack = (parts, opt = {}) => { const tot = parts.reduce((s, p) => s + p[1], 0); return `<div class="stack"><div class="stack-bar">${parts.filter(p => p[1] > 0).map(([l, v, c]) => `<span class="stack-s ${c}" style="flex:${v}"></span>`).join('')}</div>${opt.legend === false ? '' : `<ul class="stack-lg">${parts.map(([l, v, c]) => `<li class="${c}"><i></i>${esc(l)}<b>${opt.fmt ? opt.fmt(v) : num(v)}</b>${opt.pct ? `<small>${Math.round(v / tot * 100)}%</small>` : ''}</li>`).join('')}</ul>`}</div>`; };
  /* 스파크라인(SVG 선만, 글자 없음) */
  const spark = (vals, opt = {}) => { const w = 300, h = 64, max = Math.max(...vals, 1), st = w / (vals.length - 1 || 1); const pts = vals.map((v, i) => `${(i * st).toFixed(1)},${(h - 4 - v / max * (h - 8)).toFixed(1)}`); return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><path class="spark-a" d="M0,${h} L${pts.join(' L')} L${w},${h} Z"/><path class="spark-l" d="M${pts.join(' L')}" vector-effect="non-scaling-stroke"/></svg>`; };
  /* 도넛(SVG 원호만) */
  const donut = (parts, center = '') => { const tot = parts.reduce((s, p) => s + p[1], 0) || 1; let a = 0; const r = 15.915; return `<div class="donut"><svg viewBox="0 0 36 36" aria-hidden="true"><circle class="donut-bg" cx="18" cy="18" r="${r}"/>${parts.map(([l, v, c]) => { const s = `<circle class="donut-s ${c}" cx="18" cy="18" r="${r}" stroke-dasharray="${(v / tot * 100).toFixed(2)} ${(100 - v / tot * 100).toFixed(2)}" stroke-dashoffset="${(25 - a).toFixed(2)}"/>`; a += v / tot * 100; return s; }).join('')}</svg><div class="donut-c">${center}</div></div>`; };

  const assetParts = r => [['건물', r.cats['건물'] || 0, 'k1'], ['예금', r.cats['예금'] || 0, 'k2'], ['채권', r.cats['채권'] || 0, 'k3'], ['정치자금 예금', r.cats['정치자금법에따른정치자금의수입및지출을위한예금계좌의예금'] || 0, 'k4'], ['자동차 등', r.cats['부동산에관한규정이준용되는권리와자동차·건설기계·선박및항공기'] || 0, 'k5'], ['회원권', r.cats['회원권'] || 0, 'k5']];
  const voteParts = s => [['찬성', s['찬성'] || 0, 'pos'], ['반대', s['반대'] || 0, 'neg'], ['기권', s['기권'] || 0, 'warn'], ['불참', s['불참'] || 0, 'mute']];

  /* 누적 세로 막대(연도×분류) */
  const vstack = (rows, keys, opt = {}) => { const tot = r => keys.reduce((s, k) => s + (r[1][k[0]] || 0), 0); const max = Math.max(...rows.map(tot), 1); return `<div class="vbars vstack ${opt.cls || ''}" style="--n:${rows.length}">${rows.map(r => { const [l, c] = r, t = tot(r), lb = opt.lab ? opt.lab(l) : l, label = opt.tip ? opt.tip(l) : l, detail = keys.filter(k => c[k[0]]).map(k => `${k[0]} ${c[k[0]]}건`).join('\n'); return `<div class="vbars-i" tabindex="0" role="img" aria-label="${esc(`${label}, ${detail || t + '건'}`)}" data-tip="${esc(`${label}\n${detail || t + '건'}`)}"><span class="vstack-col" style="height:${t ? Math.max(2, t / max * 100).toFixed(1) : 0}%">${keys.map(k => c[k[0]] ? `<span class="${k[1]}" style="flex:${c[k[0]]}"></span>` : '').join('')}</span>${lb ? `<span class="vbars-l${opt.lc ? ' ' + opt.lc(l) : ''}">${esc(lb)}</span>` : ''}</div>`; }).join('')}</div>`; };
  /* 재임 기간 막대(간트) */
  const span = d => { const m = String(d).match(/(\d{4})(?:[.\d]*)?(?:\s*[~–-]\s*(\d{4}))?/); if (!m) return null; return [+m[1], m[2] ? +m[2] : +m[1]]; };
  const gantt = (rows, y0, y1, ticks) => `<div class="gantt"><span class="gantt-ax-pad"></span><span class="gantt-ax-pad gantt-ax-pad2"></span><div class="gantt-ax">${ticks.map(t => `<span style="left:${((t - y0) / (y1 - y0) * 100).toFixed(2)}%">${t}</span>`).join('')}</div>${rows.map((r, i) => { const [a, b] = span(r.d) || [y0, y0]; const l = (a - y0) / (y1 - y0) * 100, w = (b - a) / (y1 - y0) * 100, link = r.url || r.href || '', tip = [r.desc, r.src, link ? '근거·상세 정보 열기' : ''].filter(Boolean).join('\n'), aria = [r.title, dot(r.d), tip].filter(Boolean).join(', '), tipAttr = tip ? ` data-tip="${esc(tip)}"` : ''; return `<div class="gantt-r${r.now ? ' is-now' : ''}" data-typ="${esc(r.typ)}" data-g="${esc(r.g || '')}" data-pair="gt-${i}"><span class="gantt-d">${esc(dot(r.d))}</span>${link ? `<a class="gantt-l" href="${esc(link)}"${r.url ? ' target="_blank" rel="noopener"' : ''}${tipAttr}>${esc(r.title)}</a>` : `<button class="gantt-l" type="button"${tipAttr}>${esc(r.title)}</button>`}<span class="gantt-tr" tabindex="0" role="img" aria-label="${esc(aria)}"${tipAttr}><span class="gantt-b${b === a ? ' is-pt' : ''}" style="left:${l.toFixed(2)}%;width:${w.toFixed(2)}%"></span></span></div>`; }).join('')}</div>`;
  /* 축 눈금: 양 끝 + 10년 단위, 너비의 7% 안쪽으로 붙는 눈금은 뺌 */
  const ticks = (y0, y1) => { const g = Math.max(4, (y1 - y0) * .07), t = [y0]; for (let y = Math.ceil(y0 / 10) * 10; y < y1; y += 10) if (y - y0 >= g && y1 - y >= g) t.push(y); t.push(y1); return t; };
  /* 연도별 사진: items=[{y,u,w,h,src,cap}] — 오래된 것부터, 'N년 전' 표기 */
  const ptl = items => { const Y = new Date().getFullYear(); return `<ol class="ptl" style="--ptl-n:${items.length}">${items.map(x => `<li class="ptl-i"><a class="ptl-ph" href="${esc(x.src)}" target="_blank" rel="noopener"><img src="${esc(x.u)}" alt="" width="${x.w}" height="${x.h}" loading="lazy" data-lds-blur></a><b class="ptl-y">${x.y}</b><small class="ptl-a">${Y - x.y ? (Y - x.y) + '년 전' : '올해'}</small><span class="ptl-c">${esc(x.cap)}</span></li>`).join('')}</ol>`; };
  /* 관계 나무: 가운데 인물 → 분류 → 노드 */
  const rtree = (center, cats) => `<div class="rtree"><div class="rt-c">${center}</div><ul class="rt-br">${cats.map(([c, rs]) => `<li><span class="rt-cat">${esc(c)}<small>${rs.length}</small></span><div class="rt-n">${rs.map(r => r.kind === 'person' ? pchip(r.people[0], r.role) : `<span class="rt-g"><b>${esc(r.name)}</b><small>${esc(r.role)}</small></span>`).join('')}</div></li>`).join('')}</ul></div>`;
  /* 섹션 목차 + 스크롤 위치 표시 */
  const toc = (secs, cls = '') => `<nav class="toc ${cls}" aria-label="목차">${secs.map((x, i) => `<a class="toc-i${i ? '' : ' is-on'}" href="#${x.id}"><svg class="ic" aria-hidden="true">${document.getElementById('i-' + x.icon + '-f') ? `<use class="u0" href="#i-${x.icon}"/><use class="u1" href="#i-${x.icon}-f"/>` : `<use href="#i-${x.icon}"/>`}</svg>${esc(x.title)}${x.count ? `<small>${esc(x.count)}</small>` : ''}</a>`).join('')}</nav>`;
  const spy = ids => {
    const links = [...document.querySelectorAll('.toc-i')];
    const set = id => links.forEach(a => {
      const on = a.getAttribute('href') === '#' + id;
      a.classList.toggle('is-on', on);
      if (on) {
        const bar = a.closest('.toc--bar');
        if (bar && bar.offsetParent && !bar._userDragging) {
          bar.scrollTo({ left: Math.max(0, a.offsetLeft - bar.clientWidth / 2 + a.offsetWidth / 2), behavior: 'smooth' });
        }
      }
    });
    const io = new IntersectionObserver(es => es.forEach(en => { if (en.isIntersecting) set(en.target.id); }), { rootMargin: '-25% 0px -65% 0px' });
    ids.forEach(id => io.observe(document.getElementById(id)));
    /* 첫 섹션보다 위(히어로)에 있을 땐 첫 항목을 켬 */
    const top = () => { if (document.getElementById(ids[0]).getBoundingClientRect().top > innerHeight * .25) set(ids[0]); };
    addEventListener('scroll', top, { passive: true });
    return set;
  };
  /* 포인터·키보드·터치 공통 정보 툴팁. 브라우저 title에 의존하지 않아 모바일에서도
     그래프의 기간·값과 기사 미리보기를 같은 방식으로 확인할 수 있다. */
  let tipEl, tipFor, tipTimer;
  const hideTip = () => { clearTimeout(tipTimer); if (tipEl) tipEl.hidden = true; tipFor = null; };
  /* 지연 숨김: 막대·글자처럼 붙어 있는 요소 사이를 지날 때 숨김→표시가 연달아 일어나 깜빡이는 것을 막는다. */
  const hideTipSoon = () => { clearTimeout(tipTimer); tipTimer = setTimeout(hideTip, 90); };
  const showTip = (el, point) => {
    const text = el?.dataset?.tip;
    if (!text) return;
    clearTimeout(tipTimer);
    if (tipFor === el && tipEl && !tipEl.hidden) return; // 같은 요소 안에서 다시 그리지 않는다(깜빡임·애니메이션 재생 방지)

    // 의미없는 중복 툴팁 필터링: 엘리먼트 본문과 툴팁 텍스트가 동일하거나 단순 출처 이름만 있는 경우 미노출
    const trimmed = text.trim();
    const elText = el.textContent?.trim();
    if (elText && (elText === trimmed || elText === trimmed.replace(/^[#\s]+/, '').trim())) return;
    if (['위키데이터', '위키백과', '대한민국 국회', '열린국회정보', '국회 공보'].includes(trimmed)) return;

    if (!tipEl) {
      tipEl = document.createElement('aside');
      tipEl.id = 'nb-tip';
      tipEl.className = 'nb-tip';
      tipEl.setAttribute('role', 'tooltip');
      document.body.append(tipEl);
    }
    tipEl.replaceChildren();

    // 우측 상단 X 닫기 버튼 탑재 (모바일 터치 및 데스크톱 공통 닫기 지원)
    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'nb-tip-close';
    closeBtn.setAttribute('aria-label', '닫기');
    closeBtn.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>';
    closeBtn.onclick = (e) => {
      e.stopPropagation();
      e.preventDefault();
      hideTip();
    };
    tipEl.append(closeBtn);

    const thumb = el.dataset.thumb;
    if (thumb) { const img = document.createElement('img'); img.src = thumb; img.alt = ''; img.loading = 'lazy'; tipEl.append(img); tipEl.classList.add('has-thumb'); }
    else tipEl.classList.remove('has-thumb');
    const body = document.createElement('div');
    body.className = 'nb-tip-body';
    if (el.dataset.tipHtml || text.startsWith('<')) {
      body.innerHTML = text;
    } else {
      text.split('\n').filter(Boolean).forEach((line, i) => { const n = document.createElement(i ? 'span' : 'b'); n.textContent = line; body.append(n); });
    }
    tipEl.append(body); tipEl.hidden = false; tipFor = el;

    const r = el.getBoundingClientRect();
    const w = tipEl.offsetWidth || 340, h = tipEl.offsetHeight || 64;
    const isMobile = window.innerWidth <= 640;

    if (isMobile) {
      // 모바일에서는 화면 중앙(좌우 12px 균등 여백)에 배치하여 절대 잘리지 않도록 함
      tipEl.style.left = '12px';
      tipEl.style.right = '12px';
      tipEl.style.width = 'calc(100vw - 24px)';
      tipEl.style.maxWidth = 'calc(100vw - 24px)';
    } else {
      tipEl.style.removeProperty('right');
      tipEl.style.removeProperty('max-width');
      tipEl.style.width = '';
      const x = point?.clientX ?? r.left + r.width / 2;
      tipEl.style.left = Math.max(12, Math.min(innerWidth - w - 12, x - w / 2)) + 'px';
    }
    let topPos = (point?.clientY != null ? point.clientY + 18 : r.bottom + 10); // 커서 바로 아래가 아니라 18px 띄워 툴팁이 커서를 가리지 않게 한다
    if (topPos + h > innerHeight - 12) {
      topPos = Math.max(12, r.top - h - 10);
    }
    tipEl.style.top = topPos + 'px';
  };
  const pair = (el, on) => { const key = el?.closest('[data-pair]')?.dataset.pair; if (key) document.querySelectorAll(`[data-pair="${CSS.escape(key)}"]`).forEach(x => x.classList.toggle('is-focus', on)); };

  /* 마우스 드래그 & 터치 스와이프 가로 스크롤 (Drag-to-Scroll) */
  const enableDragScroll = (el) => {
    if (!el || el._dragBound) return;
    el._dragBound = true;
    let isDown = false, startX = 0, scrollLeft = 0, isDragging = false;
    let dragTimeout = null;
    el.classList.add('is-drag-scrollable');

    // 브라우저 네이티브 링크/이미지 드래그(고스트 끌림 간섭) 원천 차단
    el.addEventListener('dragstart', e => e.preventDefault());

    el.addEventListener('mousedown', e => {
      if (e.button !== 0) return;
      isDown = true;
      isDragging = false;
      startX = e.clientX;
      scrollLeft = el.scrollLeft;
      el._userDragging = true;
      if (dragTimeout) clearTimeout(dragTimeout);
    });

    const onMove = e => {
      if (!isDown) return;
      const dx = e.clientX - startX;
      if (!isDragging && Math.abs(dx) > 3) {
        isDragging = true;
        el.classList.add('is-dragging');
      }
      if (isDragging) {
        el.scrollLeft = scrollLeft - dx;
        e.preventDefault();
      }
    };

    const onUp = () => {
      if (!isDown) return;
      isDown = false;
      setTimeout(() => el.classList.remove('is-dragging'), 0);
      dragTimeout = setTimeout(() => { el._userDragging = false; }, 800);
      if (isDragging) {
        const prevent = ev => { ev.stopPropagation(); ev.preventDefault(); };
        el.addEventListener('click', prevent, { capture: true, once: true });
        setTimeout(() => el.removeEventListener('click', prevent, { capture: true }), 50);
      }
    };

    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    window.addEventListener('blur', onUp);
  };

  const initDragScroll = (root = document) => {
    const sel = '.seg, .toc--bar, .acards, .chips, .filters, .top nav, .tbl-w, [data-drag-scroll]';
    root.querySelectorAll(sel).forEach(enableDragScroll);
    root.querySelectorAll('.seg').forEach(watchWrap);
  };

  /* 세그먼트가 두 줄 이상으로 줄바꿈되면 .is-wrap(둥근 사각형), 한 줄이면 캡슐 유지 */
  const watchWrap = el => {
    if (el._wrapWatch || !window.ResizeObserver) return;
    el._wrapWatch = true;
    const check = () => {
      const kids = [...el.children];
      if (!kids.length) return;
      const wrapped = kids.some(k => k.offsetTop - kids[0].offsetTop > kids[0].offsetHeight * 0.6);
      el.classList.toggle('is-wrap', wrapped);
    };
    new ResizeObserver(check).observe(el);
    check();
  };

  /* 상호작용: 펼치기, 세그먼트 필터, 그래프/행 툴팁 */
  const bind = (root = document) => {
    initDragScroll(root);

    if (!root._dragObserver && window.MutationObserver) {
      root._dragObserver = new MutationObserver(mutations => {
        for (const m of mutations) {
          if (m.type === 'childList' && m.addedNodes.length) {
            initDragScroll(root);
          }
        }
      });
      root._dragObserver.observe(root === document ? document.body : root, { childList: true, subtree: true });
    }

    root.addEventListener('click', ev => {
      const b = ev.target.closest('.exp-b');
      if (b) {
        const x = b.parentElement, o = !x.classList.contains('is-open');
        const toggle = () => { x.classList.toggle('is-open', o); b.setAttribute('aria-expanded', o); x.querySelector('.exp-c').hidden = !o; };
        /* §32-2 그 자리에서 펼치기 — 연 버튼의 자리에서 내용이 이어서 펼쳐진다 */
        const PM = typeof window !== 'undefined' && window.PeopleMotion;
        if (o && PM && PM.flipOpen) PM.flipOpen(x, toggle, { target: x.querySelector('.exp-c') });
        else toggle();
        return;
      }
      const s = ev.target.closest('.seg-i');
      if (s) { const g = s.parentElement; g.querySelectorAll('.seg-i').forEach(x => { const on = x === s; x.classList.toggle('is-on', on); x.setAttribute('aria-selected', on); }); g.dispatchEvent(new CustomEvent('seg', { bubbles: true, detail: { name: g.dataset.seg, i: +s.dataset.i } })); }
    });
    root.addEventListener('pointerover', ev => { const el = ev.target.closest('[data-tip],[data-pair]'); if (!el) return; pair(el, true); const tip = el.closest('[data-tip]'); if (tip) showTip(tip, ev); });
    root.addEventListener('pointerout', ev => { const el = ev.target.closest('[data-tip],[data-pair]'); if (!el || el.contains(ev.relatedTarget)) return; pair(el, false); const tip = el.closest('[data-tip]'); if (tip === tipFor && !(tipEl && tipEl.contains(ev.relatedTarget))) hideTipSoon(); });
    document.addEventListener('pointerout', ev => { if (tipEl && !tipEl.hidden && ev.target.closest && ev.target.closest('#nb-tip') && !tipEl.contains(ev.relatedTarget) && !(tipFor && tipFor.contains(ev.relatedTarget))) hideTipSoon(); });
    root.addEventListener('focusin', ev => { const el = ev.target.closest('[data-tip],[data-pair]'); if (!el) return; pair(el, true); const tip = el.closest('[data-tip]'); if (tip) showTip(tip); });
    root.addEventListener('focusout', ev => { const el = ev.target.closest('[data-tip],[data-pair]'); if (!el || el.contains(ev.relatedTarget)) return; pair(el, false); if (el.closest('[data-tip]') === tipFor) hideTip(); });

    // 툴팁 외부 터치/클릭 닫기 및 모바일 터치 이벤트
    root.addEventListener('pointerdown', ev => {
      if (ev.target.closest('.nb-tip-close')) return;
      if (tipEl && !tipEl.hidden) {
        if (!tipEl.contains(ev.target) && !ev.target.closest('[data-tip]')) {
          hideTip();
        }
      }
      if (ev.pointerType !== 'touch') return;
      const tip = ev.target.closest('[data-tip]');
      if (tip) {
        if (tipFor === tip) {
          hideTip();
        } else {
          showTip(tip, ev);
          if (tip.dataset.tipHtml || tip.classList.contains('pchip') || !tip.closest('a')) {
            if (tip.closest('a')) ev.preventDefault();
          }
        }
      }
    });
    root.addEventListener('keydown', ev => { if (ev.key === 'Escape') hideTip(); });
  };
  /* 부호 있는 금액(천원) */
  const swon = k => (k < 0 ? '−' : '+') + won(Math.abs(k));
  /* 작은 사실 줄(라벨 위, 값 아래) */
  const mini = rows => `<dl class="mini">${rows.map(([k, v, icon]) => `<div class="mini-r"><dt>${icon ? ic(icon) : ''}${esc(k)}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
  /* 작은 표: head=[...], rows=[[...]] — 숫자 열은 오른쪽 정렬 */
  const table = (head, rows, numCols = []) => `<div class="tbl-w"><table class="tbl"><thead><tr>${head.map((h, i) => `<th${numCols.includes(i) ? ' class="n"' : ''}>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map((c, i) => `<td${numCols.includes(i) ? ' class="n"' : ''}>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  /* 묶음 목록에 이어 붙이기: 같은 묶음이면 기존 목록 끝에 붙임 */
  const grouper = (host, key, head, row) => { let k = null, list = null; return items => { for (const it of items) { const kk = key(it); if (kk !== k) { k = kk; host.insertAdjacentHTML('beforeend', `<div class="aday"><div class="aday-h">${head(kk)}</div><div class="alist"></div></div>`); list = host.lastElementChild.lastElementChild; } list.insertAdjacentHTML('beforeend', row(it)); } }; };
  /* 점진 불러오기: step개씩 render(from,to), 남은 건수 버튼 */
  const more = (host, n, step, render) => { let i = 0; const b = document.createElement('button'); b.type = 'button'; b.className = 'more-b';
    const upd = () => { const left = n - i; b.hidden = left <= 0; b.innerHTML = `<span>더 보기</span><span class="exp-n">${num(left)}건</span>${ic('chevron-down')}`; };
    const go = () => { const to = Math.min(n, i + step); render(i, to); i = to; upd(); };
    host.after(b); b.addEventListener('click', go); go(); return b; };
  /* 장기 기록 분류 → 색(의미 있는 것만 의미색) */
  const HCAT = { '보도': 'k3', '발언': 'k1', '논란': 'warn', '법적': 'neg', '활동': 'mute', '수상': 'pos' };
  const host = p => String(p || '').replace(/^https?:\/\//, '').replace(/^www\./, '').replace(/\/$/, '');
  /* 장기 기록 행: 수집기가 보존한 원문 링크가 있을 때만 새 탭으로 연결한다.
     URL이 없는 과거 스냅샷은 정보를 과장하지 않고, 같은 읽기 전용 행으로 남긴다. */
  const hrow = x => {
    const tag = x.url ? 'a' : 'div', attrs = x.url ? ` href="${esc(x.url)}" target="_blank" rel="noopener"` : '';
    const title = titleClean(x.title), tip = articleTip(x);
    return `<${tag} class="arow hrow${x.img ? ' has-thumb' : ''}"${attrs}${tip ? ` data-tip="${esc(tip)}"` : ''}${x.img ? ` data-thumb="${esc(x.img)}"` : ''}><time>${esc(md(x.d))}</time>${x.img ? `<img class="arow-img" src="${esc(x.img)}" alt="" loading="lazy" decoding="async" data-lds-blur>` : ''}<span class="arow-t">${esc(title)}</span><span class="arow-p">${x.press ? `<span>${esc(host(x.press))}</span>` : ''}<span class="tag ${['논란', '법적', '수상'].includes(x.cat) ? HCAT[x.cat] : ''}">${esc(x.cat)}</span></span></${tag}>`;
  };
  const ym = t => { const d = String(t).slice(0, 7).split('-'); return `${d[0]}년 ${+d[1]}월`; };
  const load = (u, options) => fetch(u, options).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const openAll = () => { if (/[?&]open=1/.test(location.search)) document.querySelectorAll('.exp').forEach(x => { x.classList.add('is-open'); x.querySelector('.exp-b').setAttribute('aria-expanded', true); x.querySelector('.exp-c').hidden = false; }); };
  /* 인물 사진 링크가 깨지면 깨진 아이콘 대신 기본 사람 아이콘으로 바꾼다(전 화면 공통). */
  if (typeof document !== 'undefined') document.addEventListener('error', e => {
    const img = e.target;
    if (!img || img.tagName !== 'IMG' || !img.closest('.pchip, .arow-img, .rt-n, .pc-ph, .av')) return;
    const holder = document.createElement('span'); holder.className = 'pchip-av'; holder.innerHTML = ic('user');
    img.replaceWith(holder);
  }, true);

  return { articleTip, ptl, ticks, href, gz, shard, RAW, BASE, swon, mini, table, grouper, more, HCAT, hrow, ym, toc, spy, vstack, span, gantt, rtree, agroup, esc, cleanText, ic, num, won, eok1, dot, md, ymd, dayLabel, titleClean, EVG, EVI, FILTERS, ERAS, yearOf, sh, facts, stat, exp, seg, pchip, arow, acard, quote, tl, tlItem, era, hbars, vbars, stack, spark, donut, assetParts, voteParts, bind, load, openAll };
})();
