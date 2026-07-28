{% load static %}// Şantiye Takip — Service Worker (PWA kabuğu + web push).
// Kurulabilirlik + çevrimdışı kabuk + uygulama kapalıyken bildirim.
// Sürüm artınca eski önbellek temizlenir.
//
// DİKKAT — styles.css DEĞİŞTİYSE BU SÜRÜMÜ ARTIR. Statikler "önce önbellek"
// stratejisiyle sunuluyor (aşağıda): kullanıcı daha önce siteyi açtıysa tarayıcı
// ESKİ CSS'i vermeye devam eder ve yeni tasarım hiç görünmez. Bu bir kez yaşandı
// (firma adı göstergesi eklendiğinde). Sürüm artınca eski kabuk silinir.
// st-v7 (28 Tem): Font Awesome cdnjs'ten kendi sunucumuza alındı. Bu bump teknik
// olarak ZORUNLU değil (yeni /static/vendor/... adresi hiçbir önbellekte yok, ağdan
// iner) ama BİLEREK yapıldı: sürüm artınca 'activate' eski kabuk önbelleğini siler.
// Kullanıcının şikâyet ettiği yavaşlığın 1 numaralı şüphelisi bayat service worker'dı
// ve bu, tüm cihazlarda eski kabuğu temizlemenin en ucuz yolu.
const SURUM = 'st-v8';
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

// --- WEB PUSH: uygulama kapalı olsa bile bildirim göster ---
self.addEventListener('push', (e) => {
  let veri = {};
  try { veri = e.data ? e.data.json() : {}; }
  catch (x) { veri = { mesaj: e.data ? e.data.text() : '' }; }
  const baslik = veri.baslik || 'Şantiye Takip';
  const secenekler = {
    body: veri.mesaj || '',
    icon: '{% static "icons/icon-192.png" %}',
    badge: '{% static "icons/icon-192.png" %}',
    data: { url: veri.url || '/' },
    vibrate: [90, 40, 90],       // titreşim (cihaz destekliyorsa)
    tag: 'santiye-bildirim',
    renotify: true,
  };
  e.waitUntil(self.registration.showNotification(baslik, secenekler));
});

// Bildirime tıklayınca ilgili sayfayı aç (açık sekme varsa ona odaklan)
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const hedef = (e.notification.data && e.notification.data.url) || '/';
  e.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((liste) => {
      for (const c of liste) {
        if ('focus' in c) { try { c.navigate(hedef); } catch (x) {} return c.focus(); }
      }
      if (self.clients.openWindow) return self.clients.openWindow(hedef);
    })
  );
});
