const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { chromium } = require(process.env.PEOPLE_PLAYWRIGHT || 'playwright');

const root = process.env.PEOPLE_SITE || '_site';
const base = 'http://127.0.0.1:8765/';
const server = spawn('python3', ['-m', 'http.server', '8765', '--bind', '127.0.0.1', '--directory', root], { stdio: 'ignore' });
const noOverflow = (page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

async function check() {
  for (let i = 0; i < 50; i++) {
    if (await fetch(base).then((response) => response.ok).catch(() => false)) break;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }

  const browser = await chromium.launch({ executablePath: process.env.PEOPLE_CHROME });
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    page.on('pageerror', (error) => errors.push(error.message));
    const requests = [];
    page.on('request', (request) => requests.push(new URL(request.url()).pathname));
    await page.goto(base);
    await page.locator('#featured .feature').first().waitFor();
    await page.locator('#atlas-graph .atlas-node').first().waitFor({ state: 'attached' });
    assert.equal(requests.some((path) => /\/data\/(search|people_clusters)\.json$/.test(path)), false, 'home must not load the search index or clusters up front');
    for (const width of [320, 390, 740, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await noOverflow(page), true, 'horizontal overflow at ' + width);
      assert.equal(await page.locator('#query').isVisible(), true);
    }

    // Atlas: pick a school node, see cluster members, then recenter through a member.
    await page.setViewportSize({ width: 1440, height: 1000 });
    const schoolNode = page.locator('.atlas-canvas .atlas-node.t-school').first();
    await schoolNode.click();
    await page.locator('#atlas-panel .panel-relation').waitFor();
    assert.equal(await schoolNode.getAttribute('aria-pressed'), 'true');
    const careerToggle = page.locator('#atlas-types button', { hasText: '경력' });
    await careerToggle.click();
    assert.equal(await careerToggle.getAttribute('aria-pressed'), 'false');
    assert.equal(await page.locator('.atlas-canvas .atlas-node.t-career').count(), 0);
    await careerToggle.click();
    await page.locator('#featured .feature').nth(1).click();
    await page.waitForFunction(() => new URLSearchParams(location.search).get('focus') === 'wd-Q937');
    await page.locator('#atlas-title', { hasText: '알베르트 아인슈타인' }).waitFor();

    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok((await page.locator('#query').boundingBox()).y < 420);
    const search = page.getByRole('searchbox');
    for (const [query, target] of [['봉준호', '봉준호'], ['손흥민', '손흥민'], ['Taylor Swift', '테일러 스위프트'], ['이재명', '이재명'], ['윤석열', '윤석열']]) {
      await search.fill(query);
      await page.locator('#search').getByRole('button', { name: '검색', exact: true }).click();
      const first = page.locator('#matches .result-name').first();
      await first.waitFor();
      assert.equal(await first.textContent(), target);
    }
    await page.getByRole('button', { name: '검색 초기화' }).click();
    await page.getByRole('link', { name: '문화·예술', exact: true }).click();
    await page.locator('#matches .result-name').first().waitFor();
    assert.equal(await page.locator('#matches li').count(), 24);
    await page.getByRole('button', { name: '결과 더 보기' }).click();
    await page.locator('#matches li').nth(47).waitFor();
    await page.getByRole('button', { name: '검색 초기화' }).click();
    const opener = page.getByRole('button', { name: '기생충', exact: true }).first();
    await opener.click();
    await page.getByRole('link', { name: '칸 영화제 작품 원문' }).waitFor();
    await page.keyboard.press('Escape');
    await page.locator('#work-dialog').waitFor({ state: 'hidden' });
    assert.equal(await opener.evaluate((node) => node === document.activeElement), true);

    for (const [id, expected] of [['person-song-kangho', '송강호'], ['person-elon-musk', '일론 머스크'], ['wd-Q7186', '마리 퀴리']]) {
      await page.goto(base + 'person.html?id=' + id);
      await page.locator('h1', { hasText: expected }).waitFor();
      await page.getByText('이 프로필에서 공개 원문으로 확인된 재산·범죄·체납 정보는 미확인 상태입니다.').waitFor();
      for (const width of [320, 390, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        assert.equal(await noOverflow(page), true, id + ' horizontal overflow at ' + width);
      }
      await page.setViewportSize({ width: 390, height: 844 });
    }
    // Scope toggle: preview shows the birth year only.
    await page.getByRole('button', { name: '뉴스보드 미리보기' }).click();
    await page.locator('.hero-facts dd', { hasText: /^1867년$/ }).waitFor();
    await page.getByRole('button', { name: '전체 보기' }).click();
    await page.locator('.hero-facts dd', { hasText: '1867-11-07' }).waitFor();
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}

check().catch((error) => {
  console.error(error);
  process.exitCode = 1;
}).finally(() => server.kill());
