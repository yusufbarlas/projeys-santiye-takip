# Yapılacaklar

Bu dosya **sıradaki işleri, gerekçeleriyle** tutar. Terminal kapansa da burada durur.
Bir iş bitince satırı sil ve commit mesajına neden bittiğini yaz.

**Son güncelleme:** 22 Temmuz 2026
**Canlı durum:** `a2663fb` deploy edildi · 233 test yeşil · 3 veritabanı göç etti

---

## Nasıl okunur

Sıra **yukarıdan aşağıya**dır ve gerekçelidir. Öndekiler "görünmez ama tehlikeli",
sondakiler "görünür ama beklemesi zararsız" işlerdir. Görünür bir kusuru öne almak
istersen sorun değil — ama A bölümü ne kadar beklerse, bir sorun çıktığında onu
fark etme süremiz o kadar uzar.

---

## A. Altyapı ve görünürlük — EN ÖNCELİKLİ

Şu an canlıda bir şey ters giderse **haberimiz olmaz**. Bütün bölümün amacı bu körlüğü
bitirmek. Buradaki hiçbir madde yeni özellik getirmez; hepsi "olan biteni görmek" içindir.

### A1. Uzak depo (private GitHub) — ~15 dk
Kod **yalnızca senin diskinde**. Disk giderse 7 aylık iş gider. Sunucudaki kopya bir
yedek değildir: git geçmişi yok, sadece son hâli var.
Ayrıca A3'ün ön şartıdır.

### A2. Sentry (hata izleme) — ~1 saat
Canlıda bir hata olduğunda **e-posta gelir**. Şu an bir kullanıcı hata alsa, bize
söylemedikçe öğrenemeyiz. Ücretsiz katmanı bu ölçek için fazlasıyla yeterli.
Kurulumda dikkat: `local_settings.py`'ye DSN, git'e girmez.

