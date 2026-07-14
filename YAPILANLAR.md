# Şantiye Takip — Yapılanlar Günlüğü

## 📅 14 Temmuz 2026 — (7. tur)

### 🎨 Arayüz: "amatör" hissinin kaynağı bulundu — sistem yokluğu

Renk ya da font seçimi kötü değildi; sorun bunların **bir sisteme bağlı olmamasıydı.**
Ekranlar tek tek, elle, birbirinden kopyalanarak yazılmıştı.

**Bulunan somut çürüme:**
- `.dashboard-table` **6 ayrı şablonda** yeniden tanımlanmıştı — her birinde farklı padding
  (0.85 / 0.9 / 1 / 1.1rem) ve farklı font (0.72 / 0.75 / 0.78 / 0.88 / 0.9rem).
  **Hiçbir tablonun hizalanmamasının sebebi buydu.**
- `.btn-inspect` 5 şablonda vardı ama **ekip_listesi.html'de YOKTU** → "Düzenle" linki
  tarayıcının **ham mavi altı çizili** hâlinde kalıyor ve yandaki butonun altında kesiliyordu.
- `.empty-state` 5 yerde, `.btn-delete` 2 yerde ayrı ayrı tanımlıydı.
- **Toplam 111 tekrarlanan kural** tek merkeze devredildi.

**Kurulan sistem** (`static/css/styles.css` → "TASARIM SİSTEMİ"):
- **Boşluk ölçeği** (`--sp-1..12`) ve **tipografi ölçeği** (`--fs-xs..3xl`). Artık rastgele
  `0.85rem` / `1.75rem` yok — her padding ölçekten seçiliyor. Profesyonel hissin
  en büyük tek kaynağı bu.
- Tablo, buton, rozet, boş ekran, metrik kartı, filtre çubuğu, sekme — **hepsi tek yerde.**
- Global `a` kuralı: hiçbir yerde ham mavi link kalamaz.

### 🧹 Düzeltilenler
- **Renk enflasyonu:** 5 rol rengi (amber/cyan/turuncu/teal/pembe) **kaldırıldı** — ekip listesi
  gökkuşağı gibiydi. Rol bir *durum* değil, *sıfattır*; renk taşımaz. Hepsi nötr gri;
  yalnızca dış denetçi (TOKİ/UBM) amber noktayla ayrışıyor. Renk bütçesi durumlara saklandı.
  İş Arşivi'ndeki 3 ayrı renkli çıktı butonu (amber/yeşil/kırmızı) da tek görünüme indi.
- **Yetim kartlar:** Panelde 5 metrik kartı vardı; 4'ü üstte, CİMER tek başına altta kalıyordu.
  CİMER artık **ince bir şerit**, ızgara 4'lü ve dengeli. İş Analizi'nde 6 KPI kartı da
  5+1 yerine **3×2** oldu.
- **Dikey israf:** İki ayrı tam genişlik filtre şeridi (Ada + Durum) inceltildi.
- **Tablo hijyeni:** Sütun başlıkları artık satır kırmıyor, satır yükseklikleri eşit,
  hücre içindeki süs ikonları (📍🕐👤) kaldırıldı — bilgi taşımıyorlardı.
