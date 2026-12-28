// Let's People private API — Let's People-only accounts (Google/Naver sign-in + allowlist) and
// private-tier facts (assets, crime, tax, non-public family, personal notes).
// Facts and notes are AES-256-GCM encrypted at rest with DATA_KEY; nothing here is public.

const enc = new TextEncoder();
const dec = new TextDecoder();
const now = () => Date.now();
const SESSION_DAYS = 30;
const MAX_INGEST = 2_000_000; // bytes per ingest request
const KINDS = new Set(['asset', 'crime', 'tax', 'family', 'coverage']);
const OIDC_AUDIENCE = 'lets-people-private';
// Collectors allowed to write private-tier facts: Let's People and NewsBoard, main branch only.
const OIDC_REPOSITORIES = new Set(['pyw31337/people', 'pyw31337/news']);

const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64u = (s) => unb64(s.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(s.length / 4) * 4, '='));
const rnd = (n) => b64(crypto.getRandomValues(new Uint8Array(n))).replace(/[+/=]/g, (c) => ({ '+': '-', '/': '_', '=': '' }[c]));
async function sha(text) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(text)))].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function origins(env) {
  return String(env.ORIGINS || '').split(',').map((s) => s.trim()).filter(Boolean);
}
function cors(env, req) {
  const origin = req.headers.get('Origin') || '';
  const h = { 'Vary': 'Origin' };
  if (origins(env).includes(origin)) {
    Object.assign(h, {
      'Access-Control-Allow-Origin': origin,
      'Access-Control-Allow-Headers': 'Authorization, Content-Type',
      'Access-Control-Allow-Methods': 'GET, PUT, POST, DELETE, OPTIONS',
      'Access-Control-Max-Age': '600'
    });
  }
  return h;
}
function J(env, req, body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...cors(env, req) }
  });
}

// Only redirect back to pages the site itself serves.
function safeReturn(env, ret) {
  try {
    const url = new URL(ret);
    const site = new URL(env.SITE);
    const allowed = origins(env).includes(url.origin) && (url.origin !== site.origin || url.pathname.startsWith(site.pathname));
    return allowed ? url : site;
  } catch {
    return new URL(env.SITE);
  }
}

let keyPromise;
function dataKey(env) {
  keyPromise ??= crypto.subtle.importKey('raw', unb64(env.DATA_KEY), 'AES-GCM', false, ['encrypt', 'decrypt']);
  return keyPromise;
}
async function seal(env, value) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await dataKey(env), enc.encode(JSON.stringify(value)));
  const out = new Uint8Array(12 + ct.byteLength);
  out.set(iv);
  out.set(new Uint8Array(ct), 12);
  return b64(out);
}
async function open(env, sealed) {
  const raw = unb64(sealed);
  const pt = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: raw.slice(0, 12) }, await dataKey(env), raw.slice(12));
  return JSON.parse(dec.decode(pt));
}

async function audit(env, email, action, target) {
  try {
    await env.DB.prepare('INSERT INTO audit(at,email,action,target) VALUES(?,?,?,?)').bind(now(), email || null, action, target || null).run();
  } catch { /* auditing must never break a read */ }
}

/* ── Sign-in ─────────────────────────────────────────── */

const allowed = (env, email) => String(env.ALLOWED_EMAILS || '').toLowerCase().split(',').map((s) => s.trim()).filter(Boolean).includes(email);
/* 공개 저장소에 이메일을 적지 않고 허용 계정을 더할 때 쓴다. ALLOWED_EMAIL_SHA256 에 소문자 이메일의 SHA-256 해시를 쉼표로 이어 적는다. */
async function allowedByHash(env, email) {
  const hashes = String(env.ALLOWED_EMAIL_SHA256 || '').toLowerCase().split(',').map((s) => s.trim()).filter(Boolean);
  if (!hashes.length || !email) return false;
  const digest = await crypto.subtle.digest('SHA-256', enc.encode(email));
  const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
  return hashes.includes(hex);
}

