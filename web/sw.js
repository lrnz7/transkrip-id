// Only cache the static shell. Requests for recordings and jobs bypass this worker.
// Keep the original prefix to remove pre-Notula caches on upgrade.
const prefix = 'transkrip-id:' + self.registration.scope + ':';
const version = prefix + 'v4.1.0';
const assets = ['./', './index.html', './styles.css', './results.js', './app.js', './manifest.json',
  './icon.svg', './icon-180.png', './icon-192.png', './icon-512.png']
  .map(path => new URL(path, self.registration.scope).href);

self.addEventListener('install', event => {
  event.waitUntil(caches.open(version).then(cache => cache.addAll(assets)));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith(prefix) && key !== version)
    .map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  const { request } = event;
  if (request.method !== 'GET' || !assets.includes(request.url) || request.headers.has('X-API-Key')) return;
  event.respondWith(caches.open(version).then(async cache =>
    (await cache.match(request)) || fetch(request)));
});