- **Logo:** Yan yana iki amber çip (`[ŞANTİYE][TAKİP]`) → tek işaret + kelime markası.
- **Giriş ekranı:** Ortadaki tek kart → iki panelli düzen. **Altındaki "TEST HESAPLARI"
  kutusu kaldırıldı** — ekranda `sef / Santiye123!` yazıyordu; bir ürün için bunun tek
  anlamı "bu bir demo" idi. (Demo hesapları README'de duruyor.)
- **Detay ekranı:** Süreç paneli `height:100%` yüzünden sol sütun boyuna uzayıp altında koca
  bir boşluk bırakıyordu — düzeltildi. Durum geçmişindeki **her not kırmızı "red kutusu"**
  gibi görünüyordu (atama ve onay notları dahil); nötrleştirildi.
- **Mobil:** Tek kayıt 7 satır yer kaplıyordu. Kompakt kart düzenine geçildi —
  panel sayfası **7142px → 4746px** (%33 kısaldı).

**Test:** 76/76 geçiyor — işlevde hiçbir değişiklik yok, yalnızca sunum.

---

## 📅 14 Temmuz 2026 — (6. tur)

### 🏛️ TOKİ / UBM yetkilileri artık sistemi kullanabiliyor

**Bulunan sorun:** TOKİ ve UBM yetkilileri **hiçbir şantiyeye bağlı değildi**. Şantiye kapsamı
her sorguya uygulandığı için (`apply_santiye_scope`) panelleri, CİMER listeleri ve arşivleri
**tamamen boş geliyordu** — rollerindeki "tüm kusurları görebilir" yetkisi hiçbir işe yaramıyordu.
Üstelik kayıt açma yetkileri de kapalıydı, yani **hiçbir şey bildiremiyorlardı**.

- Yeni rol bayrağı **`can_view_all_santiyeler`** (denetçi). TOKİ/UBM artık şantiyeye
  atanmadan **tüm şantiyeleri görür**. Kural tek yerde: `visible_santiye_ids()`.
- **Yönetim ekranları kapalı kaldı:** Şantiye Yönetimi, Ekip, Rol, Personel, Atama Süreleri
  hâlâ yalnızca yöneticide. Denetçi **görür ve bildirir**, yönetmez.

### 📣 Kurum bildirimi akışı (bildir → ata → yap → sonuç)

Yeni iki durum: **Atama Bekliyor** (`PENDING_ASSIGN`) ve **Talep Reddedildi** (`TALEP_RED`).
`assigned_to` / `atanan_usta` artık boş olabiliyor (atanmamış kayıt).

1. **Yetkili bildirir** ("Sorun Bildir" / "CİMER Bildir"). Usta seçmez, fotoğraf zorunlu değil.
   Kayıt **Atama Bekliyor** düşer → **yöneticiye ve o şantiyenin şefine anlık bildirim**.
2. **Yönetici/şantiye şefi** yeni **"Atama Bekleyenler"** ekranından (yan menüde kırmızı rozet)
   ya **usta atar** (kayıt normal akışa girer) ya da **gerekçeli reddeder**.
   Başka şantiyenin ustası atanamaz — form seviyesinde doğrulanır.
3. **Usta işi yapar**, şef kontrol edip kapatır (mevcut akış aynen).
4. **Yetkili sonucu öğrenir:** iş kapanınca **✅ olumlu**, talebi reddedilince
   **❌ olumsuz (nedeniyle birlikte)** bildirim alır.
- Yeni **"Bildirdiklerim"** ekranı: bildirdiği işlerin güncel aşaması, atanan usta, red nedeni.

**Not:** Reddedilen talepler **İş Arşivi'ne girmez** — arşiv "yapılmış işler" demektir, reddedilen
bir bildirimin ustası/onaylayanı/kapanışı yoktur. Bunlar panelde "Reddedildi" filtresiyle görünür.

### 🏷️ "Tüm Şantiyeler" ibaresi
- Panelde ve İş Analizi'nde ilk sekme artık **yalnızca yöneticide** "Tüm Şantiyeler" yazıyor.
  Çoklu şantiyede çalışan şef/usta **"Şantiyelerim"**, denetçi kurum **"Tüm Şantiyeler (Denetim)"** görüyor.
  (Kapsam zaten doğruydu; yanıltıcı olan etiketti.)

### 🐛 Yol boyunca düzeltilenler
- **CİMER kaydı açılınca kimseye bildirim gitmiyordu** (kusurda gidiyordu) — simetri kuruldu.
- Panelde şantiye sekmesi seçiliyken **CİMER sayaçları yalnızca yöneticide** süzülüyordu;
  şef/usta için sekme sayıları yanlış geliyordu. Düzeltildi.

**Test:** 65 → **76 test**, hepsi geçiyor. Ayrıca akış gerçek sunucuda uçtan uca sürüldü
(TOKİ bildirdi → şef attı → usta yaptı → kapandı → TOKİ olumlu bildirim aldı; red dalı da denendi).

---

## 📅 13 Temmuz 2026 — (5. tur)

### 🔒 GÜVENLİK: Dışa aktarmada veri sızıntısı kapatıldı

Görünürlük kuralı **yalnızca ekranlarda** uygulanıyordu. Kusur CSV'si (`kusur_export_csv`) ve
yazdırma raporu (`KusurRaporView`) yalnızca şantiye izolasyonu yapıyordu:
**usta, `/disa-aktar/kusur.csv` adresini açarak panelde göremediği (başkasına atanmış) tüm
kusurları indirebiliyordu.**

- Kural **tek merkeze** taşındı: `gorunur_kusurlar()` / `gorunur_cimerler()`.
- Kontrol paneli, CİMER listesi, iş arşivi, CSV, Excel, PDF ve yazdırma — **hepsi** artık bu
  yardımcıları kullanıyor. Kural bir yerde tanımlı olduğu için yeni ekran/çıktı eklenince
  kapsam dışı kalamıyor.
- Kural: Yönetici → her şey · Şantiye Şefi → kendi şantiyeleri · Kısım Şefi → kendi ustaları ·
  **Usta/Personel → yalnızca kendine atanan işler + kendi geçmişi**.
- Sızıntıyı ispatlayan **7 regresyon testi** yazıldı.

### 📊 Excel çıktıları düzeltildi (taşma)
- Uzun metinler (açıklama, şikayet metni, durum geçmişi) artık **hücre içinde kaydırılıyor** —
  yandaki hücrenin üstüne taşmıyor.
- Sütun genişlikleri içerik tipine göre: tarih dar, açıklama geniş (üst sınır korunuyor).
- Başlık satırı sabit + **otomatik filtre okları**.
- Özet sayıları (mesai günü, kapatılan iş…) artık **gerçek sayı** — Excel'de toplanabiliyor.
- Üç Excel çıktısının hepsini kapsıyor (ayrılan personel, ayrılanlar listesi, iş arşivi).

### 🎨 Arayüz
- İş Arşivi'ndeki **"Temizle" butonunun yazısı taşıyordu** (`display` tanımı yoktu, satır içi
  eleman olarak davranıp dikey dolguyu taşırıyordu). Düzeltildi; filtre butonları artık eşit
  yükseklikte ve yazı kırılmıyor. Diğer tüm butonlar tarandı, benzer sorun yok.

