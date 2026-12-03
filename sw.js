const CACHE = 'skitouren-d47095133b';
const FILES = ['./', 'index.html', 'manifest.webmanifest', 'tours.json', 'lines.json', 'wild.json', 'places.json', 'map.json', 'conditions.json',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/icon-maskable-512.png', 'icons/apple-touch-icon.png',
  'fonts/fonts.css', 'fonts/archivo-latin-1.woff2', 'fonts/archivo-latin-ext-0.woff2', 'fonts/inter-latin-3.woff2', 'fonts/inter-latin-ext-2.woff2'];
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;   // Live-Daten (SLF, Wetter) direkt
  // no-cache: beim Server nachfragen (ETag, meist nur 304) statt bis zu 10 min alter Kopie aus dem Browser-Cache
  e.respondWith(fetch(e.request.url, { cache: 'no-cache', credentials: 'same-origin', redirect: e.request.mode === 'navigate' ? 'manual' : 'follow' }).then(r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); } return r; })
    .catch(() => caches.match(e.request).then(r => r || caches.match('index.html'))));
});
