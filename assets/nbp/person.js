/* 인물 페이지(1계층, 데이터 기반 공통 화면). 묶음: data/p/x/NNN.json(scripts/people/person_pages.py)
   + 국회(data/pol/people/<id>.json) + 장기 기록(history 브랜치 h/p/<id>.json.gz) + 기사 전체(data 브랜치 t/·db/entities). 빈 섹션은 그리지 않음. */
(async () => {
  const { esc, cleanText, ic, num, href, gz, shard, RAW } = NB, app = document.getElementById('app');
  const qs = new URLSearchParams(location.search);
  const B0 = NB.BASE;
  let id = qs.get('id'), peopleSource = '';
  const loadOwner = async url => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 2000);
    try { return await NB.load(url, { signal: controller.signal }); }
    finally { clearTimeout(timeout); }
  };
  /* 없는 인물(!B)과 연결이 끊겨 못 불러온 경우(failed)를 나눠 안내한다.
     느린 회선에서 조각 받기가 시간을 넘겼다고 '인물을 찾을 수 없습니다'라고 하면
     있는 사람이 없는 것처럼 보인다. */
  const fail = (failed) => {
    const heading = failed ? '프로필을 불러오지 못했습니다' : (window.NB_FAIL_TEXT || '인물을 찾지 못했어요');
    const action = failed
      ? '<button type="button" class="lnk" id="person-retry">다시 시도</button>'
      : `<a class="lnk" href="${window.NB_HOME || B0 + 'people'}">${window.NB_HOME ? '인물 찾기' : '화제 인물 보기'}${ic('arrow-right')}</a>`;
    app.innerHTML = `<section class="hero hero--empty"><div><h1>${heading}</h1>${failed ? '<p class="hero-line">연결이 느리거나 끊겨 프로필을 받지 못했습니다. 잠시 뒤 다시 시도해 주세요.</p>' : ''}<p class="hero-line">${action}</p></div></section>`;
    if (failed) document.getElementById('person-retry')?.addEventListener('click', () => location.reload());
    document.body.dataset.ready = '1';
  };
  try {
    if (window.NB_BUNDLE) { var B = await window.NB_BUNDLE(id, qs); }
    else {
    if (!id && qs.get('n')) id = (await NB.load(B0 + 'data/p/names.json'))[qs.get('n')];
    if (!id) return fail();
    var B = (await NB.load(`${B0}data/p/x/${String(await shard(id, 256)).padStart(3, '0')}.json`))[id];
    }
    /* 인물 원장은 렛츠피플이 관리한다: 렛츠피플 공개 묶음(people/data/p/x)의 값이 우선하고, 모임 링크 키·사진 규격처럼 렛츠뉴스가 가진 부가 정보는 보존한다. */
    const canonicalPeopleId = /^wd:Q[1-9]\d*$/.test(id || '') ? id.replace(':', '-') : '';
    if (!window.NB_BUNDLE && canonicalPeopleId && B?.id === id) try {
      const PL = (await loadOwner(`https://pyw31337.github.io/people/data/p/x/${String(await shard(id, 256)).padStart(3, '0')}.json`))[id];
      if (PL?.id === canonicalPeopleId) {
        for (const k of ['n', 'k', 'o', 'd', 'b', 'dd', 'bp', 'bps', 'nat', 'aka', 'ag', 'memof', 'sportPos', 'src', 'ph', 'L', 'rel', 'car', 'wk']) {
          const v = PL[k];
          if (v == null || v === '') continue;
          if (k === 'src') B.src = { ...(B.src || {}), ...v };
          else if (k === 'ph') { if (!B.ph) B.ph = v; }
          else if (k === 'L') {
          B.L = B.L || {};
          for (const [key, label] of Object.entries(v)) {
            const prev = B.L[key];
            B.L[key] = [label[0], (prev && prev[1]) || 'family', label[2], (prev && prev[3]) || label[3] || null,
              prev && prev[4] != null ? prev[4] : label[4]];
          }
        } else if (k === 'rel') {
          /* 원장 가족 먼저, 전체 rel 뒤에: 중복 가족만 빼고 학연·경력 등은 그대로 남긴다 */
          const ledgerIds = new Set(v.map((row) => row[0]));
          const ledgerNames = new Set(Object.values(PL.L || {}).map((label) => label[0]));
          const rest = [];
          for (const row of B.rel || []) {
            if (!row || !row[0]) continue;
            const newsLabel = (B.L || {})[row[0]] || [];
            if (row[1] === 'family' && (ledgerIds.has(row[0]) || ledgerNames.has(newsLabel[0]))) {
              const hit = v.find((item) => (PL.L || {})[item[0]] && PL.L[item[0]][0] === newsLabel[0]);
              if (hit && B.L && B.L[hit[0]] && !B.L[hit[0]][3] && newsLabel[3]) B.L[hit[0]][3] = newsLabel[3];
              continue;
            }
            rest.push(row);
          }
          B.rel = [...v, ...rest];
        } else if (k === 'car') {
            const old = B.car || {};
            B.car = Object.fromEntries(Object.entries(v).map(([t, rows]) => {
              /* 렛츠피플 원장에는 연도가 없고 렛츠뉴스 수집본에는 있는 경우가 있다.
                 이름이 같으면 렛츠뉴스의 값(연도·딥링크)을 잃지 않는다. */
              const keep = new Map((old[t] || []).map(r => [r[0], [r[1], r[3]]]));
              return [t, rows.map(r => { const k2 = keep.get(r[0]) || ['', '']; return [r[0], r[1] ?? k2[0] ?? null, r[2], r[3] || k2[1] || '']; })];
            }));
            for (const [t, rows] of Object.entries(old)) if (!B.car[t]) B.car[t] = rows;
          } else B[k] = v;
        }
        peopleSource = `https://pyw31337.github.io/people/person.html?id=${canonicalPeopleId}`;
      }
    } catch (e) { /* 렛츠피플 묶음이 없으면 렛츠뉴스 값을 그대로 쓴다 */ }
  } catch (e) { return fail(true); }
  if (!B) return fail();
  /* 표시 정제(js/people-format.js): 이름·설명·직업·생년월일을 화면 직전에만 다듬는다. 원본 B는 그대로 둔다. */
  const PF = window.PeopleFormat || {};
  const rawName = String(B.n ?? '');
  const occExclude = ((B.car && B.car.occ) || []).map((row) => row[0]);
  const nm = PF.personName ? PF.personName(B.n, B.aka, occExclude) : rawName;
  const car = B.car || {}, L = B.L || {};
  const roles = B.hr || [];
  const historySubject = (day, title, link) => {
    if (B.ns === false) return true;
    let original;
    try { original = new URL(link); } catch { return false; }
    if (original.protocol !== 'https:' || ['news.google.com', 'search.naver.com'].includes(original.hostname)) return false;
    return roles.some(([role, start, end]) => {
      const subject = `${rawName} ${role}`;
      return day >= start && (!end || day <= end) && title.startsWith(subject)
        && /^(?:[이가은는]\s|\s*[,，:：·“"])/.test(title.slice(subject.length));
    });
  };
  document.title = `${nm} · ${window.NB_SITE || '렛츠뉴스'}`;
  const officialSpeechId = 'wd-Q12612463';
  /* '영상·공개 반응'은 오늘의 이슈(B.iss)가 붙은 인물에만 쓴다 — 385KB(압축)짜리
     voice.json을 이슈 없는 대부분의 프로필에서도 받던 것을 막는다. */
  const needsVoice = (B.iss || []).length > 0;
  const [Pj, H, Voice, SpeechBoard] = await Promise.all([
    B.pol ? NB.load(`${B0}data/pol/people/${B.pol}.json`).catch(() => null) : null,
    B.h && (B.ns === false || roles.length) ? gz(`${RAW}history/h/p/${B.h}.json.gz`).catch(() => null) : null,
    needsVoice ? NB.load(B0 + 'data/voice.json').catch(() => null) : null,
    id === 'wd:Q12612463'
      ? NB.load(`/people/data/history/${officialSpeechId}.json`).catch(() => null) : null,
  ]);
    const EXTRA_LOGOS = {
    '중앙대학교': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><circle cx="12" cy="12" r="10" fill="#00356b"/><path d="M7 12h10M12 7v10" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="12" r="5" fill="none" stroke="#22d3ee" stroke-width="1.5"/></svg>`,
    '사법연수원': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><circle cx="12" cy="12" r="10" fill="#1e3a8a"/><path d="M12 4v16M4 12h16M7 8l10 8M17 8L7 16" stroke="#fbbf24" stroke-width="1.8" stroke-linecap="round"/><circle cx="12" cy="12" r="3" fill="#ffffff"/></svg>`,
    '경원대학교': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><rect width="24" height="24" rx="5" fill="#0284c7"/><path d="M6 12l6-6 6 6-6 6z" fill="#ffffff"/><path d="M9 12h6" stroke="#0284c7" stroke-width="2"/></svg>`,
    '서울대학교': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><circle cx="12" cy="12" r="10" fill="#0f2042"/><path d="M7 17l5-11 5 11M8.5 13h7" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/><path d="M5 19h14" stroke="#d4af37" stroke-width="1.5"/></svg>`,
    '고려대학교': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><rect width="24" height="24" rx="5" fill="#8b0000"/><path d="M7 6h10v12l-5 3-5-3z" fill="#d4af37"/><path d="M10 10h4v6h-4z" fill="#8b0000"/></svg>`,
    '대한민국 대통령': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><circle cx="12" cy="12" r="10" fill="#0a192f"/><path d="M12 5l2 3.5 4 .5-3 3 .8 4-3.8-2-3.8 2 .8-4-3-3 4-.5z" fill="#eab308"/></svg>`,
    '대한민국 국회의원': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><circle cx="12" cy="12" r="10" fill="#047857"/><circle cx="12" cy="12" r="7.5" fill="none" stroke="#fbbf24" stroke-width="1.2"/><text x="12" y="15" font-size="7.5" font-weight="900" text-anchor="middle" fill="#fbbf24" font-family="sans-serif">國</text></svg>`,
    '경기도지사': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><rect width="24" height="24" rx="5" fill="#0284c7"/><path d="M5 8h4v8H5zm5 4h4v4h-4zm5-4h4v8h-4z" fill="#ffffff"/></svg>`,
    '서울특별시장': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><circle cx="12" cy="12" r="10" fill="#16a34a"/><path d="M7 14c2-4 8-4 10 0" stroke="#ffffff" stroke-width="2" fill="none"/><circle cx="12" cy="8" r="2.5" fill="#ffffff"/></svg>`,
    '청와대': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><path d="M3 13l9-7 9 7v6H3z" fill="#1e40af"/><path d="M6 19v-4h12v4" fill="#ffffff"/></svg>`,
    '더불어민주당': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><rect width="24" height="24" rx="5" fill="#004ea2"/><path d="M6 16V8h4.5a4 4 0 0 1 0 8H6z" fill="#ffffff"/><path d="M8 10v4h2.2a2 2 0 0 0 0-4H8z" fill="#004ea2"/></svg>`,
    '국민의힘': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><rect width="24" height="24" rx="5" fill="#e61e2b"/><path d="M6 8h12v3.5H9.5v4.5H6z" fill="#ffffff"/></svg>`,
    '조국혁신당': `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><rect width="24" height="24" rx="5" fill="#002d62"/><path d="M12 5l2.5 5 5.5.8-4 3.9.9 5.5-4.9-2.6-4.9 2.6.9-5.5-4-3.9 5.5-.8z" fill="#0091ff"/></svg>`
  };
  const lgi = (k, isAvatar = false) => {
    let icon = '';
    const name = k.split(':').slice(2).join(':') || k;
    if (B.lg?.[k]) {
      const cls = isAvatar ? 'lg lg--avatar' : 'lg';
      const size = isAvatar ? 36 : 18;
      return `<img class="${cls}" src="${esc(B.lg[k])}" alt="" width="${size}" height="${size}" loading="lazy">`;
    }
    for (const [key, icStr] of Object.entries(EXTRA_LOGOS)) {
      if (k.includes(key) || name.includes(key)) {
        icon = icStr;
        break;
      }
    }
    if (!icon) {
      icon = `<svg class="lg lg--svg" viewBox="0 0 24 24" width="18" height="18"><rect width="24" height="24" rx="5" fill="#334155"/><path d="M4 10l8-5 8 5-8 5-8-5z" fill="#94a3b8"/><path d="M7 13v4c0 2 2.5 3 5 3s5-1 5-3v-4" stroke="#94a3b8" stroke-width="1.8" fill="none"/></svg>`;
    }
    if (isAvatar) {
      return icon.replace('class="lg lg--svg"', 'class="lg lg--svg lg--avatar"').replace('width="18" height="18"', 'width="36" height="36"');
    }
    return icon;
  };
  const ql = (label) => `<a class="lk" href="people.html?q=${encodeURIComponent(label)}">${esc(label)}</a>`;   const orgLink = (name) => { const row = (B.book?.rows || []).find((x) => x.org && x.label === name); const to = row ? 'org.html?id=' + encodeURIComponent(row.org) : 'people.html?q=' + encodeURIComponent(name); const sym = row ? `<span class="org-sym" data-org-sym="${esc(row.org)}" aria-hidden="true">${esc(name.charAt(0))}</span>` : ''; return `<a class="lk" href="${to}" title="${esc(name)} 소속 인물 보기">${sym}${esc(name)}</a>`; };   const gl = (k, label) => k ? `<a class="lk" href="${href.g(k)}">${lgi(k)}<span>${esc(label)}</span></a>` : ql(label);
  const glist = (items, max = 99) => items.slice(0, max).map(([label, , , k]) => gl(k, label)).join('<i class="sep">·</i>');
  const yr = (a, b) => a ? `${a}${b ? '–' + b : '–'}` : '';

  /* 공직자 재산등록·공보 및 검증된 인적사항 기반 가족 레지스트리 */
  const FAMILY_REGISTRY = {
    '이재명': [
      { name: '김혜경', sub: 'spouse', role: '배우자 · 숙명여대 피아노과', birth: 1966, id: 'wd:Q126683810', photo: 'data:image/webp;base64,UklGRiYHAABXRUJQVlA4IBoHAAAwIwCdASpgAIAAPmEokkYkIiGhqrEMOIAMCWIAx2oBfx3UUhg9V+F/45fNJbH8V+A+cORX2Szt/tV37PmA/YD9YPdp9E/oAf6TqfPQl6WDyiHl5kF3FOGeKNahOqOPMaNheLhX8S7TUtRSWwjmxGT5FYmUKFXWFmqdYySaNqZvf+W+YTy3RPff3lPleRO64tTsn8o8vwmph1nROHZtMz+1Y/xOCpaPgg3/g0GmR3WzOr5LOoeiBASGufrMVAOnCq8axnzSMn5vkb+M4xI5aEOgFak7110vpkdQ09Y1IpY83g1UpsRHkjXfE16SGW/oBufcKPQg2dNlczEHq4wFNBdWD+RIjO+ooneTcHsxpamB/GyhICj6wGd17no6DZJBYCfo0AD+8MQL0+vTmco6fQWpuEUwBL4WooWdQDyYeVKvBo4RBrVNoNettGxb1gBsIhEdjCsxQN4YKiRC02RH7PSZz8UWF1jX3yh/9Yd201kWK1g/CevNDgBPsleqmZYi2+5jnMEJKBrt9LOCNIA6TgNO6b4emA6q3gFDc7YbDK2J9YLF+MnxEYRBpnEb906dpH1FPcK0gJu90BsvkFuma10N9gRaaTKNg0DuO+9IwuG8lS5KodS11uRjT8mHR4mT+6ArF1wsp3R3n5q083YQzo0mqriAXljGUDf8+T9aXZlfVjYBYE7ILHPl4Jfjvyv/dr1K7VYHCMICpRI12oWGTjfNzx/IVUNPDawhb/UqEGeTqJk58A140u3BTbi8YUH4uMQGtLp6pjbZOuTEoxlW8Jmzk10ImxKchkFMNxJ5uIajVebjX2K3z40dvnTglR8Ei76CB8+aO3zodS46UE4zsuFOagCpGWHQNFiNOxBG/vOU6HXCj1MxcQ51SUcu3/S1hrHv088bdcPx+tbv8YC5WNvoQTocigCF35zx1S+84K1aZ0WSY2m4aEaar6pOAv+H55BWM/lPs4ji7+Cd/IDlh3v4LbADb1HTR9Z8CL/tzHNVja33u5movEDLHQLa4rtmaoYE/GI+Xry3UfX58XObWaQ3OiA/cdQkIRC/zDYRkUnTtTMzeU2gETO1E/C0tI497pCXyQ0SIOr4tQy60BTZ+HeRNL9jw93rXHODm3zua1CsEW9wezMk0drwvX8N4BwKg12kFHE55dpRnBlAGYyQj6gjWQ+H9GSwjPP5e4HkucZkSLlUhnz1hf5mOJroa9ljxsN+8XEE+mD1/9NmtlZo8/wiZ8sWswsGrUniOt6mpEdf94Medu9CX+AAEnoP2TxcW7nJtribmtRdsDaFsLgrTaHwvv2Fw3wJ0qbX5Zr1iiXy8NGi7NqQ/tIe3YT0EzahHLwp8VVov2bG9J3y66RxUa8S9uyizWurGZa/a8bk/Gp/rpwjzh2jAcdKahwsM7eAIjQAmyAD0ODzZ2VZhnrWePJ7Gw/8u6D7NsZjWiH2pnNlKnxsVTUkje9VSEWnEhH8vfxqJ5yMQJoDUF77Ww8syq9CKe8Pq/+Gs/75SEkwXXGMKBAgoXmT7JQpxYlfglTPa4beF4eaNvg0Tn39+uzSZjWf8bYyWmhtWEc4JI5ZBvp6gVUF2EMMaSVyircyt/reCxq2Rmbf/0SXjCAd5CdZGNcYg9e8HZ4vP7B1xpCxigNv49votfsmulEa5sX0Rm2qaCsLuLfSO0KMO2Ol8QLLS68shChS00uphVp0GPnDKMfrty82rMa+q6bqqfTV7Ce0odm5K/btylBMAN1vVKbKOTDHFrvDR+Ef2VZ8KjnTegMtKvxHLLZxo5v93EBAbTnxHLBz625tXya77UE67MAIbndWxfzhMm1A36LdDtaMOzFra5M0EMjBXT3isD7Y1oyXdpkD/b0xRJzDlsNSc5OxhvAsra1Kc09jr9piKYtqrw51Hw0Ux9isAXHDa34Z8fsRanlatKQ/LBJjNm7wbZQZ8igJMZtc6C49pm2nu7DnsYp1/e95WJ5qg/nHKaBHuYb7SVsd0LRSzr25dIoXS4uLEYD06N7rsH8RUZqd97ZGcdOQGmCbT8qYw0MaUNXGfx8YbcFuR4shDhCA21VBsP903tM+JTCIFHR2fbRo7H5gbPIBJoc3btNCoPvbbu2/Zl6+n4nl+EylXP7PkPXBE7TM65/pLIepC+bOYGgze16BPOl6DRG1rx+IczXWCWchSON+pEFGyTa33smFQgw0Cm1KGtFa/Rv1ttdf5/+KRxBQBjsZMhdpqrkrbm9SXSWQ4z4AHZcbDoAzM0gSzlH64nBbDcnbKcnHJLLotE1ZWhUut3ooKzX3wPFj2l80G34f0adfgm/IUM2RjEqsinnT9iunWpxdNKOvM8UqcvTGKJdAkFTtZqW1Dfvd0O5FKOq/DreKIr4/d5K6IVcz7q7KJMq9RQwsRy/W2SkX6kJTcHa8TGWwIUOm8ayJE6vAAAA=', summary: '1991년 결혼 이래 정치 여정을 함께해 온 평생의 반려자', points: [{ label: '결혼 및 가족', val: '1991년 변호사 개업 초기 결혼, 슬하 2남' }, { label: '학력 및 이력', val: '숙명여자대학교 피아노과 85학번' }] },
      { name: '이경희', sub: 'father', role: '부친 (故 영양 이씨)', birth: 1932, death: 1986, id: 'fam:lee_kyung_hee', summary: '이재명 대표의 부친, 안동 삼계국교 교사 역임 후 광산 노무 및 환경미화', points: [{ label: '생몰 연도', val: '1932년 ~ 1986년 (향년 54세)' }, { label: '이력 및 연고', val: '경북 안동 삼계국민학교 교사 역임 후 1976년 가족과 경기 성남 이주' }, { label: '본관', val: '영양 이씨(英陽 李氏)' }] },
      { name: '구호명', sub: 'mother', role: '모친 (故 평산 신씨)', birth: 1931, death: 2020, id: 'fam:koo_ho_myung', summary: '이재명 대표의 모친, 성남 상대원시장 공중화장실 청소 관리 등 헌신', points: [{ label: '생몰 연도', val: '1931년 ~ 2020년 3월 13일 (향년 89세)' }, { label: '헌신 이력', val: '성남 상대원공단 및 시장 환경미화·화장실 관리로 7남매 부양' }, { label: '본관', val: '평산 신씨(平山 申氏)' }] },
      { name: '이동호', sub: 'son', role: '장남 (1992년생)', birth: 1992, id: 'fam:lee_dong_ho', summary: '이재명 대표의 장남으로 고려대학교 졸업', points: [{ label: '출생 및 학력', val: '1992년생 (만 34세) · 고려대학교 정경대학 정경학부 행정학과 졸업' }, { label: '공직자 재산신고', val: '국회공직자윤리위원회 재산공개 등록 대상' }] },
      { name: '이연호', sub: 'son2', role: '차남 (1993년생)', birth: 1993, id: 'fam:lee_yeon_ho', summary: '이재명 대표의 차남으로 고려대학교 졸업', points: [{ label: '출생 및 학력', val: '1993년생 (만 33세) · 고려대학교 정경대학 정경학부 행정학과 졸업' }, { label: '공직자 재산신고', val: '국회공직자윤리위원회 재산공개 등록 대상' }] },
      { name: '이재영', sub: 'elder_brother', role: '큰형 (장남)', birth: 1955, id: 'fam:lee_jae_young', summary: '이재명 7남매 중 장남, 건설현장 노동자', points: [{ label: '출생 및 이력', val: '1955년생 (만 71세) · 건설 현장 기능공 근로' }] },
      { name: '이재국', sub: 'elder_brother', role: '둘째형 (차남)', birth: 1959, id: 'fam:lee_jae_guk', summary: '이재명 7남매 중 둘째형, 건설현장 노동자', points: [{ label: '출생 및 이력', val: '1959년생 (만 67세) · 건설 현장 근로' }] },
      { name: '이재선', sub: 'elder_brother', role: '셋째형 (故 공인회계사)', birth: 1960, death: 2017, id: 'fam:lee_jae_sun', summary: '이재명 대표의 셋째 형, 공인회계사 및 박사모 성남지부장 역임', points: [{ label: '생몰 연도', val: '1960년 ~ 2017년 11월 2일 (향년 57세)' }, { label: '직업 및 활동', val: '공인회계사(한국공인회계사회) · 성남참여자치시민연대 집행위원장 · 박사모 성남지부장' }] },
      { name: '박인복', sub: 'brother_in_law', role: '형수 (이재선 배우자)', id: 'fam:park_in_bok', summary: '셋째 형 고 이재선 회계사의 배우자', points: [{ label: '가족 관계', val: '고 이재선 회계사의 부인' }] },
      { name: '이재순', sub: 'elder_sister', role: '큰누나 (장녀)', birth: 1957, id: 'fam:lee_jae_soon', summary: '이재명 7남매 중 장녀', points: [{ label: '출생', val: '1957년생 (만 69세)' }] },
      { name: '이재옥', sub: 'younger_sister', role: '여동생 (故 환경미화원)', birth: 1965, death: 2014, id: 'fam:lee_jae_ok', summary: '이재명 대표의 여동생, 성남 야탑역 환경미화원 재직 중 별세', points: [{ label: '생몰 연도', val: '1965년 ~ 2014년 (향년 49세)' }, { label: '이력', val: '분당 야탑역 환경미화원으로 근무 중 뇌출혈로 안타깝게 작고' }] },
      { name: '이재문', sub: 'younger_brother', role: '남동생 (성남시 환경미화원)', birth: 1966, id: 'fam:lee_jae_moon', summary: '이재명 대표의 막내 남동생, 성남시 환경미화원', points: [{ label: '출생 및 이력', val: '1966년생 (만 60세) · 성남시 환경미화원 재직' }] },
      { name: '김종진', sub: 'father_in_law', role: '장인 (처가)', birth: 1936, id: 'fam:kim_jong_jin', summary: '김혜경 여사의 부친, 서울 송파구 거주 자영업', points: [{ label: '출생 및 연고', val: '1936년생 · 서울 송파구' }] },
      { name: '이영숙', sub: 'mother_in_law', role: '장모 (처가)', id: 'fam:lee_young_sook', summary: '김혜경 여사의 모친', points: [{ label: '가족 관계', val: '김혜경 여사의 친모' }] }
    ],
    '윤석열': [
      { name: '김건희', sub: 'spouse', role: '배우자 · 코바나컨텐츠 대표', birth: 1972, id: 'wd:Q107805133', photo: 'https://commons.wikimedia.org/wiki/Special:FilePath/Kim_Keon-hee_2023.jpg?width=240', summary: '2012년 결혼, 코바나컨텐츠 대표이사 역임', points: [{ label: '출생 및 학력', val: '1972년생 · 경기대 회화과 학사 · 국민대 테크노디자인대학원 박사' }] },
      { name: '윤기중', sub: 'father', role: '부친 (故 연세대 명예교수)', birth: 1931, death: 2023, id: 'wd:Q111175072', summary: '연세대학교 응용통계학과 명예교수, 한국통계학회장·한국경제학회장 역임', points: [{ label: '생몰 연도', val: '1931년 ~ 2023년 8월 15일 (향년 92세)' }, { label: '학력 및 경력', val: '연세대 경제학과 · 일본 히토쓰바시대학 대학원 · 연세대 상경대학 교수' }] },
      { name: '최성자', sub: 'mother', role: '모친 (이화여대 교수 역임)', birth: 1934, id: 'fam:yoon_choi_sung_ja', summary: '이화여자대학교 사범대학 교수 역임', points: [{ label: '학력 및 경력', val: '1934년생 · 이화여자대학교 사범대학 교수 역임' }] },
      { name: '최은순', sub: 'mother_in_law', role: '장모 (사업가)', birth: 1946, id: 'fam:yoon_choi_eun_soon', summary: '김건희 여사의 모친, 요양병원 및 부동산 사업', points: [{ label: '출생', val: '1946년생' }] },
      { name: '윤신원', sub: 'younger_sister', role: '여동생', birth: 1964, id: 'fam:yoon_shin_won', summary: '윤석열 대통령의 유일한 동생', points: [{ label: '출생', val: '1964년생' }] }
    ],
    '문재인': [
      { name: '김정숙', sub: 'spouse', role: '배우자 · 성악가', birth: 1954, id: 'wd:Q29881198', photo: 'https://commons.wikimedia.org/wiki/Special:FilePath/Kim_Jung-sook_-_2019_%2840622605973%29_%28cropped%29.jpg?width=240', summary: '1981년 결혼, 서울시립합창단 단원 역임', points: [{ label: '출생 및 학력', val: '1954년생 · 경희대학교 성악과 74학번' }] },
      { name: '문용형', sub: 'father', role: '부친 (故 흥남농업계장)', birth: 1920, death: 1978, id: 'fam:moon_yong_hyung', summary: '함경남도 함주 출신, 일제강점기 흥남읍사무소 농업계장, 한국전쟁 흥남철수 거제 피란', points: [{ label: '생몰 연도', val: '1920년 ~ 1978년 (향년 58세)' }] },
      { name: '강한옥', sub: 'mother', role: '모친', birth: 1928, death: 2019, id: 'fam:moon_kang_han_ok', summary: '문재인 전 대통령의 모친, 부산 영도 거주', points: [{ label: '생몰 연도', val: '1928년 ~ 2019년 10월 29일 (향년 91세)' }] },
      { name: '문준용', sub: 'son', role: '장남 · 미디어아트 작가', birth: 1982, id: 'wd:Q74499817', summary: '건국대 시각디자인과 · 파슨스 디자인스쿨 석사, 미디어아티스트', points: [{ label: '출생 및 학력', val: '1982년생 · 파슨스 디자인스쿨 MFA' }] },
      { name: '문다혜', sub: 'daughter', role: '장녀 · 갤러리 큐레이터', birth: 1983, id: 'fam:moon_da_hye', summary: '문재인 전 대통령의 장녀', points: [{ label: '출생', val: '1983년생' }] }
    ],
    '한동훈': [
      { name: '진은정', sub: 'spouse', role: '배우자 · 김앤장 미국변호사', birth: 1975, id: 'fam:han_jin_eun_jung', summary: '김앤장 법률사무소 미국변호사, 컬럼비아 로스쿨 LL.M.', points: [{ label: '출생 및 학력', val: '1975년생 · 서울대 법대 93학번 · 컬럼비아 로스쿨' }] },
      { name: '한명수', sub: 'father', role: '부친 (故 AMK 대표이사)', birth: 1947, death: 2004, id: 'fam:han_myung_soo', summary: '어플라이드 머티어리얼즈 코리아(AMK) 대표이사 역임', points: [{ label: '생몰 연도', val: '1947년 ~ 2004년' }] },
      { name: '허수옥', sub: 'mother', role: '모친', birth: 1949, id: 'fam:han_heo_soo_ok', summary: '한동훈 전 대표의 모친', points: [{ label: '출생', val: '1949년생' }] },
      { name: '진형구', sub: 'father_in_law', role: '장인 (전 대검 공안부장)', birth: 1944, id: 'wd:Q61100689', summary: '제21대 대검찰청 공안부장 · 대전고등검찰청 검사장 역임', points: [{ label: '출생 및 경력', val: '1944년생 · 서울대 법대 63학번 · 사법시험 11회' }] }
    ],
    '오세훈': [
      { name: '송현옥', sub: 'spouse', role: '배우자 · 세종대 영화예술학과 교수', birth: 1961, id: 'wd:Q116694691', summary: '오세훈 서울시장의 배우자, 연극연출가 겸 세종대학교 영화예술학과 교수', points: [{ label: '결혼 및 가족', val: '고등학교 시절 만나 결혼, 슬하 2녀(오주원, 오승원)' }, { label: '학력 및 이력', val: '고려대학교 영문학과 학사·석사·박사, 극단 물결 대표' }] },
      { name: '오봉섭', sub: 'father', role: '부친 (故 건설업)', birth: 1933, death: 2003, id: 'fam:oh_bong_seop', summary: '오세훈 시장의 부친, 건설회사 등 재직', points: [{ label: '생몰 연도', val: '1933년 ~ 2003년 (향년 70세)' }, { label: '본관', val: '해주 오씨(海州 吳氏)' }] },
      { name: '사봉은', sub: 'mother', role: '모친 (故)', birth: 1936, death: 2020, id: 'fam:oh_sa_bong_eun', summary: '오세훈 시장의 모친', points: [{ label: '생몰 연도', val: '1936년 ~ 2020년 (향년 84세)' }] },
      { name: '오주원', sub: 'daughter', role: '장녀 · 뮤지컬 배우', birth: 1986, id: 'fam:oh_joo_won', summary: '오세훈 시장의 장녀, 뮤지컬 및 무대 배우로 활동', points: [{ label: '출생 및 학력', val: '1986년생 · 이화여자대학교 무용과 학사' }] },
      { name: '오승원', sub: 'daughter2', role: '차녀', birth: 1988, id: 'fam:oh_seung_won', summary: '오세훈 시장의 차녀', points: [{ label: '출생', val: '1988년생' }] },
      { name: '오세현', sub: 'younger_sister', role: '여동생 · 전 KT 전무', birth: 1963, id: 'fam:oh_se_hyun', summary: '오세훈 시장의 여동생, IT 전문가이자 전 KT·SK텔레콤 전무', points: [{ label: '출생 및 학력', val: '1963년생 · 서울대 컴퓨터공학 학사 · 카네기멜론대 컴퓨터공학 박사' }, { label: '주요 경력', val: 'KT 신사업개발본부장(전무) · SKT 코어엔진TF장(전무)' }] }
    ],
    '김동연': [
      { name: '정우영', sub: 'spouse', role: '배우자', id: 'fam:kim_jung_woo_young', summary: '김동연 경기도지사의 배우자', points: [{ label: '결혼 및 가족', val: '한국신탁은행 재직 시절 인연으로 결혼, 슬하 2남' }] },
      { name: '김진형', sub: 'father', role: '부친 (故)', death: 1968, id: 'fam:kim_jin_hyung', summary: '김동연 지사의 부친, 김 지사가 11세 때 조기 별세', points: [{ label: '가족사', val: '부친의 조기 별세로 청계천 판자촌과 성남 광주대단지 천막 생활을 거치며 소년 가장으로 성장' }] },
      { name: '양인석', sub: 'mother', role: '모친', birth: 1936, id: 'fam:kim_yang_in_seok', summary: '김동연 지사의 모친, 어려운 환경에서 4남매를 홀로 헌신 부양', points: [{ label: '출생 및 가족', val: '1936년생 · 남편 사별 후 청계천·성남 등지에서 노역하며 4남매 양육' }] },
      { name: '김상완', sub: 'son', role: '장남 (故)', birth: 1986, death: 2013, id: 'fam:kim_sang_wan', summary: '김동연 지사의 장남, 2013년 급성 백혈병으로 작고', points: [{ label: '생몰 연도', val: '1986년 ~ 2013년 10월 6일 (향년 28세)' }, { label: '일화', val: '국무조정실장 재직 중 아들의 투병과 부고를 외부에 알리지 않고 발인 직후 업무 복귀' }] },
      { name: '김상훈', sub: 'son2', role: '차남', birth: 1993, id: 'fam:kim_sang_hoon', summary: '김동연 지사의 차남', points: [{ label: '출생', val: '1993년생' }] }
    ],
    '조국': [
      { name: '정경심', sub: 'spouse', role: '배우자 · 전 동양대 교수', birth: 1962, id: 'wd:Q72291512', summary: '조국 대표의 배우자, 영문학자이자 전 동양대학교 교양학부 교수', points: [{ label: '출생 및 학력', val: '1962년생 · 서울대 영문학 학사/석사 · 영국 애버딘대 박사' }, { label: '가족', val: '1989년 조국 대표와 결혼, 슬하 1남 1녀' }] },
      { name: '조변현', sub: 'father', role: '부친 (故 웅동학원 전 이사장)', birth: 1937, death: 2013, id: 'fam:cho_byun_hyun', summary: '조국 대표의 부친, 고려종합건설 대표 및 학교법인 웅동학원 이사장 역임', points: [{ label: '생몰 연도', val: '1937년 ~ 2013년 (향년 76세)' }, { label: '본관', val: '창녕 조씨(昌寧 曺氏)' }] },
      { name: '박정숙', sub: 'mother', role: '모친 · 웅동학원 현 이사장', birth: 1938, id: 'fam:cho_park_jung_sook', summary: '조국 대표의 모친, 학교법인 웅동학원 현 이사장', points: [{ label: '출생 및 활동', val: '1938년생 · 한국화가 및 교육자' }] },
      { name: '조민', sub: 'daughter', role: '장녀 · 크리에이터', birth: 1991, id: 'wd:Q107617686', summary: '조국 대표의 장녀, 크리에이터 및 인플루언서 활동', points: [{ label: '출생 및 학력', val: '1991년생 · 고려대학교 환경생태공학부 학사' }] },
      { name: '조원', sub: 'son', role: '장남', birth: 1996, id: 'fam:cho_won', summary: '조국 대표의 장남, 연세대학교 대학원 석사', points: [{ label: '출생 및 학력', val: '1996년생 · 조지워싱턴대학교 학사 · 연세대학교 대학원 석사' }] },
      { name: '조권', sub: 'younger_brother', role: '남동생 · 전 웅동학원 사무국장', birth: 1967, id: 'fam:cho_kwon', summary: '조국 대표의 남동생, 전 웅동학원 사무국장', points: [{ label: '출생', val: '1967년생' }] }
    ]
  };

  /* 가족 관계 보강 (직계존비속, 형제자매, 처가 등 공적 인적사항 기반) */
  B.rel = B.rel || [];
  if (FAMILY_REGISTRY[rawName]) {
    const existingIds = new Set(B.rel.map(r => r[0]));
    const existingNames = new Set(B.rel.map(r => (L[r[0]] || [])[0]).filter(Boolean));
    for (const f of FAMILY_REGISTRY[rawName]) {
      const prev = L[f.id];
      const photo = f.photo || (prev && prev[3]) || null;
      const hasPage = (prev && prev[4] != null) ? prev[4] : (f.id.startsWith('wd:') ? 1 : 0);
      L[f.id] = [f.name, 'family', f.role, photo, hasPage];
      if (!existingIds.has(f.id) && !existingNames.has(f.name)) {
        B.rel.push([f.id, 'family', f.sub, 0.95, '공직자 재산등록 및 인적사항 공보', 1]);
        existingIds.add(f.id);
        existingNames.add(f.name);
      }
    }
  }

  /* 가족 관계 표시 정규화: 방향 소실 병합·curated QID 오류 보정.
     출처 URL의 주어 QID가 viewer와 다르면 sub는 viewer 쪽 관계이므로 역전한다
     (예: 부친이 주어인 child 행 → viewer 기준 parent). curated 행(출처가 URL이 아님)은
     이미 viewer 기준이라 역전하지 않는다. 동일인(같은 이름)은 1행으로 병합하되
     실제 QID(위키데이터 출처 행)를 유지하고 구체적인 관계를 generic보다 우선한다. */
  {
    const viewerQid = ((B.id || id || '').match(/Q[1-9]\d*/) || [])[0] || null;
    const INVERSE = {
      child: 'parent', son: 'parent', son2: 'parent', daughter: 'parent', daughter2: 'parent',
      father: 'child', mother: 'child', parent: 'child', stepparent: 'child',
      spouse: 'spouse', sibling: 'sibling', brother: 'sibling', sister: 'sibling',
      elder_brother: 'sibling', elder_sister: 'sibling', younger_brother: 'sibling', younger_sister: 'sibling',
      brother_in_law: 'relative', sister_in_law: 'relative',
      father_in_law: 'relative', mother_in_law: 'relative', relative: 'relative', cousin: 'cousin'
    };
    const SPECIFIC = { father: 3, mother: 3, son: 3, son2: 3, daughter: 3, daughter2: 3, spouse: 3,
      elder_brother: 3, elder_sister: 3, younger_brother: 3, younger_sister: 3,
      father_in_law: 3, mother_in_law: 3, brother_in_law: 2, sister_in_law: 2, brother: 2, sister: 2,
      stepparent: 2, parent: 1, child: 1, sibling: 1, cousin: 1, relative: 0 };
    /* 이름 없는 가족 행(결혼/이혼 이벤트 조각)은 표시하지 않고, 같은 사람은 정규화한 이름으로 합친다 */
    const famName = (v) => { let t = String(v || '').replace(/\s+/g, ' ').trim(); let prev; do { prev = t; t = t.replace(/\s*\([^()]*\)/g, '').trim(); } while (t !== prev); t = t.split('(')[0].replace(/[ ,;/)]+$/, '').trim(); if (!t || /^\d{4}\s*년/.test(t) || /^\(?\s*(결혼|이혼|재혼|사별|별거|사망)\s*\)?$/.test(t) || !/[가-힣A-Za-z]/.test(t)) return ''; return t; };
    const byName = new Map();
    const normalized = [];
    for (const r of B.rel || []) {
      if (!r || (r[1] !== 'family' && !String(r[1]).startsWith('family_')) || String(r[0]).startsWith('g:')) { normalized.push(r); continue; }
      const srcQid = typeof r[4] === 'string' ? ((r[4].match(/wikidata\.org\/wiki\/(Q[1-9]\d*)/) || [])[1] || null) : null;
      const sub = (srcQid && viewerQid && srcQid !== viewerQid) ? (INVERSE[r[2]] || r[2]) : r[2];
      const name = famName((L[r[0]] || [])[0] || '');
      if (!name || name === rawName || name === nm) continue;
      if (L[r[0]]) L[r[0]][0] = name;
      const row = [...r]; row[2] = sub;
      const idScore = (srcQid ? 4 : 0) + ((L[r[0]] || [])[4] ? 2 : 0) + (String(r[0]).startsWith('wd:') ? 1 : 0);
      const photo = (L[r[0]] || [])[3] || null;
      const prev = byName.get(name);
      if (!prev) {
        const entry = { row, idScore, subScore: SPECIFIC[sub] ?? 1, photo };
        byName.set(name, entry); normalized.push(entry);
        continue;
      }
      if (idScore > prev.idScore) { prev.row[0] = r[0]; if (L[prev.row[0]]) L[prev.row[0]][0] = name; prev.row[4] = r[4]; prev.row[5] = r[5]; prev.idScore = idScore; }
      if ((SPECIFIC[sub] ?? 1) > prev.subScore) { prev.row[2] = sub; prev.subScore = SPECIFIC[sub] ?? 1; }
      if ((r[3] || 0) > (prev.row[3] || 0)) prev.row[3] = r[3];
      if (!prev.photo && photo) prev.photo = photo;
    }
    B.rel = normalized.map(x => {
      if (!x || !x.row) return x;
      if (L[x.row[0]] && !L[x.row[0]][3] && x.photo) L[x.row[0]][3] = x.photo;
      return x.row;
    });
  }

  /* 인물 기수·선후배·이해관계 DB 및 툴팁 생성기 */
  const SENIORITY_PEOPLE = {
    '이재명': { name: '이재명', birth: 1963, exam: { kind: '사법시험', n: 28, y: 1986 }, inst: { kind: '사법연수원', n: 18, y: 1989 }, univ: { name: '중앙대학교', major: '법학', classOf: 82 }, role: '더불어민주당 당대표 · 제22대 국회의원', hometown: '경북 안동시' },
    '윤석열': { name: '윤석열', birth: 1960, exam: { kind: '사법시험', n: 33, y: 1991, note: '9수 끝 합격' }, inst: { kind: '사법연수원', n: 23, y: 1994 }, univ: { name: '서울대학교', major: '법학', classOf: 79 }, role: '대한민국 제20대 대통령', hometown: '서울 성북구' },
    '문재인': { name: '문재인', birth: 1953, exam: { kind: '사법시험', n: 22, y: 1980 }, inst: { kind: '사법연수원', n: 12, y: 1982, note: '차석 수료' }, univ: { name: '경희대학교', major: '법학', classOf: 72 }, role: '대한민국 제19대 대통령', hometown: '경남 거제시' },
    '한동훈': { name: '한동훈', birth: 1973, exam: { kind: '사법시험', n: 37, y: 1995, note: '만 22세 재학 중 합격' }, inst: { kind: '사법연수원', n: 27, y: 1998 }, univ: { name: '서울대학교', major: '법학', classOf: 92 }, role: '국민의힘 대표 (전임) · 전 법무부 장관', hometown: '서울 서초구' },
    '김동연': { name: '김동연', birth: 1957, exam: { kind: '행정고시', n: 26, y: 1982, note: '입법고시 6회 동시합격' }, univ: { name: '덕수상고 / 국제대학교', major: '법학', classOf: 78 }, role: '제36대 경기도지사 (현직) · 전 경제부총리', hometown: '충북 음성군' },
    '남경필': { name: '남경필', birth: 1965, univ: { name: '연세대학교', major: '사회학', classOf: 84 }, role: '제34대 경기도지사 (전직)', hometown: '경기 용인시' },
    '김문수': { name: '김문수', birth: 1951, univ: { name: '서울대학교', major: '경영학', classOf: 70 }, role: '고용노동부 장관 · 전 경기도지사', hometown: '경북 영천시' },
    '오세훈': { name: '오세훈', birth: 1961, exam: { kind: '사법시험', n: 26, y: 1984 }, inst: { kind: '사법연수원', n: 16, y: 1987 }, univ: { name: '고려대학교', major: '법학', classOf: 79 }, role: '제39대 서울특별시장 (현직) · 제16대 국회의원', hometown: '서울 성동구' },
    '조국': { name: '조국', birth: 1965, univ: { name: '서울대학교', major: '법학', classOf: 82 }, role: '조국혁신당 대표 · 제22대 국회의원 · 전 법무부 장관', hometown: '부산 서구' },
    '박균택': { name: '박균택', birth: 1966, exam: { kind: '사법시험', n: 31, y: 1989 }, inst: { kind: '사법연수원', n: 21, y: 1992 }, univ: { name: '서울대학교', major: '법학', classOf: 85 }, role: '더불어민주당 국회의원 (이재명 당대표 법률특보)', hometown: '광주 광산구' },
    '양부남': { name: '양부남', birth: 1961, exam: { kind: '사법시험', n: 31, y: 1989 }, inst: { kind: '사법연수원', n: 22, y: 1993 }, univ: { name: '전남대학교', major: '법학', classOf: 80 }, role: '더불어민주당 국회의원 (민주당 법률위원장)', hometown: '전남 담양군' },
    '김민석': { name: '김민석', birth: 1964, univ: { name: '서울대학교', major: '사회학', classOf: 82 }, role: '더불어민주당 수석최고위원 · 4선 국회의원', hometown: '서울 영등포구' },
    '지귀연': { name: '지귀연', birth: 1974, exam: { kind: '사법시험', n: 41, y: 1999 }, inst: { kind: '사법연수원', n: 31, y: 2002 }, univ: { name: '고려대학교', major: '법학', classOf: 93 }, role: '서울중앙지방법원 부장판사', hometown: '경남 밀양시' },
    '권영진': { name: '권영진', birth: 1962, univ: { name: '고려대학교', major: '영어영문학', classOf: 80 }, role: '국민의힘 국회의원 · 전 대구광역시장', hometown: '경북 안동시' },
    '김혜경': { name: '김혜경', birth: 1966, univ: { name: '숙명여자대학교', major: '피아노과', classOf: 85 }, role: '이재명 더불어민주당 대표 배우자', hometown: '서울' },
    '송현옥': { name: '송현옥', birth: 1961, univ: { name: '고려대학교', major: '영어영문학', classOf: 80 }, role: '세종대학교 영화예술학과 교수 · 오세훈 서울시장 배우자', hometown: '서울' },
    '정우영': { name: '정우영', role: '김동연 경기도지사 배우자' },
    '정경심': { name: '정경심', birth: 1962, univ: { name: '서울대학교', major: '영어영문학', classOf: 81 }, role: '전 동양대학교 교수 · 조국 대표 배우자', hometown: '서울' },
    '오세현': { name: '오세현', birth: 1963, univ: { name: '서울대학교', major: '컴퓨터공학', classOf: 82 }, role: '전 KT 전무 · 오세훈 시장 여동생', hometown: '서울' },
    '조민': { name: '조민', birth: 1991, univ: { name: '고려대학교', major: '환경생태공학부', classOf: 10 }, role: '크리에이터 · 조국 대표 장녀', hometown: '서울' },
    '하정우': { name: '하정우 (본명 김성훈)', birth: 1978, univ: { name: '중앙대학교', major: '연극영화학부', classOf: 97 }, role: '영화배우 · 영화감독 (중앙대 동문)', hometown: '서울 서초구' },
    '김수현': { name: '김수현', birth: 1988, univ: { name: '중앙대학교', major: '연극영화학과', classOf: 09 }, role: '배우 (중앙대 동문)', hometown: '서울 강남구' },
    '백선희': { name: '백선희', birth: 1969, univ: { name: '중앙대학교', major: '사회복지학' }, role: '서울신학대 교수 · 전 저출산고령사회위 (중앙대 동문)', hometown: '서울' },
    '박기웅': { name: '박기웅', birth: 1985, role: '배우 (안동 출생 동향)', hometown: '경북 안동시' },
    '김병철': { name: '김병철', birth: 1974, univ: { name: '중앙대학교', major: '연극영화학과' }, role: '배우 (안동 출생 및 중앙대 동문)', hometown: '경북 안동시' },
    '최불암': { name: '최불암 (본명 최영한)', birth: 1940, role: '원로 배우 · 제14대 국회의원', hometown: '인천' },
    '이원석': { name: '이원석', birth: 1969, exam: { kind: '사법시험', n: 37, y: 1995 }, inst: { kind: '사법연수원', n: 27, y: 1998 }, univ: { name: '서울대학교', major: '정치학', classOf: 88 }, role: '전 검찰총장', hometown: '전남 광주' },
    '박범계': { name: '박범계', birth: 1963, exam: { kind: '사법시험', n: 34, y: 1992 }, inst: { kind: '사법연수원', n: 23, y: 1994 }, univ: { name: '연세대학교', major: '법학', classOf: 85 }, role: '더불어민주당 국회의원 · 전 법무부 장관', hometown: '충북 영동군' },
    '이경희': { name: '이경희', birth: 1932, role: '부친 (故 영양 이씨)', hometown: '경북 안동시' },
    '구호명': { name: '구호명', birth: 1931, role: '모친 (故 평산 신씨)', hometown: '경북 안동시' },
    '이동호': { name: '이동호', birth: 1992, univ: { name: '고려대학교', major: '행정학', classOf: 12 }, role: '이재명 대표 장남', hometown: '경기 성남시' },
    '이연호': { name: '이연호', birth: 1993, univ: { name: '고려대학교', major: '행정학', classOf: 13 }, role: '이재명 대표 차남', hometown: '경기 성남시' },
    '이재영': { name: '이재영', birth: 1955, role: '큰형 (장남) · 건설 노동자', hometown: '경북 안동시' },
    '이재국': { name: '이재국', birth: 1959, role: '둘째형 (차남) · 건설 노동자', hometown: '경북 안동시' },
    '이재선': { name: '이재선', birth: 1960, role: '셋째형 · 공인회계사 · 전 박사모 성남지부장', hometown: '경북 안동시' },
    '박인복': { name: '박인복', role: '형수 (고 이재선 회계사 부인)' },
    '이재순': { name: '이재순', birth: 1957, role: '큰누나 (장녀)', hometown: '경북 안동시' },
    '이재옥': { name: '이재옥', birth: 1965, role: '여동생 · 전 성남 야탑역 환경미화원', hometown: '경북 안동시' },
    '이재문': { name: '이재문', birth: 1966, role: '남동생 · 성남시 환경미화원', hometown: '경북 안동시' },
    '김종진': { name: '김종진', birth: 1936, role: '장인 (김혜경 부친)', hometown: '서울 송파구' },
    '이영숙': { name: '이영숙', role: '장모 (김혜경 모친)' },
    '위근우': { name: '위근우', birth: 1980, univ: { name: '경원대학교', major: '국어국문학' }, role: '문화평론가 · 대중문화 칼럼니스트 (경원대 동문)' },
    '지수원': { name: '지수원', birth: 1967, univ: { name: '경원대학교', major: '의상학' }, role: '배우 (경원대 동문)' },
    '지윤': { name: '지윤', univ: { name: '경원대학교' }, role: '경원대 동문' },
    '김남준': { name: '김남준', birth: 1977, univ: { name: '충남대학교', major: '언론정보학' }, role: '제22대 국회의원 (이재명 계양을 정무 파트너)', hometown: '충남 천안시' },
    '최원식': { name: '최원식', birth: 1963, exam: { kind: '사법시험', n: 33, y: 1991 }, inst: { kind: '사법연수원', n: 23, y: 1994 }, univ: { name: '서울대학교', major: '법학', classOf: 82 }, role: '제19대 국회의원 (인천 계양구을 전임) · 변호사', hometown: '인천' },
    '이상권': { name: '이상권', birth: 1954, exam: { kind: '사법시험', n: 24, y: 1982 }, inst: { kind: '사법연수원', n: 14, y: 1984 }, univ: { name: '건국대학교', major: '법학', classOf: 73 }, role: '제18대 국회의원 (인천 계양구을 전임) · 전 한국전기안전공사 사장', hometown: '충남 홍성군' },
  };

  /* 인물 간 고유 맞춤 서사 DB (subject -> target 기준) */
  const CURATED_PAIRS = {
    '이재명:윤석열': {
      chipLabel: '사법연수원 5기수 후배',
      badge: '2022 대선 맞수 · 사법연수원 5기수 후배',
      summary: '2022년 제20대 대선 0.73%p차 최대 라이벌이자 현 대한민국 정치 권력의 양대 축',
      points: [
        { label: '사법연수원', val: '이재명(18기, 1989년) ↔ 윤석열(23기, 1994년) : 윤석열이 연수원 5기수 후배' },
        { label: '사법시험', val: '이재명(28회, 1986년) ↔ 윤석열(33회, 1991년 9수 합격) : 윤석열이 사시 5회 후배' },
        { label: '출생·학번', val: '윤석열(1960년생, 서울법대 79학번) ↔ 이재명(1963년생, 중앙법대 82학번) : 출생은 윤석열이 3세 연상, 3학번 선배' },
        { label: '대통령·국정', val: '2022년 대선 상대방, 2024년 4월 제20대 대통령과 제1야당 대표로서 영수회담 진행' }
      ]
    },
    '윤석열:이재명': {
      chipLabel: '사법연수원 5기수 선배',
      badge: '2022 대선 맞수 · 사법연수원 5기수 선배',
      summary: '2022년 제20대 대선 0.73%p차 최대 라이벌이자 국정 동반자·검증 상대',
      points: [
        { label: '사법연수원', val: '윤석열(23기, 1994년) ↔ 이재명(18기, 1989년) : 이재명이 연수원 5기수 선배' },
        { label: '사법시험', val: '윤석열(33회, 1991년) ↔ 이재명(28회, 1986년) : 이재명이 사시 5회 선배' },
        { label: '출생·학번', val: '윤석열(1960년생, 서울법대 79학번) ↔ 이재명(1963년생, 중앙법대 82학번) : 출생은 윤석열이 3세 연상' },
        { label: '영수회담', val: '2024년 4월 용산 대통령실에서 제20대 대통령과 제1야당 대표 간 공식 영수회담 진행' }
      ]
    },
    '이재명:문재인': {
      chipLabel: '사법연수원 6기수 선배',
      badge: '사법연수원 6기수 선배 · 대선 경선 경쟁',
      summary: '참여정부 주역과 민선 5·6·7기 성남시장/경기지사로 이어진 정권 내 주요 파트너이자 대선 경쟁자',
      points: [
        { label: '사법연수원', val: '문재인(12기, 1982년 차석) ↔ 이재명(18기, 1989년) : 문재인이 연수원 6기수 선배' },
        { label: '사법시험', val: '문재인(22회, 1980년) ↔ 이재명(28회, 1986년) : 문재인이 사시 6회 선배' },
        { label: '출생·학번', val: '문재인(1953년생, 경희법대 72학번) ↔ 이재명(1963년생, 중앙법대 82학번) : 문재인이 10세 연상' },
        { label: '정치 이력', val: '2017년 민주당 대선 경선 후보 경쟁, 문재인 정부 시기 제35대 경기도지사로 지방자치 견인' }
      ]
    },
    '문재인:이재명': {
      chipLabel: '사법연수원 6기수 후배',
      badge: '사법연수원 6기수 후배 · 전 경기도지사',
      summary: '문재인 정부 시기 지방자치를 이끈 경기지사이자 제20대 대선 민주당 후보',
      points: [
        { label: '사법연수원', val: '문재인(12기, 1982년) ↔ 이재명(18기, 1989년) : 이재명이 연수원 6기수 후배' },
        { label: '당정 관계', val: '문재인 대통령 재임 시기 경기지사로서 기본소득·재난기본소득 등 정책적 교감 및 협력' }
      ]
    },
    '이재명:김동연': {
      chipLabel: '후임 경기도지사',
      badge: '후임 경기도지사 · 대선 후보 단일화',
      summary: '제35대(이재명)와 제36대(김동연) 경기도정을 연속으로 이끈 민주당 소속 광역단체장',
      points: [
        { label: '도정 승계', val: '이재명(제35대 도지사, 2018~2021) ↔ 김동연(제36대 현 도지사, 2022~현재) : 직속 후임 도지사' },
        { label: '대선 단일화', val: '2022년 제20대 대선 당시 새로운물결-민주당 후보 단일화 및 공동정부 추진 협약 체결' },
        { label: '고시·공직', val: '김동연은 행시 26회·입법고시 6회 동시합격 정통 경제관료 출신(경제부총리 역임)' }
      ]
    },
    '김동연:이재명': {
      chipLabel: '직전 경기도지사',
      badge: '직전 경기도지사 · 당대표',
      summary: '제35대 경기도지사를 역임한 더불어민주당 당대표',
      points: [
        { label: '도정 승계', val: '김동연(제36대 도지사, 2022~현재) ↔ 이재명(제35대 도지사, 2018~2021) : 이재명이 직전 전임 도지사' },
        { label: '정당·연대', val: '2022년 대선 연대 후 민주당 합당, 현 경기도정과 중앙당 간 정책적 공조 지속' }
      ]
    },
    '이재명:남경필': {
      chipLabel: '직전 경기도지사',
      badge: '직전 전임 경기도지사 · 2018 경기지사 맞수',
      summary: '2018년 제7회 지방선거 경기도지사 선거에서 맞붙은 전임과 후임 지자체장',
      points: [
        { label: '도정 승계', val: '남경필(제34대 도지사, 2014~2018) ↔ 이재명(제35대 도지사, 2018~2021) : 이재명이 도정 계승' },
        { label: '선거 대결', val: '2018년 지방선거 맞대결에서 이재명 후보 56.4% 득표로 승리' }
      ]
    },
    '이재명:김문수': {
      chipLabel: '전전임 경기도지사',
      badge: '전임 경기도지사',
      summary: '민선 4·5기(김문수)와 민선 7기(이재명) 경기도지사 역임',
      points: [
        { label: '경기도지사', val: '김문수(제32·33대, 2006~2014) ↔ 이재명(제35대, 2018~2021) : 전임 도지사' },
        { label: '정치 궤적', val: '노동운동가 출신 보수 정치인과 소년공·인권변호사 출신 진보 정치인의 대조적 궤적' }
      ]
    },
    '이재명:오세훈': {
      chipLabel: '사법연수원 2기수 선배',
      badge: '사법연수원 2기수 선배 · 수도권 단체장 카운터파트',
      summary: '서울시장과 경기도지사로서 수도권 정책을 조율한 주요 여야 대권주자',
      points: [
        { label: '사법연수원', val: '오세훈(16기, 1987년 수료) ↔ 이재명(18기, 1989년 수료) : 오세훈이 연수원 2기수 선배' },
        { label: '사법시험', val: '오세훈(26회, 1984년 합격) ↔ 이재명(28회, 1986년 합격) : 오세훈이 사시 2회 선배' },
        { label: '출생·연령', val: '오세훈(1961년생) ↔ 이재명(1963년생) : 오세훈이 2세 연상' },
        { label: '지자체장', val: '수도권 광역단체장(서울시장·경기지사)으로서 수도권 통합환승·방역정책 등 실무 협의' }
      ]
    },
    '오세훈:이재명': {
      chipLabel: '사법연수원 2기수 후배',
      badge: '사법연수원 2기수 후배 · 수도권 단체장 카운터파트',
      summary: '서울시장과 전 경기도지사이자 여야를 대표하는 차기 대권주자 라이벌',
      points: [
        { label: '사법연수원', val: '오세훈(16기, 1987년) ↔ 이재명(18기, 1989년) : 이재명이 연수원 2기수 후배' },
        { label: '사법시험', val: '오세훈(26회, 1984년) ↔ 이재명(28회, 1986년) : 이재명이 사시 2회 후배' },
        { label: '수도권 정책', val: '기후동행카드, 경기패스, 서울편입 메가시티 등 수도권 정책 맞수' }
      ]
    },
    '이재명:지귀연': {
      chipLabel: '사법연수원 13기수 후배',
      badge: '사법연수원 13기수 후배',
      summary: '사법연수원 선후배 법조인이자 서울중앙지방법원 부장판사',
      points: [
        { label: '사법연수원', val: '이재명(18기, 1989년 수료) ↔ 지귀연(31기, 2002년 수료) : 지귀연이 연수원 13기수 후배' },
        { label: '법원 직무', val: '지귀연 판사는 서울중앙지법 형사합의부 부장판사로 재직' }
      ]
    },
    '이재명:박균택': {
      chipLabel: '사법연수원 3기수 후배',
      badge: '사법연수원 3기수 후배 · 당대표 법률특보',
      summary: '검찰 고위직 출신으로 이재명 대표의 법률 변호와 당 사법리스크 대응 총괄',
      points: [
        { label: '사법연수원', val: '이재명(18기, 1989년) ↔ 박균택(21기, 1992년) : 박균택이 연수원 3기수 후배' },
        { label: '사법시험', val: '이재명(28회, 1986년) ↔ 박균택(31회, 1989년) : 박균택이 사시 3회 후배' },
        { label: '당내 역할', val: '전 광주고검장·법무부 검찰국장 출신, 제22대 국회 진출 후 당대표 법률특보 역임' }
      ]
    },
    '이재명:양부남': {
      chipLabel: '사법연수원 4기수 후배',
      badge: '사법연수원 4기수 후배 · 당 법률위원장',
      summary: '고검장 출신으로 민주당 법률위원장을 맡아 당 사법 대응을 전담',
      points: [
        { label: '사법연수원', val: '이재명(18기, 1989년) ↔ 양부남(22기, 1993년) : 양부남이 연수원 4기수 후배' },
        { label: '당내 역할', val: '전 부산고검장 출신, 제22대 국회의원 및 민주당 법률위원회 위원장 역임' }
      ]
    },
    '이재명:김민석': {
      chipLabel: '더불어민주당 수석최고위원',
      badge: '민주당 수석최고위원 · 당 지도부 파트너',
      summary: '더불어민주당 지도부의 핵심 축으로 당 총선 상황본부장 및 수석최고위원 역임',
      points: [
        { label: '당내 직무', val: '제22대 총선 민주당 총선상황실장 역임 후 전당대회 수석최고위원 당선' },
        { label: '출생·연령', val: '김민석(1964년생, 서울대 총학생회장 출신) ↔ 이재명(1963년생) : 이재명이 1세 연상' }
      ]
    },
    '이재명:권영진': {
      chipLabel: '경북 안동 동향',
      badge: '경북 안동 동향 · 전 대구광역시장',
      summary: '경북 안동 출신 정치인으로 민선 6·7기 대구광역시장 역임',
      points: [
        { label: '지연·출생', val: '권영진(1962년생, 경북 안동) ↔ 이재명(1963년생, 경북 안동) : 동향' },
        { label: '광역단체장', val: '민선 7기 대구시장과 경기지사로서 시·도지사협의회 카운터파트' }
      ]
    }
  };

  /* 정밀 선후배·학번·연령 관계 계산기 (대칭성 보장) */
  const getSeniorityRelation = (subject, target) => {
    const s = SENIORITY_PEOPLE[subject] || {};
    const t = SENIORITY_PEOPLE[target] || {};

    // 1) 사법연수원 기수 (낮은 기수가 선배)
    if (s.inst && t.inst) {
      const diff = s.inst.n - t.inst.n;
      if (diff < 0) {
        return {
          chip: `사법연수원 ${Math.abs(diff)}기수 후배`,
          badge: `사법연수원 ${Math.abs(diff)}기수 후배`,
          detail: `${subject}(제${s.inst.n}기, ${s.inst.y}년) ↔ ${target}(제${t.inst.n}기, ${t.inst.y}년) : ${target}이 연수원 ${Math.abs(diff)}기수 후배`
        };
      } else if (diff > 0) {
        return {
          chip: `사법연수원 ${diff}기수 선배`,
          badge: `사법연수원 ${diff}기수 선배`,
          detail: `${subject}(제${s.inst.n}기, ${s.inst.y}년) ↔ ${target}(제${t.inst.n}기, ${t.inst.y}년) : ${target}이 연수원 ${diff}기수 선배`
        };
      } else {
        return {
          chip: `사법연수원 ${s.inst.n}기 동기`,
          badge: `사법연수원 ${s.inst.n}기 동기`,
          detail: `사법연수원 제${s.inst.n}기 동기 (${s.inst.y}년 동시 수료)`
        };
      }
    }

    // 2) 고시 시험 회차 (낮은 회차가 선배)
    if (s.exam && t.exam && s.exam.kind === t.exam.kind) {
      const diff = s.exam.n - t.exam.n;
      if (diff < 0) {
        return {
          chip: `${s.exam.kind} ${Math.abs(diff)}회 후배`,
          badge: `${s.exam.kind} ${Math.abs(diff)}회 후배`,
          detail: `${subject}(제${s.exam.n}회) ↔ ${target}(제${t.exam.n}회) : ${target}이 ${s.exam.kind} ${Math.abs(diff)}회 후배 합격`
        };
      } else if (diff > 0) {
        return {
          chip: `${s.exam.kind} ${diff}회 선배`,
          badge: `${s.exam.kind} ${diff}회 선배`,
          detail: `${subject}(제${s.exam.n}회) ↔ ${target}(제${t.exam.n}회) : ${target}이 ${s.exam.kind} ${diff}회 선배 합격`
        };
      } else {
        return {
          chip: `${s.exam.kind} ${s.exam.n}회 동기`,
          badge: `${s.exam.kind} ${s.exam.n}회 동기`,
          detail: `${s.exam.kind} 제${s.exam.n}회 동기 합격`
        };
      }
    }

    // 3) 대학교 학번 (낮은 학번이 선배)
    if (s.univ && t.univ && s.univ.name === t.univ.name && s.univ.classOf && t.univ.classOf) {
      const diff = s.univ.classOf - t.univ.classOf;
      if (diff < 0) {
        return {
          chip: `${s.univ.name} ${Math.abs(diff)}학번 후배`,
          badge: `${s.univ.name} ${Math.abs(diff)}학번 후배`,
          detail: `${subject}(${s.univ.name} ${s.univ.classOf}학번) ↔ ${target}(${t.univ.classOf}학번) : ${target}이 ${Math.abs(diff)}학번 후배`
        };
      } else if (diff > 0) {
        return {
          chip: `${s.univ.name} ${diff}학번 선배`,
          badge: `${s.univ.name} ${diff}학번 선배`,
          detail: `${subject}(${s.univ.name} ${s.univ.classOf}학번) ↔ ${target}(${t.univ.classOf}학번) : ${target}이 ${diff}학번 선배`
        };
      } else {
        return {
          chip: `${s.univ.name} ${s.univ.classOf}학번 동기`,
          badge: `${s.univ.name} 동문 동기`,
          detail: `${s.univ.name} ${s.univ.classOf}학번 동기 입학`
        };
      }
    }

    // 4) 출생 연도 (먼저 태어난 쪽이 연상)
    if (s.birth && t.birth) {
      const diff = s.birth - t.birth;
      if (diff > 0) {
        return {
          chip: `${diff}세 연상`,
          badge: `${diff}세 연상`,
          detail: `${target}(${t.birth}년생) ↔ ${subject}(${s.birth}년생) : ${target}이 ${diff}세 연상`
        };
      } else if (diff < 0) {
        return {
          chip: `${Math.abs(diff)}세 연하`,
          badge: `${Math.abs(diff)}세 연하`,
          detail: `${target}(${t.birth}년생) ↔ ${subject}(${s.birth}년생) : ${target}이 ${Math.abs(diff)}세 연하`
        };
      } else {
        return {
          chip: '동갑',
          badge: '동갑',
          detail: `${target}과 ${subject} 모두 ${s.birth}년생 동갑`
        };
      }
    }

    return null;
  };

  const buildRelationTooltip = (subject, target, groupKey, sub, targetId, c) => {
    if (!subject || !target || subject === target) return '';
    const sInfo = SENIORITY_PEOPLE[subject] || {};
    const tInfo = SENIORITY_PEOPLE[target] || {};

    const pairKey = subject + ':' + target;
    const curated = CURATED_PAIRS[pairKey];
    const computed = getSeniorityRelation(subject, target);

    let badgeText = '';
    let badgeClass = 'blue';
    let summary = '';
    const points = [];
    const targetRole = tInfo.role || (c && c[1] ? (c[1] + (c[2] ? ' · ' + c[2] + '계층' : '')) : '');

    let targetPhoto = c && c[3] ? (/^https?:/.test(c[3]) ? c[3] : B0 + c[3]) : null;
    if (!targetPhoto && FAMILY_REGISTRY[subject]) {
      const fam = FAMILY_REGISTRY[subject].find(x => x.name === target || x.id === targetId);
      if (fam && fam.photo) targetPhoto = fam.photo;
    }

    if (curated) {
      badgeText = curated.badge;
      badgeClass = curated.badge.includes('선배') || curated.badge.includes('후배') ? 'sen' : (curated.badge.includes('맞수') || curated.badge.includes('경쟁') ? 'rival' : 'blue');
      summary = curated.summary;
      curated.points.forEach(pt => points.push({ label: pt.label, val: pt.val }));
    } else if (computed) {
      badgeText = computed.badge;
      badgeClass = computed.badge.includes('선배') || computed.badge.includes('후배') ? 'sen' : 'blue';
      summary = `${subject}과 ${target}의 인적·공직 관계 및 이력 비교입니다.`;
      points.push({ label: '관계 분석', val: computed.detail });
      if (tInfo.role) points.push({ label: '직책·역할', val: tInfo.role });
      if (tInfo.hometown) points.push({ label: '출생·연고', val: tInfo.hometown });
    }

    if (groupKey === '가족' || groupKey === 'family' || sub === 'family' || (c && c[1] === 'family')) {
      const famList = FAMILY_REGISTRY[subject] || [];
      const famItem = famList.find(x => x.name === target || x.id === targetId);
      if (famItem) {
        badgeText = famItem.role;
        badgeClass = 'fam';
        summary = famItem.summary || `${subject}의 직계 가족으로 공직자 재산등록 및 인적사항에 등재된 가족입니다.`;
        if (famItem.points && famItem.points.length) {
          famItem.points.forEach(p => points.push({ label: p.label, val: p.val }));
        }
      } else {
        badgeText = sub || '가족';
        badgeClass = 'fam';
        summary = `${subject}의 가족 관계로 공직자 재산공개 및 인적사항에 등록된 인물입니다.`;
        if (targetRole) points.push({ label: '가족 관계', val: targetRole });
      }
    }

    if (points.length === 0) {
      if (targetRole) points.push({ label: '주요 이력', val: targetRole });
      if (tInfo.hometown) points.push({ label: '출신 연고', val: tInfo.hometown });
      if (groupKey) points.push({ label: '분류 기준', val: `${groupKey} 연계 인물` });
      if (!summary) summary = `${target}의 공직·활동 이력 및 ${subject}과의 공적 연결 관계입니다.`;
      if (!badgeText) badgeText = targetRole.split('·')[0].trim() || '인물 정보';
    }

    const formatPointVal = v => {
      if (v.includes(' : ')) {
        const parts = v.split(' : ');
        const context = parts[0];
        const highlight = parts.slice(1).join(' : ');
        return `<span class="nrt-ctx">${esc(context)}</span><strong class="nrt-strong">${esc(highlight)}</strong>`;
      }
      return `<span class="nrt-text">${esc(v)}</span>`;
    };

    const rowsHtml = points.map(pt => `
      <li class="nrt-item">
        <span class="nrt-label">${esc(pt.label)}</span>
        <div class="nrt-val">${formatPointVal(pt.val)}</div>
      </li>
    `).join('');

    return `
      <div class="nb-rel-tip">
        <div class="nrt-head">
          <div class="nrt-profile">
            ${targetPhoto 
              ? `<img class="nrt-avatar" src="${esc(targetPhoto)}" alt="${esc(target)}" loading="lazy">` 
              : `<div class="nrt-avatar nrt-avatar--placeholder"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg></div>`
            }
            <div class="nrt-title-row">
              <span class="nrt-name">${esc(target)}</span>
              ${targetRole ? `<span class="nrt-role">${esc(targetRole)}</span>` : ''}
            </div>
          </div>
          ${badgeText ? `<span class="nrt-badge ${badgeClass}">${esc(badgeText)}</span>` : ''}
        </div>
        ${summary ? `<p class="nrt-summary">${esc(summary)}</p>` : ''}
        ${rowsHtml ? `<ul class="nrt-list">${rowsHtml}</ul>` : ''}
      </div>
    `;
  };

  const getChipSub = (subject, peerName, groupKey, defaultSub, o, c) => {
    if (!groupKey) {
      return RS[defaultSub] || defaultSub;
    }
    const pairKey = subject + ':' + peerName;
    const curated = CURATED_PAIRS[pairKey];
    if (curated && curated.chipLabel) {
      return curated.chipLabel;
    }
    const computed = getSeniorityRelation(subject, peerName);
    if (computed && computed.chip) {
      return computed.chip;
    }
    if (['같은 직위', '동문', '같은 고향', '함께', '같은 정당', '같은 지역구'].includes(defaultSub)) {
      if (c && c[1]) return c[1];
      return '';
    }
    return defaultSub;
  };

  const pcard = (o, defaultSub, groupKey = null) => {
    const c = L[o] || [o];
    const peerName = c[0];
    const subLabel = getChipSub(rawName, peerName, groupKey, defaultSub, o, c);
    const tipHtml = buildRelationTooltip(rawName, peerName, groupKey, subLabel, o, c);
    const chip = NB.pchip({ name: peerName, photo: c[3] ? (/^https?:/.test(c[3]) ? c[3] : B0 + c[3]) : null }, subLabel, c[4] ? href.p(o) : null, tipHtml);
    return !c[3] && /^wd:Q\d+$/.test(o) ? chip.replace('class="pchip"', `class="pchip" data-ph-id="${o}"`) : chip;
  };
  const photo = u => /^https?:/.test(u) ? u : B0 + u;

  /* ── 첫 화면 ── */
  const ph = B.ph;
  const party = Pj?.party || (car.party || []).slice(-1)[0];
  /* 직업 목록은 구분자 혼재(`가수, 배우`)를 펴서 항목별 태그로 — ` · ` 하나로 보이게 한다. */
  const occNames = PF.splitList ? PF.splitList((car.occ || []).map((row) => row[0])) : (car.occ || []).map((row) => row[0]);
  const occ = occNames.slice(0, 3).map((name) => [name]);
  /* 한국어 소개 자리에는 한국어만. 영문 위키 설명은 접기 영역(hero-orig)으로 격리하고,
     영문 설명뿐이면 한국어 직업·역할(B.o)로 대체한다. */
  const descKo = PF.koreanText ? PF.koreanText(B.d) : (B.d || '');
  const descOrig = PF.foreignText ? PF.foreignText(B.d) : '';
  const heroRole = descKo || (PF.formatList ? PF.formatList(B.o, { koreanOnly: true, max: 3 }) : '');
  const aka = (B.aka || []).filter((name) => name && name !== rawName && name !== nm);
  const line = [B.k ? gl('kind:' + B.k, B.k) : '', ...((B.rt || []).map((tag) => '<a class="role-tag lk" href="people.html?q=' + encodeURIComponent(tag) + '">' + esc(tag) + '</a>')), party ? (Pj ? gl('g:party:' + Pj.party, Pj.party) : gl(party[3], party[0])) : '', occ.length ? glist(occ) : ''].filter(Boolean).join('<i class="sep">·</i>');
  const birth = PF.birthLabel ? (PF.birthLabel(B.bd) || PF.birthLabel(B.b)) : (B.bd ? NB.ymd(B.bd) : B.b ? B.b + '년' : '');
  const deathLabel = PF.birthLabel ? PF.birthLabel(B.dd) : (B.dd ? B.dd + '년' : '');
  const facts = [
    birth && ['출생', `<a class="lk" href="#s-career">${esc(birth)}</a>`, 'calendar'],     (B.bps?.length || B.bp) && ['출생지', [...new Set(B.bps?.length ? B.bps : [B.bp])].map((place) => gl('g:region:' + place, place)).join(' · '), 'map-pin'],     B.nat?.length && ['국적', B.nat.map((name) => ql(name)).join(' · '), 'world'],     aka.length && ['별칭', aka.map((name) => ql(name)).join(' · '), 'id-badge'],     B.ag?.length && ['소속사', B.ag.map((name) => orgLink(name)).join(' · '), 'building'],     B.memof?.length && ['소속 단체', B.memof.map((name) => orgLink(name)).join(' · '), 'building'],     B.sportPos?.length && ['포지션', B.sportPos.map((name) => ql(name)).join(' · '), 'award'],
    deathLabel && ['사망', `<a class="lk" href="#s-career">${esc(deathLabel)}</a>`, 'calendar'],
    car.edu?.length && ['학력', glist(car.edu, 3), 'school'],
    (car.team || car.emp || car.mem || car.label) && ['소속', glist((car.team || car.emp || car.mem || car.label).slice(-3)), 'building'],
    B.x?.military && ['병역', ql(B.x.military), 'shield'],
    Pj && ['국회', `제${Pj.ages.join('·')}대 · ${gl('g:region:' + Pj.district, Pj.district)}`, 'building-bank'],
  ].filter(Boolean);
  const S = B.src || {};
  const chips = [peopleSource && [peopleSource, 'user', '렛츠피플'], S.wiki && [S.wiki, 'brand-wikipedia', '위키백과'], S.wd && [S.wd, 'world', '위키데이터'], S.pol && [S.pol, 'building-bank', '열린국회정보'], S.site && [S.site, 'link', '공식 사이트'], S.quote && [S.quote, 'link', '위키인용집']].filter(Boolean);
  const phW = ph ? Math.min(300, Math.round((ph.w || 300) / 2)) : 0;
  const head = `<section class="hero">
    <div>
      ${heroRole ? `<a class="hero-role lk" href="people.html?q=${encodeURIComponent(heroRole)}">${ic('id-badge')}<span>${esc(heroRole)}</span></a>` : ''}
      <h1>${esc(nm)}${B.hz || B.en ? `<small>${[B.hz, B.en].filter(Boolean).map(esc).join(' · ')}</small>` : ''}</h1>
      ${line ? `<p class="hero-line">${line}</p>` : ''}
      ${descOrig ? `<details class="hero-orig"><summary>영문 위키 설명</summary><p lang="en">${esc(descOrig)}</p></details>` : ''}
      ${facts.length ? NB.facts(facts) : ''}
      ${chips.length ? `<div class="hero-src">${chips.map(([u, i, t]) => `<a class="src-chip" href="${esc(u)}" target="_blank" rel="noopener">${ic(i)}${t}</a>`).join('')}</div>` : ''}
    </div>
    ${ph ? `<figure class="hero-ph" style="--ph-max:${phW}px"><img src="${esc(photo(ph.u))}" alt="${esc(nm)}" width="${ph.w}" height="${ph.h}" data-lds-blur><figcaption><a href="${esc(ph.src)}" target="_blank" rel="noopener">${esc([ph.by, ph.lic].filter(Boolean).join(' · '))}</a></figcaption></figure>`
      : `<figure class="hero-ph hero-ph--none" aria-hidden="true">${ic('user')}</figure>`}
  </section>`;
  /* 생애 단계: 연도가 있는 직위 */
  const pos = (car.pos || []).filter(x => x[1]).sort((a, b) => a[1] - b[1]);
  /* 상단 생애 카드도 위키데이터의 일반 직함을 그대로 쓰지 않는다. 직위
     시작 연도와 공식 국회·대통령 임기표를 이용해 대수를 표시한다. */
  const assemblyTerm = y => ({ 2024: 22, 2022: 21, 2020: 21, 2016: 20, 2012: 19, 2008: 18, 2004: 17, 2000: 16, 1996: 15, 1992: 14, 1988: 13 }[Number(y)]);
  const presidentTerm = y => ({ 2025: 21, 2022: 20, 2017: 19, 2013: 18, 2008: 17, 2003: 16, 1998: 15, 1993: 14, 1988: 13 }[Number(y)]);
  const positionLabel = (label, y) => {
    const clean = cleanText(label), year = Number(y);
    if (/^대한민국\s*국회의원$/.test(clean)) { const term = assemblyTerm(year); return term ? `대한민국 제${term}대 국회의원` : clean; }
    if (/^대한민국\s*대통령$/.test(clean)) { const term = presidentTerm(year); return term ? `대한민국 제${term}대 대통령` : clean; }
    return clean;
  };
  const eras = pos.slice(-7).map((x, i, a) => ({ y: yr(x[1], x[2]), name: positionLabel(x[0], x[1]), href: href.g(x[3]), now: !x[2] && i === a.length - 1 }));
  /* 장기 기록 */
  const HP = H?.o || [], HI = (H?.it || []).filter(x => typeof x[0] === 'string' && typeof x[1] === 'string' && historySubject(x[0], x[1], x[5])).map(x => ({ d: x[0], title: x[1], press: HP[x[2]] || '', cat: x[3], quote: x[4], url: x[5] || '', desc: x[6] || '' })).sort((a, b) => b.d.localeCompare(a.d));
  const own = x => { const i = x.title.indexOf(rawName), q = x.title.search(/["“'‘]/); return i >= 0 && (q < 0 || i < q); };
  const Q = HI.filter(x => x.cat === '발언' && x.quote && own(x));
  /* 발언 비교 주제: 흔한 낱말이 아니라 분야별 주제와 실제로 함께한 작품·사람만 묶는다(js/people-chronicle.js). */
  const CH = window.NB_CHRONICLE;
  const politician = CH.field(B.k) === 'politics';
  const speechAgendas = CH.agendas(Q, { kind: B.k, name: rawName, works: (B.wk || []).map(w => w[1]),
    people: (B.rel || []).map(r => B.L?.[r[0]]?.[0]).concat((B.mates || [])).filter(Boolean) });
  const INC = HI.filter(x => x.cat === '논란' || x.cat === '법적');
  const AR = B.ar;
  const relN = new Set((B.rel || []).flatMap(r => r[0].startsWith('g:') ? (B.gp?.[r[0]] || []) : [r[0]])).size;
  const kp = [
    AR && NB.stat('수집 보도', num(AR.c), '건', `${num(AR.pc)}개 언론사`, '', '#s-news'),
    HI.length && NB.stat('장기 기록', num(HI.length), '건', `${HI[HI.length - 1].d.slice(0, 4)}년부터`, '', '#s-news'),
    Q.length && NB.stat('본인 발언', Q.length, '건', `최근 ${NB.ymd(Q[0].d)}`, '', '#s-q'),
    (B.ev || []).length && NB.stat('생애 기록', B.ev.length, '건', '', '', '#s-career'),
    relN && NB.stat('관계 인물', relN, '명', '', '', '#s-rel'),
    Pj?.bills?.lead_count != null && NB.stat('대표 발의', Pj.bills.lead_count, '건', `공동 발의 ${Pj.bills.co_count}건`, '', '#s-pol'),
    Pj?.assets?.records?.length && (() => { const A = Pj.assets.records, l = A[A.length - 1], p = A[A.length - 2]; return NB.stat('신고 재산', NB.eok1(l.total), '원', p ? `전년 대비 <span class="${l.total < p.total ? 'neg' : 'pos'}">${NB.eok1(l.total - p.total)}</span>` : `${l.year}년`); })(),
  ].filter(Boolean).slice(0, 6);
  const top = head + (eras.length >= 2 ? `<section class="eras">${NB.era(eras)}</section>` : '') + (kp.length > 1 ? `<section class="sec"><div class="kpis" style="--kpi-n:${kp.length}">${kp.join('')}</div></section>` : '');

  const SEC = [];
  const add = (sid, title, icon, count, body, opt = {}) => SEC.push({ id: sid, title, icon, count, html: `<section class="sec ${opt.cls || ''}" id="${sid}">${NB.sh(title, { icon, count, aside: opt.aside, href: '#' + sid })}${body}</section>` });

  /* ── 사진으로 본 변화(연도가 있는 사진 2장 이상) ── */
  if ((B.pt || []).length >= 2) add('s-ph', '사진으로 본 변화', 'photo', B.pt.length + '장', NB.ptl(B.pt.map(([y, u, w, h, src, lic, by]) => ({ y, u, w, h, src, cap: [by, lic].filter(Boolean).join(' · ') }))));

  /* ── 경력 흐름 ── */
  const norm = s => String(s || '').replace(/\s+/g, '');
  const EV = (B.ev || []).map(e => ({ d: e[0], title: e[1], typ: e[2], stage: e[3], desc: e[4], src: e[5], url: e[6], g: e[7] || null }));
  /* 출생은 연대기의 출발점이다. 정치인 데이터의 정확한 생년월일이 있는데도
     이전 수집본에 사건이 없을 때만 한 번 보완한다. */
  const timeline = EV.map(e => ({ ...e }));
  if (B.bd && !timeline.some(e => e.typ === 'birth')) timeline.push({ d: B.bd, title: '출생', typ: 'birth', stage: '출생·성장', desc: B.bp ? `${B.bp} 출생` : '', src: B.src?.wd || B.src?.wiki || '' });
  timeline.sort((a, b) => (NB.yearOf(a) - NB.yearOf(b)) || String(a.d).localeCompare(String(b.d)) || String(a.title).localeCompare(String(b.title), 'ko'));
  /* 출생은 전체 연대기의 첫 항목으로 두되, 직무 기간을 설명하는 간트에는
     넣지 않는다. 그래프의 빈 구간을 사실처럼 보이게 하지 않기 위해서다. */
  const rows = timeline.filter(e => /\d{4}/.test(e.d) && e.typ !== 'birth').map(e => ({ ...e }));
  const WDK = { pos: '직위', edu: '학력', emp: '소속', party: '정당', mem: '소속', team: '소속 팀', label: '레이블' };
  for (const k of Object.keys(WDK)) for (const [label, a, b, g] of car[k] || []) {
    if (!a) continue;
    const tail = norm(String(label).split(/\s+/).pop());
    const r = rows.find(r => norm(r.title).includes(norm(label))) || (tail.length >= 2 && rows.find(r => (NB.span(r.d) || [0])[0] === a && norm(r.title).includes(tail)));
    if (r) { r.g = r.g || g; continue; }
    rows.push({ d: a + (b && b !== a ? '~' + b : ''), title: label, typ: k, g });
  }
  rows.forEach(r => { if (!r.g) { const hit = Object.values(car).flat().find(x => x[0] && x[0].length > 2 && norm(r.title).includes(norm(x[0]))); if (hit) r.g = hit[3]; } r.href = r.g ? href.g(r.g) : null; });
  rows.sort((a, b) => (NB.span(a.d) || [0])[0] - (NB.span(b.d) || [0])[0]);
  const MAIN = new Set(['office', 'election', 'ruling', 'pos', 'party', 'team', 'emp', 'mem', 'label', 'career', 'business']);
  const main = rows.filter(r => MAIN.has(r.typ));
  let y0 = rows.length ? Math.min(...rows.map(r => (NB.span(r.d) || [9999])[0])) : (B.b || new Date().getFullYear());
  const y1 = new Date().getFullYear();
  const start = x => (NB.span(x.d || x.period || '') || [0])[0];
  const period = x => x.d ? NB.dot(x.d) : (x.period ? NB.dot(x.period) : '기간 미상');
  /* 출처별 표기가 달라도 같은 경력을 찾아 기간을 보강한다. 연도는 실제
     생애 기록에 있는 것만 합치며, 추정값을 만들어 넣지 않는다. */
  const careerKey = s => norm(cleanText(s)).replace(/[()]/g, '').replace(/대한민국/g, '').replace(/국민학교/g, '초등학교')
    .replace(/(제\d+대)당대표/g, '$1대표').replace(/도도지사/g, '도지사')
    .replace(/제\d+대|제\d+회|민선[\d,]+기|초선|재선|연임|취임|역임|수료|졸업|합격|출마|당선|학력|법학사/g, '');
  const careerMatches = (label, d = '') => {
    const key = careerKey(label);
    if (!key || key.length < 2) return [];
    let hit = rows.filter(r => { const k = careerKey(r.title); return k && (k.includes(key) || (key.length <= 5 && key.includes(k))); });
    if (/민선/.test(cleanText(label))) {
      const place = careerKey(label).replace(/민선[\d,]+기/g, '');
      const local = rows.filter(r => /민선/.test(r.title) && careerKey(r.title).includes(place));
      if (local.length) hit = local;
    }
    /* `중·고교 검정고시`처럼 상위 출처가 여러 실제 기록을 하나로 묶는
       경우에는 같은 검증 키워드의 기록을 모두 보여 기간만 병합한다. */
    if (!hit.length && key.includes('중고교')) hit = rows.filter(r => careerKey(r.title).includes('검정고시'));
    if (d && hit.length > 1) {
      const y = start({ d });
      const beginsThatYear = hit.filter(r => start(r) === y);
      const atYear = beginsThatYear.length ? beginsThatYear : hit.filter(r => { const [a, b] = NB.span(r.d) || []; return y && a <= y && y <= b; });
      if (atYear.length) hit = atYear;
    }
    return hit;
  };
  const joinedPeriod = hit => {
    if (!hit.length) return '';
    const dated = hit.map(x => x.d).filter(Boolean);
    if (dated.length === 1) return dated[0];
    const range = dated.map(NB.span).filter(Boolean);
    if (!range.length) return '';
    const a = Math.min(...range.map(x => x[0])), b = Math.max(...range.map(x => x[1]));
    return a === b ? String(a) : `${a}~${b}`;
  };
  const detailedLabel = (label, hit) => {
    const clean = cleanText(label);
    const best = hit[0]?.title || '';
    if (/^대한민국\s*대통령$/.test(clean) && best) return best.replace(/\s*취임$/, '');
    if (/^대한민국\s*국회의원$/.test(clean) && best) {
      const term = best.match(/제\d+대\s*국회의원/)?.[0];
      return term ? `대한민국 ${term}` : best;
    }
    if (/^사법연수원$/.test(clean) && best) return best.replace(/\s*수료$/, '');
    return clean;
  };
  const knownCareer = s => {
    const label = cleanText(s).replace(/^▶\s*/, '');
    const hit = careerMatches(label);
    return { label: detailedLabel(label, hit), d: joinedPeriod(hit), href: hit[0]?.href || '' };
  };
  /* 간트와 목록은 같은 세부 직함을 사용한다. 특히 역대 국회의원은
     재임 시기별 대수를 생략하지 않아 서로 다른 임기를 혼동하지 않는다. */
  const detailed = () => rows.map(r => {
    /* 위키데이터 경력에서 보강한 '대한민국 국회의원' 행은 같은 행 자신도
       검색 결과에 들어온다. 자신을 근거로 삼으면 대수 없는 제목을 그대로
       되돌리므로, 같은 기간의 원문 생애 기록을 우선 선택한다. */
    const matches = careerMatches(r.title, r.d).filter(x => x !== r);
    const specific = matches.filter(x => /제\d+대\s*(?:국회의원|대통령)/.test(x.title));
    return { ...r, title: detailedLabel(r.title, specific.length ? specific : matches) };
  });
  const assemblyCareers = (Pj?.history || []).map(knownCareer).filter(x => x.label).sort((a, b) => start(b) - start(a) || a.label.localeCompare(b.label, 'ko'));
  const wikiCareers = [];
  for (const k of ['pos', 'edu', 'emp', 'mem', 'team', 'label']) for (const [label, a, b, g] of car[k] || []) {
    const raw = cleanText(label), ownPeriod = a ? `${a}${b && b !== a ? '~' + b : ''}` : '';
    const hit = careerMatches(raw, ownPeriod);
    const verifiedPeriod = joinedPeriod(hit);
    const d = verifiedPeriod && /\./.test(verifiedPeriod) && !/\./.test(ownPeriod) ? verifiedPeriod : (ownPeriod || verifiedPeriod);
    wikiCareers.push({ label: detailedLabel(raw, hit), d, kind: WDK[k], href: g ? href.g(g) : '' });
  }
  wikiCareers.sort((a, b) => start(b) - start(a) || a.label.localeCompare(b.label, 'ko'));
    /* 국회 등록 경력과 위키데이터 경력의 출처 통합 및 중복 제거 */
  const careerMap = new Map();
  assemblyCareers.forEach(x => {
    const k = careerKey(x.label);
    careerMap.set(k, { label: x.label, d: x.d, period: period(x), href: x.href, sources: ['대한민국 국회'], kind: '국회 등록' });
  });
  wikiCareers.forEach(x => {
    const k = careerKey(x.label);
    if (careerMap.has(k)) {
      const cur = careerMap.get(k);
      cur.sources.push('위키데이터');
      if ((!cur.d || cur.d === '기간 미상') && x.d) cur.d = x.d;
      if (x.href && !cur.href) cur.href = x.href;
    } else {
      careerMap.set(k, { label: x.label, d: x.d, period: period(x), href: x.href, sources: ['위키데이터'], kind: x.kind || '경력' });
    }
  });
  /* 위키백과·소속사·소속 단체(B.book)를 같은 목록에 섞는다. 이미 있는 내용이면 비어 있는 기간·출처만 보탠다. */
  const book = B.book || { rows: [], estimated: [] };
  const looseKey = s => careerKey(s).replace(/전문학사|\d+학번|입학|편입|중퇴/g, '');
  const yearOf0 = d => (String(d || '').match(/\d{4}/) || [''])[0];
  const degree = s => (String(s).match(/전문학사|학사|석사|박사/) || [''])[0];
  for (const x of book.rows.filter(r => r.kind !== '수상' && r.kind !== '저서·작품')) {
    const key = looseKey(x.label); if (key.length < 2) continue;
    const twin = [...careerMap.values()].find(cur => {
      const k = looseKey(cur.label);
      if (yearOf0(cur.d) && yearOf0(x.d) && Math.abs(yearOf0(cur.d) - yearOf0(x.d)) > 1 && x.kind !== '학력') return false;
      if (degree(cur.label) && degree(x.label) && degree(cur.label) !== degree(x.label)) return false;
      return k === key || (Math.min(k.length, key.length) >= 4 && (k.includes(key) || key.includes(k)));
    });
    if (twin) {
      if (!twin.sources.includes(x.source)) twin.sources.push(x.source);
      if (!yearOf0(twin.d) && x.d) twin.d = x.d;
      if (x.label.length > twin.label.length && !/졸업|입학/.test(x.label)) twin.label = cleanText(x.label);
      twin.note ||= x.note;
    } else {
      careerMap.set(x.kind + key + x.d, { label: cleanText(x.label), d: x.d, href: x.org ? 'org.html?id=' + encodeURIComponent(x.org) : '', sources: [x.source], kind: x.kind, note: x.note });
      if (x.d && x.kind === '경력') rows.push({ d: x.d.replace('현재', String(y1)), title: cleanText(x.label), typ: 'career' });
    }
  }
  rows.sort((a, b) => (NB.span(a.d) || [0])[0] - (NB.span(b.d) || [0])[0]);
  if (rows.length) y0 = Math.min(...rows.map(r => (NB.span(r.d) || [9999])[0]));
  for (const cur of careerMap.values()) { cur.period = period(cur); if (cur.kind === '학력' && book.estimated.includes(cur.label)) cur.note = '추산'; }
  const mergedCareers = [...careerMap.values()].sort((a, b) => start(b) - start(a) || a.label.localeCompare(b.label, 'ko'));

  /* ── 표기 정제: 출처는 두 글자, 기간은 한 곳에, 훈장은 한국어 이름 + 원문 툴팁 ── */
  const shortSrc = s => String(s).replace(/대한민국 국회/g, '국회').replace(/위키데이터/g, '위키');
  /* 같은 훈장을 영어·이탈리아어 두 이름으로 수집한 경우 한 줄로 합친다. */
  const AWARD_ALIAS = [
    [/Knight Grand Cross[^|]*Italian Republic|Cavaliere di Gran Croce[^|]*Repubblica Italiana/i, '이탈리아 공화국 공로훈장 대십자'],
    [/^무궁화대훈장$/, '무궁화대훈장'],
    [/^타임\s*100$/i, '타임 100'],
  ];
  const awardKey = n => {
    const raw = cleanText(n);
    for (const [re, ko] of AWARD_ALIAS) if (re.test(raw)) return ko;
    return raw;
  };
  const awardList = (() => {
    const seen = new Map();
    for (const x of car.award || []) {
      const key = awardKey(x[0]);
      if (!key) continue;
      const prev = seen.get(key);
      const year = Number(x[1]) || (prev && Number(prev.year)) || 0;
      /* 원문 이름이 한국어가 아니면 툴팁으로 원문을 보존한다. */
      const tip = /[A-Za-z]/.test(key) ? '' : (x[0] !== key ? x[0] : '');
      seen.set(key, { label: key, year, href: (prev && prev.href) || x[3] || '', tip: tip || (prev && prev.tip) || '' });
    }
    return [...seen.values()].sort((a, b) => (b.year || 0) - (a.year || 0) || a.label.localeCompare(b.label, 'ko'));
  })();
  for (const x of book.rows.filter(r => r.kind === '수상')) {
    const k = looseKey(x.label), y = Number(yearOf0(x.d)) || 0;
    if (k.length > 2 && !awardList.some(a => { const o = looseKey(a.label); return (o.includes(k) || k.includes(o)) && (!a.year || !y || Math.abs(a.year - y) <= 1); })) awardList.push({ label: cleanText(x.label), year: y, href: '', tip: '' });
  }
  awardList.sort((a, b) => (b.year || 0) - (a.year || 0) || a.label.localeCompare(b.label, 'ko'));
  const careerRow = x => {
    const tip = x.sources.length > 1 ? ` data-tip="${esc('등록 출처: ' + x.sources.map(shortSrc).join(' · '))}"` : '';
    const name = `<b>${esc(x.label)}</b>`;
    return `<li class="reg-i"${tip}><span class="reg-d">${esc(x.d ? x.period : '기간 미상')}${x.note ? ` <small>${esc(x.note)}</small>` : ''}</span>${x.href ? `<a class="lk" href="${esc(x.href)}">${name}</a>` : `<a class="lk" href="people.html?q=${encodeURIComponent(x.label)}">${name}</a>`}<span class="reg-g">${esc(x.sources.map(shortSrc).join('·'))}</span></li>`;
  };
  const careerBlock = (title, icon, list, first = 30) => list.length && `<div class="reg"><h3 class="sub-t">${ic(icon)}${title} <small>${list.length}건</small></h3><ul class="reg-l">${list.slice(0, first).map(careerRow).join('')}</ul>${
    list.length > first ? NB.exp(title + ' 더 보기', (list.length - first) + '건', `<ul class="reg-l">${list.slice(first).map(careerRow).join('')}</ul>`) : ''}</div>`;
  const x0 = label => (String(label).match(/《([^》(]+)/) || [])[1] || label;
  const kinds = { edu: ['학력'], org: ['소속사', '소속 단체', '소속 팀', '음반사', '레이블'] };
  const books = book.rows.filter(r => r.kind === '저서·작품' && !(B.wk || []).some(w => careerKey(x0(r.label)) === careerKey(w[1]))).map(r => ({ ...r, period: period(r), sources: [r.source] }));
  const regBlock = [
    careerBlock('직책·경력', 'briefcase', mergedCareers.filter(x => !kinds.edu.includes(x.kind) && !kinds.org.includes(x.kind))),
    careerBlock('학력', 'school', mergedCareers.filter(x => kinds.edu.includes(x.kind))),
    careerBlock('소속', 'building', mergedCareers.filter(x => kinds.org.includes(x.kind))),
    careerBlock('저서·그 밖의 작품', 'book', books, 30),
    awardList.length && `<div class="reg"><h3 class="sub-t">${ic('trophy')}수상 <small>${awardList.length}건</small></h3><ul class="reg-l">${awardList.map(x => `<li class="reg-i"${x.tip ? ` data-tip="${esc(x.tip)}"` : ''}><span class="reg-d">${x.year || '연도 미상'}</span>${x.href ? `<a class="lk" href="${href.g(x.href)}"><b>${esc(x.label)}</b></a>` : `<a class="lk" href="people.html?q=${encodeURIComponent(x.label)}"><b>${esc(x.label)}</b></a>`}</li>`).join('')}</ul></div>`,
  ].filter(Boolean).join('');
  if (rows.length || regBlock || timeline.length || book.intro) {
    const cnt = NB.FILTERS.map(([n, f]) => [n, timeline.filter(f).length]);
    add('s-career', '경력 흐름', 'timeline-event', (mergedCareers.length + awardList.length) + '건',
      `${book.intro ? `<div class="cv-in">${window.NB_PROSE(book.intro)}</div>` : ''}${rows.length ? `<div id="gt">${NB.gantt(detailed(), y0, y1, NB.ticks(y0, y1))}</div>` : ''}
       ${regBlock}
       ${timeline.length ? NB.exp('전체 연대기', timeline.length + '건', `<div style="margin-bottom:var(--s-6)">${NB.seg('tl', cnt)}</div>${NB.tl(timeline)}`) : ''}
       ${book.intro || book.estimated.length ? `<p class="wk-src">ⓘ ${[book.intro && `소개·경력 일부 ${book.url ? `<a class="lnk" href="${esc(book.url)}" target="_blank" rel="noopener">한국어 위키백과</a>` : '한국어 위키백과'}(CC BY-SA 4.0)`, book.estimated.length && '‘추산’은 출생연도와 학제(만 6세 다음 해 3월 입학)로 계산한 기간'].filter(Boolean).join(' · ')}</p>` : ''}`,
      { cls: 'career', aside: main.length && main.length < rows.length ? NB.seg('gt', [['주요 경력', main.length], ['전체', rows.length]]) : '' });
  }

  /* ── 의정·재산(국회의원) ── */
  if (Pj) {
    const bl = Pj.bills || {}, br = bl.by_result || {}, V = Pj.votes || {}, vt = Object.entries(V.summary || {});
    const vsum = k => vt.reduce((s, [, x]) => s + (x[k] || 0), 0);
    const vTot = NB.voteParts({ 찬성: vsum('찬성'), 반대: vsum('반대'), 기권: vsum('기권'), 불참: vsum('불참') });
    const bm = bl.by_month || {}, bmK = Object.keys(bm).sort(), months = [];
    if (bmK.length) for (let d = new Date(bmK[0] + '-01T00:00:00Z'); d.toISOString().slice(0, 7) <= bmK[bmK.length - 1]; d.setUTCMonth(d.getUTCMonth() + 1)) months.push(d.toISOString().slice(0, 7));
    const res = r => r === '대안반영폐기' ? '대안 반영' : r;
    const bst = [['전체', (bl.recent || []).length], ...Object.entries(br).map(([k, v]) => [res(k), v])];
    const brow = b => `<a class="brow brow--bill" data-res="${esc(res(b.result))}" href="${esc(b.url)}" target="_blank" rel="noopener"><time>${NB.ymd(b.date)}</time><b>${esc(b.name)}<small>${b.no ? `의안번호 ${esc(b.no)} · ` : ''}${esc(b.committee || '')}${b.proposer ? ' · ' + esc(b.proposer) : ''}</small></b><span class="tag ${b.result === '계류' ? 'warn' : ''}">${esc(res(b.result) || '')}</span></a>`;
    const A = Pj.assets?.records || [], last = A[A.length - 1], aRows = A.slice().reverse();
    const ext = (u, t) => `<a class="lnk" href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}${ic('external-link')}</a>`;
    const vbill = v => `https://likms.assembly.go.kr/bill/billDetail.do?billId=${encodeURIComponent(v.id)}`;
    const cms = String(Pj.committees || '').split(/\s*[,·]\s*/).filter(Boolean);
    const blocks = [
      (bl.lead_count || bl.co_count) && `<div class="blk"><h3 class="sub-t">대표 발의 <small>제${(bl.ages || Pj.ages).join('·')}대</small></h3>
        <div class="blk-v">${NB.donut(Object.entries(br).map(([k, v]) => [k, v, k === '계류' ? 'warn' : k === '원안가결' || k === '수정가결' ? 'pos' : 'k2']), `<span><b>${bl.lead_count}</b>건</span>`)}
        <ul class="stack-lg legend-v">${Object.entries(br).map(([k, v]) => `<li class="${k === '계류' ? 'warn' : k === '원안가결' || k === '수정가결' ? 'pos' : 'k2'}"><i></i>${esc(res(k))}<b>${v}</b></li>`).join('')}<li class="mute"><i></i>공동 발의<b>${bl.co_count || 0}</b></li></ul></div>
        ${(bl.recent || []).length ? NB.exp('법안 목록', bl.recent.length + '건', `${months.length > 1 ? `<div class="bill-m"><div class="stat-l">월별 대표 발의</div>${NB.vbars(months.map(m => ["'" + m.slice(2).replace('-', '.'), bm[m] || 0, false]), { cls: 'vbars--sm' })}</div>` : ''}
          <div class="bill-f">${NB.seg('bill', bst)}</div><div>${bl.recent.map(brow).join('')}</div><div class="blk-lnk">${ext('https://likms.assembly.go.kr/bill/main.do', '의안정보시스템')}</div>`) : ''}</div>`,
      V.count && `<div class="blk"><h3 class="sub-t">본회의 표결 <small>${num(V.count)}건</small></h3>${NB.stack(vTot.filter(p => p[1]), { pct: true })}
        ${NB.exp('대수별 · 반대·기권 안건', (V.dissent || []).length + '건', `<div class="blk">${vt.map(([age, v]) => `<div><div class="stat-l" style="margin-bottom:6px">제${age}대 <b class="num">${num(Object.values(v).reduce((s, x) => s + x, 0))}</b>건</div>${NB.stack(NB.voteParts(v).filter(p => p[1]), { pct: true })}</div>`).join('')}</div>
          <div class="sub-g">${(V.dissent || []).map(v => `<a class="brow" href="${vbill(v)}" target="_blank" rel="noopener"><time>${NB.ymd(v.date)}</time><b>${esc(v.name)}</b><span class="tag ${v.vote === '반대' ? 'neg' : 'warn'}">${esc(v.vote)}</span></a>`).join('')}</div>`)}</div>`,
      last && `<div class="blk"><h3 class="sub-t">신고 재산 <small>${last.year}년</small></h3><div class="stat-v">${NB.won(last.total)}</div>
        ${A.length > 1 ? `<div style="--hb-l:3.5em">${NB.hbars(aRows.map(r => [r.year + '년', r.total]), { fmt: NB.eok1 })}</div>` : ''}
        ${NB.stack([...NB.assetParts(last), ['토지', last.land || 0, 'k5'], ['증권', last.securities || 0, 'k5']], { fmt: v => v ? NB.eok1(v) : '0' })}
        ${last.debt ? `<div class="debt">${ic('receipt')}채무<b>${NB.won(last.debt)}</b></div>` : ''}
        ${NB.exp('신고별 내역', A.length + '건', NB.table(['', ...aRows.map(r => r.year + '년')], [
          ['종전 총액', ...aRows.map(r => NB.won(r.prev))], ['증가', ...aRows.map(r => NB.won(r.inc))], ['감소', ...aRows.map(r => NB.won(r.dec))],
          ['신고 총액', ...aRows.map(r => `<b>${NB.won(r.total)}</b>`)], ['변동', ...aRows.map(r => `<span class="${r.change < 0 ? 'neg' : 'pos'}">${NB.swon(r.change)}</span>`)],
          ['채무', ...aRows.map(r => NB.won(r.debt || 0))], ['원문', ...aRows.map(r => ext(r.url, String(r.issue || '원문').replace('국회공보 ', '')))]], aRows.map((_, i) => i + 1)))}</div>`,
    ].filter(Boolean);
    add('s-pol', '의정·재산', 'scale', null, `${NB.mini([
        ['선수', esc(Pj.reelect || ''), 'award'], ['당선', `제${Pj.ages.join('·')}대${Pj.terms?.[0]?.kind ? ' · ' + esc(Pj.terms[0].kind) : ''}`, 'checkbox'],
        ['선거구', gl('g:region:' + Pj.district, Pj.district), 'map-pin'], cms.length && ['소속 위원회', cms.map(c => gl('g:committee:' + c, c)).join('<i class="sep">·</i>'), 'users-group'],
        ['정당', gl('g:party:' + Pj.party, Pj.party), 'flag'], ['당적 변경', `${(Pj.party_switches || []).length}회`, 'flag'],
      ].filter(Boolean))}${blocks.length ? `<div class="cols cols-${Math.min(3, blocks.length)}">${blocks.join('')}</div>` : ''}`);
  }

  /* ── 관계 ── */
  const FAM_CAT = {
    spouse: 'family_direct', son: 'family_direct', son2: 'family_direct', daughter: 'family_direct', daughter2: 'family_direct', child: 'family_direct',
    father: 'family_parents', mother: 'family_parents', parent: 'family_parents', stepparent: 'family_parents',
    elder_brother: 'family_siblings', younger_brother: 'family_siblings', elder_sister: 'family_siblings', younger_sister: 'family_siblings',
    brother: 'family_siblings', sister: 'family_siblings', sibling: 'family_siblings', brother_in_law: 'family_siblings', sister_in_law: 'family_siblings',
    father_in_law: 'family_inlaw', mother_in_law: 'family_inlaw', relative: 'family_inlaw', cousin: 'family_inlaw'
  };

    /* 정치·정책·이해관계 테마 레지스트리 (주식 테마주/정치 지형도 분석형 구분) */
  const THEME_MEMBERS = {
    '이재명': [
      { id: 'wd:Q16090635', name: '윤석열', cat: 'theme_rival', sub: '2022 대선 맞수', role: '제20대 대선 최대 라이벌 · 영수회담 상대' },
      { id: 'wd:Q16080198', name: '김동연', cat: 'theme_admin', sub: '도정 계승·대선 단일화', role: '제36대 경기도지사 (도정 계승) · 2022 대선 단일화 파트너' },
      { id: 'wd:Q494239', name: '오세훈', cat: 'theme_admin', sub: '수도권 단체장 카운터파트', role: '제39대 서울시장 · 수도권 메가시티/교통 정책 맞수' },
      { id: 'wd:Q12589755', name: '남경필', cat: 'theme_admin', sub: '2018 경기지사 맞수', role: '제34대 경기도지사 (직전 전임)' },
      { id: 'wd:Q126684299', name: '김문수', cat: 'theme_admin', sub: '전임 경기도지사', role: '제32·33대 경기도지사' },
      { id: 'wd:Q61100452', name: '박균택', cat: 'theme_legal', sub: '당대표 법률특보', role: '전 광주고검장 · 민주당 사법리스크 전담 변호' },
      { id: 'wd:Q119432076', name: '양부남', cat: 'theme_legal', sub: '민주당 법률위원장', role: '전 부산고검장 · 당 법률대응 총괄' },
      { id: 'wd:Q134627587', name: '지귀연', cat: 'theme_legal', sub: '중앙지법 재판부', role: '서울중앙지방법원 부장판사 (사법연수원 13기수 후배)' },
      { id: 'fam:kim_min_seok', page: false, name: '김민석', cat: 'theme_party', sub: '당 수석최고위원', role: '민주당 수석최고위원 · 총선상황실장' },
      { id: 'fam:kim_nam_jun', page: false, name: '김남준', cat: 'theme_party', sub: '계양을 정무 파트너', role: '제22대 국회의원 · 성남/경기/당대표 정무특보' }
    ],
    '윤석열': [
      { id: 'wd:Q12612463', name: '이재명', cat: 'theme_rival', sub: '2022 대선 맞수', role: '제20대 대선 0.73%p차 최대 라이벌 · 제1야당 대표' },
      { id: 'wd:Q97199071', name: '한동훈', cat: 'theme_party', sub: '정치적 동반자·당정 협의', role: '국민의힘 전 대표 · 전 법무부 장관' },
      { id: 'wd:Q494239', name: '오세훈', cat: 'theme_admin', sub: '수도권 광역단체장', role: '서울특별시장 · 여권 차기 대권주자' }
    ]
  };

  /* 테마 멤버 주입 */
  if (THEME_MEMBERS[rawName]) {
    const existingIds = new Set(B.rel.map(r => r[0]));
    const existingNames = new Set(B.rel.map(r => (L[r[0]] || [])[0]).filter(Boolean));
    for (const tm of THEME_MEMBERS[rawName]) {
      const prev = L[tm.id];
      const photo = (prev && prev[3]) || null;
      L[tm.id] = [tm.name, tm.cat, tm.role, photo, tm.page === false ? 0 : 1];
      if (!existingIds.has(tm.id)) {
        B.rel.push([tm.id, tm.cat, tm.sub, 0.98, tm.role, 1]);
        existingIds.add(tm.id);
      }
    }
  }

  const RC = [
    ['family_direct', '직계가족 (배우자·자녀)'],
    ['family_parents', '부모'],
    ['family_siblings', '형제자매'],
    ['family_inlaw', '처가·인척'],
    ['theme_rival', '정치적 맞수·대선 라이벌'],
    ['theme_admin', '광역도정·행정 러닝메이트'],
    ['theme_legal', '사법대응·법률지원단'],
    ['theme_party', '원내·당권 지도부 파트너'],
    ['school', '학연'],
    ['region', '지연'],
    ['career', '경력·조직'],
    ['party', '정당'],
    ['case', '사건·재판']
  ];
  const RS = {
    spouse: '배우자', father: '부친', mother: '모친', parent: '부모', child: '자녀', son: '장남', son2: '차남', daughter: '장녀', daughter2: '차녀',
    sibling: '형제자매', brother: '형제', sister: '자매', elder_brother: '형', younger_brother: '남동생', elder_sister: '누나', younger_sister: '여동생',
    brother_in_law: '형수', sister_in_law: '제수/형수', father_in_law: '장인', mother_in_law: '장모', relative: '친척', cousin: '사촌',
    educated: '출신 학교', alumni: '동문', birthplace: '출생지', district: '지역구', member: '소속 정당', position: '역임 직위',
    employer: '소속 기관', team: '소속 팀', member_of: '소속', court: '재판'
  };
  const PEER = { educated: '동문', alumni: '동문', birthplace: '같은 고향', district: '같은 지역구', member: '같은 정당', position: '같은 직위', employer: '같은 기관', team: '같은 팀', member_of: '같은 소속', court: '같은 재판' };
  const FAM_ORDER = {
    spouse: 1, son: 2, child: 2, daughter: 3, son2: 4, daughter2: 5,
    father: 10, mother: 11, parent: 12,
    elder_brother: 20, elder_sister: 21, younger_sister: 22, younger_brother: 23, sibling: 24, brother_in_law: 25, sister_in_law: 26,
    father_in_law: 30, mother_in_law: 31,
    relative: 40, cousin: 41
  };
  const relG = RC.map(([catKey, label]) => {
    let items;
    if (catKey.startsWith('family_')) {
      items = (B.rel || []).filter(r => (r[1] === 'family' || r[1] === catKey) && (FAM_CAT[r[2]] || 'family_inlaw') === catKey);
      items.sort((a, b) => (FAM_ORDER[a[2]] || 99) - (FAM_ORDER[b[2]] || 99));
    } else {
      items = (B.rel || []).filter(r => r[1] === catKey);
    }
    return [label, items];
  }).filter(x => x[1].length);
  if (relG.length) add('s-rel', '관계', 'affiliate', relN + '명', `<div class="rels">${relG.map(([c, rs]) => {
    const directItems = rs.filter(r => !r[0].startsWith('g:'));
    const groupItems = rs.filter(r => r[0].startsWith('g:'));
    return `<div class="rgroup">
      <div class="rg-h">${esc(c)}<small>${rs.length}</small></div>
      ${directItems.length ? `<div class="rpeers rpeers--direct">${directItems.map(r => pcard(r[0], RS[r[2]] || r[2], null)).join('')}</div>` : ''}
      ${groupItems.map(r => {
        const [o, , sub] = r;
        const peers = B.gp?.[o] || [];
        const orgName = o.split(':').slice(2).join(':') || o;
        return `<div class="rnode rnode--group">
          <div class="rgroup-header">
            ${lgi(o, true)}
            <div class="rgroup-header-text">
              <a class="lk rgroup-title" href="${href.g(o)}"><b>${esc(orgName)}</b></a>
              <small class="rgroup-sub">${esc(RS[sub] || sub)}</small>
            </div>
          </div>
          ${peers.length ? `<div class="rpeers"><span class="rpeer-l">${esc(PEER[sub] || '함께')}</span>${peers.map(p => pcard(p, PEER[sub] || RS[sub] || sub, o)).join('')}</div>` : ''}
        </div>`;
      }).join('')}
    </div>`;
  }).join('')}</div>`);

    /* ── 발언 비교 & 스탠스 변화 분석 엔진 ──
     단순 최신 발언 나열을 지양하고, 과거 시점의 입장과 현재 시점의 입장이 어떻게 변화했거나
     일관되는지 의미론적·시계열적으로 자동 판별하여 아젠다별 타임라인과 함께 제공한다. */
  const analyzeStanceShift = (items, term) => {
    if (!items || !items.length) return null;
    const POS = /추진|도입|찬성|지지|확대|전면|수용|개혁|강화|배당|환수|약속|성공|정상화|배우고|존경|계승|민생|필요|마련|공약|지켜/;
    const NEG = /반대|비판|규탄|저지|막아야|거부|부당|실패|탈옥|기소|처벌|특검|수사|조작|탄압|폐기|사기|오만|독선|심판|폭거|사퇴/;
    const getScore = text => {
      let s = 0;
      if (POS.test(text)) s += 1;
      if (NEG.test(text)) s -= 1;
      return s;
    };
    const first = items[0];
    const last = items[items.length - 1];
    const sFirst = getScore(`${first.quote} ${first.title || ''}`);
    const sLast = getScore(`${last.quote} ${last.title || ''}`);
    const yFirst = (first.d || '').slice(0, 4);
    const yLast = (last.d || '').slice(0, 4);

    if (!sFirst || !sLast || yFirst === yLast) return null;
    const changed = Math.sign(sFirst) !== Math.sign(sLast);
    const status = changed ? '표현 달라짐' : '표현 비슷함', statusClass = changed ? 'tag--warn' : 'tag--pos';
    const word = n => (n > 0 ? '찬성·추진' : '반대·비판');
    const desc = changed ? `${yFirst}년에는 ${word(sFirst)} 쪽 표현, ${yLast}년에는 ${word(sLast)} 쪽 표현을 썼습니다`
      : `${yFirst}년과 ${yLast}년 모두 ${word(sLast)} 쪽 표현을 썼습니다`;
    const firstStance = word(sFirst), lastStance = word(sLast);
    return { status, statusClass, desc, firstStance, lastStance, yFirst, yLast };
  };

  const renderAgendaCards = () => {
    if (!speechAgendas.length) return `<div class="quotes">${Q.slice(0, 6).map(NB.quote).join('')}</div>`;
    return speechAgendas.map(ag => {
      const shift = politician && ag.type === 'theme' ? analyzeStanceShift(ag.items, ag.term) : null;
      const milestones = [
        { label: `${ag.items[0].d.slice(0, 4)}년`, q: ag.items[0], stance: shift?.firstStance, isFirst: true },
        ag.items.length >= 4 ? { label: `${ag.items[Math.floor(ag.items.length / 2)].d.slice(0, 4)}년`, q: ag.items[Math.floor(ag.items.length / 2)], stance: '' } : null,
        { label: `${ag.items[ag.items.length - 1].d.slice(0, 4)}년`, q: ag.items[ag.items.length - 1], stance: shift?.lastStance, isLast: true }
      ].filter(Boolean);

      return `<div class="agenda-card">
        <div class="agenda-head">
          <div class="agenda-title">${ic(ag.icon || 'message-square')}${esc(ag.term)}</div>
          <div class="agenda-meta">
            ${shift ? `<span class="tag ${shift.statusClass}">${esc(shift.status)}</span>` : ''}
            <span class="tag tag--info">${esc(ag.span)}</span>
            <span class="tag tag--neutral">${ag.items.length}개 발언 비교</span>
          </div>
        </div>
        ${shift ? `<div class="agenda-shift-box"><span class="asb-text">${esc(shift.desc)}</span></div>` : ''}
        <div class="agenda-grid">
          ${milestones.map(m => `
            <div class="speech-step-card">
              <div class="step-head-row">
                <span class="step-phase-badge">${esc(m.label)}</span>
                ${m.stance ? `<span class="step-stance-chip ${m.isFirst ? 'chip--first' : (m.isLast ? 'chip--last' : '')}">${esc(m.stance)}</span>` : ''}
              </div>
              <span class="step-time-src">${esc(NB.ymd(m.q.d))} · ${esc(m.q.press || '언론사')}</span>
              <div class="step-quote">“${esc(m.q.quote)}”</div>
              ${m.q.title ? `<div class="step-ctx">${esc(m.q.title)}</div>` : ''}
            </div>
          `).join('')}
        </div>
        <div class="agenda-fold">
          ${NB.exp(`‘${ag.term}’ 전체 ${ag.items.length}개 발언 타임라인 보기`, `${ag.items.length}건`, `<div class="speech-timeline">${ag.items.map(q => `<div class="speech-row"><div class="speech-phase"><time>${esc(NB.ymd(q.d))}</time><span class="phase-src">${esc(q.press || '')}</span></div><div class="speech-body"><blockquote class="speech-quote">“${esc(q.quote)}”</blockquote>${q.title ? `<div class="speech-ctx">${esc(q.title)}</div>` : ''}</div></div>`).join('')}</div>`)}
        </div>
      </div>`;
    }).join('');
  };
  const hotQuotes = (Q || []).filter(q => q.hot || q.heat).slice(0, 10);
  const speechTabs = [
    ['주제별 비교', speechAgendas.length || Math.min(6, Q.length)],
    ['주요 화제 발언', hotQuotes.length || Math.min(6, Q.length)],
    ['전체 발언', Q.length],
    ...speechAgendas.map(ag => [ag.term, ag.items.length]),
  ];

  // The shared LetsPeople timeline links to signed presidential originals.
  const officialSpeeches = SpeechBoard?.id === officialSpeechId && Array.isArray(SpeechBoard.records)
    ? SpeechBoard.records.flatMap(row => {
      if (row?.kind !== 'speech' || typeof row.title !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(row.date)) return [];
      const source = row.sources?.find(s => s.kind === 'institution'
        && /^https:\/\/www\.president\.go\.kr\/speeches\/[A-Za-z0-9]+$/.test(s.url));
      return source ? [{ title: row.title, date: row.date, url: source.url }] : [];
    }) : [];
  const originalSpeechList = entries => `<ul class="reg-l">${entries.map(row =>
    `<li class="reg-i"><span class="reg-d">${esc(NB.ymd(row.date))}</span><a class="lk" href="${esc(row.url)}" target="_blank" rel="noopener"><b>${esc(row.title)}</b></a></li>`
  ).join('')}</ul>`;
  const originalSpeeches = officialSpeeches.length
    ? `${originalSpeechList(officialSpeeches.slice(0, 10))}
       ${officialSpeeches.length > 10 ? NB.exp('이전 연설문 더 보기', (officialSpeeches.length - 10) + '건', originalSpeechList(officialSpeeches.slice(10))) : ''}`
    : '';

  if (Q.length) {
    add('s-q', '발언 비교', 'messages', Q.length + '건', `<p class="compare-note">같은 주제에 대해 시기마다 어떤 말을 했는지 나란히 놓았습니다.</p>
      ${speechTabs.length ? `<div class="speech-f">${NB.seg('sq', speechTabs)}</div>` : ''}
      <div id="quote-list" class="quotes-agendas">${renderAgendaCards()}</div>
      <div id="quote-more" hidden></div>
      ${originalSpeeches ? `<h3 class="sub-t">공식 연설문</h3>${originalSpeeches}` : ''}`);
  } else if (originalSpeeches) {
    add('s-q', '공식 연설문', 'messages', officialSpeeches.length + '건', originalSpeeches);
  }

  /* ── 연결된 영상·공개 반응 ──
     인물 이름만으로 외부 게시물을 붙이지 않는다. 이 인물에게 연결된
     당일 이슈 ID를 공통 키로 삼은 공개 URL만 보여준다. */
  const issueIds = new Set((B.iss || []).map(x => x[2]));
  const voiceIssues = (Voice?.issues || []).filter(x => issueIds.has(x.id));
  const mediaSeen = new Set();
  const videos = [];
  const posts = [];
  voiceIssues.forEach(issue => {
    (issue.videos || []).forEach(v => { if (v.url && !mediaSeen.has(v.url)) { mediaSeen.add(v.url); videos.push({ t: v.t, title: v.title, url: v.url, press: v.ch || '영상', img: v.thumb || issue.image || '', desc: (v.sum || []).join(' ') }); } });
    (issue.posts || []).forEach(p => { if (p.url && !mediaSeen.has(p.url)) { mediaSeen.add(p.url); posts.push({ t: String(p.d || '').replace(/^(\d{4})(\d{2})(\d{2}).*/, '$1-$2-$3'), title: p.title || issue.title, url: p.url, press: p.src || '공개 반응', desc: p.q || '' }); } });
  });
  if (videos.length || posts.length) add('s-media', '영상·공개 반응', 'video', videos.length + posts.length + '건', `${videos.length ? `<div class="acards">${videos.slice(0, 4).filter(x => x.img).map(NB.acard).join('')}</div>` : ''}${posts.length ? `<div class="alist social-list">${posts.slice(0, 8).map(NB.arow).join('')}</div>` : ''}`);

  /* ── 기록 타임라인: 최근 보도·장기 기록·공개 기록을 하나로 모아 해마다 대표 기록을 보여 준다 ── */
  const inferCat = title => {
    if (/특검|기소|구속|체포|재판|선고|1심|2심|대법|벌금|유죄|무죄|피고인|수사|압수수색/.test(title)) return '법적';
    if (/논란|의혹|공방|규탄|공세|갈등|반발/.test(title)) return '논란';
    if (/수상|주연상|작품상|감독상|대상|훈장|트로피/.test(title)) return '수상';
    if (/["“][^"”]{4,}["”]/.test(title)) return '발언';
    return '보도';
  };
  const CAT = { 법적: ['사건·사고', 'tag--danger'], 논란: ['의혹·논란', 'tag--warn'], 수상: ['수상', 'tag--pos'], 활동: [politician ? '정책·의정' : '활동', 'tag--info'],
    정책: ['정책·의정', 'tag--info'], 발언: ['발언', 'tag--neutral'], 보도: ['보도', 'tag--neutral'] };
  const catOf = x => CAT[x.cat] || CAT.보도;
  /* 원문은 http(s) 주소만 새 창으로 연다(javascript: 등 차단). 주소가 없으면 누를 수 없는 글자로 둔다. */
  const safeLink = u => { try { const url = new URL(String(u || '')); return /^https?:$/.test(url.protocol) ? url.href : ''; } catch (e) { return ''; } };
  const recordTitle = (title, linked) => {
    const t = NB.titleClean(title);
    if (!linked) return esc(t);
    const ext = `<span class="yr-ext" aria-hidden="true">${ic('external-link')}</span><span class="sr-only">(새 창에서 기사 원문 열기)</span>`;
    /* 좁은 화면에서 제목이 줄을 바꿀 때 원문 표식만 홀로 떨어지지 않게 마지막 낱말에 붙인다 */
    const cut = t.lastIndexOf(' ');
    return cut > 0 ? `${esc(t.slice(0, cut + 1))}<span class="yr-keep">${esc(t.slice(cut + 1))}${ext}</span>` : `${esc(t)}${ext}`;
  };
  const recordRow = a => {
    const link = safeLink(a.url);
    const tag = link ? 'a' : 'div';
    const more = a.outlets > 1 ? `<small>${num(a.outlets)}개 매체</small>` : '';
    return `<${tag} class="yr-i"${link ? ` href="${esc(link)}" target="_blank" rel="noopener noreferrer"` : ''}><time>${esc(a.d.slice(5).replace('-', '.'))}</time>
      <span class="tag ${catOf(a)[1]}">${catOf(a)[0]}</span><span class="yr-t">${recordTitle(a.title, link)}</span><span class="yr-p">${esc(a.press || '')}${more}</span></${tag}>`;
  };

  const YRS = [...new Set(HI.map(x => x.d.slice(0, 4)))].sort();
  const yc = {}; HI.forEach(x => { const y = x.d.slice(0, 4); (yc[y] ||= {})[x.cat] = (yc[y][x.cat] || 0) + 1; });
  const cats = {}; HI.forEach(x => cats[x.cat] = (cats[x.cat] || 0) + 1);
  const CATS = Object.entries(cats).sort((a, b) => b[1] - a[1]);
  const mc = {}; HI.forEach(x => { const m = x.d.slice(0, 7); (mc[m] ||= {})[x.cat] = (mc[m][x.cat] || 0) + 1; });
  const mk = Object.keys(mc).sort(), mAll = [];
  if (mk.length) for (let d = new Date(mk[0] + '-01T00:00:00Z'); d.toISOString().slice(0, 7) <= mk[mk.length - 1]; d.setUTCMonth(d.getUTCMonth() + 1)) { const m = d.toISOString().slice(0, 7); mAll.push([m, mc[m] || {}]); }
  const press = AR?.top?.length ? AR.top : Object.entries(HI.reduce((o, x) => (x.press && (o[x.press] = (o[x.press] || 0) + 1), o), {})).sort((a, b) => b[1] - a[1]).slice(0, 10);

  const toA = r => Array.isArray(r) ? ({ t: r[0] || '', title: r[1], url: r[2], press: r[3], img: r[4] || '' }) : ({ t: r.t || '', title: r.title, url: r.url, press: r.press, img: r.img || '', desc: r.desc || '' });
  const articleKey = a => cleanText(NB.titleClean(a.title)).toLocaleLowerCase('ko-KR');
  const dedupeArticles = list => {
    const keys = new Set(), urls = new Set();
    return list.slice().sort((a, b) => String(b.t || '').localeCompare(String(a.t || ''))).filter(a => {
      const k = articleKey(a); if (!a?.url || !k || keys.has(k) || urls.has(a.url)) return false;
      keys.add(k); urls.add(a.url); return true;
    });
  };
  const lastA = dedupeArticles((AR?.last || []).map(toA));
  /* 같은 기사가 여러 자료에 있으면 한 번만 세고, 앞 자료에 없던 원문 URL은 뒤 자료에서 채운다 */
  const pool = [], poolBy = new Map();
  const pour = list => { for (const a of list) {
    const d = String(a.d || a.t || '').slice(0, 10), k = articleKey(a) + d.slice(0, 7);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || !articleKey(a)) continue;
    const seen = poolBy.get(k);
    if (seen) { if (!safeLink(seen.url) && safeLink(a.url)) seen.url = a.url; continue; }
    const row = { ...a, d, cat: a.cat || inferCat(a.title) };
    poolBy.set(k, row); pool.push(row);
  } };
  pour(HI); pour(lastA);
  pour((B._history?.records || []).filter(r => ['report', 'quote', 'speech', 'activity'].includes(r.kind) && r.sources?.[0]).map(r => ({
    d: r.date, title: r.title, url: r.sources[0].url, press: r.sources[0].publisher, cat: { quote: '발언', speech: '발언' }[r.kind] })));
  pour((B._newshist?.hot || []).map(r => ({ d: r.d, title: r.title, url: r.url, press: r.press, heat: r.heat })));

  const news = [
    (HI.length || press.length) && `<div class="news-top${HI.length && press.length ? '' : ' news-top--1'}">
      ${HI.length ? `<div><div class="sub-h"><h3 class="sub-t">기록 추이 <small>${num(HI.length)}건</small></h3>${mAll.length > 24 ? NB.seg('nc', [['연도별'], ['월별']]) : ''}</div>
        <div id="nc0">${NB.vstack(YRS.map(y => [y, yc[y]]), CATS.map(([c]) => [c, NB.HCAT[c] || (c === '법적' ? 'neg' : c === '논란' ? 'warn' : c === '활동' ? 'pos' : 'mute')]), { lab: y => "'" + y.slice(2), lc: y => (+y % 2 ? 'is-odd' : '') })}</div>
        ${mAll.length > 24 ? `<div id="nc1" hidden>${NB.vstack(mAll, CATS.map(([c]) => [c, NB.HCAT[c] || (c === '법적' ? 'neg' : c === '논란' ? 'warn' : c === '활동' ? 'pos' : 'mute')]), { cls: 'vbars--m', lab: m => m.endsWith('-01') && +m.slice(0, 4) % 2 === 0 ? "'" + m.slice(2, 4) : '', lc: m => (+m.slice(0, 4) % 4 ? 'is-odd' : ''), tip: m => m.replace('-', '.') })}</div>` : ''}
        ${NB.stack(CATS.map(([c, n]) => [c, n, NB.HCAT[c] || (c === '법적' ? 'neg' : c === '논란' ? 'warn' : c === '활동' ? 'pos' : 'mute')]))}</div>` : ''}
      ${press.length ? `<div><h3 class="sub-t">많이 다룬 언론사 <small>${num(AR?.pc || press.length)}곳</small></h3>${NB.hbars(press.slice(0, 6))}</div>` : ''}</div>`,
    (B.iss || []).length && '<div class="issues">' + (B.iss || []).slice().reverse().slice(0, 3).map(([d, t, i]) => `<a class="issue" href="${B0}issue/${encodeURIComponent(i)}"><span class="tag acc">${ic('news')}오늘의 이슈</span><b>${esc(t)}</b><time>${NB.ymd(d)}</time>${ic('arrow-up-right')}</a>`).join('') + '</div>',
    pool.length && `<div class="yr-hd"><h3 class="sub-t">해마다 남은 기록 <small id="yr-n"></small></h3><div class="hist-f" id="yr-f"></div></div><div id="yrs"></div>
      ${(AR?.c || 0) > lastA.length ? `<button type="button" class="yr-all" id="yr-all">뉴스보드가 모은 보도 ${num(AR.c)}건까지 불러오기</button>` : ''}
      <p class="wk-src">ⓘ 같은 사건을 다룬 기사는 하나로 묶고 하루 두 건까지만 싣습니다. 보도 제목은 각 언론사의 표현입니다.</p>`,
  ].filter(Boolean);
  /* 확인된 인물 크레딧을 먼저 그린 뒤 컬처플로우 작품 원장의 포스터를 연결한다.
     같은 작품이 연도 있는 크레딧과 연도 없는 크레딧으로 두 번 들어오면(KOBIS 코드가 다른 중복 행)
     연도가 있는 행을 남기고 연도 없는 행은 같은 화면에 다시 띄우지 않는다. */
  const workKey = (title, year) => {
    if (!title || !year) return '';
    const normalized = String(title).normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
    return normalized ? normalized + ':' + year : '';
  };
  const titleKey = title => title ? String(title).normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '') : '';
  const works = (() => {
    const rows = (B.wk || []).map(([y, t, r, u]) => ({ y, t, r, u: u || '' }))
      .sort((a, b) => (Number(b.y) || 0) - (Number(a.y) || 0));
    const datedTitles = new Set(rows.filter(w => w.y && titleKey(w.t)).map(w => titleKey(w.t)));
    const seen = new Set();
    return rows.filter(w => {
      const tk = titleKey(w.t);
      if (!tk) return true;
      if (!w.y && datedTitles.has(tk)) return false;
      const key = tk + ':' + (w.y || '');
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  })();
  const cultureBase = 'https://pyw31337.github.io/culture/';
  const workURL = (u, base = location.href) => {
    if (!u) return '';
    try {
      const link = new URL(u, base);
      return /^https?:$/.test(link.protocol) ? link.href : '';
    } catch (e) { return ''; }
  };
  const renderWorks = (list, posters) => list.map(work => {
    const match = posters.get(workKey(work.t, work.y)) || (work.y ? null : posters.get('t:' + titleKey(work.t)));
    const link = workURL(work.u) || workURL(match?.link, cultureBase);
    const poster = workURL(match?.poster, cultureBase) || workURL(match?.poster_remote, cultureBase);
    const fallback = workURL(match?.poster_remote, cultureBase);
    const art = poster
      ? `<img src="${esc(poster)}" ${fallback ? `data-alt="${esc(fallback)}" ` : ''}alt="${esc(work.t)} 포스터" loading="lazy" decoding="async" data-lds-blur data-ph="${esc(ic('movie'))}" onerror="if(this.dataset.alt&&this.src!==this.dataset.alt){this.src=this.dataset.alt}else{this.replaceWith(Object.assign(document.createElement('span'),{className:'wk-ph',innerHTML:this.dataset.ph||''}))}">`
      : `<span class="wk-ph">${ic('movie')}</span>`;
    const body = `<div class="wk-art">${art}</div><div class="wk-t">${esc(work.t)}</div><div class="wk-m">${esc([work.y, work.r].filter(Boolean).join(' · '))}</div>`;
    return link ? `<a class="wk-card" href="${esc(link)}"${new URL(link).host === location.host ? '' : ' target="_blank" rel="noopener"'}>${body}</a>` : `<a class="wk-card" href="people.html?q=${encodeURIComponent(work.t)}">${body}</a>`;
  }).join('');
  if (works.length) {
    add('s-works', '작품·크레딧', 'movie', works.length + '건', `<div class="wk-grid" id="work-credits">${renderWorks(works.slice(0, 30), new Map())}</div>${works.length > 30 ? NB.exp('작품·크레딧 더 보기', (works.length - 30) + '건', `<div class="wk-grid" id="work-credits-more">${renderWorks(works.slice(30), new Map())}</div>`) : ''}<p class="wk-src">ⓘ ${esc([...new Set(['영화진흥위원회 KOBIS', ...(B.wkSrc || [])])].join(' · '))} · 포스터 컬처플로우</p>`);
  }
  if (news.length) add('s-news', '기록 타임라인', 'history', pool.length ? num(pool.length) + '건' : '', '<span id="s-timeline"></span>' + news.join(''));

  if (window.NB_EXTRA) { for (const x of await window.NB_EXTRA(B, NB)) add(x.id, x.title, x.icon, x.count, x.html); }
  app.innerHTML = top + (SEC.length ? `<div class="body"><aside>${NB.toc(SEC)}${NB.toc(SEC, 'toc--bar')}</aside><div class="main">${SEC.map(x => x.html).join('')}</div></div>` : '');
  NB.bind();
  /* §32-5 숫자 굴리기 · §32-10 흐림에서 선명하게 — 공용 SDK는 lets-auth가 싣는다 */
  if (window.PeopleMotion) { try { window.PeopleMotion.rollNumbers(app); } catch (e) { /* noop */ } }
  /* 상호작용 */
  const gt = i => document.querySelectorAll('#gt .gantt-r').forEach((r, k) => r.hidden = i === 0 && !MAIN.has(rows[k].typ));
  if (main.length && main.length < rows.length) gt(0);

  const renderSpeech = i => {
    const host = document.getElementById('quote-list'); if (!host) return;
    const more = document.getElementById('quote-more');
    if (i === 0) {
      host.className = 'quotes-agendas';
      host.innerHTML = renderAgendaCards();
      if (more) more.hidden = true;
    } else if (i === 1) {
      host.className = 'quotes';
      const list = hotQuotes.length ? hotQuotes : Q.slice(0, 6);
      host.innerHTML = list.map(NB.quote).join('');
      if (more) more.hidden = true;
    } else if (i === 2) {
      host.className = 'quotes';
      host.innerHTML = Q.slice(0, 10).map(NB.quote).join('');
      if (more) {
        more.hidden = false;
        more.innerHTML = Q.length > 10 ? NB.exp('이전 발언 더 보기', (Q.length - 10) + '건', `<div class="quotes">${Q.slice(10).map(NB.quote).join('')}</div>`) : '';
      }
    } else {
      const ag = speechAgendas[i - 3];
      host.className = 'quotes--compare';
      host.innerHTML = ag
        ? `<p class="compare-topic"><b>‘${esc(ag.term)}’</b> 관련 인용 ${ag.items.length}건 <span>오래된 발언부터 순서대로 배치된 타임라인입니다.</span></p><div class="speech-timeline">${ag.items.map(q => `<div class="speech-row"><div class="speech-phase"><time>${esc(NB.ymd(q.d))}</time><span class="phase-src">${esc(q.press || '')}</span></div><div class="speech-body"><blockquote class="speech-quote">“${esc(q.quote)}”</blockquote>${q.title ? `<div class="speech-ctx">${esc(q.title)}</div>` : ''}</div></div>`).join('')}</div>`
        : '';
      if (more) more.hidden = true;
    }
  };

  const worksIn = y => works.filter(w => String(w.y) === y).slice(0, 4), awardsIn = y => awardList.filter(x => String(x.year) === y).slice(0, 3);
  let yrCat = '';
  const drawYears = () => {
    const host = document.getElementById('yrs'); if (!host) return;
    const years = CH.chronicle(yrCat ? pool.filter(a => catOf(a)[0] === yrCat) : pool, { name: rawName, works: works.map(w => w.t) });
    const count = {}; pool.forEach(a => { const c = catOf(a)[0]; count[c] = (count[c] || 0) + 1; });
    const tabs = [['전체', pool.length], ...Object.entries(count).sort((a, b) => b[1] - a[1])];
    document.getElementById('yr-n').textContent = years.length > 1 ? `${years[years.length - 1].year}년부터 ${years[0].year}년까지` : '';
    document.getElementById('yr-f').innerHTML = tabs.length > 2 ? tabs.map(([c, n]) => `<button type="button" class="yr-c" data-yr-cat="${c === '전체' ? '' : esc(c)}" aria-pressed="${(c === '전체' ? '' : c) === yrCat}">${esc(c)} <small>${num(n)}</small></button>`).join('') : '';
    host.innerHTML = years.map(y => {
      const facts = [...awardsIn(y.year).map(x => ['수상', x.label]), ...worksIn(y.year).map(w => ['작품', w.t])];
      return `<section class="yr"><h4>${y.year}</h4><div>
        ${facts.length && !yrCat ? `<p class="yr-x">${facts.map(([k, v]) => `<span><small>${k}</small>${ql(v)}</span>`).join('')}</p>` : ''}
        <div class="yr-l">${y.picked.map(recordRow).join('')}</div>
        ${y.rest.length ? `<button type="button" class="yr-m" data-yr="${y.year}">${y.year}년 기록 ${num(y.rest.length)}건 더 보기</button>` : ''}</div></section>`;
    }).join('');
    host.onclick = e => {
      const more = e.target.closest('[data-yr]'); if (!more) return;
      const y = years.find(x => x.year === more.dataset.yr);
      more.previousElementSibling.innerHTML = [...y.picked, ...y.rest].sort((a, b) => b.d.localeCompare(a.d)).map(recordRow).join('');
      more.remove();
    };
  };
  drawYears();
  let artsOn = false;
  const arts = async () => {
    if (artsOn || !AR) return; artsOn = true;
    const button = document.getElementById('yr-all'); if (button) { button.disabled = true; button.textContent = '불러오는 중입니다'; }
    let all = [];
    if (B.ea && AR.c < 200) { try { all = (await NB.load(`${RAW}data/db/entities/${B.ea}.json`)).timeline.filter(a => a.title.includes(rawName)).map(toA); } catch (e) { } }
    if (!all.length) {
      const mons = [...new Set((AR.m || []).map(m => m[0]))];
      const parts = await Promise.all(mons.flatMap(m => (AR.f || []).map(f => gz(`${RAW}data/db/people/${f}/${m}.json.gz`).catch(() => []))));
      all = parts.flat().map(toA);
    }
    pour(dedupeArticles(all)); drawYears(); button?.remove();
  };

  document.addEventListener('click', e => {
    if (e.target.closest('#yr-all')) arts();
    const chip = e.target.closest('[data-yr-cat]');
    if (chip) { yrCat = chip.dataset.yrCat; drawYears(); }
    const t = e.target.closest('[data-cat]');
    if (t) {
      yrCat = (CAT[t.dataset.cat] || CAT.보도)[0]; drawYears();
      document.getElementById('yr-f')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  });

  document.addEventListener('seg', e => {
    const { name, i } = e.detail;
    if (name === 'gt') gt(i);
    if (name === 'tl') { const f = NB.FILTERS[i][1]; document.querySelectorAll('.tl-i').forEach((li, k) => li.hidden = !f(timeline[k])); }
    if (name === 'sq') renderSpeech(i);
    if (name === 'nc') { document.getElementById('nc0').hidden = i !== 0; document.getElementById('nc1').hidden = i !== 1; }
    if (name === 'bill') { const v = e.target.querySelectorAll('.seg-i')[i].firstChild.textContent; document.querySelectorAll('.brow--bill').forEach(r => r.hidden = i !== 0 && r.dataset.res !== v); }
  });

  if (SEC.length) NB.spy(SEC.map(x => x.id));
  NB.openAll();
  const workCards = document.getElementById('work-credits');
  const workKeys = new Set(works.map(work => workKey(work.t, work.y)).filter(Boolean));
  const yearless = new Set(works.filter(work => !work.y).map(work => titleKey(work.t)).filter(Boolean));
  if (workCards && (workKeys.size || yearless.size)) {
    loadOwner(cultureBase + 'data/works.json').then(reg => {
      const posters = new Map();
      const put = (key, work) => posters.set(key, posters.has(key) ? null : work);
      for (const work of (Array.isArray(reg) ? reg : reg?.works) || []) {
        if (!(work.poster || work.poster_remote)) continue;
        const key = workKey(work.title, work.year);
        if (workKeys.has(key)) put(key, work);
        const tk = titleKey(work.title);
        if (yearless.has(tk)) put('t:' + tk, work);   // 연도 없는 크레딧은 제목이 하나로 정해질 때만 연결
      }
      if ([...posters.values()].some(Boolean)) { workCards.innerHTML = renderWorks(works.slice(0, 30), posters); const moreCards = document.getElementById('work-credits-more'); if (moreCards) moreCards.innerHTML = renderWorks(works.slice(30), posters); if (window.PeopleMotion) window.PeopleMotion.refreshBlur(workCards); }
    }).catch(() => { /* 확인된 인물 크레딧은 포스터 없이 유지한다. */ });
  }
  /* 장기 기록이 없는 인물은 모아 둔 보도를 바로 불러와 타임라인을 채운다 */
  if (/[?&]open=1/.test(location.search)) await arts(); else if (pool.length < 40 && AR?.c > pool.length && (AR.m || []).length <= 18) arts();
  /* 사진이 없는 관계 인물(위키데이터 ID가 있는 칩)을 렛츠피플 사진 색인으로 런타임에 채운다 */
  (async () => {
    try {
      const chips = [...document.querySelectorAll('.pchip[data-ph-id]')];
      const ids = [...new Set(chips.map(c => c.dataset.phId))];
      const groups = {};
      for (const id of ids) (groups[String(await shard(id, 256)).padStart(3, '0')] ||= []).push(id);
      await Promise.all(Object.entries(groups).map(async ([n, list]) => {
        const map = await NB.load(`https://pyw31337.github.io/people/data/ph/${n}.json`).catch(() => null);
        if (!map) return;
        for (const c of chips) {
          const u = list.includes(c.dataset.phId) && map[c.dataset.phId];
          const av = c.querySelector('.pchip-av');
          if (!u || !av) continue;
          const img = new Image(); img.width = img.height = 32; img.alt = ''; img.loading = 'lazy'; img.referrerPolicy = 'no-referrer';
          img.onload = () => av.replaceWith(img);
        img.src = u;
        }
      }));
    } catch (e) { /* 색인이 없으면 기본 아이콘 유지 */ }
  })();
  /* 조직 이름 옆 심볼 — data/orgs/logos.json(수집한 로고 경로)을 한 번만 읽어 채운다(LDS §18) */
  (async () => {
    try {
      const scan = (root) => root.querySelectorAll('a[href^="org.html?id="]:not([data-org-sym-done])').forEach((a) => {
        a.dataset.orgSymDone = '1';
        if (a.querySelector('.org-sym')) return;   // orgLink 이 이미 심볼 자리를 넣은 링크
        const m = (a.getAttribute('href') || '').match(/[?&]id=([^&]+)/);
        if (!m) return;
        const id = decodeURIComponent(m[1]);
        const sp = document.createElement('span');
        sp.className = 'org-sym'; sp.dataset.orgSym = id; sp.setAttribute('aria-hidden', 'true');
        sp.textContent = (a.textContent || '').trim().charAt(0) || '·';
        a.insertBefore(sp, a.firstChild);
      });
      scan(document);
      if (!document.querySelector('.org-sym[data-org-sym]')) return;
      const data = await NB.load(new URL('data/orgs/logos.json', document.baseURI).href).catch(() => null);
      const logos = (data && data.logos) || {};
      const paint = (root) => root.querySelectorAll('.org-sym[data-org-sym]:not([data-org-done])').forEach((sp) => {
        const file = logos[sp.dataset.orgSym];
        sp.dataset.orgDone = '1';
        if (!file || sp.querySelector('img')) return;
        const img = new Image();
        img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
        img.src = new URL(file, document.baseURI).href;
        img.onerror = () => img.remove();
        sp.appendChild(img);
      });
      paint(document);
      if (app && window.MutationObserver) {
        let queued = false;
        new MutationObserver(() => {
          if (queued) return;
          queued = true;
          Promise.resolve().then(() => { queued = false; scan(app); paint(app); });
        }).observe(app, { childList: true, subtree: true });
      }
    } catch (e) { /* 로고 표가 없으면 첫 글자 배지만 남는다 */ }
  })();
  document.body.dataset.ready = '1';
})();
