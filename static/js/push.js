/* Şantiye Takip — Web Push abonelik yönetimi (ön yüz).
   - Her sayfa yüklenişinde: izin verilmişse mevcut aboneliği O AN girişli kullanıcıya bağlar
     (cihazda hesap değişince bildirim karışmasın diye).
   - Varsa "Bildirimleri Aç/Kapat" düğmesini yönetir; tarayıcıda engellenmişse yönerge gösterir.
   - Çıkışta (logout) aboneliği siler ki bu cihaza artık push gitmesin. */
(function () {
  var cfg = window.PUSH || {};
  if (!cfg.vapidKey) return;   // push yapılandırılmamış → hiçbir şey yapma
  var destekli = ('serviceWorker' in navigator) && ('PushManager' in window) && ('Notification' in window);

  function durumYaz(metin, sinif) {
    var el = document.getElementById('push-durum');
    if (el) { el.textContent = metin; el.className = 'push-durum ' + (sinif || ''); }
  }
  function dugmeAyarla(gorunur, etiket) {
    var b = document.getElementById('push-ac-btn');
    if (!b) return;
    b.style.display = gorunur ? '' : 'none';
    if (etiket) b.textContent = etiket;
  }

  function b64ToUint8(base64) {
    var pad = '='.repeat((4 - (base64.length % 4)) % 4);
    var b64 = (base64 + pad).replace(/-/g, '+').replace(/_/g, '/');
    var raw = atob(b64);
    var arr = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) arr[i] = raw.charCodeAt(i);
    return arr;
  }

  function sunucuyaKaydet(sub) {
    return fetch(cfg.aboneUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': cfg.csrf, 'X-Requested-With': 'XMLHttpRequest' },
      body: JSON.stringify(sub)
    });
  }
  function sunucudanSil(endpoint) {
    return fetch(cfg.iptalUrl, {
      method: 'POST', keepalive: true,
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': cfg.csrf, 'X-Requested-With': 'XMLHttpRequest' },
      body: JSON.stringify({ endpoint: endpoint })
    });
  }

  function swHazir() { return navigator.serviceWorker.ready; }

  function aboneOl() {
    return swHazir().then(function (reg) {
      return reg.pushManager.getSubscription().then(function (mevcut) {
        if (mevcut) return mevcut;
        return reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: b64ToUint8(cfg.vapidKey)
        });
      });
    }).then(function (sub) {
      return sunucuyaKaydet(sub.toJSON ? sub.toJSON() : sub).then(function () { return sub; });
    });
  }

  function durumTazele() {
    if (!destekli) {
      durumYaz('Bu tarayıcı bildirim özelliğini desteklemiyor.', 'engelli');
      dugmeAyarla(false);
      return;
    }
    var izin = Notification.permission;
    if (izin === 'denied') {
      durumYaz('Bildirimler tarayıcıda engellenmiş. Açmak için adres çubuğundaki kilit/site ayarları ikonundan bu site için "Bildirimler"e İzin Ver deyin.', 'engelli');
      dugmeAyarla(false);
      return;
    }
    swHazir().then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) {
      if (sub && izin === 'granted') {
        durumYaz('Bildirimler açık ✓  Bu cihaza uygulama kapalıyken de bildirim gelir.', 'acik');
        dugmeAyarla(true, 'Bildirimleri Kapat');
      } else {
        durumYaz('Bildirimler kapalı. Görev ve durum değişikliklerini anında almak için açın.', 'kapali');
        dugmeAyarla(true, 'Bildirimleri Aç');
      }
    }).catch(function () { dugmeAyarla(true, 'Bildirimleri Aç'); });
  }

  function dugmeTikla() {
    if (!destekli) return;
    var izin = Notification.permission;
    swHazir().then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) {
      if (sub && izin === 'granted') {                 // açık → kapat
        var ep = sub.endpoint;
        return sub.unsubscribe().catch(function () { return true; })
          .then(function () { return sunucudanSil(ep); })
          .then(durumTazele);
      }
      return Notification.requestPermission().then(function (sonuc) {   // kapalı → aç
        if (sonuc !== 'granted') { durumTazele(); return; }
        return aboneOl().then(durumTazele);
      });
    }).catch(function () { durumTazele(); });
  }

  // Çıkış linklerine: önce aboneliği sil, sonra çıkışa git.
  function cikisBagla() {
    var linkler = document.querySelectorAll('a[href$="/logout/"], a[data-logout]');
    Array.prototype.forEach.call(linkler, function (a) {
      a.addEventListener('click', function (e) {
        if (!destekli) return;
        e.preventDefault();
        var hedef = a.getAttribute('href');
        function git() { window.location = hedef; }
        swHazir().then(function (reg) { return reg.pushManager.getSubscription(); })
          .then(function (sub) { return sub ? sunucudanSil(sub.endpoint) : null; })
          .catch(function () {})
          .then(git, git);
      });
    });
  }

  // Her yüklemede: izin verilmişse aboneliği O AN girişli kullanıcıya (yeniden) bağla.
  if (destekli && Notification.permission === 'granted') {
    aboneOl().catch(function () {});
  }
  document.addEventListener('DOMContentLoaded', function () {
    durumTazele();
    var b = document.getElementById('push-ac-btn');
    if (b) b.addEventListener('click', dugmeTikla);
    cikisBagla();
  });
})();
