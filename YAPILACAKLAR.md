# Yapılacaklar

Bu dosya **sıradaki işleri, gerekçeleriyle** tutar. Terminal kapansa da burada durur.
Bir iş bitince satırı sil ve commit mesajına neden bittiğini yaz.

**Son güncelleme:** 28 Temmuz 2026 gecesi — oturum sonu (kullanıcı dinlenmeye gitti)

## ⏭️ BURADAN DEVAM ET

> **Bekleyen KOD deploy'u YOK.** 28 Tem'de **5 deploy** yapıldı, hepsi doğrulandı.
> Canlıdaki kod = `05d5df0`. Yerel `main` bunun üstünde yalnız **belge commit'leri**
> taşır (kod birebir aynı, deploy gerekmez). 371 test iki turda yeşil.
>
> **Sıradaki iş: C17 — ONAY BEKLİYOR.** Görev Ata sayfası 1.269 `<option>` basıyor
> (48 KB HTML, ölçüldü: 174 ms tarayıcı yükü). Sunucu tarafı bitti (0,221 sn) ama
> kullanıcı "diğerlerine göre hâlâ yavaş" diyor ve sebebi bu. Kullanıcı **onay
> vermedi** — "C17 mi yoksa G5'e mi dönelim" sorusu açık.
>
> Yanında iki küçük iş var, C17 ile aynı deploy'a binebilir:
> **C16** (gunicorn log gürültüsü, 10 dk) ve `YAPILACAKLAR.md` bakımı.
>
> **Deploy'u kullanıcı `!` ile Git Bash'ten çalıştırır** (Claude'un yazma yapan
> `ssh`'ı izin sınıflandırıcısınca bloklanıyor; salt-okunur `ssh` ve `curl` geçiyor —
> doğrulamayı Claude yapabiliyor).

### 📏 28 Tem'de ÖLÇÜLEN GERÇEK SAYILAR (tahmin değil)

