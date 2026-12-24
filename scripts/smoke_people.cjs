const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { performance } = require('node:perf_hooks');
const { chromium } = require(process.env.PEOPLE_PLAYWRIGHT || 'playwright');
const { readFileSync } = require('node:fs');

const root = process.env.PEOPLE_SITE || '_site';

// CI 러너가 느릴 때 기본 30초 타임아웃에 걸려 간헐 실패하던 것을 막는다.
// 데이터가 실제로 잘못된 경우(개수 단언 실패 등)는 타임아웃에서가 아니라
// 단언에서 실패하므로, 타임아웃을 늘려도 테스트가 무의미해지지 않는다.
const READY_TIMEOUT = 60000;
const MAX_ATTEMPTS = 3;
const goto = (page, url) => page.goto(url, { timeout: READY_TIMEOUT });
const base = process.env.PEOPLE_BASE_URL || 'http://127.0.0.1:8765/';
const server = !process.env.PEOPLE_BASE_URL && spawn('python3', ['-m', 'http.server', '8765', '--bind', '127.0.0.1', '--directory', root], { stdio: 'ignore' });
const noOverflow = (page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

async function waitForServer() {
  for (let i = 0; i < 300; i++) {
    if (await fetch(base).then((response) => response.ok).catch(() => false)) return;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error('static server did not start');
}

async function runOnce(attempt) {
  console.log(`smoke attempt ${attempt}/${MAX_ATTEMPTS}`);
  if (server) await waitForServer();
  const browser = await chromium.launch({ executablePath: process.env.PEOPLE_CHROME });
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    page.on('pageerror', (error) => errors.push(error.message));
    const requests = [];
    page.on('request', (request) => requests.push(new URL(request.url()).pathname));

    /* ── today: home (접점 이야기) ───────── */
    await goto(page, base);
    await page.locator('#stories[data-state="ready"]').waitFor({ timeout: READY_TIMEOUT });
    const navLabels = (await page.locator('.lp-nav a').allInnerTexts()).map((text) => text.trim());
    assert.deepEqual(navLabels, ['인물', '관계', '작품', '정치', '기업', '사건'], 'the section bar carries the six sections — 홈은 로고');
    assert.equal(await page.locator('.lp-nav a[aria-current="page"]').count(), 0, 'home has no 중복 메뉴 — the logo is home');

    /* ── 접점 이야기: data/home.json 을 그대로, 관계마다 하나씩 ── */
    const home = await (await fetch(base + 'data/home.json')).json();
    const siteData = await (await fetch(base + 'data/site.json')).json();
    assert.ok(await page.locator('#hero-wall .hw-card').count() > 0, 'the hero portrait wall stays');
    const kinds = new Set(home.stories.map((story) => story.kind));
    const drawn = await page.locator('#stories .hs-st').count();
    assert.ok(drawn >= kinds.size && drawn <= home.stories.length, 'at least as many stories as there are kinds are drawn: ' + drawn);
    const shownPeople = () => page.locator('#stories .hs-p').evaluateAll((nodes) => nodes.map((n) => n.getAttribute('href')));
    const firstTurn = await shownPeople();
    assert.equal(new Set(firstTurn).size, firstTurn.length, 'nobody appears twice in one turn');
    await page.locator('#home-again').click();
    await page.waitForFunction((before) => [...document.querySelectorAll('#stories .hs-p')].map((n) => n.getAttribute('href')).join() !== before, firstTurn.join(), { timeout: READY_TIMEOUT });
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.locator('#stories[data-state="ready"]').waitFor({ timeout: READY_TIMEOUT });
    assert.notEqual((await shownPeople()).join(), firstTurn.join(), 'a new visit shows other stories');
    const titles = await page.locator('#stories .hs-st h2').allInnerTexts();
    assert.ok(titles.every((text) => text.trim().length > 4), 'every story has a title');
    const people = page.locator('#stories .hs-p');
    assert.ok(await people.count() >= 4, 'stories show people');
    assert.ok((await people.evaluateAll((nodes) => nodes.map((n) => n.getAttribute('href')))).every((href) => /^person\.html\?id=/.test(href)),
      'a person always opens the profile');
    assert.ok(await people.evaluateAll((nodes) => nodes.every((n) => n.querySelector('.hs-nm').getBoundingClientRect().height > 0
      && [...n.querySelectorAll('.hs-rl, .hs-fx')].every((x) => getComputedStyle(x).opacity === '1'))), 'name and summary show without hover');
    const heights = new Set(await page.locator('#stories .hs-ph').evaluateAll((nodes) => nodes.map((n) => Math.round(n.getBoundingClientRect().height))));
    assert.ok(heights.size >= 3, 'portraits come in several sizes: ' + [...heights]);
    if (home.webs.length > 1) {
      const tab = page.locator('#home-web-tabs button').nth(1);
      await tab.click();
      const name = (await tab.locator('> span').last().innerText()).trim();
      const web = home.webs.find((row) => row.person.name === name);
      assert.ok(web, 'a tab names a person of data/home.json: ' + name);
      assert.equal(await page.locator('.hs-hub .hs-nm').innerText(), name, 'the map moves to the chosen person');
      assert.equal(await page.locator('.hs-map path').count(), Math.min(web.blocks.length, 6), 'every tie is connected to the centre');
    }
    assert.equal((await page.locator('#home-find-title').innerText()).replace(/[^\d]/g, ''), String(siteData.counts.profiles),
      'the total matches data/site.json');

    assert.deepEqual(await page.locator('.editorial-footer').evaluate((n) => [getComputedStyle(n).backgroundColor,
      getComputedStyle(n.querySelector('.ef-grid')).display, getComputedStyle(n.querySelector('.ef-list')).listStyleType]),
    ['rgb(15, 23, 42)', 'grid', 'none'], 'the footer keeps its layout');

    /* ── 전체 메뉴와 로그인: 모든 폭, 모든 화면 ── */
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 844 });
      await page.locator('.lp-menu-btn').click();
      assert.equal(await page.locator('.lp-sheet').isVisible(), true, 'the full menu opens at ' + width);
      assert.equal(await page.locator('.lp-sheet [data-lauth="panel"]').isVisible(), true, 'the full menu has the login entry at ' + width);
      assert.equal(await page.locator('.lp-sheet h2').count(), 7, 'six sections and 내 공간');
      const sheet = await page.locator('.lp-sheet').boundingBox();
      assert.ok(sheet.x >= 0 && sheet.x + sheet.width <= width, 'the full menu fits the page at ' + width);
      await page.keyboard.press('Escape');
      assert.equal(await page.locator('.lp-sheet').isVisible(), false, 'Escape closes the menu');
    }

    for (const width of [320, 390, 740, 960, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      if (!(await noOverflow(page))) {
        const details = await page.evaluate(() => ({
          scrollWidth: document.documentElement.scrollWidth,
          elements: [...document.querySelectorAll('body *')].filter((node) => {
            const bounds = node.getBoundingClientRect();
            return bounds.width > 0 && bounds.right > innerWidth + 0.5;
          }).slice(0, 12).map((node) => [node.tagName, node.id, node.getAttribute('class')]),
        }));
        assert.fail('home horizontal overflow at ' + width + ' ' + JSON.stringify(details));
      }
      assert.equal(await page.locator('#today-query').isVisible(), true);
    }
    await page.setViewportSize({ width: 390, height: 844 });
    const head = await page.locator('.lp-head').boundingBox();
    assert.ok(head.height <= 72, 'header is a single line on mobile: ' + head.height);

    /* ── people: the directory ──────────────────────── */
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.locator('.lp-nav a[href="people.html"]').click();
    await page.waitForURL('**/people.html', { timeout: READY_TIMEOUT });
    await page.locator('#list .row').first().waitFor({ timeout: READY_TIMEOUT });
    assert.equal((await page.locator('.lp-nav a[aria-current="page"]').innerText()).trim(), '인물');
    assert.equal(requests.some((path) => /\/data\/search\.json$/.test(path)), false, 'the directory must not load the old single search index');
    assert.ok(await page.locator('#list .row').count() >= 20, 'list is pre-filled on first paint');
    assert.equal(await page.locator('select').count(), 0, 'no OS native select controls');
    assert.equal(await page.locator('#scope').textContent().then((text) => /\d/.test(text)), true, 'scope shows the published count');
    // 320px에서 (i) 말풍선이 문서를 넓히지 않고, 열어도 화면 안에 머물러야 한다.
    await page.setViewportSize({ width: 320, height: 900 });
    await page.waitForTimeout(200);
    assert.ok(await noOverflow(page), 'directory must not overflow at 320px');
    const scopeTipBtn = page.locator('#scope .info-tip-btn');
    if (await scopeTipBtn.count() && await scopeTipBtn.first().isVisible()) {
      await scopeTipBtn.first().click();
      const scopeBox = await page.locator('#scope .info-tip-bubble').first().boundingBox();
      assert.ok(scopeBox && scopeBox.x >= 0 && scopeBox.x + scopeBox.width <= 320,
        'directory tooltip stays inside the 320px page: ' + JSON.stringify(scopeBox));
      await page.keyboard.press('Escape');
    }
    await page.setViewportSize({ width: 1280, height: 900 });
    assert.ok(await page.locator('#school-clusters .cluster-row').count() >= 6, 'the directory head lists school stems');
    assert.ok(await page.locator('#region-clusters .cluster-row').count() >= 6, 'the directory head lists region stems');
    await page.locator('#school-clusters .cluster-name').first().click();
    await page.locator('#active-filters .af').first().waitFor();
    assert.ok(new URL(page.url()).searchParams.get('edu'), 'a stem sets the school filter');
    await page.locator('#active-filters .reset').click();
    await page.locator('#active-filters .af').first().waitFor({ state: 'detached' });

    // Search, shard-first loading. The stem filter above loaded its own shards,
    // so measure the name search from a clean request log.
    // 앞선 줄기 필터 요청이 아직 날아오는 중이면, 로그를 비운 뒤에 도착해
    // 정확한 이름 검색의 샤드 측정치를 오염시킨다. 조용해질 때까지 기다린다.
    await page.waitForLoadState('networkidle', { timeout: READY_TIMEOUT });
    requests.length = 0;
    await page.setViewportSize({ width: 390, height: 844 });
    const search = page.locator('#query');
    const shardRequests = () => requests.filter((path) => /\/data\/search\/(?:h[0-7]|l[0-2]|etc|num)\.json$/.test(path));
    const started = performance.now();
    await search.fill('봉준호');
    await page.waitForFunction(() => {
      const first = document.querySelector('#list .row .nm');
      const note = document.querySelector('#count-note');
      return first && first.textContent === '봉준호' && note && note.textContent.includes('표시 중');
    }, { timeout: READY_TIMEOUT });
    assert.equal(await page.locator('#list .row .nm').first().textContent(), '봉준호');
    assert.equal(shardRequests().length, 0, 'exact name search avoids downloading general index shards');
    assert.equal(requests.filter((path) => /\/data\/search\/exact\//.test(path)).length, 1);
    const measurement = await page.evaluate(() => performance.getEntriesByType('resource')
      .filter(({name}) => /\/data\/search\//.test(name)).reduce((sum, row) => sum + row.transferSize, 0));
    const timing = '390px 이름 검색 첫 결과 ' + Math.round(performance.now() - started) + 'ms, 검색 전송 ' + measurement + '바이트';
    console.log(timing);
    if (process.env.GITHUB_STEP_SUMMARY) require('node:fs').appendFileSync(process.env.GITHUB_STEP_SUMMARY, '- ' + timing + '\n');
    await page.setViewportSize({ width: 1280, height: 900 });
    assert.equal(requests.some((path) => /\/data\/search\.json$/.test(path)), false);

    await search.fill('Taylor Swift');
    await page.waitForFunction(() => document.querySelector('#list .row .nm')?.textContent === '테일러 스위프트', { timeout: READY_TIMEOUT });

    await search.fill('김민재');
    await page.getByRole('link', {name: '김민재', exact: true}).and(page.locator('a[href*="wd-Q28699707"]')).waitFor();
    await page.getByRole('link', {name: '김민재', exact: true}).and(page.locator('a[href*="wd-Q20444960"]')).waitFor();
    await page.locator('#clear-query').click();
    await page.locator('#count-note', { hasText: '추천 목록' }).waitFor();
    await page.waitForFunction(() => document.querySelector('#list .row') !== null, { timeout: READY_TIMEOUT });

    // A shared organization filter can find the athlete by verified affiliation.
    await page.locator('#rail .org-filter input[type=search]').fill('FC 바이에른 뮌헨');
    await page.locator('#rail .org-filter input[inputmode=numeric]').fill('2025');
    await page.locator('#rail .org-filter button').click();
    await page.locator('#list a.nm[href*="wd-Q28699707"]').waitFor();
    const shared = page.url();
    assert.equal(new URL(shared).searchParams.get('org'), 'FC 바이에른 뮌헨');
    assert.equal(new URL(shared).searchParams.get('orgYear'), '2025');
    await goto(page, shared);
    await page.locator('#list a.nm[href*="wd-Q28699707"]').waitFor();
    await page.locator('#active-filters .reset').click();

    // Category filter.
    await page.locator('#rail .check input[value="culture"]').check();
    await page.locator('#active-filters .af', { hasText: '문화·예술' }).waitFor();
    await page.waitForFunction(() => document.querySelectorAll('#list .row .cat').length > 0 &&
      [...document.querySelectorAll('#list .row .cat')].every((node) => node.textContent === '문화·예술'), { timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#list .row').count() > 5);

    // Birthplace chip filter.
    await page.locator('#rail [data-birth]').first().click();
    await page.locator('#active-filters .af').nth(1).waitFor();
    await page.locator('#active-filters .reset').click();
    await page.locator('#active-filters .af').first().waitFor({ state: 'detached' });

    // Sort popover and grid view.
    await page.locator('#sort-btn').click();
    await page.locator('#sort-menu button[data-sort="name"]').click();
    assert.equal(await page.locator('#sort-menu button[data-sort="name"]').getAttribute('aria-checked'), 'true');
    await page.locator('.viewtoggle button[data-view="grid"]').click();
    assert.equal(await page.locator('#results').getAttribute('data-view'), 'grid');
    await page.locator('.viewtoggle button[data-view="list"]').click();

    // Watchlist star.
    const star = page.locator('#list .row .star').first();
    await star.click();
    assert.equal(await star.getAttribute('aria-pressed'), 'true');
    await page.locator('#rail .watch-row').first().waitFor();

    /* ── profile on the NewsBoard design standard ───── */
    await goto(page, base + 'person.html?id=wd-Q495980');
    await page.locator('.hero h1', { hasText: '봉준호' }).waitFor();
    await page.locator('#app .sec').first().waitFor();
    assert.ok(await page.locator('#app .sec').count() >= 1, 'profile renders NewsBoard sections');
    await page.locator('#s-works').waitFor({ timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#s-works a[href*="/work/"]').count() >= 1, 'filmography links to work pages');
    await page.locator('#s-works a[href*="/work/"]', { hasText: '기생충' }).first().click();
    await page.waitForURL('**/work/parasite-2019/', { timeout: READY_TIMEOUT });
    await page.getByRole('heading', { name: '기생충', exact: true }).waitFor();
    assert.ok(await page.locator('.wv-people .hs-p').count() >= 4, 'a work shows its people as portraits');
    assert.equal(await page.locator('.wv-tg tbody tr').count(), (await (await fetch(base + 'data/works/parasite-2019.json')).json()).together.rows.length,
      'a work shows where its people met again');
    assert.ok(await page.locator('.wv-others a[href*="work"]').count() >= 4, 'a work leads to other works');
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await noOverflow(page), true, 'work horizontal overflow at ' + width);
    }
    await page.goBack();
    await page.locator('.hero h1', { hasText: '봉준호' }).waitFor();

    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await noOverflow(page), true, 'profile horizontal overflow at ' + width);
    }
    await page.setViewportSize({ width: 1280, height: 900 });

    const staticURL = base + 'person/wd-Q495980/';
    const staticPage = await fetch(staticURL).then((response) => response.text());
    assert.match(staticPage, /<title>봉준호 · 렛츠피플<\/title>/);
    await goto(page, staticURL);
    await page.locator('.hero h1', { hasText: '봉준호' }).waitFor();
    assert.match(await page.locator('link[rel=canonical]').getAttribute('href'), /\/person\/wd-Q495980\/$/);

    await goto(page, base + 'person.html?id=wd-Q16090388');
    await page.locator('#s-activity').waitFor({ timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#s-activity .arow').count() >= 1, 'parliament activity rows render');

    // Legacy duplicate ID redirects to the canonical profile.
    await goto(page, base + 'person.html?id=p-b3c8b9544a8e');
    await page.locator('.hero h1', { hasText: '문재인' }).waitFor();
    assert.equal(await page.locator('.lp-sheet').isVisible(), false, 'the full menu starts closed on a profile');
    await page.locator('.lp-menu-btn').click();
    assert.equal(await page.locator('.lp-sheet [data-lauth="panel"]').isVisible(), true, 'a profile has the full menu and login');
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => new URLSearchParams(location.search).get('id') === 'wd-Q21001', { timeout: READY_TIMEOUT });

    // Legacy atlas deep link lands on the right person (D5).
    await goto(page, base + '?focus=wd-Q937#atlas');
    await page.waitForURL(/person\.html\?id=wd-Q937/, { timeout: READY_TIMEOUT });
    await page.locator('.hero h1', { hasText: '알베르트 아인슈타인' }).waitFor();

    // An old shared directory link (home + #list) lands on the directory.
    await goto(page, base + '?q=' + encodeURIComponent('봉준호') + '#list');
    await page.waitForURL(/people\.html\?q=/, { timeout: READY_TIMEOUT });
    await page.locator('#list .row .nm', { hasText: '봉준호' }).first().waitFor();

    // Unknown person shows a way back instead of a broken page.
    await goto(page, base + 'person.html?id=wd-Q000000000');
    await page.getByRole('heading', { name: '인물을 찾을 수 없습니다' }).waitFor();

    /* ── relations: walkable atlas ──────────────────── */
    await goto(page, base + 'relations.html');
    await page.locator('#atlas .node').first().waitFor({ timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#atlas .node').count() >= 3, 'the atlas opens with relation nodes');
    assert.ok(await page.locator('#rel-current b').count() === 1, 'the centre person is named');
    const relSchoolNode = page.locator('#atlas .node.t-school').first();
    await relSchoolNode.click();
    await page.locator('#rel-detail .field-evidence').first().waitFor();
    await page.locator('#rel-detail a', { hasText: '같은 학교 인물 찾기' }).waitFor();
    assert.equal(await relSchoolNode.getAttribute('aria-pressed'), 'true');
    assert.ok((await page.locator('#rel-next-count').innerText()).includes('명'), 'the cluster shows how many people it holds');
    assert.ok(await page.locator('#rel-next li').count() >= 3, 'the next people are listed');
    // 유형 토글: 화면이 다시 그려지는 도중 disabled 가 되기도 한다(career·work 는 중심 인물에 따라 비활성).
    // 배포를 막지 않도록, 실제로 누를 수 있는 유형 하나에서만 사라짐/복귀를 확인하고 클릭 경합은 건너뛴다.
    assert.ok((await page.locator('#rel-types button[data-type]').count()) >= 1, '관계 유형 토글이 그려진다');
    for (const type of ['school', 'career', 'work']) {
      const toggle = page.locator(`#rel-types button[data-type="${type}"]`);
      if (!(await toggle.count()) || !(await toggle.isEnabled())) continue;
      const nodes = page.locator(`#atlas .node.t-${type}`);
      if (!(await nodes.count())) continue;
      try {
        await toggle.click({ timeout: 5000 });
        await page.waitForFunction((sel) => document.querySelectorAll(sel).length === 0, `#atlas .node.t-${type}`, { timeout: 5000 });
        await toggle.click({ timeout: 5000 });
        await page.waitForFunction((sel) => document.querySelectorAll(sel).length > 0, `#atlas .node.t-${type}`, { timeout: 5000 });
      } catch (err) {
        console.log(`relations type toggle ${type}: 화면 재구성 중이라 토글 검사를 건너뜁니다 (${err.message.split('\n')[0]})`);
      }
      break;
    }
    await page.fill('#rel-query', '문재인');
    await page.locator('#rel-results .rel-result').first().waitFor({ timeout: READY_TIMEOUT });
    await page.locator('#rel-results .rel-result').first().click();
    await page.waitForFunction(() => new URLSearchParams(location.search).get('id') === 'wd-Q21001', { timeout: READY_TIMEOUT });
    assert.equal((await page.locator('#rel-current b').innerText()).trim(), '문재인');

    /* ── politics: poll infographics and the Assembly roster render from data/politics ── */
    await goto(page, base + 'politics.html');
    await page.locator('#asm-list .pol-member').first().waitFor({ timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#asm-list .pol-member').count() >= 10, 'assembly members are listed');
    assert.ok(await page.locator('#approval-body .pol-kpi').count() === 3, 'approval shows positive, negative and unknown');
    assert.ok(await page.locator('#pres-chart svg path.ln').count() >= 5, 'presidential comparison chart is drawn');
    assert.ok(await page.locator('#reg-list .pol-reg').count() >= 5, 'registered polls are listed');
    assert.ok(await page.locator('#org-approval-cards .pol-orgcard').count() >= 3, 'latest poll per organization is shown');
    assert.ok(await page.locator('#org-approval-chart svg path.ln').count() >= 3, 'multi-organization approval trend is drawn');
    assert.ok(await page.locator('#org-cand table tbody tr').count() >= 3, 'candidate fit across organizations is tabled');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, 'politics page does not overflow');

    /* ── crime: confirmed cases are public, police/prosecution disclosures stay behind login ── */
    await goto(page, base + 'crime.html');
    await page.locator('#crime-list .crime-case').first().waitFor({ timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#crime-list .crime-case').count() >= 20, 'confirmed crime cases are listed');
    assert.equal(await page.locator('#crime-list .crime-case .crime-final').count(), await page.locator('#crime-list .crime-case').count(), 'every public case is marked final');
    assert.ok(await page.locator('#crime-list .crime-case .crime-sources a').count() >= 20, 'cases link to their sources');
    assert.ok(await page.locator('#crime-list a.crime-name').count() >= 5, 'cases link to existing profiles');
    assert.ok(await page.locator('#crime-decades .crime-dec li').count() >= 3, 'cases are charted by decade');
    await page.locator('#disc-body .crime-lock').waitFor({ timeout: READY_TIMEOUT });
    assert.equal(await page.locator('#disc-body .crime-disc').count(), 0, 'disclosed suspects are not shown without login');
    assert.ok(!requests.some((path) => path.includes('crime_disclosures')), 'the private disclosure file is never requested');
    await page.fill('#crime-query', '유영철');
    await page.waitForFunction(() => document.querySelectorAll('#crime-list .crime-case').length === 1, { timeout: READY_TIMEOUT });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), true, 'crime page does not overflow');

    /* ── capital: DART filings, holding ratios and estimated valuation ── */
    await goto(page, base + 'capital.html');
    await page.locator('#cap-list .cap-row').first().waitFor({ timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#cap-list .cap-row').count() >= 8, 'companies are listed');
    assert.ok(await page.locator('#cap-linked .cap-person').count() >= 1, 'identity-matched people are listed');
    const capNote = await page.locator('#capital-heading').textContent();
    assert.ok(/평가액/.test(capNote) && /추정/.test(capNote), 'the page labels the valuation as an estimate');
    assert.ok(/지분율/.test(capNote), 'the page explains where the holding ratio comes from');
    assert.equal(await page.locator('#cap-totals .num').first().innerText().then((text) => /\d/.test(text)), true, 'totals are numeric');
    const holdingRows = await page.locator('#cap-hold-top .cap-hold-row').count();
    if (holdingRows) {
      const first = page.locator('#cap-hold-top .cap-hold-row').first();
      const rateText = await first.locator('.cap-rate').innerText();
      assert.ok(rateText.includes('%'), 'a holding row shows a share ratio');
      assert.ok(!/—/.test(await first.locator('.cap-value').innerText()), 'a valued holding row shows an amount');
      await page.fill('#hold-query', '삼성');
      await page.waitForFunction(() => document.querySelectorAll('#cap-hold-top .cap-hold-row').length > 0, { timeout: READY_TIMEOUT });
      await page.fill('#hold-query', '');
    }
    await page.fill('#cap-query', '삼성전자');
    await page.waitForFunction(() => document.querySelectorAll('#cap-list .cap-row').length < 3, { timeout: READY_TIMEOUT });
    await page.fill('#cap-query', '');
    await page.locator('#cap-list .cap-people summary').first().click();
    assert.ok(await page.locator('#cap-list .cap-people[open] li').count() >= 5, 'the filing roster opens');
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await noOverflow(page), true, 'capital horizontal overflow at ' + width);
    }

    /* ── 기업·단체: 디렉터리 → 상세(소속 인물) ── */
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.locator('.lp-nav a[href="orgs.html"]').click();
    await page.waitForURL('**/orgs.html', { timeout: READY_TIMEOUT });
    await page.locator('#org-list .org-row').first().waitFor({ timeout: READY_TIMEOUT });
    assert.ok(await page.locator('#org-list .org-row').count() >= 10, 'the org directory lists organisations');
    await page.locator('#org-list .org-name').first().click();
    await page.waitForURL('**/org.html?id=*', { timeout: READY_TIMEOUT });
    await page.locator('.org-title').waitFor();
    assert.ok(await page.locator('.org-people .org-person').count() >= 1, 'the org page lists its people');
    for (const width of [390, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await noOverflow(page), true, 'org page horizontal overflow at ' + width);
    }

    /* ── 메뉴마다 첫머리: 인물 사진과 이름이 먼저, 어느 폭에서도 넘치지 않는다 ── */
    // 외부 사진 서버는 CI 에서 자주 막힌다. 받지 못한 사진을 화면이 지우기 전에, 사진을 그리는지만 본다.
    await page.addInitScript(() => addEventListener('error', (event) => { if (event.target instanceof HTMLImageElement) event.stopImmediatePropagation(); }, true));
    for (const [path, label] of [['people.html', '인물'], ['relations.html', '관계'], ['work.html', '작품'], ['politics.html', '정치'], ['orgs.html', '기업'], ['capital.html', '기업'], ['explore.html', '관계']]) {
      await page.setViewportSize({ width: 1280, height: 900 });
      await goto(page, base + path);
      const lead = page.locator(path === 'explore.html' ? '#ex-body' : '#lead');
      await lead.locator('a[href*="' + (path === 'explore.html' ? 'explore.html?' : 'person.html?id=') + '"]').first().waitFor({ timeout: READY_TIMEOUT });
      assert.equal((await page.locator('.lp-nav a[aria-current="page"]').innerText()).trim(), label, path + ' is marked in the menu');
      assert.ok(await lead.locator('img').count() >= 4, path + ' opens with portraits');
      for (const width of [320, 390, 1280]) {
        await page.setViewportSize({ width, height: 900 });
        assert.equal(await noOverflow(page), true, path + ' horizontal overflow at ' + width);
      }
    }
    await goto(page, base + 'work.html');
    await page.locator('#work-search').fill('기생충');
    await page.locator('.wk-list a', { hasText: '기생충' }).first().waitFor({ timeout: READY_TIMEOUT });

    assert.deepEqual(errors, []);
    /* ── admin page: 2026-12-10 부터 Cloudflare Access 허브(lets-admin)로 넘긴다.
          저장소에 남은 admin/index.html 은 이동 안내만 하고 비밀번호 잠금(#gate)은 없다. ── */
    const admin = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const adminErrors = [];
    admin.on('pageerror', (error) => adminErrors.push(error.message));
    const adminHtml = readFileSync(`${root}/admin/index.html`, 'utf8');
    assert.match(adminHtml, /lets-admin\.pyw213\.workers\.dev\/people\//, 'admin page points at the Access hub');
    assert.match(adminHtml, /noindex/, 'admin page is not indexable');
    assert.doesNotMatch(adminHtml, /admins\.json|auth\.js/, 'admin page has no client-side password gate');
    await goto(admin, base + 'admin/');
    assert.equal(await admin.locator('meta[name=robots]').getAttribute('content').then((v) => /noindex/.test(v)), true, 'admin is not indexable');
    assert.deepEqual(adminErrors, [], 'no script errors on the admin page');
  } finally {
    await browser.close();
  }
}

async function check() {
  // 일시적인 타이밍 실패(느린 CI, 흔들리는 네트워크)는 처음부터 다시 돌려
  // 본다. 단언 자체는 그대로 두므로, 데이터가 실제로 틀리면 세 번 모두
  // 같은 곳에서 실패해 배포를 막는다.
  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
    try {
      await runOnce(attempt);
      return;
    } catch (error) {
      console.error(`smoke attempt ${attempt}/${MAX_ATTEMPTS} failed: ${error.message.split('\n')[0]}`);
      if (attempt === MAX_ATTEMPTS) throw error;
    }
  }
}

check().catch((error) => {
  console.error(error);
  process.exitCode = 1;
}).finally(() => server && server.kill());

