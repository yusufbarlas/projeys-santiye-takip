# Şantiye Takip

Çok-şantiyeli **imalat kusuru / eksik takip**, **CİMER şikayet yönetimi** ve **usta puantaj (mesai/mola)** sistemi. Django 5.0 tabanlı, koyu/açık temalı web uygulaması.

---

## 1. Hızlı Başlangıç

En kolay yol: proje klasöründeki **`baslat.bat`** dosyasına çift tıkla. Otomatik olarak:
1. Django kurulu değilse bağımlılıkları kurar (ilk çalıştırma)
2. Veritabanını günceller (`migrate`)
3. Rolleri ve kullanıcıları hazırlar (`kurulum`)
4. Tarayıcıyı açar ve sunucuyu başlatır → **http://127.0.0.1:8000/**

Terminalden çalıştırmak istersen:
```powershell
cd C:\Users\yusuf\OneDrive\Desktop\santiye_takip
python manage.py runserver
```

Durdurmak için sunucu penceresinde **CTRL+C**. Tarayıcıda değişiklik görünmezse **Ctrl+F5** (hard refresh).

---

## 2. Kullanıcılar

İlk kurulumda oluşturulan demo hesaplar — **şifre hepsinde: `Santiye123!`**

| Kullanıcı | Rol | Ne yapar |
|-----------|-----|----------|
| `admin` | Yönetici (superuser) | Her şeyi görür/yönetir, şantiye açar, şef atar, `/admin/` paneli |
| `sef` | Şantiye Şefi | Kendi şantiye(ler)ini yönetir, kusur açar, onaylar, puantaj onaylar |
| `kisim` | Kısım Şefi | Kendi ustalarını denetler |
| `usta` | Taşeron Usta | Kendine atanan işleri yapar, puantaj girer |
| `personel` | Personel | Usta dışı saha personeli; atanan işi yapar, puantaj girer |
| `toki` | TOKİ Yetkilisi | **Denetçi:** tüm şantiyeleri görür, sorun/CİMER bildirir, takip eder; onay/red yetkisi |
| `ubm` | UBM Yetkilisi | **Denetçi:** tüm şantiyeleri görür, sorun/CİMER bildirir, takip eder; onay/red yetkisi |

> Yeni kullanıcı: **Ekip Yönetimi** ekranından (şef/admin) veya `/admin/` panelinden eklenir.

---

## 3. Özellikler

### 3.1. Çok-şantiyeli yapı (veri izolasyonu)
- **Admin** yeni şantiye oluşturur ve her şantiyeye bir veya **birden fazla şef** atar.
- Bir **şef birden fazla şantiyenin** şefi olabilir (çok-çok ilişki).
- Herkes **yalnızca kendi şantiyesini** görür; admin tümünü görür (üstteki seçiciyle bir şantiyeye odaklanabilir).
- Kusur/CİMER oluşturulunca ilgili şantiyeye otomatik bağlanır.

### 3.1.1. Aynı kişi birden fazla şantiyede (ikinci hesap AÇMAYIN)
- Bir usta/şef **birden fazla şantiyede** çalışabilir. İkinci bir kullanıcı hesabı açmaya **gerek yoktur**.
- **Şantiye Yönetimi → şantiye adına tıkla** → şantiye detay sayfası açılır:
  - Personel rol başlıklarına göre listelenir (Şantiye Şefleri / Kısım Şefleri / Taşeron Ustalar / Diğer), **ad + telefon + e-posta** ile birlikte.
  - Alttaki **"Mevcut Personeli Bu Şantiyeye Ata"** panelinden, kişi başka şantiyede çalışıyor olsa bile **tek tuşla "Ata"** denir; kişi **ek olarak** bu şantiyeye bağlanır, eskisinden kopmaz.
  - "Çıkar" butonu kişiyi yalnızca o şantiyeden çıkarır (hesabı silmez).
- **Birincil şantiye:** kişinin yeni puantaj/kayıtlarının varsayılan olarak açıldığı şantiye. Şantiye detayında "Birincil" rozetiyle görünür.
- Çoklu şantiyedeki kişi **tek hesapla** bağlı olduğu tüm şantiyelerin işlerini ve bildirimlerini görür.

