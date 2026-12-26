// This service worker was found to load a remote script from 3nbf4.com (a
// hijacked-service-worker ad-injection payload). It is replaced by this benign
// worker, which removes any copy a browser may still have installed and clears
// whatever that payload cached. Do not register any service worker on this
// site; if one is ever added again, it must be reviewed like production code.
self.addEventListener('install', function () {
  self.skipWaiting();
});
self.addEventListener('activate', function (event) {
  event.waitUntil((async function () {
    try {
      var names = await caches.keys();
      await Promise.all(names.map(function (n) { return caches.delete(n); }));
    } catch (e) { /* nothing to clean */ }
    try { await self.registration.unregister(); } catch (e) { /* already gone */ }
    try {
      var clients = await self.clients.matchAll({ type: 'window' });
      clients.forEach(function (c) { return c.navigate(c.url); });
    } catch (e) { /* best effort */ }
  })());
});
