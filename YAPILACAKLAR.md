# Yapılacaklar

Bu dosya **sıradaki işleri, gerekçeleriyle** tutar. Terminal kapansa da burada durur.
Bir iş bitince satırı sil ve commit mesajına neden bittiğini yaz.

**Son güncelleme:** 22 Temmuz 2026 (akşam)
**Bağlam:** Ürün **henüz yayınlanmadı**, tek firma var (İntek). Sıradaki aşama
kullanıcının **canlı testi**.

---

## ⚠️ CANLIDA NE VAR, KODDA NE VAR — önce buraya bak

İkisi AYNI DEĞİL. Bu ayrım kaybolursa "düzelttik" denen bir şeyin kullanıcıda hâlâ
bozuk olduğu fark edilmez.

| | Durum |
|---|---|
| **Canlıdaki uygulama** | `cb989fc` (G10a) — 22 Tem gecesi deploy edildi, yerel `main` ile **aynı** |
| **İstisna** | Yedek betiği sunucuda **elle kuruldu**, o iş canlıda çalışıyor |
| **Testler** | **277 test**, iki turda da yeşil |
| **Uzak depo** | **YOK** — kod yalnızca bu diskte (madde 3) |

### ⚠️ CANLIDAKİ VERİ GÖSTERMELİK

Kullanıcının 22 Tem'deki sözü: canlıdaki veri şu an **sunum amaçlı**. Gerçek
veriye geçildiğinde **kendisi haber verecek** ("artık veriler gerçek ve güvenlik
hat safhada olmalı"). O cümle duyulunca aşağıdaki kapı açılır.

**Gerçek veri kapısı — o an ZORUNLU olanlar:** Sentry (madde 4) · G7'nin
güvenlik yarısı (Excel/PDF sunucuda kapansın) · `/security-review` bir kez ·
yedeğin kullanıcı diskine indirilmesi · Gizlilik Politikası (D3).

**Sentry kullanıcının isteğiyle her oturumda hatırlatılır.**

### 🔵 SIRADAKİ İŞ: madde 3 — uzak depo (15 dk, canlıya dokunmaz)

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

**Bu deploy'a özel uyarı:** CSS büyük ölçüde değişti (425 satır şablondan
`styles.css`'e taşındı). Detay sayfaları **stilsiz görünürse** sebebi
`public_html/static/` altındaki bayat `collectstatic` kopyasıdır — o tuzağın
tetiklenme ihtimali bu deploy'da her zamankinden yüksek.

**Deploy sonrası gözle bakılacak:** kusur detay + CİMER detay ekranları (CSS
taşındı) · panelde ilk girilen kaydın en üstte olması · yeni kusurda şantiye
seçmeden kaydetmeyi denemek (hata vermeli) · ustanın "İşi Bitir" ekranında video
alanının görünmesi.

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
| 3 | Uzak depo (private GitHub) | ⬜ **~15 dk** — kod hâlâ tek diskte |
| 4 | Sentry (hata izleme) | ⏸️ ERTELENDİ — kullanıcı erteledi |
| 5 | Arama sunucuya | ✅ Kodda — deploy bekliyor |
| 6 | Excel'de şişen hücreler | ✅ Kodda — deploy bekliyor |
| 7 | PDF/Excel'de fotoğraf | ✅ Kodda — deploy bekliyor |
| 8 | **DEPLOY** | 🔴 **SIRADAKİ İLK İŞ** — yukarı bak |

---

# G / T serisi — 22 Tem akşamı kararlaştırıldı

## Bitenler (bu oturumda)

| # | İş | Commit |
|---|---|---|
| G1 | Şantiye seçimi zorunlu (kusur + CİMER + görev atama) | `49ed78f` |
| G2a | Kayıt açarken fotoğraf zorunlu DEĞİL (isteyen yükler) | `49ed78f` |
| G2b | Usta işi bitirirken foto, video ya da ikisi birden | `49ed78f` |
| G3 | Platform girişindeki "telefon klavyesi…" yazısı | Zaten `6d6a0dc`'de düzelmiş, deploy bekliyor |
| G4 | Panel + CİMER listesinde **ilk giren en üstte** (F1) | `097436a` |
| T1 | 642 ölü import silindi | `fab886c` |
| T2 | ~425 satır kopya CSS `styles.css`'e taşındı | `fab886c` |
| T3 | İkiz ayrışma koruması (test) | `fab886c` |
| G10a | **Kanamayı durdur** — red artık kanıt silmiyor, turlar korunuyor | aşağıda |
| G7 | Usta ekranı sadeleşti + dışa aktarım saha çalışanına kapandı | aşağıda |

### G7 nasıl çözüldü (deploy bekliyor)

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

### G10a nasıl çözüldü (deploy bekliyor)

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

| # | İş | Süre | Not |
|---|---|---|---|
| **G6** | Silme (onaylı, gerçek silme) | 45 dk | ⬅️ sıradaki |
| **G8** | Aynı konuma tekrar giriş uyarısı | 1 saat | |
| **G10b** | Tam zaman tüneli (forum geçmişi) | 3–4 saat | |
| **G9** | Bir göreve çoklu usta | 2,5–3 saat | sahada ÇİFT usta gidiyor — zorunlu |
| **G5** | Düzenleme (şef + kısım şefi) | 1,5 saat | |
| **G6** | Silme (onaylı, gerçek silme) | 45 dk | |

Toplam ~10 saat. Sıra tesadüfi değil, gerekçeleri aşağıda.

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

- **Deploy** (yukarıdaki üç komut)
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

**Öğrenilen desen:** bulunan hataların neredeyse hepsi *sessiz*di — çökmüyor, hata
vermiyor, sadece yanlış sonuç veriyorlardı. `distinct()` çalışmıyordu, kapanış zamanı
iki türlü hesaplanıyordu, 41 test toplanmıyordu ama ekranda "OK" yazıyordu, şantiye
seçilmeden kayıt başka şantiyeye düşüyordu, iki ikiz şablon aynı bileşeni farklı
gösteriyordu. Bu yüzden eklenen testler tek tek hataları değil, **hata sınıflarını**
kapatır.