**Test:** 54 → **65 test**, hepsi geçiyor.

---

## 📅 13 Temmuz 2026 — (4. tur)

### 🗂️ Proje artık Git'te (önemli)
Proje bugüne kadar **hiç versiyon kontrolünde değildi**. `git init` yapıldı:
- `main` dalı = sistemin çalışan hali. Deneysel işler ayrı dalda yapılıp beğenilirse birleştiriliyor.
- `.gitignore`: `venv/` (68 MB), `db.sqlite3`, `media/`, `public_html/static/` depoya girmez.
- Veritabanının tarihli yedeği alındı (`db_yedek_*.sqlite3`).

### ✨ Mikro-etkileşimler (ölçülü doz)
- Ortak hareket ritmi: tek süre/eğri seti (`--gecis` değişkenleri) — dağınık animasyon yok.
- Panel metrikleri **0'dan hedefe sayar**; kartlar sırayla belirir (toplam < 300 ms).
- Sayfa geçişinde üstte **ince amber ilerleme çubuğu**.
- **Form gönderiminde buton kilitlenir.** Görsel geri bildirimin yanında asıl işi:
  **çift tıklamayla mükerrer kayıt açılmasını engeller** (açık bir riskti).
- Alert kutularında kalan süre çubuğu; yükleniyor iskeleti sınıfı.
- **`prefers-reduced-motion`:** sistemde "hareketi azalt" açıksa tüm animasyonlar durur.
- Tüm hareket `transform`/`opacity` üzerinden (GPU) — sahadaki telefonda takılmaz.

