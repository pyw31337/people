// Browser e2e for the signed-in flow (not in CI): real site + worker code via Playwright routing.
// Usage: build with PEOPLE_PRIVATE_API=https://lp-api.test into _site_priv, serve it on 127.0.0.1:8767, then
//   node --no-warnings test/e2e.mjs <records.json from sync_private_store.records()> <screenshot dir>
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
import worker from '../src/index.js';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const db = new DatabaseSync(':memory:');
db.exec(readFileSync(new URL('../schema.sql', import.meta.url), 'utf8'));
const stmt = (sql, args = []) => ({
  bind: (...a) => stmt(sql, a), first: async () => db.prepare(sql).get(...args) ?? null,
  all: async () => ({ results: db.prepare(sql).all(...args) }), run: async () => (db.prepare(sql).run(...args), {}),
  _exec: () => (/^\s*select|returning/i.test(sql) ? { results: db.prepare(sql).all(...args) } : (db.prepare(sql).run(...args), { results: [] }))
});
const SITE = 'http://127.0.0.1:8767/';
const env = { DB: { prepare: (s) => stmt(s), batch: async (l) => l.map((s) => s._exec()) }, SITE, ORIGINS: 'http://127.0.0.1:8767',
  GOOGLE_CLIENT_ID: 'cid', GOOGLE_CLIENT_SECRET: 'x', ALLOWED_EMAILS: 'owner@example.com',
  DATA_KEY: Buffer.from(crypto.getRandomValues(new Uint8Array(32))).toString('base64'), INGEST_KEY: 'k'.repeat(40) };
const API = 'https://lp-api.test';
const realFetch = globalThis.fetch;
globalThis.fetch = async (url, init) => String(url).startsWith('https://oauth2.googleapis.com')
  ? new Response(JSON.stringify({ id_token: 'h.' + Buffer.from(JSON.stringify({ aud: 'cid', email: 'owner@example.com', email_verified: true })).toString('base64url') + '.s' }))
  : realFetch(url, init);

const { records } = JSON.parse(readFileSync(process.argv[2], 'utf8'));
for (let i = 0; i < records.length; i += 40) {
  const r = await worker.fetch(new Request(API + '/ingest', { method: 'POST', headers: { Authorization: 'Bearer ' + env.INGEST_KEY }, body: JSON.stringify({ records: records.slice(i, i + 40) }) }), env);
  assert.equal(r.status, 200);
}
console.log('ingested', db.prepare('select count(*) n from facts').get().n, 'facts');

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
await page.route(API + '/**', async (route) => {
  const req = route.request();
  let res = await worker.fetch(new Request(req.url(), { method: req.method(), headers: req.headers(), body: ['GET', 'HEAD'].includes(req.method()) ? undefined : req.postData() }), env);
  const loc = res.headers.get('Location') || '';
  if (loc.startsWith('https://accounts.google.com/')) {   // stand in for Google's consent screen
    res = await worker.fetch(new Request(API + '/auth/google/callback?code=c&state=' + new URL(loc).searchParams.get('state')), env);
  }
  const headers = Object.fromEntries(res.headers);
  await route.fulfill({ status: res.status, headers, body: Buffer.from(await res.arrayBuffer()) });
});
await page.route('https://accounts.google.com/**', async (route) => {
  const state = new URL(route.request().url()).searchParams.get('state');
  await route.fulfill({ status: 302, headers: { Location: API + '/auth/google/callback?code=c&state=' + state } });
});

await page.goto(SITE + 'person.html?id=wd-Q16090388');
await page.locator('h1', { hasText: '우원식' }).waitFor();
await page.getByText('렛츠피플 계정으로 로그인하면 볼 수 있습니다').waitFor();
await page.locator('#account').getByRole('button', { name: '로그인' }).click();
await page.locator('.account-email', { hasText: 'owner@example.com' }).waitFor();
await page.locator('.private-block h3', { hasText: '재산' }).waitFor();
assert.equal(new URL(page.url()).hash, '', 'token removed from the address bar');
const assetRows = await page.locator('.asset-row').count();
console.log('asset rows shown', assetRows);
assert.ok(assetRows > 0);
await page.screenshot({ path: process.argv[3] + '/private-profile.png', fullPage: false });
await page.locator('#s-verification').screenshot({ path: process.argv[3] + '/private-assets.png' });
// Preview hides private tier
await page.getByRole('button', { name: '뉴스보드 미리보기' }).click();
assert.equal(await page.locator('.private-block').count(), 0);
await page.getByRole('button', { name: '전체 보기' }).click();
// Note round trip
await page.locator('#private-note').fill('관심 의원');
await page.getByRole('button', { name: '메모 저장' }).click();
await page.getByText('저장했습니다.').waitFor();
await page.reload();
await page.locator('#private-note').waitFor();
assert.equal(await page.locator('#private-note').inputValue(), '관심 의원');
// Logout
await page.locator('#account').getByRole('button', { name: '로그아웃' }).click();
await page.locator('#account').getByRole('button', { name: '로그인' }).waitFor();
assert.equal(await page.locator('.private-block').count(), 0);
assert.deepEqual(errors, []);
await browser.close();
console.log('e2e ok');
