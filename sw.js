// 렛츠피플 서비스 워커 — /people/ 스코프. 화면은 네트워크 우선(최신 데이터), 끊기면 저장본.
// 정적 자산은 캐시 우선 + 뒤에서 갱신. 캐시 삭제는 자기 접두사(lets-people-)만.
const CACHE = 'lets-people-shell-v5';
const PREFIX = 'lets-people-';
const CORE = ['./', './manifest.webmanifest', './assets/icon-192.png', './assets/icon-512.png', './assets/maskable-512.png', './assets/og-1200x630.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE)
    .then(c => Promise.allSettled(CORE.map(u => c.add(u))))
    .then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k.startsWith(PREFIX) && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/')) return;

  if (req.mode === 'navigate') {
    e.respondWith(
      fetch(req)
        .then(r => { if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(req, copy)); } return r; })
        .catch(() => caches.match(req).then(r => r || caches.match('./')))
    );
    return;
  }

  if (/\.(?:css|js|mjs|png|jpe?g|svg|webp|woff2?)$/.test(url.pathname)) {
    e.respondWith(
      caches.match(req).then(hit => {
        const net = fetch(req).then(r => {
          if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
          return r;
        });
        return hit || net;
      })
    );
  }
});