### 3.1.2. İşten ayrılan personel
- Ekip Yönetimi (veya şantiye detayı) → **"İşten Ayrıldı"** butonu → neden (İstifa / İşten Çıkarıldı / Sözleşme Bitti / Diğer) + açıklama.
- Bu işlem: hesabı **kapatır** (kişi bir daha **giriş yapamaz**), şantiye bağlarını koparır, açık mesaisini otomatik paydos eder ve kişiyi **Ayrılan Personel** arşivine kaydeder.
- **İş geçmişi (kusur / CİMER / puantaj) korunur.** Kişi gerçekten silinmez — çünkü `Kusur.assigned_to` CASCADE olduğundan gerçek silme, o kişinin tüm iş kayıtlarını da yok ederdi.
- **Ayrılan Personel** ekranı (yan menü): ad, telefon, rol, çalıştığı şantiyeler, ayrılma nedeni/tarihi, işlemi yapan yönetici. Gerekirse **"İşe İade"** ile hesap yeniden açılır.
- Bu ekranların tümü **yalnızca yöneticiye** açıktır.

### 3.2. Kusur (imalat eksiği) takibi
Durum akışı: **Açık → Kısım Şefi Kontrolünde → Şantiye Şefi Onayında → Kapatıldı**
- Şef kusur açar (fotoğraflı), ustaya atar.
- Usta tamamlanma fotoğrafı yükler → kısım şefi kontrol eder → şantiye şefi kapatır.
- Ada / Blok / Daire-Mahal **serbest metin** (her şantiyede farklı olabilir).

### 3.3. CİMER şikayet yönetimi
Resmi CİMER başvuruları için ayrı modül; benzer onay akışı + kapatıldığında **tutanak (yazdırılabilir)** çıktısı.

### 3.4. Puantaj (mesai / mola takibi)
- **Usta ekranı (Puantajım):** `İşe Başla → Mola Ver → Devam Et → Paydos` butonları, canlı çalışma/mola süresi.
- Paydosta kayıt **şef onayına** düşer (Onay Bekliyor).
- **Şef/Admin (Puantaj Onay):** kimin ne kadar çalıştığını/mola verdiğini görür, **onaylar veya reddeder** (gerekçeyle).

