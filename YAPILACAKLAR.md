# Yapılacaklar

Bu dosya **sıradaki işleri, gerekçeleriyle** tutar. Terminal kapansa da burada durur.
Bir iş bitince satırı sil ve commit mesajına neden bittiğini yaz.

**Son güncelleme:** 22 Temmuz 2026
**Canlı durum:** `bca845a` deploy edildi · 233 test yeşil · 3 veritabanı göç etti
**Bağlam:** Ürün **henüz yayınlanmadı**, tek firma var (İntek). Sıradaki aşama
kullanıcının **canlı testi**. Liste bu gerçeğe göre sıralandı.

---

## Nasıl okunur

Üç bölüm var:

- **ŞİMDİ** — canlı teste çıkmadan önce bitmesi gerekenler. Kısa liste, bilerek kısa.
- **F. Kullanıcı düzenlemeleri** — canlı testten çıkan, kullanıcının gördüğü işler.
  Burası test sürdükçe büyüyecek.
- **ERTELENDİ** — doğru işler, ama tek firmalı ve yayınlanmamış bir üründe getirisi düşük.
  **Silinmediler.** Her birinin yanında *ne zaman geri geleceği* yazıyor.

Kural: ertelenen bölüm her oturum başında bir kez hatırlatılır. Unutulmaları
listeden düşürülmeleri anlamına gelmez.

---

# ŞİMDİ — canlı testten önce

## 1. Yedeğin geri yüklendiğini KANITLA — ~30 dk
Yedekler alınıyor (`/opt/backups/`: `db_*`, `media_*`, `roller_*`) ama **geri yükleme
hiç denenmedi**. Denenmemiş yedek, yedek sayılmaz.

Bu iş **canlı testten önce** olmalı: şu ana kadarki veri demo, ama testle birlikte
gerçek kusur kayıtları, fotoğraflar ve puantajlar girmeye başlayacak. Onlar geri alınamaz.

Prova: boş bir veritabanına `db_projeys_intek_*.sql.gz` yükle, kayıt sayılarını karşılaştır.

## 2. Yedek nereden tetikleniyor? — ~15 dk
`crontab -l` root için **boş** çıktı, ama dosya tarihleri gece 03:30'da yedek alındığını
gösteriyor. Demek başka bir kullanıcının cron'unda ya da systemd timer'da.
**Nerede olduğunu bilmiyoruz** — yani bir gün durursa fark etmeyiz.
Bul, belgele, çalıştığını doğrulayan bir kontrol ekle.

## 3. Uzak depo (private GitHub) — ~15 dk
Kod **yalnızca kullanıcının diskinde**. Disk giderse 7 aylık iş gider. Sunucudaki kopya
bir yedek değildir: git geçmişi yok, sadece son hâli var.

## 4. Sentry (hata izleme) — ~1 saat
Canlı test **tam olarak** bunun için var. Sahada bir sayfa patlarsa, Sentry olmadan
elde yalnız "bir şey oldu" kalır; Sentry ile hangi satır, hangi kullanıcı, hangi veriyle
patladığı e-postaya düşer. Test döneminde değeri normalden yüksek.
Kurulumda dikkat: DSN `local_settings.py`'ye yazılır, git'e girmez.
*Hesap açmak için kullanıcı gerekli.*

## 5. Arama sunucuya taşınsın — (C1)
Listelerin üstündeki arama kutusu **tarayıcıda** çalışıyor, satırları gizleyip gösteriyor.
Sayfalama geldiği için artık **yalnız açık sayfada** arıyor — kullanıcı "kayıt yok" sanır.
Sessiz bir yanlışlık, canlı testte ilk çarpılacak şeylerden.
Çözüm: filtreyi DB'ye taşımak (`?ara=` parametresi + `icontains`).
Türkçe karakter tuzağı: PostgreSQL Türkçe yerelinde `UPPER('intek')='İNTEK'` —
karşılaştırmayı DB'ye bırak, Python'da `lower()` yapma.

## 6. Excel'de hücreler şişiyor — (B1)
Satır yükseklikleri düz olmalı. `export.py` · `xlsx_response`.

