// VERSION is stamped with the build timestamp by vite.config.ts's
// stampServiceWorkerVersion plugin on every `npm run build` — no manual
// bump needed. This placeholder is only what a raw dev-server load sees.
const VERSION = 'dev';
const CACHE = `pa-product-${VERSION}`;

const PRECACHE_URLS = [
  '/',
  '/manifest.json',
  '/icon-192.png',
  '/icon-512.png',
];

// ── Install ──────────────────────────────────────────────────────────────────
// Precache the app shell and take over right away. Waiting for every tab to
// close meant an installed app (which never fully closes) kept running an
// old version indefinitely after each deploy.
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE)
      .then(cache => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

// ── Activate ─────────────────────────────────────────────────────────────────
// Delete every cache whose key doesn't match the current VERSION, then claim
// all open tabs so the new SW is in control immediately after the user reloads.
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(
        keys.filter(k => k !== CACHE).map(k => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});


// ── Push ──────────────────────────────────────────────────────────────────────
// Reminders and the morning brief, sent by the server's scheduler. Skipped
// when a window is focused (the in-app notification already shows it).
self.addEventListener('push', event => {
  if (!event.data) return;

  let payload = { title: 'Assistant 🔔', body: '' };
  try { payload = event.data.json(); } catch {
    payload.body = event.data.text();
  }

  event.waitUntil(
    self.clients
      .matchAll({ type: 'window', includeUncontrolled: true })
      .then(clients => {
        if (clients.some(c => c.focused)) return;

        return self.registration.showNotification(payload.title, {
          body: payload.body,
          icon: '/icon-192.png',
          badge: '/icon-192.png',
          tag: 'reminder',
          renotify: true,
          vibrate: [200, 100, 200],
          data: { url: '/' },
        });
      })
  );
});

// ── Notification click ────────────────────────────────────────────────────────
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil(
    self.clients
      .matchAll({ type: 'window', includeUncontrolled: true })
      .then(clients => {
        const existing = clients.find(c => c.url.startsWith(self.location.origin));
        if (existing) return existing.focus();
        return self.clients.openWindow('/');
      })
  );
});

// ── Fetch ─────────────────────────────────────────────────────────────────────
self.addEventListener('fetch', event => {
  const { request } = event;
  const url = new URL(request.url);

  // Never intercept non-GET, API calls, WebSocket upgrades, or auth redirects.
  if (request.method !== 'GET') return;
  if (url.pathname.startsWith('/api/') ||
      url.pathname.startsWith('/ws/')  ||
      url.pathname.startsWith('/auth/')) return;

  if (request.mode === 'navigate') {
    // App shell (index.html): network-first, so a deploy is live on the next
    // open; the cached copy is only for offline.
    event.respondWith(networkFirst(request));
  } else {
    // Static assets (content-hashed file names): cache-first.
    event.respondWith(cacheFirst(request));
  }
});

// ── Strategies ───────────────────────────────────────────────────────────────

async function networkFirst(request) {
  const cache = await caches.open(CACHE);
  try {
    const response = await fetch(request, { cache: 'no-store' });
    if (response.ok) cache.put('/', response.clone());
    return response;
  } catch {
    return (await cache.match('/')) ?? new Response('Offline', { status: 503 });
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;

  try {
    const response = await fetch(request);
    if (response.ok) cache.put(request, response.clone());
    return response;
  } catch {
    return new Response('', { status: 408 });
  }
}
