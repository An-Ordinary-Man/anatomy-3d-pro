const CACHE_SHELL = 'anatomy-pro-shell-v28';
const CACHE_MODELS = 'anatomy-pro-models-v7';
const CACHE_SUP = 'anatomy-pro-sup-v14';

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches
      .keys()
      .then(keys =>
        Promise.all(
          keys
            .filter(k => k.startsWith('anatomy-pro-') && k !== CACHE_SHELL && k !== CACHE_MODELS && k !== CACHE_SUP)
            .map(k => caches.delete(k)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;

  // Dynamic funding data: never cache
  if (url.pathname.endsWith('/funding.json')) return;

  // Author announcements & model metadata JSON: Network-First (bypass HTTP cache so new structures appear immediately)
  if (url.pathname.endsWith('/announcements.json') || (url.pathname.includes('/models/') && url.pathname.endsWith('.json'))) {
    event.respondWith(
      fetch(req, {cache: 'no-cache'})
        .then(resp => {
          if (resp && resp.status === 200) {
            const copy = resp.clone();
            caches.open(CACHE_SHELL).then(c => c.put(req, copy)).catch(() => {});
          }
          return resp;
        })
        .catch(() => caches.match(req)),
    );
    return;
  }

  // Supplemental GLB packs: versioned separately (CACHE_SUP) so organ/vessel updates take effect immediately without redownloading core body chunks
  if (url.pathname.includes('/models/supplemental-') && url.pathname.endsWith('.glb')) {
    event.respondWith(
      caches.open(CACHE_SUP).then(async cache => {
        const cached = await cache.match(req);
        if (cached) return cached;
        const resp = await fetch(req, {cache: 'no-cache'});
        if (resp && resp.status === 200) {
          cache.put(req, resp.clone()).catch(() => {});
        }
        return resp;
      }),
    );
    return;
  }

  // Immutable core body binary chunks, Draco decoders & hashed JS/CSS assets: Cache-First
  if (url.pathname.includes('/models/') || url.pathname.includes('/draco/') || url.pathname.includes('/assets/') || url.pathname.endsWith('.png') || url.pathname.endsWith('.svg')) {
    const cacheName = url.pathname.includes('/models/') ? CACHE_MODELS : CACHE_SHELL;
    event.respondWith(
      caches.open(cacheName).then(async cache => {
        const cached = await cache.match(req);
        if (cached) return cached;
        const resp = await fetch(req, {cache: 'no-cache'});
        if (resp && resp.status === 200) {
          cache.put(req, resp.clone()).catch(() => {});
        }
        return resp;
      }),
    );
    return;
  }

  // HTML navigation: Network-First with no-cache so updated JS/CSS hashes take effect immediately
  if (req.mode === 'navigate' || url.pathname.endsWith('/') || url.pathname.endsWith('.html')) {
    event.respondWith(
      fetch(req, {cache: 'no-cache'})
        .then(resp => {
          if (resp && resp.status === 200) {
            const copy = resp.clone();
            caches.open(CACHE_SHELL).then(c => c.put(req, copy)).catch(() => {});
          }
          return resp;
        })
        .catch(() => caches.match(req).then(c => c || caches.match('./'))),
    );
  }
});
