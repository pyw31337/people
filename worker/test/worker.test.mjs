// Run: cd worker && npm test  (Node 22+, uses node:sqlite as a D1 stand-in)
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import worker from '../src/index.js';

function d1() {
  const db = new DatabaseSync(':memory:');
  db.exec(readFileSync(new URL('../schema.sql', import.meta.url), 'utf8'));
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    first: async () => db.prepare(sql).get(...args) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    run: async () => { db.prepare(sql).run(...args); return { success: true }; },
    _exec: () => (/^\s*(select|with)|returning/i.test(sql) ? { results: db.prepare(sql).all(...args) } : (db.prepare(sql).run(...args), { results: [] }))
  });
  return { prepare: (sql) => stmt(sql), batch: async (list) => list.map((s) => s._exec()), raw: db };
}

const SITE = 'https://pyw31337.github.io/people/';
const key = Buffer.from(crypto.getRandomValues(new Uint8Array(32))).toString('base64');
const ALLOWED = 'owner@example.com, Spouse@example.com';
const env = {
  DB: d1(), SITE, ORIGINS: 'https://pyw31337.github.io', GOOGLE_CLIENT_ID: 'cid', GOOGLE_CLIENT_SECRET: 'sec',
  ALLOWED_EMAILS: ALLOWED, ALLOWED_EMAIL_SHA256: 'ce765de419010d756c5439cbaffc8f46eba2f9acbf4bed4eae764f189d69e4d4',
  DATA_KEY: key, INGEST_KEY: 'k'.repeat(40)
};
const API = 'https://lets-people-private.example.workers.dev';
const call = (path, init = {}) => worker.fetch(new Request(API + path, init), env);
const realFetch = globalThis.fetch;
let googleEmail = 'owner@example.com';
globalThis.fetch = async (url, init) => {
  if (String(url).startsWith('https://oauth2.googleapis.com/token')) {
    const claims = Buffer.from(JSON.stringify({ aud: 'cid', email: googleEmail, email_verified: true })).toString('base64url');
    return new Response(JSON.stringify({ id_token: 'h.' + claims + '.s' }));
  }
  if (String(url).startsWith('https://lets-account.pages.dev/auth/me')) {
    const t = (init.headers.Authorization || '').replace('Bearer ', '');
    const who = { goodgoodgoodgoodgoodgoodgoodgoodgoodgood: { email: 'owner@example.com', providers: ['google'] },
      passpasspasspasspasspasspasspasspasspasspass: { email: 'owner@example.com', providers: [] },
      strangerstrangerstrangerstrangerstrangerstr: { email: 'x@example.com', providers: ['google'] },
      // 네이버 이메일 계정에 허용된 구글 계정을 연결한 경우 / 허용되지 않은 구글을 연결한 경우
      linkedlinkedlinkedlinkedlinkedlinkedlinkedli: { email: 'me@naver.example', providers: ['naver', 'google'], pe: { google: 'owner@example.com' } },
      otherotherotherotherotherotherotherotherothe: { email: 'owner@example.com', providers: ['google'], pe: { google: 'x@example.com' } },
      // 네이버로 확인된 허용 계정 / 네이버 이메일은 허용 목록 밖이지만 연결된 네이버 이메일이 허용 / 네이버 비허용 / 이메일·비밀번호만으로 만든 허용 이메일 계정
      navernavernavernavernavernavernavernavernaver: { email: 'pyw213@naver.com', providers: ['naver'], pe: { naver: 'pyw213@naver.com' } },
      navermailnavermailnavermailnavermailnaver: { email: 'pyw213@naver.com', providers: ['naver'], pe: {} },
      naverlinkedlinkedlinkedlinkedlinkedlinkedli: { email: 'me2@naver.example', providers: ['naver'], pe: { naver: 'pyw213@naver.com' } },
      naverstrangenaverstrangenaverstrangenaverstrang: { email: 'other@naver.com', providers: ['naver'], pe: { naver: 'other@naver.com' } },
      naverpasswordnaverpasswordnaverpasswordnaver: { email: 'pyw213@naver.com', providers: [], pe: {} } }[t];
    return who ? new Response(JSON.stringify({ user: { email: who.email }, providers: who.providers, provider_emails: who.pe })) : new Response('{}', { status: 401 });
  }
  return realFetch(url, init);
};

async function login(email) {
  googleEmail = email;
  const start = await call('/auth/google/start?ret=' + encodeURIComponent(SITE + 'person.html?id=wd-Q1'));
  assert.equal(start.status, 302);
  const state = new URL(start.headers.get('Location')).searchParams.get('state');
  const back = await call('/auth/google/callback?code=c&state=' + state);
  return new URLSearchParams(new URL(back.headers.get('Location')).hash.slice(1));
}