async function authStart(env, url) {
  if (!env.GOOGLE_CLIENT_ID) return J(env, new Request(url), { error: 'unavailable' }, 503);
  const ret = safeReturn(env, url.searchParams.get('ret') || env.SITE).href;
  const st = rnd(24);
  await env.DB.prepare('INSERT INTO oauth_state(st,exp,ret) VALUES(?,?,?)').bind(st, now() + 600_000, ret).run();
  const q = new URLSearchParams({
    client_id: env.GOOGLE_CLIENT_ID, redirect_uri: url.origin + '/auth/google/callback', response_type: 'code',
    scope: 'openid email', state: st, prompt: 'select_account'
  });
  return Response.redirect('https://accounts.google.com/o/oauth2/v2/auth?' + q, 302);
}

function backTo(ret, params) {
  const url = new URL(ret);
  url.hash = new URLSearchParams(params).toString();
  return Response.redirect(url.href, 302);
}

async function authCallback(env, url) {
  const code = url.searchParams.get('code');
  const st = url.searchParams.get('state');
  const row = st ? await env.DB.prepare('DELETE FROM oauth_state WHERE st=? RETURNING exp, ret').bind(st).first() : null;
  const ret = row?.ret || env.SITE;
  if (!code || !row || row.exp < now()) return backTo(ret, { lpe: 'retry' });
  let claims = null;
  try {
    // The id_token comes straight from Google's token endpoint over TLS (OIDC Core 3.1.3.7).
    const r = await (await fetch('https://oauth2.googleapis.com/token', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({
        code, client_id: env.GOOGLE_CLIENT_ID, client_secret: env.GOOGLE_CLIENT_SECRET,
        redirect_uri: url.origin + '/auth/google/callback', grant_type: 'authorization_code'
      })
    })).json();
    if (r.id_token) claims = JSON.parse(dec.decode(b64u(r.id_token.split('.')[1])));
  } catch { claims = null; }
  const email = String(claims?.email || '').toLowerCase();
  if (!claims || claims.aud !== env.GOOGLE_CLIENT_ID || !email || claims.email_verified !== true) return backTo(ret, { lpe: 'retry' });
  if (!allowed(env, email)) {
    await audit(env, email, 'denied_login', null);
    return backTo(ret, { lpe: 'not_allowed' });
  }
  const token = rnd(32);
  await env.DB.batch([
    env.DB.prepare('INSERT INTO users(email,created,last_seen) VALUES(?,?,?) ON CONFLICT(email) DO UPDATE SET last_seen=excluded.last_seen').bind(email, now(), now()),
    env.DB.prepare('INSERT INTO sessions(th,email,exp,created) VALUES(?,?,?,?)').bind(await sha(token), email, now() + SESSION_DAYS * 864e5, now()),
    env.DB.prepare('DELETE FROM sessions WHERE exp < ?').bind(now())
  ]);
  await audit(env, email, 'login', null);
  return backTo(ret, { lpt: token });
}

const accountCache = new Map();
/* 통합 계정(렛츠 계정) 토큰: 구글·네이버처럼 이메일 소유가 확인된 간편 로그인으로 연결된 계정의 이메일이
   허용 목록에 있을 때만 인정한다. 이메일·비밀번호만으로 만든 계정은 이메일 소유가 확인되지 않아 제외한다. */
const PROVEN_PROVIDERS = ['google', 'naver'];
async function accountEmail(env, token) {
  const hit = accountCache.get(token);
  if (hit && hit.exp > now()) return hit.email;
  let email = null;
  try {
    const base = (env.ACCOUNT_API || 'https://lets-account.pages.dev').replace(/\/$/, '');
    const res = await fetch(base + '/auth/me', { headers: { Authorization: 'Bearer ' + token, Accept: 'application/json' } });
    if (res.ok) {
      const body = await res.json();
      const mail = String(body?.user?.email || '').toLowerCase();
      const providers = body?.providers || [];
      /* 네이버로 만든 계정에 구글을 연결한 경우처럼 계정 이메일과 연결한 간편 로그인 이메일이 다를 수 있다(provider_emails).
         허용 여부는 연결된 간편 로그인이 확인한 이메일을 먼저 보고, 없으면 계정 이메일을 본다.
         이메일·비밀번호만으로 만든 계정(providers 가 비어 있음)은 소유가 확인되지 않아 열지 않는다. */
      for (const provider of PROVEN_PROVIDERS) {
        if (!providers.includes(provider)) continue;
        const proven = String(body?.provider_emails?.[provider] || '').toLowerCase();
        if (proven && (allowed(env, proven) || await allowedByHash(env, proven))) { email = proven; break; }
        if (mail && (allowed(env, mail) || await allowedByHash(env, mail))) { email = mail; break; }
      }
    }
  } catch { /* 계정 서비스 장애 시 비공개 기록은 열지 않는다 */ }
  if (accountCache.size > 200) accountCache.clear();
  accountCache.set(token, { email, exp: now() + 60000 });
  return email;
}