## 7. PDF ve Excel'de fotoğraf yok — (B2)
Kayıtların fotoğrafları çıktılara hiç basılmıyor. `export.py`.
Not: `pdf_gorsel_izgarasi` yardımcısı var ama iş arşivi çıktısında kullanılmıyor —
önce oradan bak.

---

# F. Kullanıcı düzenlemeleri

Kullanıcının **kullanım deneyimi** notları. Canlı test sürdükçe buraya eklenecek.
Teknik borç değil — uygulamayı kullanan insanın gördüğü şeyler.

### F1. Kusur listesi sıralaması
İlk girilen kusur **en üstte** durmalı ve liste giriş sırasını takip etmeli.
Şu anki sıralama farklı; kullanıcı kayıtları girdiği sırayla takip etmek istiyor.
Etkilenen yerler tek tek gezilmeli: panel listesi, arşiv, CİMER listesi ve
Excel/PDF çıktıları — sıralama her birinde ayrı tanımlı olabilir.

### F2. …
*(canlı testten gelecekler buraya)*

---

# ERTELENDİ — unutulmadı, sırası gelmedi

Hepsi doğru iş. Hiçbiri **tek firmalı, yayınlanmamış** bir üründe bugün getiri sağlamıyor.
Yanlarında geri gelme koşulları yazılı.

## Altyapı

| İş | Neden değerli | Ne zaman geri gelir |
|---|---|---|
| **CI — GitHub Actions** | 233 test her push'ta otomatik; "çalıştırmayı unuttuk" biter | Uzak repo kurulduktan sonra, ikinci geliştirici ya da ikinci firma gelince |
| **PostgreSQL yavaş sorgu logu** (`log_min_duration_statement=500ms`) | Hangi sayfanın yavaşladığını tahmin etmeyi bırakırız. Tek satır ayar | Canlı testte "yavaş" şikayeti gelirse hemen |
| **django-debug-toolbar** (yalnız `DEBUG=True`) | N+1'i yazarken görürüz. İş Analizi'nin ~12.000 sorgusu bununla ilk gün yakalanırdı | Bir sonraki büyük ekran/sorgu işinden önce |
| **Coverage ölçümü** | Hangi kodun *hiç* test edilmediğini gösterir. İş Analizi'nin sıfır testi olduğu tesadüfen fark edildi | CI kurulduğunda, aynı iş içinde |
| **Pre-commit hook** (`ruff` + hızlı testler) | Kırık kod commit edilemez. Tam takım 3,5 dk sürdüğü için hook'ta yalnız hızlılar | CI'dan sonra; ikisi aynı kuralı paylaşmalı |
| **Staging (deneme) ortamı** | Canlıya çıkmadan gerçek ortamda deneme | Firma sayısı artınca zorunlu olacak |
| **`/security-review` bir kez** | 3283 satır 14 modüle bölündü, görünürlük kuralları yer değiştirdi. Çok kiracılı sistemde ucuz sigorta | İkinci firma açılmadan önce — izolasyon o zaman gerçek anlam kazanır |

## Ölçek borçları