test('health reports configuration without secrets', async () => {
  const body = await (await call('/health')).json();
  assert.deepEqual(body, { ok: true, login: true, encryption: true });
});

test('collectors ingest encrypted facts; readers need an allowed session', async () => {
  const bearer = { Authorization: 'Bearer ' + env.INGEST_KEY };
  assert.equal((await call('/ingest', { method: 'POST', body: '{}' })).status, 401);
  const records = [{ key: 'name:우원식', kind: 'asset', src: '관보', items: [{ rel: '배우자', assets: ['배우자 상가 …'], year: '2026' }] },
                   { key: 'id:wd-Q1', kind: 'tax', src: '명단', items: [{ amount: '1억' }] }];
  const res = await (await call('/ingest', { method: 'POST', headers: bearer, body: JSON.stringify({ records }) })).json();
  assert.deepEqual(res, { ok: true, keys: 2, facts: 2 });
  // Re-running replaces instead of duplicating.
  await call('/ingest', { method: 'POST', headers: bearer, body: JSON.stringify({ records }) });
  const stored = env.DB.raw.prepare('SELECT enc FROM facts').all();
  assert.equal(stored.length, 2);
  assert.ok(stored.every((r) => !r.enc.includes('배우자') && !Buffer.from(r.enc, 'base64').toString().includes('배우자')), 'facts are encrypted at rest');
  assert.equal((await call('/private/person?id=wd-Q1&name=우원식')).status, 401);

  const back = await login('owner@example.com');
  const token = back.get('lpt');
  assert.ok(token && token.length >= 40);
  const auth = { Authorization: 'Bearer ' + token, Origin: 'https://pyw31337.github.io' };
  const me = await call('/me', { headers: auth });
  assert.equal(me.headers.get('Access-Control-Allow-Origin'), 'https://pyw31337.github.io');
  assert.deepEqual(await me.json(), { email: 'owner@example.com' });
  const person = await (await call('/private/person?id=wd-Q1&name=' + encodeURIComponent('우원식'), { headers: auth })).json();
  assert.equal(person.facts.asset[0].rel, '배우자');
  assert.equal(person.facts.asset[0].match, 'name');
  assert.equal(person.facts.tax[0].match, 'id');

  const save = await call('/private/note?id=wd-Q1', { method: 'PUT', headers: auth, body: JSON.stringify({ text: '메모', tags: ['관심'] }) });
  assert.equal(save.status, 200);
  const again = await (await call('/private/person?id=wd-Q1', { headers: auth })).json();
  assert.equal(again.note.text, '메모');

  env.ALLOWED_EMAILS = 'spouse@example.com';
  assert.equal((await call('/me', { headers: auth })).status, 401, 'removing an address revokes its session');
  env.ALLOWED_EMAILS = ALLOWED;
});

test('accounts outside the allowlist cannot sign in', async () => {
  const back = await login('stranger@example.com');
  assert.equal(back.get('lpe'), 'not_allowed');
  assert.equal(back.get('lpt'), null);
});

test('login only returns to the site', async () => {
  const start = await call('/auth/google/start?ret=' + encodeURIComponent('https://evil.example/steal'));
  const state = new URL(start.headers.get('Location')).searchParams.get('state');
  const row = env.DB.raw.prepare('SELECT ret FROM oauth_state WHERE st=?').get(state);
  assert.equal(row.ret, SITE);
});

test('a forged GitHub token is rejected', async () => {
  const fake = [Buffer.from(JSON.stringify({ alg: 'none' })).toString('base64url'), Buffer.from(JSON.stringify({ iss: 'https://token.actions.githubusercontent.com', aud: 'lets-people-private', repository: 'pyw31337/people', ref: 'refs/heads/main', exp: 9e9 })).toString('base64url'), 'sig'].join('.');
  assert.equal((await call('/ingest/status', { headers: { Authorization: 'Bearer ' + fake } })).status, 401);
});