async function who(env, req) {
  const t = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (t.length < 40) return null;
  const row = await env.DB.prepare('SELECT email, exp FROM sessions WHERE th=?').bind(await sha(t)).first();
  // Removing an address from ALLOWED_EMAILS revokes its sessions immediately.
  if (row && row.exp > now() && allowed(env, row.email)) return row.email;
  return await accountEmail(env, t);
}

/* ── Collectors (GitHub Actions OIDC or INGEST_KEY) ─────── */

let jwks;
async function trustedGitHub(token, audience, allowedClaims) {
  try {
    if (token.length > 8192 || !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token)) return null;
    const [h, p, sg] = token.split('.');
    const head = JSON.parse(dec.decode(b64u(h)));
    const body = JSON.parse(dec.decode(b64u(p)));
    if (head.alg !== 'RS256' || body.iss !== 'https://token.actions.githubusercontent.com' ||
        body.aud !== audience || body.ref !== 'refs/heads/main' || !(body.exp * 1000 > now()) ||
        !allowedClaims(body)) return null;
    if (!jwks || jwks.at < now() - 36e5 || (jwks.at < now() - 60e3 && !jwks.keys.some((key) => key.kid === head.kid))) {
      const response = await fetch('https://token.actions.githubusercontent.com/.well-known/jwks');
      if (!response.ok) return null;
      jwks = { at: now(), keys: (await response.json()).keys };
    }
    const jwk = jwks.keys.find((key) => key.kid === head.kid);
    if (!jwk) return null;
    const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
    return (await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64u(sg), enc.encode(h + '.' + p))) ? 'github:' + body.repository : null;
  } catch {
    return null;
  }
}

async function trustedCollector(env, req) {
  const t = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  if (!t) return null;
  if (env.INGEST_KEY && t.length >= 32 && (await sha(t)) === (await sha(env.INGEST_KEY))) return 'key';
  return trustedGitHub(t, OIDC_AUDIENCE, (body) => OIDC_REPOSITORIES.has(body.repository));
}

async function ledger(env, req, url) {
  const token = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
  const actor = token && await trustedGitHub(token, 'lets-people-ledger', (body) =>
    body.repository === 'pyw31337/people' &&
    body.workflow_ref === 'pyw31337/people/.github/workflows/daily_ingest.yml@refs/heads/main');
  if (!actor) return new Response(null, { status: 401 });
  if (!env.LEDGER) return new Response(null, { status: 503 });

  const key = url.pathname.slice('/ledger/'.length);
  const expected = /^(?:ledger\/([a-f0-9]{64})\.db|evidence\/([a-f0-9]{64})\.json)$/.exec(key);
  if (!expected) return new Response(null, { status: 404 });
  const headers = { 'Cache-Control': 'private, no-store' };
  const uploadId = url.searchParams.get('uploadId');
  const multipart = expected[1] && (uploadId || url.searchParams.has('uploads'));
  if (multipart && req.method === 'POST' && !uploadId) {
    const upload = await env.LEDGER.createMultipartUpload(key);
    return Response.json({ uploadId: upload.uploadId }, { headers });
  }
  if (multipart && uploadId) {
    const upload = env.LEDGER.resumeMultipartUpload(key, uploadId);
    if (req.method === 'PUT' && req.body) {
      const part = Number(url.searchParams.get('part'));
      if (!Number.isInteger(part) || part < 1 || part > 10000) return new Response(null, { status: 400 });
      return Response.json(await upload.uploadPart(part, req.body), { headers });
    }
    if (req.method === 'POST') {
      const parts = await req.json();
      if (!Array.isArray(parts) || !parts.length || parts.length > 10000 ||
          parts.some((part, index) => part?.partNumber !== index + 1 || typeof part.etag !== 'string')) {
        return new Response(null, { status: 400 });
      }
      await upload.complete(parts);
      return new Response(null, { status: 204, headers });
    }
    if (req.method === 'DELETE') {
      await upload.abort();
      return new Response(null, { status: 204, headers });
    }
  }
  if (req.method === 'GET') {
    const object = await env.LEDGER.get(key);
    return new Response(object?.body || null, { status: object ? 200 : 404, headers });
  }
  if (req.method === 'PUT' && req.body) {
    const sha256 = expected[1] || expected[2];
    const result = await env.LEDGER.put(key, req.body, { sha256, onlyIf: { etagDoesNotMatch: '*' } });
    return new Response(null, { status: result ? 201 : 204, headers });
  }
  return new Response(null, { status: 405, headers });
}