### 🖼️ Görseller
- **Şantiye kapak fotoğrafı** (`Santiye.kapak`) → Şantiye Yönetimi listesi **kapak fotoğraflı kartlara** dönüştü.
- **Profil fotoğrafı** (`UserProfile.foto`) → yan menü avatarı + şantiye personel listesi.
  Fotoğraf yoksa baş harfler gösterilmeye devam eder.
- **Otomatik küçültme** (`kusur_takip/gorsel.py`): telefondan çekilen 3000×2000 fotoğraf →
  1350×900'e iner. EXIF dönüşü uygulanır (fotoğraf yan yatmaz). Bozuk dosyada çökme yok —
  küçültme başarısızsa orijinal kullanılır, yükleme kaybolmaz.
- Formlarda **anında önizleme** (dosya sunucuya gitmeden gösterilir).
- **Boş ekran görselleri:** şantiye / arşiv / personel için elle çizilmiş SVG'ler
  (`templates/parts/`). Dış bağımlılık yok, temaya uyum sağlar.

**Yakalanan hata:** Şantiye ve Ekip formlarında `enctype="multipart/form-data"` eksikti —
bu haliyle fotoğraf yüklemesi **sessizce çalışmazdı**. Düzeltildi.

**Test:** 49 → **54 test**, hepsi geçiyor.

---

## 📅 13 Temmuz 2026 — (3. tur)

### 🎨 Arayüz Yenileme: İnşaat Kurumsal Tema + Daraltılabilir Menü

**Görsel dil değişti:** Koyu cam (glassmorphism) + neon + 3D tilt →
**koyu antrasit + baret sarısı (amber) vurgu, düz opak yüzeyler, keskin kenarlar, az gölge.**

