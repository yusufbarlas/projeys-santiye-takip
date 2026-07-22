# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Dil

Kod, yorum, değişken adları, commit mesajları ve kullanıcıya dönen tüm metinler **Türkçe**dir
(`gorunur_kusurlar`, `santiye_personel_ata`, `Atama Bekliyor`). Yeni kod yazarken bu dili sürdür;
karışık Türkçe-İngilizce isimlendirme yapma. Django'nun kendi API'leri (`models`, `views`) doğal
olarak İngilizce kalır.

## Komutlar

Sanal ortam `venv/` içindedir; komutları onun python'u ile çalıştır:

```powershell
.\venv\Scripts\python.exe manage.py runserver          # Sunucu → http://127.0.0.1:8000/
.\venv\Scripts\python.exe manage.py migrate            # Şema
.\venv\Scripts\python.exe manage.py kurulum            # Rolleri + demo kullanıcıları kurar (idempotent)
.\venv\Scripts\python.exe manage.py test kusur_takip   # 233 test (~3,5 dk, PostgreSQL)
.\venv\Scripts\python.exe manage.py test kusur_takip.tests.test_gorunurluk   # Tek konu
.\venv\Scripts\python.exe manage.py test kusur_takip.tests.test_gorunurluk.SinifAdi.test_metodu
```

Testler `tests/` **paketinde**, konuya göre 13 dosyada — tek test çalıştırırken yol artık
modül adını da içerir. `tests/__init__.py` bilerek **boştur**: alt modüller oraya import
edilirse unittest aynı sınıfı hem paketten hem kendi dosyasından toplar ve her test iki kez
çalışır.

`baslat.bat` bunların hepsini sırayla yapıp tarayıcıyı açar (kullanıcının normal yolu).

Demo hesaplar — şifre hepsinde `Santiye123!`: `admin`, `sef`, `kisim`, `usta`, `personel`, `toki`, `ubm`.

## Mimari

Tek Django uygulaması (`kusur_takip`) üzerine kurulu, çok-şantiyeli kusur/CİMER/puantaj takip sistemi.
Sistem çok kiracılıdır: her firma **ayrı veritabanında** yaşar, erişim subdomain iledir
(`intek.projeys.com`). Çıplak alan (`projeys.com`) yalnız vitrini ve platform panelini
(`/yonetim/`) sunar; uygulama adresleri orada **hiç kayıtlı değildir**, Django admin dahil.

### Modül boyutu — KURAL
Bir Python modülü **800 satırı geçtiyse bölünür**. Sayı tahmin değil, yaşanmış sınırdır:
`views.py` 3283 satıra ulaştığında VS Code yanıt vermez oldu ve dosya, üzerinde
çalışılamadığı için bölündü. Ama sayı tek başına karar vermez — asıl ölçüt **dosyada kaç
bağımsız iş alanı olduğudur**. Bildirimsel dosyalar (`models.py` gibi: tek konu, düşük
yoğunluk) uzun kalabilir; mantık yoğun dosyalar bu sayıya varmadan bölünmelidir.
**Yeni bir iş alanı baştan kendi modülünde açılır**, önce büyük dosyaya eklenip sonra
ayrılmaz. Kural `tests/test_yapi.py` ile otomatik denetlenir.

### Ekranlar `views/` paketinde
`views.py` yoktur; ekranlar konuya göre 14 modüldedir. En önemlisi **`views/kapsam.py`** —
görünürlük kuralları orada yaşar (aşağıya bak). `views/__init__.py` hepsini yeniden dışa
açar, bu yüzden `from .views import X` her yerde çalışmaya devam eder.
Yeni ekranı ilgili modüle yaz; yeni bir iş alanıysa yeni modül aç ve `__init__.py`'ye ekle.

**Tuzak:** modüller bir alt dizinde olduğu için uygulama içi göreli importlar bir seviye
yukarıyı gösterir (`from ..models import ...`). Fonksiyon **içindeki** importlar da buna
dahildir ve `manage.py check` bunu **görmez** — fonksiyon çağrılana kadar çalışmaz.
Bir kez yaşandı; `test_yapi.py` artık denetliyor.

### Üç iş alanı, tek kalıp
`Kusur` (imalat eksiği) ve `CimerSikayet` (resmi şikayet) **birbirinin ikizidir**: aynı durum akışı,
ayrı model ve ayrı görsel/geçmiş tabloları. Birinde bir davranış değiştirirsen diğerinde de karşılığını
değiştir (`kusur_durum_guncelle` ↔ `cimer_durum_guncelle`). Üçüncü alan `Puantaj`/`Mola` (mesai takibi),
onunki ayrı bir akış.

Durum akışı: `PENDING_ASSIGN` → `OPEN` → `MASTER_CONTROL` → `AWAITING_APPROVAL` → `CLOSED`,
uç dal `TALEP_RED`. `PENDING_ASSIGN` ve `TALEP_RED` yalnızca **kurum bildirimi** (TOKİ/UBM) akışında
kullanılır: yetkili ustasız bildirir, ustayı admin/şef atar, sonuç yetkiliye bildirim olarak döner.

### Görünürlük TEK merkezde — en kritik kural
Kim neyi görür kararı **`views/kapsam.py`** içindeki dört yardımcıda tanımlıdır:

- `gorunur_kusurlar(user, qs=None)` / `gorunur_cimerler(user, qs=None)` — rol + şantiye kapsamı
- `apply_santiye_scope(qs, user)` — şantiye izolasyonu
- `can_access_record(user, record)` — tekil kayıt erişimi