test('only the main ingestion workflow can read the private ledger', async () => {
  const path = '/ledger/ledger/' + 'a'.repeat(64) + '.db';
  assert.equal((await call(path)).status, 401);
  assert.equal((await call(path, { headers: { Authorization: 'Bearer ' + env.INGEST_KEY } })).status, 401);

  const keys = await crypto.subtle.generateKey({
    name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256'
  }, true, ['sign', 'verify']);
  const publicKey = await crypto.subtle.exportKey('jwk', keys.publicKey);
  const fakeNetwork = globalThis.fetch;
  globalThis.fetch = async () => Response.json({ keys: [{ ...publicKey, kid: 'test-ledger' }] });
  env.LEDGER = { get: async () => ({ body: 'private test ledger' }) };
  const encode = (value) => Buffer.from(JSON.stringify(value)).toString('base64url');
  const claims = {
    iss: 'https://token.actions.githubusercontent.com', aud: 'lets-people-ledger', repository: 'pyw31337/people',
    ref: 'refs/heads/main', workflow_ref: 'pyw31337/people/.github/workflows/daily_ingest.yml@refs/heads/main',
    exp: Math.floor(Date.now() / 1000) + 360
  };
  async function headers(overrides) {
    const unsigned = encode({ alg: 'RS256', kid: 'test-ledger' }) + '.' + encode({ ...claims, ...overrides });
    const signature = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', keys.privateKey, Buffer.from(unsigned));
    return { Authorization: 'Bearer ' + unsigned + '.' + Buffer.from(signature).toString('base64url') };
  }
  try {
    assert.equal((await call(path, { headers: await headers({ aud: 'lets-people-private' }) })).status, 401);
    assert.equal((await call(path, { headers: await headers({ workflow_ref: 'another-workflow' }) })).status, 401);
    const valid = await headers({});
    const tampered = valid.Authorization.split('.').slice(0, 2).join('.') + '.forsig';
    assert.equal((await call(path, { headers: { Authorization: tampered } })).status, 401);
    const result = await call(path, { headers: valid });
    assert.equal(result.status, 200);
    assert.equal(result.headers.get('Cache-Control'), 'private, no-store');
    assert.equal(await result.text(), 'private test ledger');
  } finally {
    globalThis.fetch = fakeNetwork;
    delete env.LEDGER;
  }
});

test('통합 계정 토큰: 구글·네이버로 확인된 허용 계정만 열린다', async () => {
  const me = (t) => call('/me', { headers: { Authorization: 'Bearer ' + t } });
  assert.equal((await me('goodgoodgoodgoodgoodgoodgoodgoodgoodgood')).status, 200);
  assert.equal((await me('passpasspasspasspasspasspasspasspasspasspass')).status, 401);
  assert.equal((await me('strangerstrangerstrangerstrangerstrangerstr')).status, 401);
  // 계정 이메일은 허용 목록에 없어도, 연결된 구글 이메일이 허용 목록에 있으면 열린다.
  assert.equal((await me('linkedlinkedlinkedlinkedlinkedlinkedlinkedli')).status, 200);
  // 연결된 구글 이메일이 허용 목록에 없으면 계정 이메일이 허용이어도 계정 이메일 기준으로 판단한다(기존 동작).
  assert.equal((await me('otherotherotherotherotherotherotherotherothe')).status, 200);
});

test('통합 계정 토큰: 네이버로 확인된 허용 계정도 열린다(이메일·비밀번호만은 막힌다)', async () => {
  const me = (t) => call('/me', { headers: { Authorization: 'Bearer ' + t } });
  // 네이버로 가입한 계정: 연결된 네이버 이메일이 해시 허용 목록(ALLOWED_EMAIL_SHA256)에 있다.
  assert.equal((await me('navernavernavernavernavernavernavernavernaver')).status, 200);
  // provider_emails.naver 가 없어도 계정 이메일이 허용 목록에 있으면 열린다.
  assert.equal((await me('navermailnavermailnavermailnavermailnaver')).status, 200);
  // 네이버 계정 이메일은 허용 목록 밖이어도, 연결된 네이버 이메일이 허용 목록에 있으면 열린다.
  assert.equal((await me('naverlinkedlinkedlinkedlinkedlinkedlinkedli')).status, 200);
  // 네이버 이메일이 허용 목록에 없으면 거절한다.
  assert.equal((await me('naverstrangenaverstrangenaverstrangenaverstrang')).status, 401);
  // 이메일·비밀번호만으로 만든 계정은 이메일이 허용 목록에 있어도 소유가 확인되지 않아 거절한다.
  assert.equal((await me('naverpasswordnaverpasswordnaverpasswordnaver')).status, 401);
});

test('public stats: 원장 전체 규모만, 사람별 정보 없음', async () => {
  const res = await call('/private/stats', { headers: { Origin: 'https://pyw31337.github.io' } });
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.ok(Number.isInteger(body.facts) && Number.isInteger(body.people) && Array.isArray(body.kinds));
  assert.ok(!JSON.stringify(body).includes('wd-Q'));
});
