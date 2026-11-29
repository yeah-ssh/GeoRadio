// Minimal service worker: makes GeoRadio installable; caches the app shell for flaky networks.
const CACHE = "georadio-v1";
const SHELL = ["/", "/style.css", "/app.js", "/audio.js", "/mic.js", "/icon.svg", "/manifest.json"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (u.origin !== location.origin || u.pathname.startsWith("/ws") || u.pathname.startsWith("/api")) return;
  e.respondWith(fetch(e.request).then((r) => { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return r; })
    .catch(() => caches.match(e.request)));
});