Canlı veri: **1.078 daire · 69 blok · 6 ada · 31 mahal · 32 kullanıcı · 34 kusur.**
Disk %15 (57 GB'ın 8,1 GB'i, 47 GB boş). Medya 24 MB / 48 dosya, **video 0**.
Medyanın 24 dosyası **sahipsiz** (hiçbir kayıt göstermiyor; C10'dan sonra açılamıyor da).

| Ölçüm | Önce | Sonra |
|---|---|---|
| `/gorev/ata/` | **1,758 sn** | **0,221 sn** (8 kat) |
| Görev Ata sorgu (15 kişi) | 87 | **31** — ve kişi sayısıyla artık BÜYÜMÜYOR |
| Panel küçük resmi | 317 KB | **10 KB** |
| `styles.css` | 69.755 B | **20.340 B** |
| Eşzamanlı istek | 3 | **12** |
| Foto yüklerken worker kilidi | 30–85 sn | ~0,2 sn |

Kıyas (aynı dilim): `/login/` 0,666 (şifre hash'i, **kasıtlı**) · `/gorev/ata/` 0,221 ·
`/` 0,195 · `/kusur/ekle/` ~0,25 · `/analiz/` 0,072.

### ⚠️ 28 Tem'de ÖĞRENİLEN İKİ DERS (tekrarlama)

1. **Log satırındaki istek sayısını veri sayısı sanma.** nginx kaydındaki
   `98 /konum/daire/ekle/ POST` "98 daire var" diye okundu; gerçek sayı **1.078**'di.
   Veri sayısı veritabanından alınır, log'dan değil.
2. **Ölçülmemiş rakamı tahmin olarak bile söz gibi sunma.** "1,78 → ~0,3 sn" denmişti;
   doğru davranış ölçüp söylemekti (sonuç 0,221 çıktı, ama şans eseri).

**⚠️ DERS:** `display:flex` olan bir öğede `element.hidden=true` GİZLEMEZ — yazar `display` kuralı,
`[hidden]`'ın UA `display:none`'ını ezer. Gizlemek isteniyorsa `.sinif[hidden]{display:none}` gibi
açık bir kural gerek. Usta panelinde arama/daraltma bu yüzden çalışmıyordu.

**⚠️ DERS:** vitrin.css'i koyuya çevirince `yonetim.css` eski açık-tema değişkenlerini
(`--gri-*`, `--golge`) kullanmaya devam edip **/yonetim/ okunamaz** oldu (beyaz zemin, açık gri
yazı). Düzeltildi. **vitrin.css'in değişken adlarını değiştirirsen yonetim.css'i de güncelle.**

**⚠️ AÇIK İŞ — HER OTURUM HATIRLAT:** Kullanıcı uygulamayı **gerçek mağaza uygulaması**
(App Store/Play) yapmak istiyor, "es geçme" dedi. Yol: TWA (Android) mı Capacitor (iOS+Android) mı
seçilecek. Ayrıntı: memory `gercek-app-plani`. Şu an PWA.
**Bağlam:** Ürün **henüz yayınlanmadı**, tek firma var (İntek). Sıradaki aşama
kullanıcının **canlı testi**.

---

# 📋 TAM LİSTE — "nerde kaldık" deyince ÖNCE bunu göster

Kullanıcının isteği (25 Tem): bekleyen · ertelenen · yapılacak her iş, **ne zaman** ve
**ne işe yaradığı** ile burada dursun; "nerde kaldık" denince hepsi önüne gelsin, unutmasın.

## 🔴 AKTİF / KARAR BEKLEYEN

| İş | Ne zaman | Ne işe yarar |
|---|---|---|
| **C17 — Görev Ata 1.269 option** | ⬅️ **ONAY BEKLİYOR** — "C17 mi, G5 mi?" sorusu açık | Sunucu bitti (0,221 sn) ama tarayıcı 1.269 `<option>` çiziyor (48 KB, 174 ms). Queryset POST doğrulaması için geniş KALMALI, widget'ın hepsini basması gerekmiyor — daraltmayı zaten JS yapıyor. **Tuzak:** form hatayla dönünce seçili daire kaybolmamalı (testle korunacak). ~1 saat |
| **C16 — gunicorn log gürültüsü** | C17 ile aynı deploy'a binebilir | Her restart'ta journald'a "Control server error: /home/santiye" düşüyor (21 Tem'den beri, bugünkü işlerden DEĞİL). Zararsız ama C6'dan sonra erişim kayıtları da journald'da — sürekli kırmızı satır gerçek hatayı gizler. Çözüm: `--no-control-socket`. **Davranış değişikliği SIFIR** (özellik zaten hiç çalışmıyor). `/home/santiye` açmak tercih EDİLMEDİ: o, şu an kapalı bir özelliği AÇAR. 10 dk |
| **C18 — Yük testi** | 💬 **KONUŞULACAK** — kullanıcı "listeye ekle ama gene konuşalım" dedi, ONAY YOK | Kullanıcının sorusu: *"1000 kullanıcı işlem yapsa sorun olur mu?"* **CEVABI BİLMİYORUZ** — hiç yük testi yapılmadı. Bugünkü en yoğun an 2 kişiydi. C7 tavanı 3→12 eşzamanlı isteğe çıkardı ama bu hesap, ölçüm değil. Sanal kullanıcılarla kademeli yük bindirip "kaç eşzamanlı kullanıcıda süre bozuluyor" eğrisini çıkarmak ~1 saat. Sonuç, sunucuyu ne zaman büyütmek gerektiğini **rakamla** söyler. **Not:** 1000 kayıtlı kullanıcı ≠ 1000 eşzamanlı (tepe saatte genelde %5-10'u). Ertelenen **C3** maddesiyle aynı konu — birleştirilebilir |
| **Sahipsiz 24 medya dosyası** | Karar sende | ~15 MB, hiçbir kayıt göstermiyor, C10'dan sonra açılamıyor da. Silme DİKKATLİ yapılmalı: "veritabanında yok" her zaman "çöp" demek değil — önce kuru çalışmayla listelenip gözden geçirilmeli |
| **Gerçek app** (App Store/Play) | Kullanıcı **TWA mı Capacitor mı** seçince | Uygulamayı mağazadan indirilebilir gerçek app yapmak. Kullanıcı "es geçme" dedi. Bkz. memory `gercek-app-plani` |
| **Sentry** (hata izleme) | Canlı test / 1000 kullanıcı öncesi; "veriler gerçek" gününde ZORUNLU | Hataları kullanıcı söylemeden otomatik yakalamak. sentry.io'da hesap + DSN gerek |
| ~~C5 yavaşlık~~ ✅ | **BİTTİ 28 Tem** | nginx gzip/önbellek + Font Awesome içeri + C6/C7/C8/C10/C14 — hepsi canlıda ve ölçüldü |
| ~~C12 video sıkıştırma~~ ❌ | **İPTAL — kullanıcı kararı** | Video da sıkıştırılmayacak; medya kanıttır, bozulmaz. Disk sorunu olursa **depolama sunucusu** alınacak. Kullanıcı istemedikçe gündeme GETİRME |

## 🟡 PLANLI GELİŞTİRME (G serisi)

| İş | Ne zaman | Ne işe yarar |
|---|---|---|
| **G5 — Kayıt düzenleme** | **Sıradaki** iş | Şef + kısım şefi, açılmış kusuru/CİMER'i (usta işe başlamadan) düzeltebilsin |
| **G10b — Tam zaman tüneli** | En son (additive) | Kusur altında ilk tespitten son cevaba her şey forum gibi; hiçbir şey silinmez |

## 🟠 GERÇEK VERİ KAPISI — "artık veriler gerçek" dendiği gün ZORUNLU

| İş | Ne işe yarar |
|---|---|
| ~~`/media/` yetkilendirme~~ ✅ | **BİTTİ — C10, 28 Tem canlıda.** Bu kapı maddesi kapandı; artık giriş yapmayan hiçbir dosyayı açamıyor, kullanıcı da yalnız panelde görebildiği kayıtların medyasını görüyor |
| **Sentry** | Yukarıda |
| **`/security-review` bir kez** | Görünürlük/izolasyon kodunu güvenlik gözüyle taramak |
| **`SECRET_KEY` döndür** | `local_settings.py`'ye taşı; şu an `settings.py`'de gömülü `django-insecure-` |
| **Yedeği kendi diskine indir** | Yedekler yalnız sunucuda; kayıp riskine karşı |
| **Gizlilik/Kullanım Şartları (D3)** | Yasal zorunluluk (para alınmadan önce) |

## 🔵 ERTELENDİ — sırası gelmedi (tetikçisiyle)

| İş | Ne zaman geri gelir | Ne işe yarar |
|---|---|---|
| **Disk büyütme / depolama sunucusu** | Disk %60'a gelince (bugün **%15**) — C11 uyarıyı `SON_DURUM.txt`'ye düşürecek | ⭐ **KULLANICININ SEÇTİĞİ ÇÖZÜM:** "işlemcisi kötü ama diski devasa olan bir depolama sunucusu alırız". Kod değişikliği **sıfır**. ⚠️ Depolama sunucusu da bir **dosya sistemi** olacağı için C10'un X-Accel çözümü o gün de çalışır — presigned URL'e geçmek GEREKMEZ |
| **Medya nesne depolamaya (S3)** | ⬇️ **GÜNDEMDEN DÜŞTÜ** — yukarıdaki çözüm tercih edildi. Muhtemelen hiç gelmeyecek | Kullanıcı "canımı sıktı" dedi, alternatifler sunuldu. Sıra: disk izleme (C11 ✅) → yedek ayrımı (C13 ✅) → **disk büyütme** → nesne depolama EN SON. KVKK engeli de var (fotoğrafta daire adresi + hak sahibi adı; yurt dışı bölge hukuki karar). Bkz. memory `medya-bozulmaz-karari` |
| CI — GitHub Actions | 🔓 **Ön koşul açıldı** (uzak depo 29 Tem kuruldu) — kullanıcı isteyince | Her push'ta 371 testi otomatik koşmak. Kilidi açılan ikinci iş: pre-commit hook |
| PostgreSQL yavaş sorgu logu | "Yavaş" şikâyeti gelince | Hangi sorgu yavaş, bulmak |
| django-debug-toolbar | Sonraki büyük sorgu/ekran işinden önce | Sayfa başına sorgu sayısını görmek |
| Coverage ölçümü | CI kurulunca | Testin kodun ne kadarını kapsadığı |
| Pre-commit hook (ruff + hızlı test) | CI'dan sonra | Commit'ten önce otomatik kontrol |
| Staging ortamı | Firma sayısı artınca | Canlıya inmeden deneme ortamı |
| İş Analizi bellek tavanı (**C2**) | İkinci büyük firmadan önce — *söz* | Büyük veride bellek taşmasını önlemek |
| Ölçek varsayımları (**C3**) | 5. firmaya yaklaşırken | Gerçek kapasiteyi ölçmek (kaç kullanıcı kaldırır) |
| Şablon bölme (**C4**) | `is_analizi.html` 975 satır | Bakımı kolaylaştırmak |
| CLAUDE.md güncelleme | Sonraki mimari iş öncesi | `forms/` paketini dokümana işlemek |
| PWA adı firma başına (**D4**) | İkinci firmadan önce | Her firmanın ana ekran uygulaması kendi adıyla |
| Ada benzersizliği regresyon testi (**D5**) | İkinci şantiye açılınca | Aynı adlı ada çakışmasını testle korumak |
| Demo talebi bildirimi (**D2**) | Vitrin yayına girince | Demo talebi düşünce haber almak |

## 🟣 KULLANICININ ELLE YAPACAKLARI

| İş | Ne işe yarar |
|---|---|
| **Gözle bak: G7, G6, G8, G9** | Canlıda ama hiç denenmedi — çalıştığını doğrulamak |
| **Telefon:** `intek.projeys.com` ana ekrana ekle + bildirim izni | PWA + push'u kendi telefonunda kurmak |
| **VS Code:** Reload Window + PostgreSQL şifresi | Geliştirme ortamını tamamlamak |
| **Yedeği kendi bilgisayarına indir** (ayda bir) | Sunucu kaybına karşı elde yedek |

## ⚫ KAPALI — dokunulmayacak
SSL/Cloudflare · `kusur.py`↔`cimer.py` birleştirme · sesli not · web push iOS · geofence.

---

## ⚠️ CANLIDA NE VAR, KODDA NE VAR — önce buraya bak

İkisi AYNI DEĞİL. Bu ayrım kaybolursa "düzelttik" denen bir şeyin kullanıcıda hâlâ
bozuk olduğu fark edilmez.

| | Durum |
|---|---|
| **Canlıdaki uygulama** | **`05d5df0`** — 28 Tem gecesi. C6+C7+C8+C10+C11+C13+C14+C15 ve bekleyen Font Awesome, hepsi indi ve doğrulandı |
| **Yerel `main`** | **canlı ile AYNI** — bekleyen deploy yok |
| **Testler** | **371**, iki turda da yeşil |

### 28 Temmuz — 5 deploy, hepsi doğrulandı

| # | Commit | İçerik | Doğrulama |
|---|---|---|---|
| 1 | `7e03746` | **C6** ölçüm kaydı · **C7** kapasite 3→12 + upload tamponu + push spam · **Font Awesome** | FA 200+gzip · `sw.js` st-v8 · `sure=`/`upstream=` yazıyor · `--threads 4` |
| 2 | `e4d8a4d` | **C10** `/media/` yetkilendirme · **C11** disk uyarısı · **C13** medya yedeği haftalık | 8 MB foto anonim **302, 0 bayt** · `/korumali-medya/` dışarıdan **404** |
| 3 | `f6788c7`+`86c1ae8` | **C8** görsel türevleri + 24 eski dosya için türev üretimi | Orijinal **8.010.105 bayt aynı** · liste türevi 10.059 bayt |
| 4 | `4e2038e` | C8 düzeltmesi: `goster` kaldırıldı + boyut koruması | `turev/` 3,0 MB→**240 KB**, 48→24 dosya |
| 5 | `05d5df0` | **C15** kiracı izolasyonu · **C14** Görev Ata N+1 | `/gorev/ata/` **1,758→0,221 sn** |

**Deploy kuralı (28 Tem'de kararlaştırıldı):** migration varsa ya da sunucu ayarı
değişiyorsa ya da gözle bakılacak görünür değişiklik varsa **ayrı deploy**.
Görünmez düzeltmeler toplanabilir, ama **üçten fazlasını bir arada indirme**.

### Önceki dönem (referans)

| | Durum |
|---|---|
| **📄 `TEKNIK_OZET.md`** | 28 Tem: kod tabanı baştan sona tarandı, dışarıya verilebilir tam teknik doküman çıkarıldı (27 model, 14 view modülü, multi-tenant kurgusu, 12 teknik borç). Mimari analiz için kullanıcı istedi |
| **⚠️ Canlı nginx ≠ depo şablonu** | Canlı ayar **elle** düzenlendi (yedek + `nginx -t` + reload). Depodaki `deploy/nginx-santiye.conf` aynı içeriği taşıyor ama **certbot'un SSL satırları onda YOK** — olduğu gibi indirilirse site HTTPS'ten düşer. Şablon yalnız **sıfır kurulum** içindir. 28 Tem'deki iki nginx işi de (`c6_c7_uygula.sh`, `c10_uygula.sh`) bu yüzden şablonu KOPYALAMAZ, canlı dosyayı temel alıp üzerine ekler |
| **✅ nginx deploy** | 28 Tem sabahı: gzip_types + `/static/` nginx'ten + 30 gün önbellek. `styles.css` 69.755 → **20.340 bayt**. Başlıklarla doğrulandı. Yedek: `santiye.yedek-2026-07-28_1120` |
| **✅ PWA/panel deploy** | 25 Tem `489f43a`: vitrin/yönetim ProjeYS ikonu (bulanık favicon çözüldü), `projeys.com`'da bayat SW temizliği, Görev Ata ustalar **panelden seçilir**. Doğrulandı: ikon 200, `usta-panel`×18, `st-v6`. **Gözle bakılmadı** (aşağıda) |
| **✅ 4 düzeltme deploy** | 25 Tem `979b6d5`: (1) Görev Ata bilgi kutusu metni düzeldi, (2) formda şantiye öne alındı, (3) daire/blok **doğal sıralama** (`1,2,3…10,11`), (4) admin+şef **şifre sıfırlama** (eski şifre sormadan). Doğrulandı: sunucuda `dogal_anahtar`×5 + "Yeni Parola"×1. 97 test 2 tur yeşil. **Gözle bakılmadı** (aşağıda) |
| **✅ Vitrin deploy** | 25 Tem `97950f0`: koyu tema, animasyonlu ProjeYS markası, ızgara+tik logosu, `projeyonsis@gmail.com`. Yalnız `vitrin.html`+`vitrin.css`. Doğrulandı. **Gözle bakılmadı** |
| **✅ Deploy** | 23 Tem: `0027_coklu_usta` + `0028_temsilci_ustalari_tasi` → `[X]` (3 DB: default, master, intek). Servis `active`, site `302`. Canlı dosyalar `HEAD` ile karşılaştırılarak doğrulandı |
| **İstisna** | Yedek betiği sunucuda **elle kuruldu**, o iş canlıda çalışıyor |
| **Testler** | **371 test**, iki turda da yeşil (28 Tem gecesi) |
| **Canlı veri** | 28 Tem gecesi veritabanından SAYILDI: **1.078 daire · 69 blok · 6 ada · 31 mahal · 32 kullanıcı · 34 kusur**. Medya 24 MB / 48 dosya (**video 0**, 24 dosya sahipsiz). Disk %15. (Anlık sayı için canlıdan bak, buradaki rakam bayatlar — **ve log'dan değil veritabanından say**, bkz. yukarıdaki ders.) **Gerçek veri kapısı açılmıyor** — kullanıcı kararı: "sadece sunum için, sorun yok" |
| **Uzak depo** | ✅ **VAR — 29 Tem:** `yusufbarlas/projeys-santiye-takip` (**private**). 119 commit'in tamamı gitti, uzak HEAD = yerel HEAD. `local_settings.py` uzakta **404** (DB şifresi gitmedi) — doğrulandı. ⚠️ **Public'e ÇEVRİLMEZ:** `deploy/setup2.sh:100` düz metin `FIRMA_ADMIN_SIFRESI` ve `settings.py:24` gömülü geliştirme `SECRET_KEY`'i taşıyor. ⚠️ **`git push` PowerShell'den ÇALIŞMIYOR** ("Could not resolve host", DNS sağlamken; `gh` çalışıyor) — push **Git Bash**'ten yapılır, deploy komutlarıyla aynı kural. **Deploy yöntemi DEĞİŞMEDİ** (`git archive` + `scp`); canlı sunucu GitHub'dan haberdar değil |

### ⚠️ CANLIDAKİ VERİ GÖSTERMELİK

Kullanıcının 22 Tem'deki sözü: canlıdaki veri şu an **sunum amaçlı**. Gerçek
veriye geçildiğinde **kendisi haber verecek** ("artık veriler gerçek ve güvenlik
hat safhada olmalı"). O cümle duyulunca aşağıdaki kapı açılır.

**Gerçek veri kapısı — o an ZORUNLU olanlar:** Sentry (madde 4) ·
`/security-review` bir kez · yedeğin kullanıcı diskine indirilmesi ·
`SECRET_KEY` döndürülüp `local_settings.py`'ye taşınsın (şu an
`settings.py:24`'te gömülü, `django-insecure-` varsayılanı) ·
Gizlilik Politikası (D3) ·
**`/media/` yetkilendirmesi (aşağıda, 23 Tem'de bulundu)**.
G7'nin güvenlik yarısı ✅ **bitti** (`bc2e9e0`).

**✅ `/media/` AÇIĞI KAPANDI — C10, 28 Tem canlıda ve doğrulandı.**
Eskiden `urls.py:20` yüklenen tüm foto/videoyu hiçbir yetki kontrolü olmadan
sunuyordu. Artık karar **kaydın görünürlüğüne** bağlı (`views/kapsam.py:medya_erisebilir`)
ve baytları nginx gönderiyor (`X-Accel-Redirect`). Kanıt: daha önce anonim olarak
8.010.105 bayt inen fotoğraf şimdi **302 → /login/, 0 bayt**; `/korumali-medya/`
dışarıdan **404** (`internal`). Kiracı izolasyonu bedava geldi: sorgu aktif firma
veritabanında çalışır, başka firmanın dosyası bulunamaz.

**Sentry kullanıcının isteğiyle her oturumda hatırlatılır.**

### ⏸️ SIRADAKİ İŞ: ÖNCE C5 KARARI, SONRA G5 — düzenleme (şef + kısım şefi) (~1,5 saat)

23 Tem'de kullanıcı "önce hız" dedi ve C5 açıldı (aşağıda), **G5 duraklatıldı**.
Sonra "başka iPhone'da sorun yok" bulgusu geldi ve kullanıcı **"onay bekle"** dedi.
Yani şu an **hiçbir iş aktif değil** — C5 telefon testinin sonucunu bekliyor.
Telefon testi service worker'ı işaret ederse C5 küçülür ve G5'e dönülür.

**G9 (çoklu usta) BİTTİ ve CANLIDA** — 9 adım, 321 test, `/security-review` temiz,
23 Tem deploy edildi ve doğrulandı. G9 bilerek G5'ten önce yapıldı çünkü düzenleme
formunda usta seçimi var. Sıradaki iş G5.

**Canlıda gözle denenmedi:** G7, G6, G8, **G9** — dördü de canlıda, hiçbiri denenmedi.

### ⏸️ C5 — Yavaşlık incelemesi (23 Tem, ONAY BEKLİYOR, canlıya HİÇBİR ŞEY İNMEDİ)

Kullanıcı "uygulama 5-6 sn'de açılıyor, çıkış da yavaş" dedi. İnceleme yapıldı,
**hiçbir değişiklik uygulanmadı.**

**⚠️ Sonradan gelen bulgu — teşhis daraldı:** kullanıcı **başka bir iPhone'da denedi,
site anında açıldı.** Yani aşağıdaki eksikler o 5-6 saniyenin SEBEBİ değil. Sağlıklı
ağda site zaten hızlı (ölçüldü). Bunlar sebep değil **kırılganlık** — yavaş ağda acıyı
katlarlar, iyi ağda görünmezler. Tek cihazda olan yavaşlık cihaza bakmayı gerektirir.

**En güçlü şüpheli: service worker.** Uygulama PWA, kullanıcının telefonunda ana ekrana
eklenmiş; SW **her gezinmeyi** araya girip yakalıyor. Eski sürüm takılı kaldıysa hem
panelin hem çıkışın yavaş olmasını açıklar — ve "çıkış hiç sorgu yapmıyor ama yine de
yavaş" gözlemini ağ teorisinden **daha iyi** açıklar. Sonra: operatör/DNS/VPN, Safari
depolama durumu.

**Sıradaki ayrıştırma adımı (kullanıcı yapacak):** sorunlu telefonda ana ekrandaki
uygulamayı sil + Safari'de site verilerini temizle + tekrar gir.
→ Hızlandıysa **service worker**, çözüm kodda.
→ Hâlâ yavaşsa o telefonun **ağı**, o zaman aşağıdaki gzip/önbellek işi gerçekten
değerli olur (çünkü tam da yavaş ağda fark yaratır).

#### Ölçülenler (23 Tem, canlıdan — bunlar gerçek ve hâlâ geçerli)

| Ne | Sonuç |
|---|---|
| Kök sayfa HTML | 0,15 sn, gzip'li — **sunucu hızlı** |
| `styles.css` | 70 KB, **gzip YOK**, **Cache-Control YOK**, ETag yok |
| Font Awesome (cdnjs) | 102 KB CSS + 150 KB font, **dış sunucu**, render'ı bloke ediyor |
| Statikler | nginx değil **Django/gunicorn** sunuyor |

Toplam: her gezinmede ~322 KB, çoğu render-bloke, hiçbiri önbelleğe alınmıyor.

**Üç ayrı neden:**
1. nginx'in varsayılan `gzip_types` listesi yalnız `text/html` içerir → HTML sıkışıyor,
   CSS/JS sıkışmıyor. 70 KB → ~12 KB olurdu.
2. Statiklerde önbellek başlığı yok; üstelik URL'de `?v=` var ve sorgu dizisi olup
   `Cache-Control` göndermeyen adresleri tarayıcıların çoğu **hiç** önbelleğe almaz
   → her gezinmede yeniden iner.
3. Font Awesome dışarıdan: ayrı DNS+TLS, bizim kurallarımıza tabi değil, o sunucu
   yavaşlarsa uygulama açılmıyor. (`jsdelivr` = fancybox + chart.js, daha az kritik.)

Ayrıca: her statik dosya isteği TÜM middleware zincirinden geçiyor —
`SubdomainFirmaMiddleware` dahil, yani **dosya başına master DB'ye bir `Firma` sorgusu**,
sayfa başına ~5 kez.

#### Kararlaştırılan yaklaşım — nginx ayarı düzeltilir, o kadar

**⚠️ Bu bölüm bir kez YANLIŞ yazıldı, düzeltildi — eski hâline dönme.**

Yanlış anlaşılan şey tek bir sözcüktü. Kullanıcı "yama kabul etmiyoruz" dedi;
Claude bunu "sunucuda elle dosya düzenlenmez, depo kaynaktır" sanıp buraya
certbot'u yeniden yapılandıran ağır bir plan yazdı.

Kullanıcının **"yama" sözcüğüyle kastettiği "sorunun üstünü geçici olarak örten
çözüm"dü ve REDDETTİĞİ ŞEY BUDUR** — kalıcı çözüm istiyor. Sunucudaki bir
yapılandırma dosyasını düzenlemeye ise bir itirazı yok; kendi sözü:
*"yamadan kastın sorunu geçici kapatmak değilse yama sorun olmaz."*

nginx ayarını düzeltmek geçici bir çözüm DEĞİL, doğru katmandaki kalıcı
düzeltmedir — dosyalar sıkışmadan ve önbelleklenmeden gidiyor, ayar tam olarak
bunu düzelten yer.

Yani yapılacak iş sade: **canlıdaki nginx ayarına gzip_types + `/static/` ve
`/media/` için nginx servisi + önbellek başlıkları eklenir.**
**certbot'a ve SSL bloklarına DOKUNULMAZ** — `certonly --webroot`'a geçmek gerekmiyor.

**G5/G10b'ye etkisi sıfır. Uygulama koduna etkisi yok.**

**Neden Django tarafında çözmüyoruz:** `GZipMiddleware` + Django'dan önbellek başlığı
mümkündü (hepsi depoda, test edilebilir, sunucuya dokunmadan). Elendi — yanlış katman.
Asıl kusur 70 KB CSS'in bir Python worker'ından geçmesi; Django'ya sıkıştırma eklemek
bunu ucuzlatır, **ortadan kaldırmaz**. Statik dosya Python'a hiç uğramamalı.

#### ✅ 28 Tem — nginx yarısı CANLIYA İNDİ ve doğrulandı

Ön koşul çözüldü: canlı ayar dosyası okundu. **Teşhis kanıtlandı** —
`/etc/nginx/nginx.conf:46`'da `gzip on;` açıktı ama **`gzip_types` satırı yorumdaydı**
(satır 53, `#` ile kapalı); nginx'in varsayılanı yalnız `text/html`. HTML sıkışıyor,
CSS sıkışmıyordu. Site dosyasında da yalnız `location / { proxy_pass }` vardı —
her `.css`/`.png` isteği gunicorn'a gidiyordu.

Canlı dosya **temel alınıp üzerine eklendi** (şablon indirilmedi); `diff` ile
doğrulandı: yalnız ekleme, certbot'un SSL satırlarına dokunulmadı. Kurulum
yedek + `nginx -t` + hata halinde otomatik geri alma ile yapıldı, `reload` —
**kesinti yok**. Yedek: `sites-available/santiye.yedek-2026-07-28_1120`.

Ölçülen sonuç (`curl -I`, 302 yeterli sayılmadı — [[deploy-dogrulama]] dersi):

| | Önce | Sonra |
|---|---|---|
| `styles.css` | 69.755 bayt, gzip ❌, önbellek ❌ | **20.340 bayt**, `gzip` ✅, `max-age=2592000` ✅, `ETag` ✅ |
| İkon/manifest | önbellek ❌ | 30 gün ✅ |
| Sunan | Django/gunicorn | **nginx** |
| Kök / login | 75 / 92 ms | 52 / 80 ms |
| Django admin statiği | — | **200** (`try_files → @django` yedeği çalışıyor, `collectstatic` hâlâ gerekmiyor) |

**`alias` DEĞİL `root` kullanıldı** — `alias` + `try_files` nginx'te `$uri`'yi takma
ada göre çözmez ve sessizce yanlış dosyaya bakar.

**`/media/` bilerek nginx'e ALINMADI** (şablondan da çıkarıldı). Medya ileride Django
tarafında yetkilendirilecek; nginx doğrudan servis etseydi istek Django'ya hiç uğramaz
ve o güvenlik düzeltmesi **sessizce çalışmazdı**. Foto/video zaten sıkıştırılmış,
gzip'ten fayda görmez — kayıp yok.

**Küçük artık:** nginx varsayılan `gzip_comp_level` 1; seviye 5 ile `styles.css`
20.340 → ~14 KB olur. Yapılmadı, tek satır.

#### ✅ Font Awesome içeri alındı — 28 Tem CANLIDA (doğrulandı: 200 + gzip, `sw.js` **st-v8**)

Ölçüm: cdnjs **577 ms** (kendi sunucumuz 140 ms) ve **render'ı bloke eden** bir
stylesheet — "takılma/donma" hissini en iyi bu açıklıyor. Ayrıca cdnjs erişilemezse
uygulama ikonsuz açılıyordu.

- `static/vendor/fontawesome/` → `css/all.min.css` + `webfonts/` altında 4 woff2
  (solid, regular, brands, v4uyum). **Klasör düzeni bozulmamalı**: CSS fontlara
  `../webfonts/` ile ulaşır.
- `base.html:24` → cdnjs yerine `{% static_v %}`. Böylece A'daki gzip + 30 gün
  önbellek bu dosyaya da uygulanıyor.
- **Sıra önemliydi: A önce, B sonra.** Tersi geri gitme olurdu — cdnjs FA'yı gzip'li
  ve 1 yıl önbellekli veriyor; gzip/önbellek olmadan kendimize alsaydık 102 KB'ı her
  gezinmede ham gönderirdik.
- Şablonlarda **eski v4 stili ikon yok** (`class="fa fa-…"`), yalnız `fa-solid` (438)
  + `fa-regular` (14) → uyumsuzluk riski yok. `brands` hiç kullanılmıyor ama fontu
  yine de kondu (tarayıcı kullanılmayan fontu indirmez, ileride biri kullanırsa kırılmaz).
- `sw.js` `SURUM` → `st-v7` (sonra C7'de push.js değişince **`st-v8`** oldu; canlıdaki
  değer budur). Teknik olarak zorunlu değildi (yeni adres hiçbir
  önbellekte yok); **bilerek** yapıldı — sürüm artınca `activate` eski kabuk önbelleğini
  siler, bu da yavaşlığın 1 numaralı şüphelisi olan bayat SW'yi tüm cihazlarda
  temizlemenin en ucuz yolu.
- **O gün 328 test iki turda yeşildi; gün sonunda 371'e çıktı.**

**⚠️ Deploy `systemctl restart santiye` ister → uçuşan istekler düşer. Kullanıcı veri
girişindeyken YAPILMAZ; "dur" dediğinde inecek.**

#### Sonraki adımlar (henüz yapılmadı)

- **Diğer dış bağımlılıklar:** `fancybox` (kusur/CİMER detayı — sunumda gösterilecek
  fotoğraf galerisi!) ve `chart.js` (İş Analizi) hâlâ jsdelivr'dan geliyor.
- **`sw.js` gizli tuzağı:** `cache.match(istek, { ignoreSearch: true })` (satır ~51)
  `?v=` sorgu dizisini **yok sayıyor** → `static_v`'nin önbellek kırması SW üzerinden
  çalışmıyor. Dosyadaki "styles.css değiştiyse SÜRÜMÜ ARTIR" uyarısının gerçek sebebi
  bu. Tasarım tutarlı ama kırılgan: sürümü artırmayı unutan biri, değişikliğin
  kullanıcıya hiç ulaşmadığını fark etmez.
- **Sürümlemeyi her yere yay.** `?v=<mtime>` şu an yalnız `styles.css`, `push.js` ve
  FA'da; ikonlar sürümsüz. Hepsi geçirilirse önbellek 30 gün değil **1 yıl
  `immutable`** yapılabilir.
- **`gzip_comp_level 5`** — yukarıdaki küçük artık.
- **Deploy doğrulaması başlıklara baksın:** `curl -I` ile `Content-Encoding: gzip` ve
  `Cache-Control` görülmeli. 302 yetmez ([[deploy-dogrulama]] dersinin aynısı).

### 💾 Medya nesne depolamaya — ayrıntı (28 Tem, yalnız NOT, iş açılmadı)

Kullanıcı sordu, "şimdilik sadece eklensin" dedi. Bugün **sorun yok** (22 MB, 30 dosya,
disk %15). İleride kaçınılmaz olduğu için not düşülüyor.

**⚠️ ESKİ HÂLİ YANLIŞTI (28 Tem düzeltildi):** burada "fotoğraflar küçültülüyor
(~0,5 MB), sorun onlar değil" yazıyordu. **Yanlıştı** — `kucult()` yalnız personel
fotoğrafı ve şantiye kapağında çağrılıyordu; kusur/CİMER'deki 10 `ImageField`'in
**hiçbiri** küçültmeden geçmiyordu (sunucuda 8 MB'lık ham telefon fotoğrafı vardı).

**Bugünkü doğru durum (C8):** orijinal **BİLEREK** küçültülmüyor — kullanıcı kararı,
fotoğraf kanıttır, kalitesi düşmez. Hız, yanına üretilen **320 px liste türevinden**
geliyor (317 KB → 10 KB). Yani disk büyümesi fotoğraf tarafında da gerçek.

**Neden gelecek:** **Video sıkıştırılmıyor** (C12 iptal — kullanıcı kararı) ve dört
yerde var (kusur + CİMER × işe-başlama + onarım), üst sınır 200 MB. Bugün **video
sayısı 0**, yani sorun henüz doğmadı. Boş disk 47 GB.
**C13 ile yedek yükü azaldı:** medya artık günlük değil haftalık yedekleniyor
(önce 15 kopya duruyordu: 24 MB medyaya karşılık 330 MB yedek dizini).
**C11 uyarı koydu:** disk %60'ı geçince `SON_DURUM.txt`'nin 2. satırına yazılır.
Çözüm sırası kullanıcı kararı: **önce disk büyütme / depolama sunucusu**, nesne
depolama en son.

**Yan fayda:** bugün `MEDIA_ROOT` **tüm kiracılar için tek**. Nesne depolamada firma başına
ön ek/kova vermek kolay — DB-per-tenant felsefesiyle tutarlı hale gelir.

**⚠️ KARAR SIRASI — atlanırsa iş iki kez yapılır:** depolama kararı `/media/`
yetkilendirmesinin tasarımını belirler. Yerel diskte kalınırsa çözüm `X-Accel-Redirect`
(dosya nginx'in eriştiği diskte olmak zorunda); nesne depolamaya geçilirse çözüm
**presigned URL** — tamamen farklı kod. **Önce depolama, sonra yetkilendirme.**

**⚠️ KVKK:** fotoğraflarda daire adresi, hak sahibi adı, telefon var — kişisel veri.
AWS'nin en yakın bölgesi Frankfurt (yurt dışı). TOKİ ile çalışan bir sistemde bu teknik
değil **hukuki** karardır; Türkiye'de veri merkezi olan sağlayıcı bu riski kaldırır.
Karar verilmeden önce sorulmalı.

**Ucuz ara yol:** Django'nun `Storage` API'si ile depolama katmanı soyutlanırsa kod
`default_storage` üzerinden konuşur, arkasında ne olduğunu bilmez. Bugün yerel diskte
kalınır, taşınma günü tek katman değişir.

---

### Deploy komutları (referans — 22 Tem akşamı çalıştı)

Migration varsa `tum_firmalar_migrate` şart — o komut default + master + tüm firma
veritabanlarını tek seferde günceller.

Claude'un deploy komutu izin sınıflandırıcısınca **bloklanır**; kullanıcı `!` ile
kendi çalıştırır ve **o satır PowerShell DEĞİL, Git Bash'tir**.

```
cd /c/santiye_takip && git archive HEAD -o /tmp/santiye_head.tar && scp -i ~/.ssh/santiye_vds /tmp/santiye_head.tar root@185.22.184.182:/tmp/santiye_head.tar
```
```
ssh -i ~/.ssh/santiye_vds root@185.22.184.182 "cd /opt/santiye && tar -xf /tmp/santiye_head.tar && chown -R santiye:santiye /opt/santiye && runuser -u santiye -- venv/bin/python manage.py tum_firmalar_migrate && systemctl restart santiye && systemctl is-active santiye"
```
```
curl -s -o /dev/null -w "%{http_code}\n" https://intek.projeys.com/
```

Beklenen: `active` ve `302`.

**Gözle bakılacak (G7):** usta hesabıyla gir —
panelde metrik kartları, CİMER şeridi ve filtreler görünmemeli, kendi işleri
listede durmalı, Excel/PDF butonları olmamalı. Şef hesabında hepsi yerinde
olmalı.

---

## Nasıl okunur

- **ŞİMDİ** — canlı teste çıkmadan önce bitmesi gerekenler.
- **G / T serisi** — 22 Tem akşamı kullanıcıyla kararlaştırılan yeni işler.
- **ERTELENDİ** — doğru işler, ama bugün getirisi düşük. **Silinmediler.**

**NUMARALAR SABİTTİR.** Bir iş bitince numarası boşalır, kalanlar KAYDIRILMAZ.
Bir kez yeniden numaralandırıldı ve kullanıcının takip ettiği numaralar değişti
("5'i yaptın ama 4 nerede?"). Numara bir kimliktir, sıra değil.

---

# ŞİMDİ — canlı testten önce

| No | İş | Durum |
|---|---|---|
| 1 | Yedeğin geri yüklendiğini kanıtla | ✅ Bitti — canlıda |
| 2 | Yedeği kim tetikliyor, bul | ✅ Bitti — canlıda |
| 3 | Uzak depo (private GitHub) | ✅ **Bitti — 29 Tem** `yusufbarlas/projeys-santiye-takip` (private) |
| 4 | Sentry (hata izleme) | ⏸️ ERTELENDİ — kullanıcı erteledi |
| 5 | Arama sunucuya | ✅ Bitti — canlıda |
| 6 | Excel'de şişen hücreler | ✅ Bitti — canlıda |
| 7 | PDF/Excel'de fotoğraf | ✅ Bitti — canlıda |
| 8 | DEPLOY | ✅ Bitti — 22 Tem gecesi (`cb989fc` canlıda) |

---

# G / T serisi — 22 Tem akşamı kararlaştırıldı

## Bitenler (bu oturumda)

| # | İş | Commit |
|---|---|---|
| G1 | Şantiye seçimi zorunlu (kusur + CİMER + görev atama) | `49ed78f` |
| G2a | Kayıt açarken fotoğraf zorunlu DEĞİL (isteyen yükler) | `49ed78f` |
| G2b | Usta işi bitirirken foto, video ya da ikisi birden | `49ed78f` |
| G3 | Platform girişindeki "telefon klavyesi…" yazısı | Zaten `6d6a0dc`'de düzelmiş, canlıda |
| G4 | Panel + CİMER listesinde **ilk giren en üstte** (F1) | `097436a` |
| T1 | 642 ölü import silindi | `fab886c` |
| T2 | ~425 satır kopya CSS `styles.css`'e taşındı | `fab886c` |
| T3 | İkiz ayrışma koruması (test) | `fab886c` |
| G10a | **Kanamayı durdur** — red artık kanıt silmiyor, turlar korunuyor | aşağıda |
| G7 | Usta ekranı sadeleşti + dışa aktarım saha çalışanına kapandı | aşağıda |
| G6 | Kayıt silme (onaylı, gerçek silme, dosyalar da gider) | aşağıda |
| G8 | Aynı konuma tekrar giriş uyarısı (uyarır, engellemez) | `164ec04` |
| G9 | Bir göreve çoklu usta (9 adım, **canlıda** — 23 Tem, migration'lı) | `94d8f13`→`7f34115` |

### G6 nasıl çözüldü (canlıda)

Yetki **koda sabit yazılmadı**: `SantiyeRolu.can_delete_defect` alanı eklendi,
rol ekranından açılıp kapanıyor. Tohumlarda yalnız **Şantiye Şefi**'nde açık
(+ yönetici her zaman) — kullanıcı kararı.

- `views/ortak.py:kayit_sil_akisi()` — yetki + şantiye izolasyonu + dosya
  temizliği tek yerde; `kusur_sil` ve `cimer_sil` ince sarmalayıcı.
- **GET onay ekranı gösterir, POST siler.** Onay ekranı kaydın başlığını ve
  konumunu yazdırır, "bu işlem geri alınamaz" der.
- **Dosyalar diskten de gider.** `_medyalari_sil()` satırlardan ÖNCE çağrılır —
  sonra çağrılsaydı CASCADE ilişkileri boşaltmış olurdu ve dosyalar öksüz
  kalırdı (G10a'da düzeltilen sorunun aynısı silme tarafından geri gelirdi).
- Ortak şablonlar: `kayit_sil_onay.html`, `_sil_butonu.html` (ikizler tek kopya).
- `silebilir_mi()` butonu, `kayit_sil_akisi()` silmeyi AYNI koşuldan karar verir;
  ayrışsalardı kullanıcı görünen bir butona basıp yetkisizlik hatası alırdı.
- 9 yeni test: `tests/test_silme.py` (GET'in silmemesi ve dosya temizliği dahil).

`_dosyayi_sil` / `_medyalari_sil` `views/santiye.py`'den `views/ortak.py`'ye
taşındı — artık iki silme yolu (şantiye silme, kayıt silme) aynı kopyayı kullanıyor.

### G7 nasıl çözüldü (canlıda)

`views/kapsam.py`'ye iki yardımcı: **`yalnizca_kendi_isleri(user)`** (rol adına
değil yetkiye bakar — `gorunur_kusurlar`'daki `assigned_to=user` dalıyla aynı
koşul) ve **`disa_aktarabilir(user)`**, artı `DisaAktarimMixin`.

- Panelde saha çalışanına metrik kartları, CİMER sayaç şeridi, ada ve durum
  filtreleri gösterilmez. **İşleri listede kalır** (CİMER işleri dahil) —
  bildirimi kaçıran usta işini oradan bulmalı.
- Excel/CSV/PDF/yazdırma **sunucuda da** kapalı: `kusur_export_csv`,
  `is_arsivi_excel`, `is_arsivi_pdf` → 403; `kusur_rapor`, `is_arsivi_yazdir`
  → yönlendirme. Buton gizlemek tek başına koruma sayılmadı.
- 6 yeni test: `tests/test_usta_ekrani.py`.

**Yol boyunca çıkan iki sessiz hata (ikisini de testler yakaladı):**
1. `KusurRaporView`'da `DisaAktarimMixin`, `KusurEkraniMixin`'den SONRA
   yazılmıştı. İkisi de `UserPassesTestMixin` ve Django yalnız MRO'daki **ilk**
   `test_func`'ı çalıştırır — denetim hiç çalışmıyordu, usta raporu açabiliyordu.
2. Panel testi `cimer-serit` **sınıf adını** arıyordu; o ad şablonun kendi
   `<style>` bloğunda da geçtiği için blok gizlenmiş olmasına rağmen eşleşiyordu.
   Kontroller artık görünen metne bakıyor.

**Bulgu:** "usta panelde göremediğini indirebiliyor" açığı zaten kapalıymış —
dışa aktarma uçları `gorunur_kusurlar` kullanıyordu. G7'de değişen politikaydı:
usta artık **kendi işini bile** indiremez. Kapsam testleri bu yüzden dışa
aktarabilen en dar rollere (kısım şefi / şantiye şefi) taşındı; korunan hata
sınıfı aynı kaldı.

### G10a nasıl çözüldü (canlıda)

Red işlemi `onarim_gorselleri` / `kontrol_gorselleri` satırlarını siliyor,
`kapanis_notu`'nu boşaltıyordu. Artık **hiçbir şey silinmez**:

- `Kusur.revizyon_no` / `CimerSikayet.revizyon_no` — her redde bir artar
- 4 medya modelinde `revizyon` damgası — hangi turda yüklendiği kalıcı
- `KusurGecmisi.kapanis_notu` — ustanın o turdaki notu redde geçmişe kopyalanır
- Detay ekranında galeri yalnız güncel turu gösterir; eskiler
  **"Önceki Denemeler"** bloğunda açılır (`templates/_onceki_turlar.html`,
  kusur + CİMER **ortak** parça)
- `views/ortak.py:_revizyon_baglami()` — tur ayrımı tek yerde, ikizler ortak kullanır
- 5 regresyon testi: `tests/test_red_kanit.py`

Eski `completed_image` alanına dokunulmadı (geriye dönük uyumluluk); şablonda
artık yalnız hiç red almamış kayıtlarda yedek olarak gösteriliyor.

## Sıradakiler

Sıra 22 Tem gecesi kullanıcıyla kararlaştırıldı ve **onaylandı**:

| # | İş | Süre | Not |
|---|---|---|---|
| **G5** | Düzenleme (şef + kısım şefi) | 1,5 saat | ⬅️ **sıradaki** — formda usta seçimi var, G9 önce bitti |
| **G10b** | Tam zaman tüneli (forum geçmişi) | 3–4 saat | en son, additive |

**G9 bitti** (aşağıda). Kalan kısıt yok; G5 → G10b sırası önerilir.

---

### G7 — Usta ekranı (kullanıcının 2 + 3 numaralı isteği)

Usta panelinde **metrik kartları, durum filtre şeridi, ada filtresi, CİMER
şeridi ve Excel/PDF butonları** kalkar; geriye kendi işlerinin listesi kalır
(bildirimi kaçırırsa işini bulacak bir yere ihtiyacı var).

Excel/PDF **sadece gizlenmez, sunucuda da kapatılır** — gizli buton adresi elle
yazılabilir; panelde görünmeyen veriyi dosya olarak indirebilmek bu projede
yaşanmış bir güvenlik hatasıdır.

**AÇIK SORU:** ustaya atanmış CİMER işleri kendi listesinde kalmaya devam edecek
(yalnız sayaç kalkıyor). Kullanıcıya soruldu, cevap alınmadı.

### G8 — Aynı konuma tekrar giriş uyarısı (kullanıcının 4 numaralı isteği)

Aynı ada-blok-daire-mahal'e yeni kayıt açılırken **uyarır, engellemez**:
"daha önce bu iş için şu ustalar gitti" der, eski kayıtları bağlantıyla listeler,
"Yine de kaydet" sunar. Hem kusur bildirmede hem görev atamada çalışır.
**Kapsam: aynı konumdaki TÜM kayıtlar, kapananlar dahil** (kullanıcı seçti).

### G8 nasıl çözüldü ✅ (`164ec04`, canlıda)

- `views/ortak.py`: `ayni_konum_kayitlari()` + `tekrar_uyarisi_gerek()` +
  `TekrarUyarisiMixin` — mantık tek yerde, kusur ekleme ve görev atama ortak kullanır
- **Görünürlükten geçer** (`gorunur_kusurlar` / `gorunur_cimerler`): kullanıcı
  panelde göremediği bir kaydın varlığını uyarıdan öğrenemez — test korur
- `templates/_tekrar_uyarisi.html` ikizler için tek parça. Uyarı varken asıl
  kaydet düğmesi gizlenir; ikisi birden dururken hangisinin ne yaptığı belirsiz olurdu
- **Bilinen sınır:** tarayıcı dosya alanını yeniden dolduramaz — uyarıdan sonraki
  gönderimde seçili fotoğraf boş gider. Sessiz kayıp olmasın diye uyarı bunu yazıyor
  (kullanıcı bu çözümü seçti; dosyayı saklayıp geri bağlamak ~45 dk'lık ayrı iş)
- 9 test: `tests/test_tekrar_uyarisi.py`

**Yol boyunca çıkan hata:** fotoğraf notu ilk yazılışında **çok satırlı `{# #}`**
yorumuydu — Django'da öyle bir yorum yoktur, metin sayfaya basılır. `test_yapi.py`
yakaladı (aynı hata `6d6a0dc`'de de yaşanmıştı). `{% comment %}`'e çevrildi.

**Süreç dersi:** ikinci tur "kırmızı" çıktı ve bir an kırılganlık sanıldı — değildi.
Koşu sürerken şablon düzenlenmişti, test diskteki yeni hali okudu. **Tam tur koşarken
dosyaya dokunma**, yoksa sonuç yorumlanamaz hale gelir.

### G10b — Tam zaman tüneli (kullanıcının en büyük isteği)

Hiçbir fotoğraf, video, not, açıklama veya cevap **asla silinmez**. Her onay/ret/
düzeltme kendi notunu ve materyalini taşır; kusur kaydının altında ilk tespitten
son cevaba kadar her şey **forum/sohbet gibi kronolojik** listelenir.

Temel var: `KusurGecmisi` zaten omurga (defect FK + changed_by + created_at +
gerekçe, kronolojik). Üzerine one-to-many medya modeli gelecek.

**Sesli not İSTENMEDİ** — kullanıcı bunu talep etmediğini belirtti, kapsam dışı.
**Geçmişte silinmiş veriler önemsiz** — test verisiydi, kurtarma denenmeyecek.

### G9 — Çoklu usta (kullanıcının 1 numaralı isteği)

Kullanıcı kararları:
- **"Biri bitirince yeter"** — ilk bitiren kaydı kısım şefine gönderir
- **Aynı kısım şefine bağlı ustalar birlikte atanır** — sistem farklı kısım
  şeflerine bağlı ustaların aynı göreve atanmasına izin vermez, atama ekranında uyarır

Bu iki karar akışı ve onay merciini büyük ölçüde koruduğu için işin riski
başlangıçta sanılandan düşük.

### G5 / G6 — Düzenleme ve silme

Kullanıcı kararları:
- **Düzenleme:** şantiye şefi + kısım şefi + admin
- **Silme:** yalnız şantiye şefi + admin
- **Gerçek silme** (yumuşak silme değil), onay ekranıyla — kaydın başlığı
  yazdırılacak ve "bu işlem geri alınamaz" denecek
- **Düzenleme sınırı:** yalnız usta işe başlamadan önce (`PENDING_ASSIGN` / `OPEN`)
- Yetkiler koda sabit yazılmaz, rol alanı olarak eklenir (`can_edit_defect`,
  `can_delete_defect`) — rol ekranından açılıp kapanır

**Bilerek G9'dan SONRA:** düzenleme formunda usta seçimi var; çoklu usta önce
gelirse form bir kez doğru yapılır, iki kez değil.

---

# ERTELENDİ — unutulmadı, sırası gelmedi

| İş | Ne zaman geri gelir |
|---|---|
| **4. Sentry (hata izleme)** | Kullanıcı erteledi (22 Tem): "çok acil değilse sonra". Tek başına bitirilemez — sentry.io'da hesap açıp DSN alınması gerek. **Canlı test başlamadan önce yapılması en mantıklısı** |
| **CI — GitHub Actions** | Uzak repo kurulduktan sonra |
| **PostgreSQL yavaş sorgu logu** | Canlı testte "yavaş" şikayeti gelirse |
| **django-debug-toolbar** | Bir sonraki büyük ekran/sorgu işinden önce |
| **Coverage ölçümü** | CI kurulduğunda |
| **Pre-commit hook** (`ruff` + hızlı testler) | CI'dan sonra |
| **Staging ortamı** | Firma sayısı artınca |
| **`/security-review` bir kez** | İkinci firma açılmadan önce |
| **İş Analizi bellek tavanı (C2)** | **İkinci büyük firmadan önce — bu bir söz** |
| **Ölçek varsayımları ölçülmedi (C3)** | 5. firmaya yaklaşırken |
| **Şablon bölme (C4)** | Kalan: `is_analizi.html` 975 satır (440 CSS + 217 JS). Detay şablonları T2'de çözüldü |
| **CLAUDE.md güncellemesi** | Sonraki mimari iş öncesi. **forms/ paketi eklendi, CLAUDE.md hâlâ tek `forms.py` anlatıyor** |
| **PWA adı firma başına (D4)** | İkinci firmadan önce |
| **Ada benzersizliği regresyon testi (D5)** | İkinci şantiye açılmadan önce |
| **Demo talebi bildirimi (D2)** | Vitrin yayına girince |
| **Vitrin metinleri ve logo (D1)** | Yayın öncesi |
| **Gizlilik Politikası / Kullanım Şartları (D3)** | **İkinci firmadan para alınmadan önce** |

---

# Kullanıcının yapacakları

- **CANLIDA GÖZLE BAK** — G7 + G6 + G8 + G9 canlıda, hiçbiri denenmedi:
  - **G9:** göreve birden fazla usta ata (aynı kısım şefine bağlı olmalı, değilse
    uyarmalı) → ustalardan **biri** bitirince kayıt kısım şefine gitmeli; açık
    görevde sonradan usta ekle/çıkar çalışmalı; liste ve dosya çıktılarında
    usta adlarının hepsi görünmeli
  - **G8:** aynı ada-blok-daire-mahal'e ikinci kayıt aç → uyarı çıkmalı, eski
    kayıtlar bağlantılı listelenmeli, fotoğraf notu görünmeli, "Yine de kaydet" geçmeli
  - **G7:** usta hesabıyla gir → metrik kartları, CİMER şeridi, filtreler,
    Excel/PDF butonları **olmamalı**; kendi işleri listede durmalı. Şefte hepsi yerinde
  - **G6:** şef hesabıyla kayıt sil → onay ekranında başlık + konum yazmalı
- **Telefon**: `intek.projeys.com` → ana ekrana ekle → bildirim iznini yeniden ver
- **VS Code**: Reload Window, PostgreSQL eklentisine şifre gir
- **Yedeği kendi bilgisayarına indir** — yedekler yalnızca sunucunun diskinde.
  Canlı test başlamadan önce bir kez, sonra ayda bir. **Git Bash**:
  ```
  mkdir -p /c/Users/yusuf/projeys_yedek && cd /c/Users/yusuf/projeys_yedek && \
  scp -i ~/.ssh/santiye_vds "root@185.22.184.182:/opt/backups/*_$(date +%F)_*.gz" . && ls -la
  ```
  Sağlamlık kontrolü:
  `cd /c/Users/yusuf/projeys_yedek && for f in *.gz; do gzip -t "$f" && echo "OK $f" || echo "BOZUK $f"; done`
- **Yönetim paneli**: `projeys.com/yonetim/` adresini yer imine ekle

---

# Kapalı — dokunulmayacak

- **SSL, Cloudflare, wildcard**: kullanıcı kapattı. Normal sertifika 19 Eki 2026'ya
  kadar geçerli, otomatik yenilenir. **Kullanıcı açmadıkça bir daha önerilmeyecek.**
- **`kusur.py` ↔ `cimer.py` birleştirmesi**: ÖNERİLMEDİ ve yapılmayacak. İkizlik
  bilinçli bir karar; birleştirmek iki iş alanını birbirine kilitler ve CİMER'e
  özgü olanı (resmi süre, hak sahibi, tutanak) her yerde özel duruma çevirir.
  Bunun yerine **ayrışma teste bağlandı** (T3, `tests/test_yapi.py`).
- **Sesli not**: kullanıcı istemedi.
- Ayrı konular: web push iOS · geofence.

---

## Kullanabileceğimiz hazır araçlar (Claude Code komutları)

| Komut | Ne yapar | Ne zaman |
|---|---|---|
| **`/security-review`** | Değişiklikleri güvenlik gözüyle tarar | Görünürlük/izolasyon kodu değiştiğinde |
| **`/code-review`** | Çalışma dizinindeki değişiklikleri inceler | Her büyük değişiklikten sonra |
| **`/code-review ultra`** | Çok ajanlı derin inceleme (bulutta, ücretli, **kullanıcı** tetikler) | Büyük refactor'lardan sonra |
| **`/simplify`** | Değişen kodu sadeleştirir | Refactor sonrası temizlik |
| **`/schedule`** | Zamanlanmış bulut görevi kurar | "Her hafta yedeği geri yükle ve doğrula" |
| **`/fewer-permission-prompts`** | Sık kullanılan güvenli komutları izin listesine ekler | Aynı izinleri her oturum onaylamayı bırakmak için |

---

## Kapananlar (22 Tem 2026)

| Commit | İş |
|---|---|
| `b6dee63` | Mobilde Çıkış Yap'a inilemiyordu + telefon klavyesi kullanıcı adını büyütüyordu |
| `39a578c` | Giriş denemelerine kaba kuvvet sınırı |
| `bf176e6` | İş Analizi N+1: ~12.000 sorgu → 28 |
| `527a031` | Panel, arşiv ve CİMER listesine sayfalama |
| `d959e15` | Sorgu desenlerine göre 13 indeks |
| `a2f5aa3` | Aynı adlı adalar farklı şantiyelerde birleşiyordu |
| `a2663fb` | `views.py` (3283) ve `tests.py` (2979) modüllere bölündü |
| `b1f2b9a` | Yedek: geri yükleme kanıtlandı · sessiz başarısızlık kapatıldı |
| `6d6a0dc` | Arama sunucuya taşındı (C1) + çok satırlı `{# #}` yorumu hatası |
| `300b497` | Excel satır yükseklikleri · arşiv PDF'ine fotoğraflar |
| `49ed78f` | G1 + G2a + G2b (şantiye zorunlu, foto serbest, ustaya video) |
| `097436a` | G4 — panel ve CİMER'de ilk giren en üstte |
| `fab886c` | T1 + T2 + T3 (ölü importlar, kopya CSS, ikiz koruması) |
| `bc2e9e0` | G7 — usta ekranı sadeleşti, dışa aktarım saha çalışanına kapandı |
| `4b935a2` | G6 — kayıt silme (onaylı, gerçek silme, dosyalar da gider) |
| `164ec04` | G8 — aynı konuma tekrar giriş uyarısı |
| `94d8f13`→`7f34115` | **G9 — bir göreve çoklu usta (9 adım, 23 Tem canlıda)** |

## Kapananlar (28 Temmuz 2026 — performans + güvenlik günü)

| Commit | İş |
|---|---|
| `7e03746` | **C6** ölçüm kaydı (nginx `$request_time` + gunicorn `--access-logfile`) · **C7** gthread 3→12 eşzamanlı, `proxy_request_buffering on`, push.js sayfa başına POST atmayı bıraktı |
| `e4d8a4d` | **C10** `/media/` yetkilendirme (X-Accel) · **C11** disk uyarısı · **C13** medya yedeği haftalık |
| `f6788c7` `86c1ae8` | **C8** görsel türevleri — orijinal korunur; `turevleri_uret` komutu (firma alias'ı kaydı düzeltmesi dahil) |
| `4e2038e` | C8: `goster` türevi kaldırıldı (müşterisi yoktu ve **orijinalden büyük çıkıyordu**) + boyut koruması |
| `d16184f` | **C15** arka plan iş parçacığı **yanlış veritabanına yazıyordu** — `tenant.arkaplan_calistir` |
| `05d5df0` | **C14** Görev Ata N+1 — kişi başına 5 sorgu kaldırıldı (87→31, kişi sayısıyla büyümüyor) |

**28 Tem'in dersi bir öncekiyle aynı sınıftan:** bulunan hataların hepsi *sessiz*di.
Türev üretimi hiç çalışmıyordu (`ContentFile(name=None)` → `AttributeError` → `except`
yutuyor), "küçültme" fotoğrafı **büyütüyordu**, arka plan iş parçacığı **yanlış
veritabanını** siliyordu, `turevleri_uret --firma` alias'ı kaydetmediği için düşecekti.
Hiçbiri çökmüyor, hiçbiri hata vermiyordu.

**Ve asıl ders: ÖNCE ÖLÇÜM.** C6 ilk iş yapıldığı için C14'ün teşhisi tahmin değil
kanıt oldu (`sure == upstream` → sorun ağda değil Django'da). Testin diş taşıdığı da
kanıtlandı: prefetch geçici kaldırılıp koşuldu, kırmızı yandı (87 not less than 40).

**Öğrenilen desen:** bulunan hataların neredeyse hepsi *sessiz*di — çökmüyor, hata
vermiyor, sadece yanlış sonuç veriyorlardı. `distinct()` çalışmıyordu, kapanış zamanı
iki türlü hesaplanıyordu, 41 test toplanmıyordu ama ekranda "OK" yazıyordu, şantiye
seçilmeden kayıt başka şantiyeye düşüyordu, iki ikiz şablon aynı bileşeni farklı
gösteriyordu. Bu yüzden eklenen testler tek tek hataları değil, **hata sınıflarını**
kapatır.
