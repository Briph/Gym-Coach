/* Gym Coach offline copy, used only when the app is opened as a web page (for example GitHub Pages, added to the home screen).
   The app page: the latest version when there's signal, the saved copy when there isn't (or after 4 seconds of weak signal).
   Fonts: the saved copy first. Workout data isn't touched here: it stays in the phone's localStorage. */
const CACHE = 'gymcoach-v1';
const FILES = ['manifest.webmanifest', 'icon.png'];
const HOME = new URL('./', self.location).pathname;

self.addEventListener('install', e => {
  /* the page itself must be saved, or the previous version of this file stays in charge */
  e.waitUntil(caches.open(CACHE).then(c => Promise.all([c.add('./'), ...FILES.map(f => c.add(f).catch(() => {}))])));
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET') return;
  const u = new URL(r.url);
  if (r.mode === 'navigate') {
    /* only the app's own page counts as the app; opening another file here (icon.png, a test…) is left to the browser */
    if (u.origin === location.origin && (u.pathname === HOME || u.pathname === HOME + 'index.html')) e.respondWith(latestOrSaved(e, r, './'));
  } else if (u.origin === location.origin) e.respondWith(latestOrSaved(e, r, r));
  else if (/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)) e.respondWith(savedFirst(r));
});

async function latestOrSaved(e, r, key) {
  const c = await caches.open(CACHE);
  const net = fetch(r).then(res => { if (res.ok) e.waitUntil(c.put(key, res.clone()).catch(() => {})); return res; });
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