// Body: { replace: true|false, records: [{ key, kind, src, items: [ ... ] }] }
// Each (key, kind) given is replaced as a whole, so a re-run never duplicates facts.
async function ingest(env, req, via) {
  const text = await req.text();
  if (text.length > MAX_INGEST) return J(env, req, { error: 'too_big' }, 413);
  let body;
  try { body = JSON.parse(text); } catch { return J(env, req, { error: 'bad_json' }, 400); }
  const records = Array.isArray(body.records) ? body.records : [];
  const stmts = [];
  let facts = 0;
  for (const r of records) {
    if (typeof r.key !== 'string' || !/^(id|name):.{1,120}$/.test(r.key) || !KINDS.has(r.kind) || !Array.isArray(r.items)) {
      return J(env, req, { error: 'bad_record', key: String(r.key).slice(0, 40) }, 400);
    }
    stmts.push(env.DB.prepare('DELETE FROM facts WHERE key=? AND kind=?').bind(r.key, r.kind));
    for (let i = 0; i < Math.min(r.items.length, 200); i++) {
      stmts.push(env.DB.prepare('INSERT INTO facts(key,kind,ord,enc,src,updated) VALUES(?,?,?,?,?,?)')
        .bind(r.key, r.kind, i, await seal(env, r.items[i]), String(r.src || '').slice(0, 200), now()));
      facts++;
    }
  }
  for (let i = 0; i < stmts.length; i += 400) await env.DB.batch(stmts.slice(i, i + 400));
  await env.DB.prepare('INSERT OR REPLACE INTO ingest_runs(at,keys,facts,via,note) VALUES(?,?,?,?,?)')
    .bind(now(), records.length, facts, via, String(body.note || '').slice(0, 200)).run();
  return J(env, req, { ok: true, keys: records.length, facts });
}

/* 로그인 전에도 보이는 원장 전체 규모(사람 수·건수·종류별). 사람별 존재 여부는 밝히지 않는다. D1 읽기 보호를 위해 엣지에 6시간 캐시. */
async function publicStats(env, req) {
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const key = new Request('https://stats.invalid/private-stats');
  const hit = cache && await cache.match(key);
  let body = hit ? await hit.json() : null;
  if (!body) {
    const { results } = await env.DB.prepare('SELECT kind, COUNT(DISTINCT key) people, COUNT(*) facts FROM facts GROUP BY kind').all();
    const total = await env.DB.prepare('SELECT COUNT(DISTINCT key) people FROM facts').first();
    body = { facts: results.reduce((s, r) => s + r.facts, 0), people: total ? total.people : 0, kinds: results, at: now() };
    if (cache) await cache.put(key, new Response(JSON.stringify(body), { headers: { 'Cache-Control': 'public, max-age=21600' } }));
  }
  return J(env, req, body);
}

async function ingestStatus(env, req) {
  const [kinds, last] = await env.DB.batch([
    env.DB.prepare('SELECT kind, COUNT(DISTINCT key) keys, COUNT(*) facts FROM facts GROUP BY kind'),
    env.DB.prepare('SELECT at, keys, facts, via, note FROM ingest_runs ORDER BY at DESC LIMIT 5')
  ]);
  return J(env, req, { kinds: kinds.results, runs: last.results });
}

