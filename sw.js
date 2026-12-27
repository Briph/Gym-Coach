/* Gym Coach offline copy, used only when the app is opened as a web page (for example GitHub Pages, added to the home screen).
   The app page: the latest version when there's signal, the saved copy when there isn't (or after 4 seconds of weak signal).
   Fonts: the saved copy first. Workout data isn't touched here: it stays in the phone's localStorage. */
const CACHE = 'gymcoach-v1';
const FILES = ['./', 'manifest.webmanifest', 'icon.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => Promise.all(FILES.map(f => c.add(f).catch(() => {})))));
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET') return;
  const u = new URL(r.url);
  if (r.mode === 'navigate') e.respondWith(latestOrSaved(e, r, './'));
  else if (u.origin === location.origin) e.respondWith(latestOrSaved(e, r, r));
  else if (/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)) e.respondWith(savedFirst(r));
});

async function latestOrSaved(e, r, key) {
  const c = await caches.open(CACHE);
  const net = fetch(r).then(res => { if (res.ok) return c.put(key, res.clone()).then(() => res); return res; });
  e.waitUntil(net.catch(() => {}));
  const saved = await c.match(key);
  if (!saved) return net;
  return Promise.race([net.catch(() => saved), new Promise(ok => setTimeout(() => ok(saved), 4000))]);
}

async function savedFirst(r) {
  const c = await caches.open(CACHE);
  const hit = await c.match(r);
  if (hit) return hit;
  const res = await fetch(r);
  if (res.ok || res.type === 'opaque') c.put(r, res.clone());
  return res;
}