**Yeni ekran, liste, CSV/Excel/PDF/yazdırma çıktısı eklerken bu yardımcıları kullan.**
Doğrudan `Kusur.objects.all()` / `CimerSikayet.objects.all()` üzerinden sorgu yazmak, kullanıcının
panelde göremediği veriyi dosya olarak indirebilmesine yol açar — bu daha önce yaşanmış bir güvenlik
hatasıdır ve testlerle korunmaktadır.

### Yetkiler rol nesnesinde, kodda sabit değil
Roller veritabanındadır (`SantiyeRolu`), yetkiler boolean alanlar: `can_view_all_defects`,
`can_close_defect`, `can_approve_defect_to_waiting`, `can_manage_team`, `can_view_all_santiyeler` vb.
Yetki kontrolünü rol **adına** göre yazma (`role.name == 'Şantiye Şefi'` gibi), yetki **alanına** göre
yaz — roller ekrandan düzenlenebiliyor. `RoleRequiredMixin` bunu view seviyesinde uygular.

İş bölümü: **şef kontrol eder, usta/personel iş yapar.** Şef saha işi yapmaz (tamamlanma fotoğrafı
yüklemez), usta onay vermez. TOKİ/UBM denetçidir: şantiyeye atanmadan hepsini görür
(`can_view_all_santiyeler`), yönetim ekranlarına giremez.

### Çoklu şantiye
Bir kişi birden fazla şantiyede çalışabilir (`UserProfile.santiyeler` M2M + `santiye` = birincil).
İkinci hesap **açılmaz**. Bir şantiyenin birden fazla şefi olabilir (`Santiye.sefler` M2M).
Panelde şantiye sekmeleriyle geçiş yapılır; URL'den başka şantiye zorlanamaz (test edilir).

### Personel silinmez, ayrılır
`Kusur.assigned_to` CASCADE olduğu için kullanıcıyı gerçekten silmek onun tüm iş geçmişini yok eder.
Bunun yerine `AyrilanPersonel` arşivi: hesap kapanır (giriş yapamaz), şantiye bağları kopar, açık
mesai paydos edilir, iş geçmişi korunur. "İşe İade" ile geri açılır.

## Tuzaklar

**Testler + eski Python 3.14 yaması.** Django 5.2, Python 3.14'ü **resmen destekliyor**; eski
`kusur_takip/patches.py` (Django 5.0'ın `BaseContext.__copy__` çöküşü için) **kaldırıldı** — artık
böyle bir tuzak yok. Testler standart Django test istemcisiyle (`TestCase` + `self.client`) yazılır;
görünürlük/şantiye-izolasyonu testleri view mantığını doğrudan **`RequestFactory`** ile çağırır
(bkz. `tests.py` başındaki açıklama). Yeni test eklerken aynı kalıbı sürdür.

**collectstatic GEREKMEZ — ve bayat kopyalar tuzaktır.** `urls.py` statikleri `staticfiles.views.serve`
+ `insecure=True` ile doğrudan `static/` kaynağından sunar (canlıda da). Tek gerçek CSS
**`static/css/styles.css`**. Depoda `staticfiles/` ve `public_html/static/` klasörleri de bulunabilir
(ikisi de `.gitignore`'da, hiçbir kod okumaz) — bunlar eski `collectstatic` çıktılarıdır ve **bayatlar**.
CSS düzenlerken yanlışlıkla o kopyaları açma; `public_html/` canlıda web kök dizini olduğu için oradaki
bayat bir kopya Apache tarafından Django'ya sorulmadan servis edilebilir.

**Tema tek yerden.** Tüm renk/yüzey değerleri `styles.css` içindeki `:root` değişkenlerinden gelir
(`--primary`, `--radius`, `--elev-1..4`); açık tema `:root[data-theme="light"]` bloğunda. Şablonlara
sabit renk kodu yazma. Ortak bileşenler (tablo, rozet, buton, boş ekran) dosyanın sonundaki
"TASARIM SİSTEMİ" bölümünde **tek kez** tanımlıdır — şablon içinde yeniden tanımlama.

**PDF'te Türkçe.** reportlab'ın Helvetica'sı `ş/ğ/ı/İ` basamaz; `export.py` **Vera.ttf** gömer.
Font değiştirilecekse Türkçe glyph içerdiğinden emin ol.

**DEBUG otomatik.** Windows (geliştirme) → açık, Linux (canlı) → kapalı. Elle değiştirme;
gerekirse `DJANGO_DEBUG=1/0`.

## Veritabanı

**PostgreSQL 17** (aktif). Yerel: Windows servisi `postgresql-x64-17` (otomatik başlar), veri
`C:\Users\yusuf\pgdata17`, DB `santiye_takip`. Canlı: VDS'te PostgreSQL 17, aynı DB adı. Bağlantı
bilgileri (motor, kullanıcı, şifre) git-dışı `santiye_takip/local_settings.py` içinde. Şema
değiştirmeden önce yedek al: `pg_dump santiye_takip > db_yedek_<tarih>.sql` (bu desen `.gitignore`'da).
Sunucu çalışırken veri temizliği yapma — önce `runserver`/servis süreçlerini durdur.

Eskiden kullanıldı, artık **aktif değil**: SQLite (`db.sqlite3`, ilk dönem) → MariaDB (19–20 Tem 2026,
tek gün) → PostgreSQL. Depoda kalan `db*.sqlite3` dosyaları eski dönemden, hiçbir kod okumaz.