### A3. CI — her commit'te testler otomatik (~1 saat)
233 testi şu an elle çalıştırıyoruz. Unutulursa kimse fark etmez. GitHub Actions ile
her push'ta çalışsın; kırmızıysa birleştirme engellensin.
PostgreSQL servisi gerektirir (testler PG'ye bağlı).

### A4. Yedeğin geri yüklendiğini KANITLA — ~30 dk
Yedekler alınıyor (`/opt/backups/`: `db_*`, `media_*`, `roller_*`) ama **geri yükleme
hiç denenmedi**. Denenmemiş yedek, yedek sayılmaz.
Prova: boş bir veritabanına `db_projeys_intek_*.sql.gz` yükle, kayıt sayılarını karşılaştır.

### A5. Yedek nereden tetikleniyor? — ~15 dk
`crontab -l` root için **boş** çıktı, ama dosya tarihleri gece 03:30'da yedek alındığını
gösteriyor. Demek başka bir kullanıcının cron'unda ya da systemd timer'da.
**Nerede olduğunu bilmiyoruz** — yani bir gün durursa fark etmeyiz.
Bul, belgele, çalıştığını doğrulayan bir kontrol ekle.

### A6. PostgreSQL yavaş sorgu kaydı — ~10 dk
`log_min_duration_statement = 500ms`. Hangi sayfanın yavaşladığını tahmin etmeyi
bırakırız. Tek satır ayar, bedeli yok.

### A7. `django-debug-toolbar` (yalnız geliştirmede) — ~30 dk
N+1'i **yazarken** görürüz, aylar sonra değil. Bugün düzelttiğimiz İş Analizi hatası
(~12.000 sorgu) bununla ilk gün yakalanırdı.
`DEBUG=True` iken açılmalı, canlıda asla.

### A8. Coverage ölçümü — ~30 dk
Hangi kodun **hiç** test edilmediğini gösterir. İş Analizi'nin sıfır testi olduğunu
bugün tesadüfen fark ettim; ölçüm olsa ilk günden bilinirdi.

### A9. Pre-commit hook — ~30 dk
Commit öncesi `ruff` + hızlı testler. Kırık kod commit edilemez.
Tam test takımı 3,5 dakika sürdüğü için hook'ta yalnız hızlı olanlar çalışmalı.

### A10. Staging (deneme) ortamı — ~yarım gün
Canlıya çıkmadan gerçek ortamda deneme. Firma sayısı artınca zorunlu olacak;
şu an tek firma varken ertelenebilir.

---

## B. Bilinen kusurlar (senin bulguların)

### B1. Excel'de hücreler şişiyor
Satır yükseklikleri düz olmalı. `export.py` · `xlsx_response`.

### B2. PDF ve Excel'de fotoğraf yok
Kayıtların fotoğrafları çıktılara hiç basılmıyor. `export.py`.
Not: `pdf_gorsel_izgarasi` yardımcısı var ama iş arşivi çıktısında kullanılmıyor —
önce oradan bak.

### B3. Telefona bildirim düşmüyor
Subdomain'e geçişte web push abonelikleri **sıfırlandı** (abonelik adrese bağlıdır).
Telefonda `intek.projeys.com`'u ana ekrana ekleyip izni yeniden vermek gerekiyor.
iOS'ta ana ekrana eklemeden push zaten hiç çalışmaz (Apple kuralı).

---

## C. Ölçek borçları

### C1. Arama sunucuya taşınmalı
Listelerin üstündeki arama kutusu **tarayıcıda** çalışıyor, satırları gizleyip gösteriyor.
Sayfalama geldiği için artık **yalnız açık sayfada** arıyor.
Çözüm: filtreyi DB'ye taşımak (`?ara=` parametresi + `icontains`).
Türkçe karakter tuzağı: PostgreSQL Türkçe yerelinde `UPPER('intek')='İNTEK'` —
karşılaştırmayı DB'ye bırak, Python'da `lower()` yapma.

### C2. İş Analizi'nin bellek tavanı
Sorgu sayısı sabitlendi (28, veriden bağımsız) ama sayfa hâlâ **tüm kayıtları belleğe
alıyor**. 50 bin kusurlu bir firmada her açılış onlarca MB.
Çözüm: süre hesaplarını da SQL'e vermek, ya da varsayılan tarih aralığı zorlamak
(ör. son 90 gün).
**İkinci büyük firmadan önce yapılmalı.**

### C3. Ölçek varsayımları ölçülmedi
Hiçbiri bugün sorun değil, ama hiçbiri test de edilmedi:
- **PostgreSQL bağlantı sınırı** (varsayılan 100). Firma veritabanları `CONN_MAX_AGE=0`
  ile çalışıyor — her istekte yeni bağlantı. 40 firma × 3 worker'da sınıra yaklaşılır mı?
- **Sunucu boyutu**: 2 vCPU / 4 GB. 5-10 firma için rahat, 40 firma için muhtemelen değil.
- **Deploy süresi**: migrasyon her firmada tek tek çalışır; 40 firma = 40 migrate.
- **Yedek süresi/boyutu**: firma sayısıyla doğrusal büyür.

### C4. Şablon bölme
`is_analizi.html` 884 satır, `kusur_detay.html` 832, `cimer_detay.html` 799.
Modül boyutu kuralının şablon karşılığı. Çoğu satır gömülü CSS/JS — asıl çözüm
o CSS'i `styles.css`'e, JS'i ayrı dosyaya taşımak.

---

## D. Bakım ve içerik

### D1. Vitrin metinleri ve logo
Şu an yer tutucu metinler var.

### D2. Demo talebi bildirimi
Yeni talep gelince haber verilmiyor; panele bakmak gerekiyor. E-posta yeterli.

### D3. Gizlilik Politikası / Kullanım Şartları sayfaları
Ticari SaaS için gerekli.

### D4. PWA adı firma başına
Manifest'te ad sabit "Şantiye Takip". Her firma ayrı PWA kurduğu için firma adını
taşımalı — TOKİ birden fazla firmayı takip ederse hepsi aynı isimde görünür.

### D5. Ada benzersizliği için regresyon testi genişletmesi
C1 (ada birleşme) düzeltildi ve 5 testle korunuyor. Ama Excel/PDF çıktılarında ada
filtresi hâlâ ada adına göre mi süzüyor, kontrol edilmeli.

---

## E. Senin yapacakların

- **VS Code**: Reload Window (Django + Ruff eklentileri devreye girsin),
  PostgreSQL eklentisine şifre gir.
- **Telefon**: `intek.projeys.com` → ana ekrana ekle → bildirim iznini yeniden ver.
- **Yönetim paneli**: `projeys.com/yonetim/` adresini yer imine / ana ekrana ekle
  (adres gizli kalsın, adres çubuğuna yazınca `intek.` otomatik tamamlaması karıştırıyor).

---

## Kullanabileceğimiz hazır araçlar (Claude Code komutları)

Bunlar bu ortamda **zaten var**, sadece kullanmıyoruz:

| Komut | Ne yapar | Ne zaman kullanmalı |
|---|---|---|
| **`/security-review`** | Değişiklikleri güvenlik gözüyle tarar | Çok kiracılı bir sistemde en değerlisi. Görünürlük/izolasyon kodu her değiştiğinde |
| **`/code-review`** | Çalışma dizinindeki değişiklikleri inceler | Her büyük değişiklikten sonra, commit'ten önce |
| **`/code-review ultra`** | Çok ajanlı derin inceleme (bulutta, ücretli, **sen** tetiklersin) | Büyük refactor'lardan sonra — bugünkü modül bölme tam bir aday |
| **`/simplify`** | Değişen kodu sadeleştirir (hata aramaz, kalite bakar) | Refactor sonrası temizlik |
| **`/schedule`** | Zamanlanmış bulut görevi kurar | A4/A5 için: "her hafta yedeği geri yükle ve kayıt sayısını doğrula" |
| **`/fewer-permission-prompts`** | Sık kullanılan güvenli komutları izin listesine ekler | Her oturumda aynı izinleri onaylamayı bırakmak için |

**Önerim:** bugünkü bölmeden sonra bir kez **`/security-review`** çalıştırmak. 3283 satırlık
dosya 14 modüle bölündü; görünürlük kuralları yer değiştirdi. Testler davranışın aynı
kaldığını söylüyor ama güvenlik gözüyle ikinci bir bakış ucuz bir sigorta.

---

## Bugün kapananlar (22 Tem 2026)

Silme — neyin neden yapıldığının kaydı.

| Commit | İş |
|---|---|
| `b6dee63` | Mobilde Çıkış Yap'a inilemiyordu (`100vh` → `100dvh`) + telefon klavyesi kullanıcı adını büyütüyordu |
| `39a578c` | Giriş denemelerine kaba kuvvet sınırı (her iki giriş kapısında) |
| `bf176e6` | İş Analizi N+1: ~12.000 sorgu → 28, veri büyüyünce değişmiyor |
| `527a031` | Panel, arşiv ve CİMER listesine sayfalama |
| `d959e15` | Sorgu desenlerine göre 13 indeks |
| `a2f5aa3` | Aynı adlı adalar farklı şantiyelerde birleşiyordu |
| `a2663fb` | `views.py` (3283) ve `tests.py` (2979) modüllere bölündü |

**Bugün öğrenilen desen:** bulunan hataların neredeyse hepsi *sessiz*di — çökmüyor,
hata vermiyor, sadece yanlış sonuç veriyorlardı. `distinct()` çalışmıyordu, kapanış
zamanı iki türlü hesaplanıyordu, 41 test toplanmıyordu ama ekranda "OK" yazıyordu.
Bu yüzden eklenen testler tek tek hataları değil, **hata sınıflarını** kapatır.