/* ── Private reads ──────────────────────────────────── */

async function person(env, req, url, email) {
  const id = url.searchParams.get('id') || '';
  const name = (url.searchParams.get('name') || '').trim();
  if (!/^[A-Za-z0-9_-]{1,90}$/.test(id) || name.length > 120) return J(env, req, { error: 'bad_request' }, 400);
  const keys = ['id:' + id, ...(name ? ['name:' + name] : [])];
  const rows = (await env.DB.prepare(`SELECT key, kind, ord, enc, src, updated FROM facts WHERE key IN (${keys.map(() => '?').join(',')}) ORDER BY kind, key, ord`)
    .bind(...keys).all()).results;
  const out = {};
  for (const row of rows) {
    (out[row.kind] ||= []).push({ ...(await open(env, row.enc)), src: row.src, match: row.key.startsWith('id:') ? 'id' : 'name', updated: row.updated });
  }
  const note = await env.DB.prepare('SELECT enc, updated FROM notes WHERE email=? AND pid=?').bind(email, id).first();
  await audit(env, email, 'read_person', id);
  return J(env, req, { id, facts: out, note: note ? { ...(await open(env, note.enc)), updated: note.updated } : null });
}

async function saveNote(env, req, url, email) {
  const id = url.searchParams.get('id') || '';
  if (!/^[A-Za-z0-9_-]{1,90}$/.test(id)) return J(env, req, { error: 'bad_request' }, 400);
  let body;
  try { body = await req.json(); } catch { return J(env, req, { error: 'bad_json' }, 400); }
  const text = String(body.text || '').slice(0, 20_000);
  const tags = (Array.isArray(body.tags) ? body.tags : []).map((t) => String(t).slice(0, 30)).slice(0, 20);
  if (!text && !tags.length) {
    await env.DB.prepare('DELETE FROM notes WHERE email=? AND pid=?').bind(email, id).run();
    return J(env, req, { ok: true, deleted: true });
  }
  await env.DB.prepare('INSERT INTO notes(email,pid,enc,updated) VALUES(?,?,?,?) ON CONFLICT(email,pid) DO UPDATE SET enc=excluded.enc, updated=excluded.updated')
    .bind(email, id, await seal(env, { text, tags }), now()).run();
  return J(env, req, { ok: true, updated: now() });
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const p = url.pathname;
    if (p.startsWith('/ledger/')) {
      try { return await ledger(env, req, url); } catch { return new Response(null, { status: 502 }); }
    }
    if (req.method === 'OPTIONS') return new Response(null, { headers: cors(env, req) });
    try {
      if (p === '/' || p === '/health') {
        return J(env, req, { ok: true, login: Boolean(env.GOOGLE_CLIENT_ID && env.ALLOWED_EMAILS), encryption: Boolean(env.DATA_KEY) });
      }
      if (p === '/private/stats' && req.method === 'GET') return await publicStats(env, req);
      if (p === '/auth/google/start') return await authStart(env, url);
      if (p === '/auth/google/callback') return await authCallback(env, url);
      if (p.startsWith('/ingest')) {
        const via = await trustedCollector(env, req);
        if (!via) return J(env, req, { error: 'auth' }, 401);
        if (p === '/ingest' && req.method === 'POST') return await ingest(env, req, via);
        if (p === '/ingest/status' && req.method === 'GET') return await ingestStatus(env, req);
        return J(env, req, { error: 'not_found' }, 404);
      }
      const email = await who(env, req);
      if (!email) return J(env, req, { error: 'auth' }, 401);
      if (p === '/me') return J(env, req, { email });
      if (p === '/logout' && req.method === 'POST') {
        const t = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
        await env.DB.prepare('DELETE FROM sessions WHERE th=?').bind(await sha(t)).run();
        return J(env, req, { ok: true });
      }
      if (p === '/private/person' && req.method === 'GET') return await person(env, req, url, email);
      if (p === '/private/note' && req.method === 'PUT') return await saveNote(env, req, url, email);
      return J(env, req, { error: 'not_found' }, 404);
    } catch (error) {
      console.error('lets-people-private', error && (error.stack || error.message));
      return J(env, req, { error: 'server' }, 500);
    }
  }
};
