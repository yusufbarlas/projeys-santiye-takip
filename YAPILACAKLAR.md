# Yapılacaklar

Bu dosya **sıradaki işleri, gerekçeleriyle** tutar. Terminal kapansa da burada durur.
Bir iş bitince satırı sil ve commit mesajına neden bittiğini yaz.

**Son güncelleme:** 22 Temmuz 2026
**Bağlam:** Ürün **henüz yayınlanmadı**, tek firma var (İntek). Sıradaki aşama
kullanıcının **canlı testi**. Liste bu gerçeğe göre sıralandı.

---

## ⚠️ CANLIDA NE VAR, KODDA NE VAR — önce buraya bak

İkisi AYNI DEĞİL. Bu ayrım kaybolursa "düzelttik" denen bir şeyin kullanıcıda hâlâ
bozuk olduğu fark edilmez.

| | Durum |
|---|---|
| **Canlıdaki uygulama** | `bca845a` — 22 Tem sabahı deploy edildi |
| **Yerel `main`** | `300b497` — **3 commit deploy EDİLMEDİ** (`b1f2b9a`, `6d6a0dc`, `300b497`) |
| **İstisna** | Yedek betiği sunucuda **elle kuruldu**, yani o iş canlıda çalışıyor |
| **Testler** | 253 test, iki turda da yeşil |
| **Uzak depo** | **YOK** — kod yalnızca bu diskte (madde 3) |

**Deploy bekleyen davranış değişiklikleri:** sunucu tarafı arama · Excel'de düz satır
yükseklikleri · arşiv PDF'inde fotoğraflar · iki şablondaki görünür yorum metni.
Deploy komutları `deploy/DEPLOY.md` içinde; servis çalışanı `st-v5` olduğu için
kullanıcıların tarayıcısı yeni CSS'i alacak.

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

**NUMARALAR SABİTTİR.** Bir iş bitince numarası boşalır, kalanlar KAYDIRILMAZ.
Bir kez yeniden numaralandırıldı ve kullanıcının takip ettiği numaralar değişti
("5'i yaptın ama 4 nerede?"). Numara bir kimliktir, sıra değil.

---

# ŞİMDİ — canlı testten önce

Numaralar sabittir; biten madde numarası boşalır. Tam tablo:

| No | İş | Durum |
|---|---|---|
| 1 | Yedeğin geri yüklendiğini kanıtla | ✅ Bitti — canlıda |
| 2 | Yedeği kim tetikliyor, bul | ✅ Bitti — canlıda |
| 3 | Uzak depo (private GitHub) | ⏸️ **Aşağıda** — kullanıcı günün sonuna bıraktı |
| 4 | Sentry (hata izleme) | ⏸️ **ERTELENDİ bölümünde** — kullanıcı erteledi |
| 5 | Arama sunucuya | ✅ Kodda — deploy bekliyor |
| 6 | Excel'de şişen hücreler | ✅ Kodda — deploy bekliyor |
| 7 | PDF/Excel'de fotoğraf | ✅ Kodda — deploy bekliyor |
| 8 | **DEPLOY** | ⬜ 3 commit canlıya çıkmadı |

## 3. Uzak depo (private GitHub) — ~15 dk
Kod **yalnızca kullanıcının diskinde**. Disk giderse 7 aylık iş gider. Sunucudaki kopya
bir yedek değildir: git geçmişi yok, sadece son hâli var.
**Kullanıcı bunu bilerek günün sonuna bıraktı** — "canlı test için hazır olunduğunda".

## 8. Deploy — biriken 3 commit canlıya
`b1f2b9a` (yedek betiği — betik zaten elle kuruldu, kalanı kod), `6d6a0dc` (arama),
`300b497` (Excel + PDF). Yöntem `deploy/DEPLOY.md`'de; `git archive` → `scp` → `tar`
→ `chown` → `systemctl restart santiye`. Claude'un deploy komutu izin
sınıflandırıcısınca bloklanır, **kullanıcı `!` ile kendi çalıştırır ve o satır
Git Bash'tir** (PowerShell değil).

---

# F. Kullanıcı düzenlemeleri

Kullanıcının **kullanım deneyimi** notları. Canlı test sürdükçe buraya eklenecek.
Teknik borç değil — uygulamayı kullanan insanın gördüğü şeyler.

