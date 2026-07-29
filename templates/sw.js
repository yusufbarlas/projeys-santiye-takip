{% load static cache_bust %}// Şantiye Takip — Service Worker (PWA kabuğu + web push).
// Kurulabilirlik + çevrimdışı kabuk + uygulama kapalıyken bildirim.
//
// --- O6 (29 Tem): SÜRÜMÜ ELLE ARTIRMAK ARTIK GEREKMİYOR ---
// Eskiden burada "styles.css DEĞİŞTİYSE BU SÜRÜMÜ ARTIR" uyarısı vardı ve unutan
// kişi, değişikliğin kullanıcıya HİÇ ulaşmadığını fark etmiyordu. Sebebi aşağıdaki
// fetch bloğundaki `{ ignoreSearch: true }` idi: `static_v` her dosyaya ?v=<mtime>
// damgası basıyor, yani dosya değişince ADRES değişiyor — ama ignoreSearch bu damgayı
// YOK SAYDIĞI için service worker eski kopyayı "aynı dosya" sanıp vermeye devam
// ediyordu. Kalıcı bayatlama; tek çıkış yolu sürümü artırıp TÜM kabuğu silmekti.
// Bir dosya değişti diye her şeyin yeniden inmesinin sebebi buydu.
//
// Artık: eşleşme BİREBİR (ignoreSearch yok) ve CEKIRDEK listesi `static_v` kullanıyor.
// İki sonucu var:
//   1. Bir varlık değişince yalnız O varlık iner, kabuğun geri kalanı önbellekte kalır.
//   2. Bu dosyanın kendi içeriği de değişir (damgalar içinde), tarayıcı bayt farkını
//      görüp yeni service worker'ı KENDİLİĞİNDEN kurar. Yani sürüm otomatik ilerler.
//
// SURUM yalnızca BU DOSYANIN MANTIĞI değişince artırılır (önbellek düzenini
// sıfırlamak için). Varlık değişiklikleri için artık dokunulmaz.
// st-v9 (29 Tem, O6): eşleşme birebire çevrildi + çekirdek sürümlendi. Bu bump
// BİLEREK yapıldı — ignoreSearch döneminden kalan bayat kopyaları tüm cihazlarda
// bir kez temizlemek için.
const SURUM = 'st-v9';
const KABUK = 'kabuk-' + SURUM;

// Çevrimdışıyken de açılabilmesi için önden saklanan çekirdek varlıklar.
// `static_v` ZORUNLU: damgasız yazılırsa o varlık bir daha hiç tazelenmez.
const CEKIRDEK = [
  '/offline/',
  '{% static_v "css/styles.css" %}',
  '{% static_v "icons/icon-192.png" %}',
  '{% static_v "icons/icon-512.png" %}',
];

// Aynı dosyanın ESKİ damgalı kopyalarını önbellekten düşürür.
// Birebir eşleşmeye geçince `styles.css?v=1` ve `?v=2` ayrı iki kayıt olur;
// temizlenmezse önbellek her sürümde bir kopya daha biriktirir.
async function eskiSurumleriBirak(cache, guncelUrl) {
  const guncel = new URL(guncelUrl, self.location.origin);
  const silinecek = [];
  for (const anahtar of await cache.keys()) {
    const eski = new URL(anahtar.url);
    if (eski.pathname === guncel.pathname && eski.search !== guncel.search) {
      silinecek.push(cache.delete(anahtar));
    }
  }
  return Promise.all(silinecek);
}

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(KABUK).then((c) => c.addAll(CEKIRDEK)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    // Başka sürüme ait kabukları tamamen sil.
    const anahtarlar = await caches.keys();
    await Promise.all(anahtarlar.filter((k) => k !== KABUK).map((k) => caches.delete(k)));
    // Aynı kabuk içinde kalmış eski damgalı çekirdek kopyalarını da düş.
    // (SURUM sabit kalıp yalnız bir varlık değiştiğinde olan durum budur.)
    const cache = await caches.open(KABUK);
    for (const url of CEKIRDEK) {
      await eskiSurumleriBirak(cache, url);
    }
    await self.clients.claim();
  })());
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

  // Statikler (css/js/görsel/font). Strateji adresin damgalı olup olmamasına bağlı:
  //
  //   Damgalı (?v=…)  → ÖNCE ÖNBELLEK. Adres içeriği birebir tanımladığı için
  //                     önbellekteki kopya tanım gereği doğrudur; ağa hiç çıkılmaz.
  //   Damgasız        → ÖNBELLEĞİ VER, ARKADA TAZELE. Damgasız bir adres bayatlayabilir
  //                     (ör. FontAwesome'ın kendi CSS'inden çağırdığı webfont'lar),
  //                     bu yüzden her kullanımda arkadan güncellenir. Hızdan ödün yok.
  //
  // ignoreSearch KULLANILMAZ — bu dosyanın başındaki O6 açıklamasına bak.
  if (['style', 'script', 'image', 'font'].includes(istek.destination)) {
    const damgali = url.searchParams.has('v');
    e.respondWith((async () => {
      const cache = await caches.open(KABUK);
      const saklanan = await cache.match(istek);          // birebir eşleşme
      if (damgali && saklanan) return saklanan;

      const agdan = fetch(istek).then(async (r) => {
        if (r.ok) {
          await cache.put(istek, r.clone());
          await eskiSurumleriBirak(cache, istek.url);
        }
        return r;
      }).catch(() => saklanan);

      if (saklanan) { e.waitUntil(agdan); return saklanan; }
      return agdan;
    })());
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
    // static_v: CEKIRDEK'te de damgalı duruyor — aynı adresi kullanınca bildirim
    // ikonu önbellekten gelir, çevrimdışıyken bile görünür.
    icon: '{% static_v "icons/icon-192.png" %}',
    badge: '{% static_v "icons/icon-192.png" %}',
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