| İş | Neden değerli | Ne zaman geri gelir |
|---|---|---|
| **İş Analizi'nin bellek tavanı** (C2) | Sorgu sayısı sabitlendi (28) ama sayfa hâlâ **tüm kayıtları belleğe alıyor**. 50 bin kusurlu bir firmada her açılış onlarca MB. Çözüm: süre hesaplarını SQL'e vermek ya da varsayılan tarih aralığı (ör. son 90 gün) | **İkinci büyük firmadan önce — bu bir söz, ertelenmesi burada bitiyor** |
| **Ölçek varsayımları ölçülmedi** (C3) | PG bağlantı sınırı (varsayılan 100; firma DB'leri `CONN_MAX_AGE=0`, her istekte yeni bağlantı) · sunucu 2 vCPU/4 GB · deploy migrasyonu her firmada tek tek · yedek boyutu firma sayısıyla doğrusal | 5. firmaya yaklaşırken |
| **Şablon bölme** (C4) | `is_analizi.html` 884, `kusur_detay.html` 832, `cimer_detay.html` 799 satır. Modül boyutu kuralının şablon karşılığı. Çoğu satır gömülü CSS/JS — asıl çözüm o CSS'i `styles.css`'e, JS'i ayrı dosyaya taşımak | Bu şablonlardan birinde ciddi bir iş çıktığında, o işin parçası olarak |

## İçerik ve bakım

| İş | Not | Ne zaman geri gelir |
|---|---|---|
| **CLAUDE.md güncellemesi** | Bazı bölümler hâlâ tek firmalık mimariyi anlatıyor | Sonraki mimari iş öncesi |
| **PWA adı firma başına** (D4) | Manifest'te ad sabit "Şantiye Takip". Her firma ayrı PWA kuruyor; TOKİ birden fazla firmayı izlerse hepsi aynı isimde görünür | İkinci firmadan önce |
| **Ada benzersizliği regresyon testi** (D5) | C1 düzeltildi, 5 testle korunuyor. Ama Excel/PDF çıktılarında ada filtresi hâlâ ada *adına* göre mi süzüyor, kontrol edilmeli | 6/7. maddeler (`export.py`) yapılırken aynı anda bak |
| **Demo talebi bildirimi** (D2) | Yeni talep gelince haber verilmiyor; panele bakmak gerekiyor. E-posta yeterli | Vitrin gerçekten yayına girince |
| **Vitrin metinleri ve logo** (D1) | Şu an yer tutucu metinler | Yayın öncesi |
| **Gizlilik Politikası / Kullanım Şartları** (D3) | Ticari SaaS için gerekli | Yayın öncesi — **ikinci firmadan para alınmadan önce** |

---

# Kullanıcının yapacakları

- **Telefon**: `intek.projeys.com` → ana ekrana ekle → bildirim iznini yeniden ver.
  (B3: subdomain'e geçişte web push abonelikleri **sıfırlandı**, abonelik adrese bağlıdır.
  iOS'ta ana ekrana eklemeden push zaten hiç çalışmaz — Apple kuralı.)
- **VS Code**: Reload Window (Django + Ruff eklentileri devreye girsin),
  PostgreSQL eklentisine şifre gir.
- **Yönetim paneli**: `projeys.com/yonetim/` adresini yer imine / ana ekrana ekle
  (adres gizli kalsın; adres çubuğuna yazınca `intek.` otomatik tamamlaması karıştırıyor).

---

# Kapalı — dokunulmayacak

- **SSL, Cloudflare, wildcard**: kullanıcı kapattı. Normal sertifika, 19 Eki 2026'ya
  kadar geçerli, otomatik yenilenir. **Kullanıcı açmadıkça bir daha önerilmeyecek.**
- Ayrı konular: web push iOS · geofence.

---

## Kullanabileceğimiz hazır araçlar (Claude Code komutları)

| Komut | Ne yapar | Ne zaman |
|---|---|---|
| **`/security-review`** | Değişiklikleri güvenlik gözüyle tarar | Görünürlük/izolasyon kodu değiştiğinde. Ertelendi → ikinci firma öncesi |
| **`/code-review`** | Çalışma dizinindeki değişiklikleri inceler | Her büyük değişiklikten sonra, commit'ten önce |
| **`/code-review ultra`** | Çok ajanlı derin inceleme (bulutta, ücretli, **kullanıcı** tetikler) | Büyük refactor'lardan sonra |
| **`/simplify`** | Değişen kodu sadeleştirir (hata aramaz, kalite bakar) | Refactor sonrası temizlik |
| **`/schedule`** | Zamanlanmış bulut görevi kurar | 1. madde için: "her hafta yedeği geri yükle ve kayıt sayısını doğrula" |
| **`/fewer-permission-prompts`** | Sık kullanılan güvenli komutları izin listesine ekler | Aynı izinleri her oturum onaylamayı bırakmak için |

---

## Kapananlar (22 Tem 2026)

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
| `bca845a` | Yapılacaklar kalıcı belgeye alındı |

**Öğrenilen desen:** bulunan hataların neredeyse hepsi *sessiz*di — çökmüyor, hata
vermiyor, sadece yanlış sonuç veriyorlardı. `distinct()` çalışmıyordu, kapanış zamanı
iki türlü hesaplanıyordu, 41 test toplanmıyordu ama ekranda "OK" yazıyordu.
Bu yüzden eklenen testler tek tek hataları değil, **hata sınıflarını** kapatır.
