const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { performance } = require('node:perf_hooks');
const { chromium } = require(process.env.PEOPLE_PLAYWRIGHT || 'playwright');

const root = process.env.PEOPLE_SITE || '_site';
const base = process.env.PEOPLE_BASE_URL || 'http://127.0.0.1:8765/';
const server = !process.env.PEOPLE_BASE_URL && spawn('python3', ['-m', 'http.server', '8765', '--bind', '127.0.0.1', '--directory', root], { stdio: 'ignore' });
const noOverflow = (page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

async function waitForServer() {
  for (let i = 0; i < 60; i++) {
    if (await fetch(base).then((response) => response.ok).catch(() => false)) return;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error('static server did not start');
}

async function check() {
  if (server) await waitForServer();
  const browser = await chromium.launch({ executablePath: process.env.PEOPLE_CHROME });
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    page.on('pageerror', (error) => errors.push(error.message));
    const requests = [];
    page.on('request', (request) => requests.push(new URL(request.url()).pathname));

    /* ── today: home (newsroom A + summary D) ───────── */
    await page.goto(base);
    await page.locator('#spot[data-state="ready"]').waitFor();
    const navLabels = (await page.locator('.sectionnav a').allInnerTexts()).map((text) => text.trim());
    assert.deepEqual(navLabels, ['오늘', '인물', '관계', '지분'], 'the section bar carries the four menus');
    assert.equal((await page.locator('.sectionnav a[aria-current="page"]').innerText()).trim(), '오늘');
    await page.locator('#summary:not([hidden])').waitFor();
    const siteData = await (await fetch(base + 'data/site.json')).json();
    assert.equal((await page.locator('#total-people').innerText()).replace(/[^\d]/g, ''), String(siteData.counts.profiles),
      'the summary total matches data/site.json');
    assert.ok(await page.locator('#today-stats > div').count() >= 4, 'the summary lists measured figures');
    assert.ok(await page.locator('#today-schools .stem').count() >= 6, 'school stems are listed');
    assert.ok(await page.locator('#today-regions .stem').count() >= 6, 'region stems are listed');

    /* ── portal spotlight band (built from today's real headlines) ── */
    assert.equal(await page.locator('#spot-leads .lead').count(), 3, 'spotlight shows three lead cards');
    assert.ok(await page.locator('#spot-tabs .tab').count() >= 2, 'spotlight groups people by field');
    assert.ok(await page.locator('#spot-panels .panel:not([hidden]) .mini').count() >= 1, 'the open field lists people');
    const why = await page.locator('#spot-leads .why').first().innerText();
    assert.ok(why.length > 12, 'every lead card says why it is hot: ' + why);
    const leadHrefs = await page.locator('#spot-leads .lead').evaluateAll((nodes) => nodes.map((node) => node.getAttribute('href')));
    assert.ok(leadHrefs.every((href) => /^(person\.html\?id=|https:\/\/)/.test(href)), 'lead cards go to a profile or the source article');
    const secondTab = page.locator('#spot-tabs .tab').nth(1);
    await secondTab.click();
    assert.equal(await secondTab.getAttribute('aria-selected'), 'true');
    assert.equal(await page.locator('#spot-panels .panel').nth(0).isVisible(), false, 'only the chosen field is open');
    assert.equal(await page.locator('#spot-panels .panel').nth(1).isVisible(), true);
    await page.locator('#spot-tabs .tab').first().click();

    // A long source attribution must stay inside the article column on narrow screens.
    await page.setViewportSize({ width: 320, height: 900 });
    const briefRole = page.locator('#spot-leads .lead-brief .role').first();
    const originalRole = await briefRole.textContent();
    await briefRole.evaluate((node) => { node.textContent = 'VeryLongSourceAttribution'.repeat(8); });
    assert.ok(await briefRole.evaluate((node) => node.getBoundingClientRect().right <= innerWidth),
      'brief attribution must stay inside the 320px page');
    await briefRole.evaluate((node, text) => { node.textContent = text; }, originalRole);

    // A split spotlight column must also constrain long names at tablet width.
    await page.setViewportSize({ width: 740, height: 900 });
    const briefName = page.locator('#spot-leads .lead-brief .lead-head b').last();
    const originalName = await briefName.textContent();
    await briefName.evaluate((node) => { node.textContent = 'VeryLongSpotlightName'.repeat(12); });
    assert.ok(await noOverflow(page), 'long spotlight name must fit the split columns at 740px');
    await briefName.evaluate((node, text) => { node.textContent = text; }, originalName);

    for (const width of [320, 390, 740, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      if (!(await noOverflow(page))) {
        const details = await page.evaluate(() => ({
          scrollWidth: document.documentElement.scrollWidth,
          elements: [...document.querySelectorAll('body *')].filter((node) => {
            const bounds = node.getBoundingClientRect();
            return bounds.width > 0 && bounds.right > innerWidth + 0.5 &&
              !node.closest('.tabs, .picks ul');
          }).slice(0, 12).map((node) => [node.tagName, node.id, node.getAttribute('class')]),
        }));
        assert.fail('home horizontal overflow at ' + width + ' ' + JSON.stringify(details));
      }
      assert.equal(await page.locator('#today-query').isVisible(), true);
    }

    // Mobile header is one line and the spotlight stays on phones.
    await page.setViewportSize({ width: 390, height: 844 });
    const head = await page.locator('.masthead').boundingBox();
    assert.ok(head.height <= 72, 'masthead is a single line on mobile: ' + head.height);
    assert.equal(await page.locator('#spot').isVisible(), true, 'the spotlight band stays on phones');
    const spotTab = await page.locator('#spot-tabs .tab').first().boundingBox();
    assert.ok(spotTab.height >= 44, 'field tabs are tappable (44px): ' + spotTab.height);
    const leadWidth = await page.locator('#spot-leads .lead').first().boundingBox();
    assert.ok(leadWidth.width <= 390 - 32, 'lead cards never exceed the phone column');

    /* ── people: the directory ──────────────────────── */
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.locator('.sectionnav a[href="people.html"]').click();
    await page.waitForURL('**/people.html');
    await page.locator('#list .row').first().waitFor();
    assert.equal((await page.locator('.sectionnav a[aria-current="page"]').innerText()).trim(), '인물');
    assert.equal(requests.some((path) => /\/data\/search\.json$/.test(path)), false, 'the directory must not load the old single search index');
    assert.ok(await page.locator('#list .row').count() >= 20, 'list is pre-filled on first paint');
    assert.equal(await page.locator('select').count(), 0, 'no OS native select controls');
    assert.equal(await page.locator('#scope').textContent().then((text) => /\d/.test(text)), true, 'scope shows the published count');
    assert.ok(await page.locator('#school-clusters .cluster-row').count() >= 6, 'the directory head lists school stems');
    assert.ok(await page.locator('#region-clusters .cluster-row').count() >= 6, 'the directory head lists region stems');
    await page.locator('#school-clusters .cluster-name').first().click();
    await page.locator('#active-filters .af').first().waitFor();
    assert.ok(new URL(page.url()).searchParams.get('edu'), 'a stem sets the school filter');
    await page.locator('#active-filters .reset').click();
    await page.locator('#active-filters .af').first().waitFor({ state: 'detached' });

    // Search, shard-first loading. The stem filter above loaded its own shards,
    // so measure the name search from a clean request log.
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
    });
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
    await page.waitForFunction(() => document.querySelector('#list .row .nm')?.textContent === '테일러 스위프트');

    await search.fill('김민재');
    await page.getByRole('link', {name: '김민재', exact: true}).and(page.locator('a[href*="wd-Q28699707"]')).waitFor();
    await page.getByRole('link', {name: '김민재', exact: true}).and(page.locator('a[href*="wd-Q20444960"]')).waitFor();
    await page.locator('#clear-query').click();
    await page.locator('#count-note', { hasText: '추천 목록' }).waitFor();
    await page.waitForFunction(() => document.querySelector('#list .row') !== null);

    // A shared organization filter can find the athlete by verified affiliation.
    await page.locator('#rail .org-filter input[type=search]').fill('FC 바이에른 뮌헨');
    await page.locator('#rail .org-filter input[inputmode=numeric]').fill('2025');
    await page.locator('#rail .org-filter button').click();
    await page.locator('#list a.nm[href*="wd-Q28699707"]').waitFor();
    const shared = page.url();
    assert.equal(new URL(shared).searchParams.get('org'), 'FC 바이에른 뮌헨');
    assert.equal(new URL(shared).searchParams.get('orgYear'), '2025');
    await page.goto(shared);
    await page.locator('#list a.nm[href*="wd-Q28699707"]').waitFor();
    await page.locator('#active-filters .reset').click();

    // Category filter.
    await page.locator('#rail .check input[value="culture"]').check();
    await page.locator('#active-filters .af', { hasText: '문화·예술' }).waitFor();
    await page.waitForFunction(() => document.querySelectorAll('#list .row .cat').length > 0 &&
      [...document.querySelectorAll('#list .row .cat')].every((node) => node.textContent === '문화·예술'));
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

    /* ── profile + light atlas ──────────────────────── */
    await page.goto(base + 'person.html?id=wd-Q495980');
    await page.locator('h1', { hasText: '봉준호' }).waitFor();
    await page.locator('#atlas .node').first().waitFor();
    assert.ok(await page.locator('#atlas .node').count() >= 3, 'atlas renders relation nodes');
    await page.getByRole('link', { name: '기록 타임라인', exact: true }).click();
    const timeline = page.locator('#s-timeline');
    await timeline.getByRole('button', { name: '작품·수상' }).click();
    const oscar = timeline.locator('.history-list > li', { hasText: '아카데미 감독상' });
    await oscar.getByRole('link', { name: '미국 영화예술과학아카데미' }).waitFor();
    assert.equal(await timeline.getByRole('button', { name: '작품·수상' }).getAttribute('aria-pressed'), 'true');
    assert.ok(await oscar.getByRole('link').count() >= 2);
    assert.ok(!requests.some(path => path.includes('/data/history/') && !path.endsWith('/wd-Q495980.json')),
      'only the open profile timeline is fetched');

    const schoolNode = page.locator('#atlas .node.t-school').first();
    await schoolNode.click();
    await page.locator('#atlas .atlas-detail .rel .field-evidence summary[aria-label^="근거"]').waitFor();
    await page.locator('#atlas .atlas-detail a.go', { hasText: '같은 학교 인물' }).waitFor();
    assert.equal(await schoolNode.getAttribute('aria-pressed'), 'true');

    const careerToggle = page.locator('#atlas-types button[data-type="career"]');
    await careerToggle.click();
    assert.equal(await careerToggle.getAttribute('aria-pressed'), 'false');
    assert.equal(await page.locator('#atlas .node.t-career').count(), 0);
    await careerToggle.click();

    // No public "재산·범죄·체납 미확인" rows on the profile.
    const text = await page.locator('#profile').innerText();
    assert.equal(/재산 미확인|범죄 미확인|체납 미확인/.test(text), false, 'no unverified trait rows');

    // Work dialog.
    const workButton = page.locator('#s-works li', { hasText: '기생충' }).getByRole('button', { name: '미리보기' }).first();
    await workButton.click();
    await page.locator('#work-dialog').waitFor({ state: 'visible' });
    await page.getByRole('link', { name: /칸 영화제 작품 원문/ }).waitFor();
    await page.keyboard.press('Escape');
    await page.locator('#work-dialog').waitFor({ state: 'hidden' });
    const filmographyLink = page.locator('#s-works').getByRole('link', { name: '기생충', exact: true });
    await filmographyLink.click();
    await page.waitForURL('**/work/parasite-2019/');
    await page.getByRole('heading', { name: '기생충', exact: true }).waitFor();
    await page.getByRole('link', { name: '봉준호' }).waitFor();
    await page.getByRole('link', { name: '칸 영화제 작품 원문' }).waitFor();
    await page.goBack();
    await filmographyLink.waitFor();


    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await noOverflow(page), true, 'profile horizontal overflow at ' + width);
    }

    // Mobile atlas is a readable list, not a clipped canvas.
    await page.setViewportSize({ width: 390, height: 844 });
    const nodeBoxes = await page.locator('#atlas .canvas .node').evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().width));
    assert.ok(nodeBoxes.every((width) => width > 250), 'mobile relation rows use the column width');

    // Both canonical identities survive and the athlete has a field-specific source.
    await page.goto(base + 'person.html?id=wd-Q28699707');
    await page.locator('.who-copy .lede', {hasText: '축구 선수'}).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('id'), 'wd-Q28699707');
    const birthEvidence = page.locator('.fact-box').first().locator('summary');
    await birthEvidence.click();
    await page.getByRole('link', {name: 'FC 바이에른 뮌헨 원문'}).first().waitFor();
    const issue = new URL(await birthEvidence.locator('..').getByRole('link', {name: '정정 요청'}).getAttribute('href'));
    assert.match(issue.searchParams.get('body'), /wd-Q28699707/);

    await page.goto(base + 'person.html?id=wd-Q20444960');
    await page.locator('.who-copy .lede', {hasText: '배우'}).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('id'), 'wd-Q20444960');

    const staticURL = base + 'person/wd-Q495980/';
    const staticPage = await fetch(staticURL).then((response) => response.text());
    assert.match(staticPage, /<title>봉준호 · 렛츠피플<\/title>/);
    await page.goto(staticURL);
    await page.locator('#atlas .node').first().waitFor();
    assert.match(await page.locator('link[rel=canonical]').getAttribute('href'), /\/person\/wd-Q495980\/$/);

    await page.goto(base + 'person.html?id=wd-Q16090388');
    await page.getByRole('heading', {name: '의정활동'}).waitFor();
    await page.getByRole('button', {name: '산불피해지원대책 특별위원회 구성의 건'}).click();
    await page.locator('#record-dialog[open]').getByRole('link', {name: '국회 회의록 열기'}).waitFor();
    await page.keyboard.press('Escape');
    await page.locator('#record-dialog').waitFor({state: 'hidden'});
    await page.locator('#s-activity summary').click();
    await page.getByRole('link', {name: '국회사무처 원문'}).waitFor();
    await page.getByRole('button', {name: '관심 인물 추가', exact: true}).first().click();
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(base + 'people.html');
    await page.locator('#rail .watch-updates summary', {hasText: '미확인'}).waitFor();

    // Legacy duplicate ID redirects to the canonical profile.
    await page.goto(base + 'person.html?id=p-b3c8b9544a8e');
    await page.locator('h1', { hasText: '문재인' }).waitFor();
    await page.waitForFunction(() => new URLSearchParams(location.search).get('id') === 'wd-Q21001');

    // Legacy atlas deep link lands on the right person (D5).
    await page.goto(base + '?focus=wd-Q937#atlas');
    await page.waitForURL(/person\.html\?id=wd-Q937/);
    await page.locator('h1', { hasText: '알베르트 아인슈타인' }).waitFor();
    assert.equal(await page.locator('#atlas').count(), 1);

    // An old shared directory link (home + #list) lands on the directory.
    await page.goto(base + '?q=' + encodeURIComponent('봉준호') + '#list');
    await page.waitForURL(/people\.html\?q=/);
    await page.locator('#list .row .nm', { hasText: '봉준호' }).first().waitFor();

    // Unknown person shows a way back instead of a broken page.
    await page.goto(base + 'person.html?id=wd-Q000000000');
    await page.getByRole('heading', { name: '인물을 찾을 수 없습니다' }).waitFor();

    /* ── relations: walkable atlas ──────────────────── */
    await page.goto(base + 'relations.html');
    await page.locator('#atlas .node').first().waitFor();
    assert.ok(await page.locator('#atlas .node').count() >= 3, 'the atlas opens with relation nodes');
    assert.ok(await page.locator('#rel-current b').count() === 1, 'the centre person is named');
    const relSchoolNode = page.locator('#atlas .node.t-school').first();
    await relSchoolNode.click();
    await page.locator('#rel-detail .field-evidence').first().waitFor();
    await page.locator('#rel-detail a', { hasText: '같은 학교 인물 찾기' }).waitFor();
    assert.equal(await relSchoolNode.getAttribute('aria-pressed'), 'true');
    assert.ok((await page.locator('#rel-next-count').innerText()).includes('명'), 'the cluster shows how many people it holds');
    assert.ok(await page.locator('#rel-next li').count() >= 3, 'the next people are listed');
    const relCareerToggle = page.locator('#rel-types button[data-type="career"]');
    await relCareerToggle.click();
    assert.equal(await page.locator('#atlas .node.t-career').count(), 0, 'a type toggle removes those nodes');
    await relCareerToggle.click();
    await page.fill('#rel-query', '문재인');
    await page.locator('#rel-results .rel-result').first().waitFor();
    await page.locator('#rel-results .rel-result').first().click();
    await page.waitForFunction(() => new URLSearchParams(location.search).get('id') === 'wd-Q21001');
    assert.equal((await page.locator('#rel-current b').innerText()).trim(), '문재인');

    /* ── capital: DART filings, holding ratios and estimated valuation ── */
    await page.goto(base + 'capital.html');
    await page.locator('#cap-list .cap-row').first().waitFor();
    assert.ok(await page.locator('#cap-list .cap-row').count() >= 8, 'companies are listed');
    assert.ok(await page.locator('#cap-linked .cap-person').count() >= 1, 'identity-matched people are listed');
    const capNote = await page.locator('#cap-note').innerText();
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
      await page.waitForFunction(() => document.querySelectorAll('#cap-hold-top .cap-hold-row').length > 0);
      await page.fill('#hold-query', '');
    }
    await page.fill('#cap-query', '삼성전자');
    await page.waitForFunction(() => document.querySelectorAll('#cap-list .cap-row').length < 3);
    await page.fill('#cap-query', '');
    await page.locator('#cap-list .cap-people summary').first().click();
    assert.ok(await page.locator('#cap-list .cap-people[open] li').count() >= 5, 'the filing roster opens');
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await noOverflow(page), true, 'capital horizontal overflow at ' + width);
    }

    assert.deepEqual(errors, []);
    /* ── admin page: locked by default, no script errors, a wrong password is refused, not indexable ── */
    const admin = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const adminErrors = [];
    admin.on('pageerror', (error) => adminErrors.push(error.message));
    await admin.goto(base + 'admin/');
    assert.equal(await admin.locator('#gate').isVisible(), true, 'admin starts locked');
    assert.equal(await admin.locator('#app').isHidden(), true, 'admin dashboard hidden before login');
    assert.equal(await admin.locator('meta[name=robots]').getAttribute('content').then((v) => /noindex/.test(v)), true, 'admin is not indexable');
    await admin.fill('#gatePw', 'not-the-password');
    await admin.click('#gateBtn');
    await admin.waitForFunction(() => document.querySelector('#gateMsg').textContent.trim().length > 0);
    assert.equal(await admin.locator('#app').isHidden(), true, 'a wrong password does not unlock');
    assert.deepEqual(adminErrors, [], 'no script errors on the admin page');
  } finally {
    await browser.close();
  }
}

check().catch((error) => {
  console.error(error);
  process.exitCode = 1;
}).finally(() => server && server.kill());
