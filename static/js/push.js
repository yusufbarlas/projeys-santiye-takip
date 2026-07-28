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

  /* --- SON BAĞLAMA (C7/K5, 28 Tem) ---
     Bu dosya her sayfa yüklenişinde sunucuya abonelik POST'u atıyordu. Ölçüldü:
     tek günde 374 istek — yani her sayfa gezinmesi sunucuya 1 değil 2 iş çıkarıyordu
     ve ikincisi DB yazmasıydı. Oysa gönderimin tek amacı aboneliği O AN girişli
     kullanıcıya bağlamak; ikisi de değişmediyse tekrar göndermenin karşılığı yok.

     Anahtar = abonelik adresi + kullanıcı. Kullanıcı anahtarın parçası olmak
     ZORUNDA: aynı cihazda hesap değişirse anahtar da değişmeli, yoksa bildirimler
     sessizce eski hesaba bağlı kalır. */
  var SON_BAGLAMA = 'push_son_baglama';

  function baglamaAnahtari(endpoint) {
    return (endpoint || '') + '|' + (cfg.kullanici || '');
  }
  function sonBaglamaOku() {
    try { return localStorage.getItem(SON_BAGLAMA); } catch (e) { return null; }
  }
  function sonBaglamaYaz(endpoint) {
    try { localStorage.setItem(SON_BAGLAMA, baglamaAnahtari(endpoint)); } catch (e) {}
  }
  function sonBaglamaSil() {
    try { localStorage.removeItem(SON_BAGLAMA); } catch (e) {}
  }

  function sunucuyaKaydet(sub) {
    var veri = sub.toJSON ? sub.toJSON() : sub;
    return fetch(cfg.aboneUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': cfg.csrf, 'X-Requested-With': 'XMLHttpRequest' },
      body: JSON.stringify(veri)
    }).then(function (yanit) {
      // YALNIZ sunucu kabul ettiyse işaretle. Hata alınmışsa işaretlenmez ki
      // sonraki sayfa yüklemesi yeniden denesin — sessizce kaybolmasın.
      if (yanit && yanit.ok) sonBaglamaYaz(veri.endpoint || sub.endpoint);
      return yanit;
    });
  }
  function sunucudanSil(endpoint) {
    sonBaglamaSil();   // çıkış/kapatma: bir sonraki bağlama mutlaka sunucuya gitsin
    return fetch(cfg.iptalUrl, {
      method: 'POST', keepalive: true,
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': cfg.csrf, 'X-Requested-With': 'XMLHttpRequest' },
      body: JSON.stringify({ endpoint: endpoint })
    });
  }

  function swHazir() { return navigator.serviceWorker.ready; }

  /* `zorla=true` → önbelleğe bakmadan gönder. Düğmeyle açmada kullanılır: kullanıcı
     az önce izin verdi, sunucuya ulaştığından emin olmak isteriz. Sayfa yüklemesinde
     ise `zorla` verilmez ve değişmemişse gönderim atlanır. */
  function aboneOl(zorla) {
    return swHazir().then(function (reg) {
      return reg.pushManager.getSubscription().then(function (mevcut) {
        if (mevcut) return mevcut;
        return reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: b64ToUint8(cfg.vapidKey)
        });
      });
    }).then(function (sub) {
      if (!zorla && sonBaglamaOku() === baglamaAnahtari(sub.endpoint)) {
        return sub;   // abonelik + kullanıcı aynı → sunucuya gitmeye gerek yok
      }
      return sunucuyaKaydet(sub).then(function () { return sub; });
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
        return aboneOl(true).then(durumTazele);   // düğmeyle açıldı → mutlaka gönder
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

  // Her yüklemede: izin verilmişse aboneliği O AN girişli kullanıcıya bağla.
  // Değişmediyse `aboneOl` sunucuya hiç gitmez (bkz. "son bağlama").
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
