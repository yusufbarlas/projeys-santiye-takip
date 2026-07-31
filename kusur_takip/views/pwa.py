# -*- coding: utf-8 -*-
"""PWA kabuğu: manifest, service worker ve çevrimdışı sayfası (O7, 31 Tem 2026).

Bu üç adres eskiden `urls.py` içinde çıplak `TemplateView.as_view()` olarak
duruyordu. Kendi iş alanları olduğu için buraya alındı (bkz. CLAUDE.md — yeni
iş alanı kendi modülünde açılır); asıl sebep aşağıdaki önbellek kararının bir
yere YAZILMASI gerekmesiydi.

## Neden önbellek başlığı eklendi — ÖLÇÜM

31 Tem'de kullanıcı *"130 istek fazla, bu kadar işlem yapılmadı"* dedi ve haklı
çıktı. Canlı nginx kaydından tek kullanıcının bir saati sayıldı:

    GET /sw.js           36
    GET /manifest.json   36     <-- 72 istek, %55'i SAF İSRAF
    GET /  (panel)       29
    diğer hepsi         ~29

Yani **29 sayfa görüntüleme 3 katı Django isteği doğuruyordu.**

Sebep: bu iki adres birer Django rotası, `/static/` altında DEĞİL. 28 Tem'de
nginx'e kurulan 30 günlük statik önbellek kuralı bunlara hiç dokunmuyor; yanıtta
ne `Cache-Control` ne `ETag` vardı → tarayıcı her gezinmede yeniden indiriyordu.

Bedeli 670 bayt değil: `tenant.py` HER istekte `Firma.objects.using(
"projeys_master")` sorgusu atar. 72 gereksiz istek = 72 gereksiz master-DB
sorgusu, ve bu **kullanıcı sayısıyla doğrusal büyür.**

## Süreler neden bu değerler

`sw.js` **KISA (5 dk)** — çünkü O6 tam da *"değişiklik cihaza kendiliğinden
ulaşsın"* diye yapıldı. Uzun önbellek O6'yı sırtından vurur: deploy ettiğin
düzeltme, süre dolana kadar kullanıcıya HİÇ ulaşmaz. Tarayıcılar service worker
betiği için `max-age`'i zaten en fazla 24 saat onurlandırır; biz çok altında
kalıyoruz. 5 dakika, gözlenen 36 isteği ~12'ye indirir ve canlı testte bir
düzeltmenin telefona inmesi 5 dakikayı geçmez.

`manifest.json` **UZUN (1 gün)** — içeriği sabit metin + ikon yolları; kullanıcıya
özel hiçbir veri yok (31 Tem'de şablon okunarak doğrulandı). 36 istek ~1'e iner.
⚠️ Bedeli: bir ikon değişirse eski manifest en fazla bir gün yaşar — kozmetik.
⚠️ D4 (firma başına PWA adı) gelince manifest firmaya özel olacak; önbellek
tarayıcıda köken (subdomain) başına ayrıldığı için o zaman da güvenlidir.

## `Vary: Cookie` neden KALDIRILMADI — kapsam bilerek daraltıldı

İlk planda kaldırılacaktı. Kaldırılmadı, çünkü:

1. `SessionMiddleware.process_response` view'dan SONRA çalışır ve oturuma
   dokunulmuşsa `Vary: Cookie`'yi geri ekler. View içinde silmek işe yaramaz;
   silmek için global bir middleware gerekirdi — yani her isteğe maliyet
   ekleyerek her isteğin maliyetini düşürmeye çalışmak.
2. Kazancı marjinal: `Vary: Cookie` önbelleği çerez DEĞERİNE göre bölüyor,
   çerez ise bir oturum boyunca sabit. Yani isabet oranı zaten yüksek; asıl
   engel `Cache-Control`'ün YOKLUĞUYDU, o da bu dosyada çözüldü.

Gerekirse ayrı bir iş olarak açılır; ölçülen 72 isteğin ~%82'si bu dosyayla gidiyor.
"""
from django.views.decorators.cache import cache_control
from django.views.generic import TemplateView

#: Service worker betiği — kısa ömür (yukarıdaki gerekçe: O6'yı bozmamak için).
SW_ONBELLEK_SN = 5 * 60
#: Manifest — uzun ömür (içeriği sabit, kullanıcıya özel veri yok).
MANIFEST_ONBELLEK_SN = 24 * 60 * 60

manifest_gorunumu = cache_control(max_age=MANIFEST_ONBELLEK_SN)(
    TemplateView.as_view(
        template_name='manifest.json',
        content_type='application/manifest+json',
    )
)

service_worker_gorunumu = cache_control(max_age=SW_ONBELLEK_SN)(
    TemplateView.as_view(
        template_name='sw.js',
        content_type='application/javascript',
    )
)

#: Çevrimdışı sayfası: service worker gezinme isteği ağa çıkamayınca bunu basar
#: (bkz. sw.js `navigate` dalı). Önbellek başlığı KOYULMAZ — bu sayfayı zaten
#: service worker kendi önbelleğinde tutuyor; HTTP önbelleği ayrıca gerekmez.
cevrimdisi_gorunumu = TemplateView.as_view(template_name='offline.html')
