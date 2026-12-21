const CACHE_SHELL = 'anatomy-pro-shell-v5';
const CACHE_MODELS = 'anatomy-pro-models-v3';

self.addEventListener('install', event => {
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(
        keys
          .filter(k => k !== CACHE_SHELL && k !== CACHE_MODELS)
          .map(k => caches.delete(k)),
      ),
    ).then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Dynamic funding data: never cache
  if (url.pathname.endsWith('/funding.json')) return;

  // Author announcements: Network-First so new updates appear immediately while still readable offline
  if (url.pathname.endsWith('/announcements.json')) {
    event.respondWith(
      fetch(req)
        .then(resp => {
          if (resp && resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_SHELL).then(c => c.put(req, copy)).catch(() => {});
          }
          return resp;
        })
        .catch(() => caches.match(req)),
    );
    return;
  }

  // Metadata JSON under /models/: Network-First so newly added structures appear immediately while still working offline
  if (url.pathname.includes('/models/') && url.pathname.endsWith('.json')) {
    event.respondWith(
      fetch(req)
        .then(resp => {
          if (resp && resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_SHELL).then(c => c.put(req, copy)).catch(() => {});
          }
          return resp;
        })
        .catch(() => caches.match(req)),
    );
    return;
  }

  // Large binary 3D models & immutable hashed JS/CSS: Cache-First (instant offline load on revisit!)
  if (url.pathname.includes('/models/') || url.pathname.includes('/assets/') || url.pathname.endsWith('.png') || url.pathname.endsWith('.svg')) {
    const cacheName = url.pathname.includes('/models/') ? CACHE_MODELS : CACHE_SHELL;
    event.respondWith(
      caches.open(cacheName).then(async cache => {
        const cached = await cache.match(req);
        if (cached) return cached;
        const resp = await fetch(req);
        if (resp && resp.status === 200) {
          cache.put(req, resp.clone()).catch(() => {});
        }
        return resp;
      }),
    );
    return;
  }

  // HTML navigation: Network-First, fallback to cached shell when offline
  if (req.mode === 'navigate' || url.pathname.endsWith('/') || url.pathname.endsWith('.html')) {
    event.respondWith(
      fetch(req)
        .then(resp => {
          if (resp && resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_SHELL).then(c => c.put(req, copy)).catch(() => {});
          }
          return resp;
        })
        .catch(() => caches.match(req).then(c => c || caches.match('./'))),
    );
  }
});