- **Palet:** `--primary` indigo (#6366f1) → **amber (#f0a921)**. Amber üstünde beyaz okunmadığı için
  `--primary-ink` (koyu mürekkep) değişkeni eklendi — butonlarda yazı koyu.
- **Yüzeyler:** `backdrop-filter` (cam) tamamen kaldırıldı, kartlar opak. Köşeler 20px → **6px**.
  Neon glow gölgeler kaldırıldı; durum kartları artık **kalın sol kenar şeridiyle** ayrışıyor.
  3D tilt/kalkma efektleri kaldırıldı (hover'da yalnızca kenar belirginleşiyor).
- **Durum renkleri korundu** (açık/kontrolde/onayda/kapalı) ama neon parlaklığı düşürüldü.
- **Daraltılabilir yan menü:** başlıktaki `«` butonu menüyü 280px → 76px **ikon moduna** alır;
  ikon üstüne gelince isim baloncuğu çıkar. Tercih `localStorage`'da saklanır ve sayfa boyanmadan
  önce uygulanır (titreme yok). Mobilde devre dışı — menü orada zaten tam ekran açılıyor.
- **Açık tema** yeni palete uyarlandı (kağıt beyazı zemin + koyulaştırılmış amber).

**Teknik temizlik:**
- Şablonlarda **sabit kodlanmış 49 indigo renk** ve tüm cam efekti kalıntıları temizlendi;
  hepsi CSS değişkenlerine bağlandı. Artık **tek yerden** (`:root`) renk değiştirilebiliyor.
- Sayfa içi `<style>` bloklarındaki sabit `color: #fff` metinler temaya bağlandı (açık temada
  görünmez metin sorunu önlendi) — buton/rozet üstündeki beyazlar korundu.
- **Yedek:** eski tema `static/css/styles_eski.css` olarak duruyor, geri dönülebilir.

**Test:** 49/49 test geçiyor, 22 sayfanın tamamı açılıyor. İşlevde değişiklik yok.

---

## 📅 13 Temmuz 2026 — (2. tur)

### 📄 Gerçek Excel/PDF Çıktıları, Şantiye Sekmeleri, Süreli Atama, İş Arşivi

**Aşama 7 — Excel/PDF altyapısı**
- `openpyxl` + `reportlab` kuruldu (`requirements.txt`'e eklendi).
- Yeni `kusur_takip/export.py`: gerçek `.xlsx` (biçimli başlık, çok sekme, donmuş satır) ve
  gerçek `.pdf` (A4, künye kutusu, özet kartları, tablo, sayfa numarası, imza alanı) üretir.
- **Türkçe karakter notu:** PDF'te standart Helvetica `ş/ğ/ı/İ` basamıyor. reportlab ile gelen
  **Vera.ttf gömülüyor** — Windows'ta da Linux sunucuda da çalışır, ek font kurulumu gerekmez.

**Aşama 8 — Ayrılan personel dosyası**
- Ayrılanlar ekranında her kişi için **Excel** ve **PDF** butonu + "Tümünü Excel'e Aktar".
- **Excel:** 3 sekme — `Künye` (bilgiler + özet), `Puantaj` (tüm mesailer), `Yaptığı İşler` (kusur + CİMER).
- **PDF (daha detaylı):** künye, çalışma özeti (toplam çalışma/mola, kapatılan/açık iş),
  puantaj dökümü (toplam satırlı), iş dökümü (**her işin durum geçmişiyle**), CİMER tablosu, imza alanı.

**Aşama 9 — Çoklu şantiye sekmeleri**
- Şantiye seçici artık sadece admin'de değil: **birden fazla şantiyede çalışan usta/şef** de
  panelde **sekmelerle** (`Tümü | rams2 | rams3`) geçiş yapıyor. İş Analizi ekranında da geçerli.
- Tek şantiyedeki kullanıcıya sekme gösterilmez (kalabalık yapmasın).
- **Güvenlik:** URL'den (`?santiye=<id>`) çalışmadığı bir şantiye zorlanamaz — filtre yok sayılır.

**Aşama 10 — Süreli atama + yönetici onayı**
- Yeni `AtamaSuresi` modeli. Şantiye detayında "Ata" satırında **Görev Bitişi** tarihi (boş = süresiz).
- Süre dolunca kişi **otomatik çıkarılmaz**: yöneticiye **bir kez** bildirim gider ve yeni
  **"Atama Süreleri"** ekranına düşer. Yan menüde kırmızı sayı rozeti çıkar.
- Yönetici üç seçenekten birini seçer: **Kaldır** / **Uzat** (yeni tarih) / **Süresiz Yap**.
- "Kaldır" kişiyi yalnızca o şantiyeden çıkarır — hesabı kapatılmaz, diğer şantiyeleri korunur.
- Şantiye detayında süreli görevler "Bitiş: gg.aa.yyyy", süresi geçenler kırmızı "Süre doldu" rozetiyle.

**Aşama 11 — Genel iş arşivi**
- Yeni **"İş Arşivi"** ekranı (yan menüde): kapatılmış kusurlar + çözülmüş CİMER şikayetleri.
- Filtreler: şantiye, ada, işi yapan, tür, tarih aralığı + canlı arama.
- **Yazdır** (temiz rapor sayfası), **Excel** ve **PDF** çıktıları — filtreler çıktıya da yansır.
- Kapsam: admin tümünü, şef kendi şantiyelerini, **usta yalnızca kendi tamamladığı işleri** görür.

**Aşama 12 — "Personel" rolü + rol doğrulaması**
- Yeni **Personel** rolü: usta gibi **iş yapar** (tamamlanma fotoğrafı + puantaj), kontrol/onay yetkisi yok.
  Demo hesabı: `personel / Santiye123!`
- Rol ayrımı testle sabitlendi: **Şef kontrol eder/kapatır/ekip yönetir ama sahada iş yapmaz;
  Kısım Şefi ara kontrol yapıp şefe gönderir; Usta ve Personel işi yapar.**

**Test:** Test sayısı **25 → 49**. Tüm sayfalar (22 rota) gerçek veritabanıyla açılıyor.

---

## 📅 13 Temmuz 2026

### 👥 Çoklu Şantiye Ataması + Ayrılan Personel Arşivi

**Sorun:** Bir kişi (şef/usta) yalnızca **tek şantiyeye** bağlanabiliyordu. Aynı kişiyi ikinci
şantiyede çalıştırmak için **ikinci bir hesap açmak** gerekiyordu. Ayrıca işten ayrılanlar için
bir akış yoktu; "Sil" butonu kişiyi gerçekten siliyor ve **tüm iş geçmişini de yok ediyordu**.

**Aşama 1 — Veri modeli**
- `UserProfile.telefon` alanı eklendi.
- `UserProfile.santiyeler` (**çoklu şantiye**, M2M) eklendi. `santiye` alanı **"birincil şantiye"**
  olarak kaldı (yeni kayıt/puantaj bunun üstüne açılır).
- Yeni `AyrilanPersonel` modeli (ad, telefon, rol, şantiyeler, neden, tarih, işlemi yapan).
- Migrationlar: `0012_userprofile_santiyeler_...`, `0013_santiye_baglarini_tasi` (mevcut şantiye
  bağları otomatik yeni alana kopyalandı — eski veriler bozulmadı).

**Aşama 2 — Çoklu şantiye izolasyonu**
- `visible_santiye_ids()` artık şeflik + çoklu atama + birincil şantiyenin **birleşimini** döndürür.
- İki şantiyede çalışan bir usta **tek hesapla** ikisinin de işlerini/bildirimlerini görür.
- Ekip listesi, personel durumu, usta seçim listeleri çoklu atamaya göre çalışıyor.
- Ekip Ekle/Düzenle formunda **telefon** ve **çoklu şantiye seçimi** (Ctrl ile birden fazla).

**Aşama 3+4 — Şantiye detay sayfası + tek tuşla atama** (Şantiye Yönetimi → şantiye adına tıkla)
- Rol başlıkları altında gruplu personel: Şantiye Şefleri / Kısım Şefleri / Taşeron Ustalar / Diğer.
- Her satırda ad, **telefon**, e-posta, bağlı kısım şefi, "Mesaide" ve **"Ayrıca: X Şantiyesi"** rozeti.
- **"Mevcut Personeli Bu Şantiyeye Ata"** paneli: arama + **tek tuşla "Ata"**. Kişi başka şantiyede
  çalışıyor olsa bile **ek olarak** atanır, eski şantiyesinden kopmaz — **yeni hesap açılmaz**.
- Rolü "Şantiye Şefi" olan kişi atanınca şantiyenin şef listesine de eklenir. Kişiye bildirim gider.
- "Çıkar" butonu: kişiyi sadece o şantiyeden çıkarır, hesabı silmez.

**Aşama 5 — İşten ayrılan personel**
- Ekip Yönetimi ve şantiye detayındaki **"İşten Ayrıldı"** butonu → neden (İstifa / İşten Çıkarıldı /
  Sözleşme Bitti / Diğer) + açıklama + onay kutusu.
- İşlem: hesap **kapatılır (bir daha giriş yapamaz)**, şantiye bağları koparılır, açık mesaisi
  otomatik paydos edilir, kişi **Ayrılanlar** arşivine yazılır.
- **Geçmiş kusur/CİMER/puantaj kayıtları korunur.** (Gerçek silme, `Kusur.assigned_to` CASCADE
  olduğu için iş geçmişini de yok ederdi — bu yüzden "kapat + arşivle" tercih edildi.)
- **Ayrılan Personel** ekranı (yan menüde): arama + neden filtresi + **"İşe İade"** butonu.
- Eski tehlikeli "Sil" rotası artık silmiyor, güvenli ayrılma ekranına yönlendiriyor.

**Aşama 6 — Test**
- Test sayısı **10 → 25**. Yeni testler: çoklu atama yeni hesap açmıyor mu, iki şantiyedeki usta
  ikisinin işlerini görüyor mu, ayrılan giriş yapabiliyor mu (yapamamalı), **ayrılınca iş geçmişi
  duruyor mu**, işe iade, yetki kontrolleri.
- 16 sayfanın tamamı gerçek veritabanıyla açılıyor (smoke test).

**Not:** Tüm bu ekranlar **yalnızca yönetici (admin)** erişimine açıktır.

---

## 📅 12 Temmuz 2026

### 🚚 Taşıma & Altyapı Düzeltmeleri
- Proje **OneDrive dışına** taşındı: artık `C:\santiye_takip` (kırmızı X / senkron sorunları bitti).
  - Masaüstünde **"Santiye Takip Baslat"** kısayolu oluşturuldu → tek tıkla çalışır.
  - Eski `OneDrive\Desktop\santiye_takip` klasörü **kullanılmıyor** (silinmedi, VS Code açık tutuyor).
  - ⚠️ Bundan sonra hep `C:\santiye_takip` kopyası kullanılacak.
- `baslat.bat` sağlamlaştırıldı: PATH yerine önce `venv` Python'ını kullanır, hata olursa pencere açık kalır.
- **Hata düzeltmesi:** Şantiye Yönetimi sayfası açılışta 500 (`FieldError`) veriyordu — eski `manager`
  alanı `sefler` (M2M) ile değiştirildi. Düzeltildi.

### 🔔 Yeni Özellik Seti (Bildirim + Görev + Panel + Personel)

**Aşama 0 — Uygulama içi bildirim (🔔)**
- Zil + kırmızı okunmamış rozeti (yan menü + mobil üst bar), ~20 sn'de bir otomatik tazeleme.
- Bildirimler sayfası, tıkla → ilgili kayda git + okundu işaretle, "Tümünü okundu işaretle".
- Django admin'de Bildirimler kaydı.

**Aşama 1 — Sorun bildiriminde anlık bildirim**
- Yeni kusur/sorun açılınca: yönetici + şantiye şefi "Yeni sorun bildirildi", atanan usta "git bak"
  bildirimi alır (kaydı açan hariç).

**Aşama 2 — Görev atama (admin + şantiye şefi)**
- "Görev Ata" ekranı: kişi seç → görev otomatik onun şantiyesine bağlanır, kişiye anlık bildirim.
- Fotoğraf **zorunlu değil** (daire sakini bildirince fotoğrafsız görev açılabilir).
- Şef yalnızca **kendi şantiyesindeki** kişiye atayabilir; başka şantiyeye atama reddedilir.

**Aşama 3 — Kontrol paneli "sorunlu daireler" netleştirme**
- Listeye **fotoğraf sütunu** (thumbnail; yoksa placeholder) eklendi.
- Ada seçilince **"{Ada} — Sorunlu Daireler"** bağlam başlığı + kayıt sayısı.
- Durum filtresi korundu.

**Aşama 4 — Personel durumu ("kim hangi şantiyede")**
- Admin ekranı: her şantiye altında kişiler + rolleri + bağlı kısım şefi + "Mesaide" rozeti.
- Şantiyeye atanmamış kişiler ayrı uyarı kartında.

**Ek — Şantiye Şefi yetkileri**
- Şef artık **görev atayabilir** (kendi şantiyesine) ve **puantajlara onay/red** verebilir
  (puantaj zaten `can_manage_team` ile açıktı, doğrulandı).

### 🗄️ Teknik Notlar
- Yeni migrationlar: `0010_bildirim`, `0011_alter_kusur_initial_image`.
- Yeni dosyalar: `context_processors.py`, `templates/bildirim_listesi.html`, `templates/gorev_ata.html`,
  `templates/personel_durum.html`.
- Demo giriş: **admin / Santiye123!** (sef / kisim / usta / toki / ubm aynı şifre).
- Tüm aşamalar tek tek test edildi (giriş → gezinme → bildirim → görev → puantaj → personel).

---

## 🔜 Yarın için olası devam maddeleri (öneriler)
- [ ] E-posta / telefon push bildirimi (Aşama 5 — opsiyoneldi).
- [ ] Kısım Şefi'ne de görev atama / puantaj onay yetkisi vermek (istenirse).
- [ ] Bildirim sesi / masaüstü tarayıcı bildirimi.
- [ ] "Görev Ata" için CİMER şikayetlerini de kapsama.
- [ ] Personel ekranından doğrudan şantiye atama/değiştirme kısayolu.

> Not: Bu liste sadece fikir; yarın ne isteyeceğine sen karar verirsin.