### 3.5. Dışa aktarma
- **Gerçek Excel (`.xlsx`):** Ayrılan personel raporu (3 sekmeli) ve İş Arşivi — biçimli, çift tıkla açılır. Başlık satırı sabit + filtre okları; uzun metinler hücre içinde kaydırılır (yandaki hücreye taşmaz); sayılar gerçek sayı olarak yazılır (Excel'de toplanabilir).
- **Gerçek PDF:** Ayrılan personel raporu (ayrıntılı) ve İş Arşivi — tek tıkla iner, imza alanlı.
- **CSV + Yazdır:** Kusur ve puantaj listeleri (Dashboard / Puantaj Onay), yazdırılabilir rapor sayfaları.
- PDF'lerde Türkçe karakter sorunu yoktur (gömülü font — bkz. Teknik Notlar).

### 3.6. Şantiye sekmeleri (çoklu şantiyede çalışanlar için)
Birden fazla şantiyede çalışan usta veya şef, panelde **sekmelerle** şantiyeler arasında geçiş yapar
(`Tüm Şantiyeler | rams2 | rams3`). Tek şantiyedekilere sekme gösterilmez. Kişi yalnızca **kendi**
şantiyelerinin sekmesini görür; URL'den başka şantiye zorlanamaz.

### 3.7. Süreli atama (görev bitiş tarihi)
- Şantiye detayında personeli atarken isteğe bağlı **"Görev Bitişi"** tarihi girilir (boş = süresiz).
- Süre dolunca kişi **otomatik çıkarılmaz**: yöneticiye bildirim gider, yan menüdeki **Atama Süreleri**
  ekranında onay bekler. Yönetici **Kaldır / Uzat / Süresiz Yap** seçeneklerinden birini seçer.
- "Kaldır" kişiyi yalnızca o şantiyeden çıkarır — hesabı kapatılmaz, diğer şantiyeleri korunur.

### 3.8. İş Arşivi (tamamlanmış işler)
- Yan menüdeki **İş Arşivi**: kapatılmış kusurlar + çözülmüş CİMER şikayetleri bir arada.
- Filtreler: şantiye, ada, işi yapan, tür, tarih aralığı + canlı arama.
- **Yazdır / Excel / PDF** çıktısı alınabilir (uygulanan filtreler çıktıya da yansır).
- Kapsam: admin tümünü, şef kendi şantiyelerini, usta yalnızca kendi tamamladığı işleri görür.

### 3.9. İş Analizi
Grafikler (Chart.js): ada yoğunluğu, aylık trend, usta performansı/hızı, proje sağlık skoru, liderlik tablosu. Şantiyeye göre filtrelenir.

### 3.10. Django Admin paneli (`/admin/`)
`admin` hesabıyla tüm kayıtları (kullanıcı, şantiye, kusur, CİMER, puantaj/mola, atama süresi, ayrılan personel) **listeler, filtreler, düzenler, siler**.

### 3.11. Arayüz
- **İnşaat kurumsal tema:** koyu antrasit zemin + **baret sarısı (amber)** vurgu. Düz opak yüzeyler, keskin kenarlar, az gölge. (Eski camsı/neon tasarım kaldırıldı.)
- **Daraltılabilir yan menü:** başlıktaki `«` butonuyla menü ikon moduna küçülür; ikonun üstüne gelince isim baloncuğu çıkar. Tercih tarayıcıda hatırlanır.
- **Açık/Koyu tema** geçişi (menü altındaki buton, tercih hatırlanır).
- **Mobilde** listeler otomatik **kartlara** dönüşür; menü tam ekran açılır.
- Her listede **canlı arama/filtre** kutusu.

### 3.12. Görseller ve hareket
- **Şantiye kapak fotoğrafı:** Şantiye Yönetimi listesi kapak fotoğraflı kartlar halinde görünür (şantiye düzenleme ekranından yüklenir, anında önizlemeli).
- **Profil fotoğrafı:** kişilere fotoğraf eklenebilir (Ekip Ekle/Düzenle). Yan menü avatarında ve şantiye personel listesinde görünür; **yoksa baş harfler** gösterilir.
- **Otomatik küçültme:** yüklenen fotoğraflar kaydedilmeden önce küçültülür (kapak en fazla 1600×900, profil 400×400). Telefondan çektiğiniz 5–8 MB'lık görseli doğrudan yükleyebilirsiniz; EXIF dönüş bilgisi uygulanır, fotoğraf yan yatmaz.
- **Ölçülü hareket:** panel rakamları sayarak yükselir, kartlar sırayla belirir, sayfa geçişinde üstte ince ilerleme çubuğu çıkar. Form gönderilirken buton kilitlenir — bu aynı zamanda **çift tıklamayla mükerrer kayıt açılmasını engeller**.
- **Erişilebilirlik:** işletim sisteminde "hareketi azalt" açıksa tüm animasyonlar otomatik kapanır.
- **Boş ekran görselleri:** şantiye/arşiv/personel boşken elle çizilmiş SVG görseller gösterilir (dış bağımlılık yok, temayla uyumlu).

---

## 4. Roller ve Yetkiler

**İş bölümü:** **Şef kontrol eder** (işi onaylar/kapatır, ekibi yönetir — sahada iş yapmaz).
**Kısım Şefi** ara kontrolü yapıp şefe gönderir. **Usta ve Personel işi yapar** (tamamlanma fotoğrafı
yükler, puantaj girer — onay yetkisi yoktur).

### Kim neyi görür (görünürlük kuralı)

| Rol | Ne görür |
|-----|----------|
| Yönetici | Her şey |
| **TOKİ / UBM (denetçi)** | **Tüm şantiyeler** — şantiyeye atanmasına gerek yok (`can_view_all_santiyeler`). Yönetim ekranlarına giremez. |
| Şantiye Şefi | Kendi şantiye(ler)inin tamamı |
| Kısım Şefi | Kendine bağlı ustaların işleri |
| Taşeron Usta / Personel | **Yalnızca kendine atanan işler + kendi geçmişi** (tamamladığı işler, kendi puantajı) |

"Tüm Şantiyeler" ibaresi yalnızca yönetici ve denetçi kurumda görünür; çoklu şantiyede çalışan
şef/usta panelde **"Şantiyelerim"** görür.

Bu kural **tek merkezde** tanımlıdır (`views.py` → `gorunur_kusurlar()` / `gorunur_cimerler()`) ve
**ekranlar, listeler, CSV / Excel / PDF / yazdırma çıktılarının hepsi** bu yardımcıları kullanır.
Yeni bir ekran veya çıktı eklerken **mutlaka bu yardımcıları kullanın** — doğrudan
`Kusur.objects.all()` üzerinden sorgu yazmayın, aksi halde kullanıcı panelde göremediği veriyi
dosya olarak indirebilir.

| Rol | Ne yapar | İş yapar mı? | Onaylar mı? |
|-----|----------|--------------|-------------|
| Şantiye Şefi | Kusur açar, kapatır, ekip/puantaj yönetir | Hayır | **Evet (final)** |
| Kısım Şefi | Ustaları denetler, işi şefe gönderir | Hayır | Ara onay |
| Taşeron Usta | Atanan işi yapar, fotoğraf yükler, puantaj girer | **Evet** | Hayır |
| Personel | Usta dışı saha personeli — aynı şekilde işi yapar | **Evet** | Hayır |
| TOKİ / UBM | **Sorun/CİMER bildirir**, takip eder; onay bekleyeni kapatır/reddeder | Hayır | Evet |

Roller **Rol Yönetimi** ekranından veya `/admin/` üzerinden düzenlenebilir. Yetki alanları:

| Yetki | Açıklama |
|-------|----------|
| `can_view_all_defects` | Şantiyedeki tüm kusurları görür |
| `can_create_defect` | Kusur/CİMER kaydı açabilir |
| `can_upload_completed_image` | Tamamlanma fotoğrafı yükler (usta/personel) → **Puantajım** erişimi |
| `can_approve_defect_to_waiting` | İşi onaylayıp şefe gönderir (kısım şefi) |
| `can_close_defect` | Kusuru kapatır (final onay) |
| `can_reject_defect` | Reddeder / revizyon ister |
| `can_manage_team` | Ekip + rol yönetimi + **Puantaj Onay** + **İş Analizi** + **Atama Bekleyenler** |
| `can_view_all_santiyeler` | **Denetçi (TOKİ/UBM):** şantiyeye atanmadan tümünü görür |

### Kurum bildirimi akışı (TOKİ / UBM)

TOKİ/UBM yetkilisi sahada gördüğü sorunu **usta seçmeden** bildirir; ustayı yönetici veya
şantiye şefi atar. Yetkili işin aşamasını takip eder ve **sonucu bildirim olarak alır**.

```
Yetkili bildirir  →  ATAMA BEKLİYOR  →  (yönetici/şefe bildirim)
                          ├─ Usta atanır  →  AÇIK → … → KAPATILDI  →  ✅ yetkiliye olumlu bildirim
                          └─ Reddedilir   →  TALEP REDDEDİLDİ      →  ❌ yetkiliye nedeniyle bildirim
```

- **Sorun Bildir / CİMER Bildir** (yetkili) · **Bildirdiklerim** (takip ekranı)
- **Atama Bekleyenler** (yönetici + şantiye şefi, yan menüde kırmızı rozet): usta ata veya gerekçeli reddet.
- Reddedilen talep **İş Arşivi'ne girmez** (yapılmış iş değil); panelde "Reddedildi" filtresiyle görünür.

---

## 5. Teknik Notlar (bakım için önemli)

### DEBUG otomatik
`settings.py` ortama göre karar verir: **Windows (geliştirme) → açık**, **Linux sunucu (canlı) → kapalı**. Elle değiştirmeye gerek yok. `DJANGO_DEBUG=1/0` ile ezilebilir. Canlıya çıkarken ayrıca bir şey yapman gerekmez.

### collectstatic GEREKMEZ
Statik dosyalar (`static/css/styles.css`) doğrudan kaynaktan sunulur (`urls.py` içinde `staticfiles.views.serve` + `insecure=True`). CSS düzenle → Ctrl+F5, biter. Canlıda da collectstatic gerekmez.

### Önbellek kırma
CSS linkine dosyanın değişiklik zamanı otomatik eklenir (`{% static_v %}` — `cache_bust.py`). Dosya değişince tarayıcı yeni sürümü kendiliğinden indirir.

### Python 3.14 yaması
Django 5.0'ın `BaseContext.__copy__` metodu Python 3.14'te çöküyordu (admin liste sayfaları + test istemcisi). `kusur_takip/patches.py` bunu düzeltir, `apps.py` `ready()` içinde uygulanır. Django, Python 3.14'ü resmi destekleyen sürüme yükseltilirse bu yama kaldırılabilir.

### Tema / renk değiştirme
Tüm renkler `static/css/styles.css` içindeki `:root` değişkenlerinden gelir. Vurgu rengini
değiştirmek için `--primary`, `--primary-hover`, `--primary-ink` (vurgu üstündeki yazı rengi),
`--primary-soft` ve `--primary-border` değerlerini güncellemek yeterlidir — şablonlarda sabit
kodlanmış renk bırakılmadı. Açık tema karşılıkları `:root[data-theme="light"]` bloğundadır.

Yüzey dili de değişkenlerle kontrol edilir: `--radius` (köşe keskinliği), `--elev-1..4` (gölge
derinliği), `--bg-card` / `--bg-main` (zeminler).

> Eski camsı (glassmorphism) tema yedeği: `static/css/styles_eski.css`. Geri dönmek isterseniz
> bu dosyayı `styles.css` üzerine kopyalamanız yeterlidir (menü daraltma özelliği o temada çalışmaz).

### Excel / PDF çıktıları ve Türkçe karakterler
Gerçek `.xlsx` için **openpyxl**, gerçek `.pdf` için **reportlab** kullanılır (`kusur_takip/export.py`).

PDF'te standart Helvetica fontu `ş / ğ / ı / İ` harflerini **basamaz** (WinAnsi sınırı). Bu yüzden
reportlab ile birlikte gelen **Vera.ttf gömülür** — hem Windows'ta hem Linux sunucuda çalışır,
sisteme ayrıca font kurmak gerekmez. Font değiştirilecekse Türkçe glyph içerdiğinden emin olun.

### Veritabanı
SQLite (`db.sqlite3`). Bağımlılıklar: `requirements.txt` (Django 5.0.14, Pillow, openpyxl, reportlab).

---

## 6. Faydalı Komutlar

```powershell
python manage.py runserver          # Sunucuyu başlat
python manage.py migrate            # Veritabanı şemasını uygula
python manage.py kurulum            # Rolleri + demo kullanıcıları oluştur (idempotent)
python manage.py test kusur_takip   # Otomatik testleri çalıştır (10 test)
python manage.py createsuperuser    # Yeni yönetici oluştur
```

---

## 7. Otomatik Testler

`python manage.py test kusur_takip` — **76 test**: **kurum bildirimi akışı** (TOKİ/UBM kapsamı, atama bekleyen iş ustada görünmüyor mu, olumlu/olumsuz sonuç bildirimi, başka şantiyenin ustası atanamıyor mu), şantiye izolasyonu, çoklu şef, **çoklu şantiye ataması**, erişim kontrolü, puantaj süre hesabı ve onay akışı, serbest metin, **işten ayrılma** (hesap kapanıyor mu, iş geçmişi korunuyor mu, işe iade), **Excel/PDF çıktıları**, **şantiye sekmeleri ve URL zorlama güvenliği**, **süreli atama + yönetici onayı**, **iş arşivi kapsamı**, **rol yetkileri** (şef iş yapmaz, usta onaylamaz).

> Not: Testler Python 3.14 uyumu için doğrudan view mantığı (RequestFactory) üzerinden yazılmıştır.

---

## 8. Proje Yapısı (özet)

```
santiye_takip/
├── baslat.bat                 # Tek tıkla başlatma (kurulum + sunucu)
├── manage.py
├── requirements.txt
├── db.sqlite3                 # Veritabanı
├── santiye_takip/             # Proje ayarları
│   ├── settings.py            # DEBUG otomatik, tema, statik
│   └── urls.py                # statik/medya sunumu (collectstatic'siz)
├── kusur_takip/               # Ana uygulama
│   ├── models.py              # Santiye, Kusur, CimerSikayet, Puantaj, Mola, UserProfile, SantiyeRolu
│   ├── views.py               # Tüm ekranlar + şantiye izolasyon yardımcıları + puantaj + export
│   ├── forms.py               # Formlar (çoklu şef, şantiye seçimi, serbest ada)
│   ├── admin.py               # Django admin kayıtları
│   ├── patches.py             # Python 3.14 uyumluluk yaması
│   ├── templatetags/cache_bust.py   # Önbellek kırma etiketi
│   └── management/commands/kurulum.py  # Idempotent kurulum komutu
├── templates/                 # HTML şablonları (base, dashboard, puantaj, ...)
└── static/css/styles.css      # Tüm stiller (koyu/açık tema, 3D, mobil kart)
```

---

## 9. Sık Karşılaşılanlar

- **Değişiklik görünmüyor:** Ctrl+F5 (hard refresh). Statik dosyalar için collectstatic gerekmez.
- **Usta kendine atanan işi/puantajı görmüyor:** Usta bir şantiyeye bağlı olmalı → Ekip Yönetimi veya `/admin/`.
- **`python manage.py` "No module named django":** Bağımlılıklar kurulu değil → `python -m pip install -r requirements.txt` (ya da `baslat.bat` ilk çalıştırmada halleder).
- **Canlıya alırken:** `DEBUG` otomatik kapanır (Linux). `ALLOWED_HOSTS` içinde alan adının ekli olduğundan emin ol (`settings.py`).

---

*Son güncelleme: 2026-07-11*