### F1. Kusur listesi sıralaması — ⬜ SIRADA, kullanıcıdan ayrıntı bekleniyor
İlk girilen kusur **en üstte** durmalı ve liste giriş sırasını takip etmeli.
Şu an listeler yeniden eskiye (`-created_at`) sıralı; kullanıcı kayıtları girdiği
sırayla takip etmek istiyor.

**Sorulan ama henüz cevaplanmayan:** hangi ekranlar (panel / arşiv / CİMER / hepsi),
ve ölçüt kayıt tarihi mi yoksa başka bir şey mi (ada-blok sırası gibi).

Etkilenen yerler tek tek gezilmeli — sıralama her birinde ayrı tanımlı:
`views/panel.py` (`_birlesik_sayfa` çağrısı), `views/raporlar.py` (`_arsiv_filtreleri`
sonundaki `order_by`), CİMER listesi ve modellerin `Meta.ordering`'i. Excel/PDF
çıktıları da aynı sırayı izlemeli, yoksa ekran ve kâğıt farklı sıra gösterir.

### F2. …
*(canlı testten gelecekler buraya)*

---

# ERTELENDİ — unutulmadı, sırası gelmedi

Hepsi doğru iş. Hiçbiri **tek firmalı, yayınlanmamış** bir üründe bugün getiri sağlamıyor.
Yanlarında geri gelme koşulları yazılı.

## Altyapı

| İş | Neden değerli | Ne zaman geri gelir |
|---|---|---|
| **4. Sentry (hata izleme)** | Canlıda bir sayfa patladığında hangi satır, hangi kullanıcı, hangi veriyle patladığı e-postaya düşer. Şu an bir kullanıcı hata alsa, söylemedikçe öğrenemeyiz. DSN `local_settings.py`'ye yazılır, git'e girmez | **Kullanıcı erteledi** (22 Tem): "çok acil değilse sonra". Tek başına bitirilemez — sentry.io'da hesap açıp DSN alınması gerekiyor. Canlı testte ilk gerçek hata yaşandığında değeri anlaşılacak; **canlı test başlamadan önce yapılması en mantıklısı** |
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
| **Ada benzersizliği regresyon testi** (D5) | C1 düzeltildi, 5 testle korunuyor. Ama Excel/PDF çıktılarında ada filtresi hâlâ ada *adına* göre mi süzüyor, kontrol edilmeli. `_arsiv_filtreleri` sayısal olmayan `?ada=` değerinde hâlâ `ada__ad`'e düşüyor (eski bağlantılar için bilinçli) — o yol iki şantiyenin aynı adlı adasını birleştirir | **6/7 yapılırken bakılacaktı, BAKILMADI.** Ekranlar artık her zaman kimlik ürettiği için pratikte tetiklenmiyor; ikinci şantiye açılmadan önce kapatılmalı |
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
- **Yedeği kendi bilgisayarına indir** — yedekler yalnızca sunucunun diskinde duruyor;
  disk giderse yedek de gider (bu bir kez yaşandı, eski sunucu iptal edilmişti).
  Canlı test başlamadan önce bir kez, sonra ayda bir. **Git Bash** (`!` satırı):
  ```
  mkdir -p /c/Users/yusuf/projeys_yedek && cd /c/Users/yusuf/projeys_yedek && \
  scp -i ~/.ssh/santiye_vds "root@185.22.184.182:/opt/backups/*_$(date +%F)_*.gz" . && ls -la
  ```
  İndirdikten sonra sağlamlık kontrolü:
  `cd /c/Users/yusuf/projeys_yedek && for f in *.gz; do gzip -t "$f" && echo "OK $f" || echo "BOZUK $f"; done`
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
| `d101346` | Yapılacaklar canlı teste göre yeniden sıralandı |
| `b1f2b9a` | Yedek: geri yükleme kanıtlandı · sessiz başarısızlık kapatıldı · tetikleyici bulunup belgelendi |
| `6d6a0dc` | **5.** Arama sunucuya taşındı (C1) + çok satırlı `{# #}` yorumu hatası (2 şablon) |
| — | **6.** Excel satır yükseklikleri düzleşti (B1) · **7.** Arşiv PDF'ine fotoğraflar (B2) |

**Öğrenilen desen:** bulunan hataların neredeyse hepsi *sessiz*di — çökmüyor, hata
vermiyor, sadece yanlış sonuç veriyorlardı. `distinct()` çalışmıyordu, kapanış zamanı
iki türlü hesaplanıyordu, 41 test toplanmıyordu ama ekranda "OK" yazıyordu.
Bu yüzden eklenen testler tek tek hataları değil, **hata sınıflarını** kapatır.
