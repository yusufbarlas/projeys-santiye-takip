{% load static %}// Şantiye Takip — Service Worker (PWA kabuğu). Bildirim/push YOK; sadece
// kurulabilirlik + çevrimdışı kabuk. Sürüm artınca eski önbellek temizlenir.
const SURUM = 'st-v1';
const KABUK = 'kabuk-' + SURUM;

// Çevrimdışıyken de açılabilmesi için önden saklanan çekirdek varlıklar
const CEKIRDEK = [
  '/offline/',
  '{% static "css/styles.css" %}',
  '{% static "icons/icon-192.png" %}',
  '{% static "icons/icon-512.png" %}',
];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(KABUK).then((c) => c.addAll(CEKIRDEK)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((anahtarlar) => Promise.all(anahtarlar.filter((k) => k !== KABUK).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const istek = e.request;
  if (istek.method !== 'GET') return;                    // POST/PUT vb. asla önbelleğe alınmaz
  const url = new URL(istek.url);
  if (url.origin !== self.location.origin) return;       // dış kaynak (ör. CDN) → tarayıcıya bırak

  // Sayfa gezinmeleri: önce ağ (taze veri + CSRF), ağ yoksa çevrimdışı sayfası.
  // HTML hiç önbelleğe alınmaz → bayat/oturum karışması olmaz.
  if (istek.mode === 'navigate') {
    e.respondWith(fetch(istek).catch(() => caches.match('/offline/')));
    return;
  }

  // Statikler (css/js/görsel/font): önce önbellek, arkada tazele.
  if (['style', 'script', 'image', 'font'].includes(istek.destination)) {
    e.respondWith(
      caches.open(KABUK).then(async (cache) => {
        const saklanan = await cache.match(istek, { ignoreSearch: true });
        const agdan = fetch(istek)
          .then((r) => { if (r.ok) cache.put(istek, r.clone()); return r; })
          .catch(() => saklanan);
        return saklanan || agdan;
      })
    );
  }
});
