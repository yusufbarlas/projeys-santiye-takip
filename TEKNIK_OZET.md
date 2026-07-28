# ProjeYS — Eksiksiz Teknik Özet Dokümanı

**Hazırlanma tarihi:** 28 Temmuz 2026
**Kaynak:** kod tabanının doğrudan taranması (modeller, view'lar, routing, middleware, settings, yönetim komutları)
**Amaç:** projenin mimarisini ve iş mantığını dışarıdan bir mimara/uzmana eksiksiz aktarmak

> Bu doküman kodun **o anki gerçek hâlini** anlatır, tasarım niyetini değil.
> Ölçülen sayılar (satır, model, test adedi) taramadan gelir.
> Sunucu adresi, şifre ve anahtar gibi gizli değerler **bilerek dışarıda bırakılmıştır.**

---

## 1. Projenin Amacı ve İş Mantığı

### 1.1 Ne işe yarar

ProjeYS, **toplu konut şantiyelerinde imalat kusurlarının ve resmî vatandaş şikâyetlerinin
uçtan uca takibini** yapan, çok firmalı (SaaS) bir web uygulamasıdır. Ek olarak saha
personelinin **mesai (puantaj)** takibini yürütür.

Çözdüğü asıl problem: bir dairede tespit edilen eksiğin *kim tarafından, ne zaman, hangi
kanıtla* giderildiğinin ve *kimin onayladığının* kayıt altına alınması. Sistem her adımda
**fotoğraf/video kanıtı** ve **yazılı not** zorunlu tutarak, sonradan itiraz edilemeyecek
bir denetim izi üretir.

### 1.2 Üç iş alanı

| Alan | Model | Ne temsil eder |
|---|---|---|
| **Kusur** | `Kusur` | İmalat eksiği (boya, sıva, tesisat…) — iç kaynaklı tespit |
| **CİMER Şikâyeti** | `CimerSikayet` | Vatandaşın resmî kanaldan yaptığı şikâyet — **yasal cevap süresi** var |
| **Puantaj** | `Puantaj` + `Mola` | Mesai takibi — ayrı ve bağımsız akış |

**Kusur ve CİMER birbirinin ikizidir:** aynı durum akışı, aynı kanıt kuralları, aynı
konum yapısı; ama **ayrı modeller ve ayrı görsel/geçmiş tabloları**. Bu bilinçli bir
karardır (bkz. §8.3) — CİMER'e özgü alanlar (`resmi_sure_sonu`, `hak_sahibi`,
`sikayet_no`, tutanak çıktısı) birleştirilmiş bir modelde her yerde özel durum olurdu.

### 1.3 Ana iş akışı — kusur yaşam döngüsü

```
                     ┌──────────────────┐
   (TOKİ/UBM bildirir)│ PENDING_ASSIGN   │  Atama Bekliyor
                     │ (ustası yok)      │
                     └────────┬─────────┘
                        admin/şef atar
                              ↓
   (şef/kısım şefi açar) ┌────────┐
   ──────────────────────►│  OPEN  │  Açık — usta atanmış, iş başlamamış
                          └───┬────┘
        usta: "İşe Başla"     │  ZORUNLU: giriş notu + en az 1 foto/video
                              ↓
                    ┌──────────────────┐
                    │   IN_PROGRESS    │  Usta Sahada
                    └────────┬─────────┘
        usta: "İşi Bitir"    │  ZORUNLU: kapanış notu + en az 1 foto/video
                              ↓
                  ┌────────────────────┐
                  │   MASTER_CONTROL   │  Kısım Şefi Kontrolünde
                  └───────┬────────┬───┘
     kısım şefi onaylar   │        │  reddeder → revizyon_no++ → OPEN'a döner
     (ZORUNLU: kontrol    │        │  (hiçbir kanıt SİLİNMEZ, tur olarak saklanır)
      fotoğrafı)          ↓        └──────────────────────┐
              ┌────────────────────┐                      │
              │ AWAITING_APPROVAL  │  Şantiye Şefi Onayında│
              └───────┬────────┬───┘                      │
   şef/TOKİ kapatır   │        │  reddeder ───────────────┘
                      ↓
                 ┌─────────┐
                 │ CLOSED  │  Kapatıldı
                 └─────────┘

   Uç dal:  PENDING_ASSIGN ──(admin/şef geçersiz bulur)──► TALEP_RED
```

**CİMER akışı ikizdir**, tek fark ara durum adları:
`PENDING_ASSIGN → OPEN → IN_PROGRESS → CONTROL → CLOSED`, uç dal `TALEP_RED`.
(CİMER'de `AWAITING_APPROVAL` yoktur — tek kontrol kademesi vardır.)

### 1.4 İş bölümü kuralı — mimarinin omurgası

> **Şef kontrol eder, usta/personel iş yapar.**

- **Şantiye Şefi** saha işi yapmaz — tamamlanma fotoğrafı yükleyemez
  (`can_upload_completed_image=False`)
- **Usta** onay veremez — kapatma/onaylama yetkisi yoktur
- **TOKİ/UBM** denetçidir — sorun bildirir ve nihai kapatmayı verir, ama yönetim
  ekranlarına (ekip, rol, şantiye) giremez

Bu ayrım koda sabit yazılmamıştır; rol nesnesindeki boolean alanlarla ifade edilir (§4).

### 1.5 Kurum bildirimi (TOKİ/UBM) alt akışı

`PENDING_ASSIGN` ve `TALEP_RED` durumları **yalnızca** bu akışta kullanılır:

1. TOKİ/UBM yetkilisi **ustasız** bir sorun bildirir → kayıt `PENDING_ASSIGN` düşer
2. Yönetici/şantiye şefi menüdeki rozetten görür (`bekleyen_talep_sayisi`) ve **usta atar**
   → kayıt `OPEN` olur ve normal akışa girer
3. Ya da bildirimi **geçersiz bulup reddeder** (`talep_red_nedeni` zorunlu) → `TALEP_RED`
4. Her iki sonuç da bildiren kuruma **bildirim olarak döner** (`talep_eden` FK üzerinden)

### 1.6 Kanıt bütünlüğü — "hiçbir şey silinmez" ilkesi

Sistemin en önemli veri kuralı: **red işlemi hiçbir kanıtı silmez.**

- `Kusur.revizyon_no` / `CimerSikayet.revizyon_no` her redde **bir artar**
- Dört medya modelinde `revizyon` damgası var → hangi turda yüklendiği kalıcı
- `KusurGecmisi.kapanis_notu` → ustanın o turdaki notu redde geçmişe **kopyalanır**
  (asıl alan bir sonraki denemede üzerine yazılacağı için)
- Detay ekranında galeri **yalnız güncel turu** gösterir; eskiler *"Önceki Denemeler"*
  bloğunda açılır

---

## 2. Teknoloji Stack'i ve Mimari Yapı

### 2.1 Stack

| Katman | Teknoloji | Sürüm |
|---|---|---|
| Dil | Python | 3.14 |
| Çatı | **Django** | 5.2.16 (LTS) |
| Veritabanı | **PostgreSQL** | 17 |
| DB sürücüsü | `psycopg[binary]` | 3.3.4 |
| Görsel işleme | `pillow` | 12.3.0 |
| Excel çıktısı | `openpyxl` | 3.1.5 |
| PDF çıktısı | `reportlab` | 5.0.0 |
| Web push | `pywebpush` | 2.0.3 |
| Uygulama sunucusu | gunicorn (3 worker) | — |
| Ters vekil | nginx | 1.24 |
| İşletim sistemi | Ubuntu 24.04 (canlı) / Windows (geliştirme) | — |

**Bağımlılık sayısı bilerek düşüktür.** Django REST Framework, Celery, Redis, React/Vue
gibi katmanlar **yoktur**. Arayüz **sunucu tarafında işlenen Django şablonlarıdır**;
JavaScript yalnızca serpiştirilmiş etkileşim içindir (bağımlı dropdown, arama, panel).

### 2.2 Mimari biçimi: modüler monolit

Proje **tek bir Django projesidir** ve **iki uygulama** içerir:

| Uygulama | Sorumluluk | Veritabanı |
|---|---|---|
| `kusur_takip` | Tüm iş mantığı (kusur, CİMER, puantaj, personel, konum) | **Firma DB'si** |
| `firmalar` | Kiracı kaydı + vitrin + platform paneli | **Yalnız `projeys_master`** |

Monolit olmasına rağmen **içeride sıkı modülerlik** uygulanır:

```
kusur_takip/
├── models.py            1.065 satır — TÜM modeller tek dosyada (bildirimsel, düşük yoğunluk)
├── views/               14 modül, 4.795 satır  ← views.py YOKTUR
│   ├── kapsam.py        294  ★ GÖRÜNÜRLÜK KURALLARI — projenin en kritik dosyası
│   ├── ortak.py         684    ikizlerin paylaştığı mantık (silme, tur, bildirim, sayfalama)
│   ├── santiye.py       621    şantiye yönetimi + atama süreleri + arşiv çıktıları
│   ├── panel.py         580    kontrol paneli + iş analizi
│   ├── personel.py      466    personel durumu + ayrılan personel arşivi
│   ├── raporlar.py      430    CSV/Excel/PDF/yazdırma
│   ├── kusur.py         379    kusur ekranları + durum geçişleri
│   ├── cimer.py         345    CİMER ekranları (kusur ikizi)
│   ├── talep.py         279    kurum bildirimi (TOKİ/UBM)
│   ├── konum.py         237    Ada/Blok/Daire/Mahal + cascading JSON
│   ├── puantaj.py       163    mesai/mola
│   ├── ekip.py          137    kullanıcı + rol yönetimi
│   ├── bildirim.py      102    uygulama içi bildirim + web push abonelik
│   └── oturum.py         49    giriş/çıkış (deneme sınırlı)
├── forms/               5 modül, 999 satır
├── tests/               21 modül, 4.982 satır — 328 test
├── management/commands/ kurulum, yeni_firma, tum_firmalar_migrate, sifre_guncelle
├── tenant.py            173  çok-kiracılı yönlendirme + middleware
├── routers.py            35  veritabanı yönlendiricisi
├── export.py            383  Excel/PDF üretim altyapısı
├── gorsel.py                 yüklenen fotoğrafı küçültme
├── push.py                   web push gönderimi
├── giris_sinirlama.py   117  kaba kuvvet koruması
└── context_processors.py     her şablona bildirim/firma/menü verisi
```

**Yürürlükteki kural:** bir Python modülü **800 satırı geçtiyse bölünür**. Bu sayı
tahmin değil, yaşanmış bir sınırdır — `views.py` 3.283 satıra ulaştığında editör yanıt
vermez oldu. Kural `tests/test_yapi.py` ile **otomatik denetlenir**.

`views/__init__.py` tüm alt modülleri yeniden dışa açar; bu sayede `from .views import X`
her yerde çalışmaya devam eder (bölme sırasında hiçbir çağıranın değişmemesi bilinçliydi).

### 2.3 Çok kiracılılık (Multi-tenant) — **veritabanı başına izolasyon**

Seçilen model: **database-per-tenant** (şema paylaşımı veya satır bazlı `tenant_id` değil).

```
                    ┌───────────────────────────────┐
   intek.projeys.com│  SubdomainFirmaMiddleware     │
   ───────────────► │  1. host → kapsam çöz          │
                    │  2. Firma'yı master'dan bul    │
                    │  3. thread-local alias ayarla  │
                    └──────────────┬────────────────┘
                                   ↓
                    ┌───────────────────────────────┐
                    │  FirmaRouter (DATABASE_ROUTER)│
                    │  app == 'firmalar' → master   │
                    │  diğer hepsi → aktif_db()     │
                    └──────────────┬────────────────┘
           ┌───────────────────────┼───────────────────────┐
           ↓                       ↓                       ↓
  ┌────────────────┐     ┌──────────────────┐   ┌──────────────────┐
  │ projeys_master │     │  projeys_intek   │   │ projeys_<firma2> │
  │ Firma          │     │ TÜM uygulama     │   │ TÜM uygulama     │
  │ DemoTalebi     │     │ tabloları        │   │ tabloları        │
  │ (yalnız bunlar)│     │ + kendi auth_user│   │ + kendi auth_user│
  └────────────────┘     └──────────────────┘   └──────────────────┘
```

#### Üç istek kapsamı (`tenant.istek_kapsami`)

| Kapsam | Hangi adres | Ne olur |
|---|---|---|
| `KAPSAM_VITRIN` | `projeys.com`, `www.projeys.com`, **tanınmayan her alan** | `request.urlconf = urls_vitrin` → **uygulama adresleri HİÇ KAYITLI DEĞİL**, Django admin dahil. DB = `default` |
| `KAPSAM_GELISTIRME` | `localhost`, `127.0.0.1`, IP ile başlayan, `*.trycloudflare.com` | Uygulama sunulur, DB = `default` |
| `KAPSAM_KIRACI` | `<sub>.projeys.com` | `Firma` master'dan çözülür, DB = `firma_<sub>`. Bulunamazsa **view'a hiç ulaşmadan 404** |

**Vitrinin ayrı URL haritası olmasının sebebi teknik değil, operasyoneldir:** `admin`
hesabı **her firma veritabanında aynı ad ve şifreyle** bulunur (bilinçli karar,
`ORTAK_HESAP_TANIMLARI`). Çıplak alan uygulamayı sunsaydı, bir firmanın yöneticisi oraya
kendi bilgileriyle girip **boş bir panele** düşer ve verisini kaybettiğini sanırdı.
Adresleri tek tek engellemek yerine **haritada hiç kayıtlı olmamaları** seçilmiştir —
unutulan bir adres açık kalamaz.

#### Kritik izolasyon detayları

1. **Middleware sırası:** `SubdomainFirmaMiddleware`, `SessionMiddleware` ve
   `AuthenticationMiddleware`'den **ÖNCE** çalışır. Aksi hâlde `django_session` ve
   `auth_user` sorguları yanlış veritabanına giderdi.

2. **`SESSION_COOKIE_DOMAIN` ASLA ayarlanmaz.** Django varsayılanı (`None`) çerezi
   isteğin geldiği alan adına birebir bağlar — `intek.projeys.com`'da açılan oturum
   `firma2.projeys.com`'a gönderilmez. `.projeys.com` yazılsaydı izolasyon tarayıcı
   tarafında delinirdi. Bu, settings.py'de açık bir yorumla korunmaktadır.

3. **Alias her istekte açıkça ayarlanır ve `finally` bloğunda sıfırlanır** — worker'lar
   arası sızıntı olmasın diye (`threading.local`).

4. **Ölçek kuralı:** çalışma anında eklenen firma DB'lerinde `CONN_MAX_AGE = 0`
   **zorla** atanır (`setdefault` değil). Kalıcı bağlantı olsaydı her worker dokunduğu
   her firma için bir PostgreSQL bağlantısı açık tutardı: 3 worker × 100 firma = 300
   bağlantı, PostgreSQL varsayılan sınırı 100 → sistem onlarca firmada
   *"too many connections"* ile çökerdi. Sıfırlanınca bağlantı sayısı firma sayısına
   değil, **eş zamanlı istek sayısına** bağlı olur.

5. **Şema güncellemesi:** `manage.py tum_firmalar_migrate` — `default` + `projeys_master`
   + **tüm firma veritabanlarını** tek seferde migrate eder. Bir firmada hata olursa
   komut durmaz, kalanlara devam eder ve sonunda başarısızları listeler.

#### Yeni firma açma (`manage.py yeni_firma <sub> "<Ad>"`)

1. Subdomain doğrulanır (RFC uyumlu tek etiket; `www`, `admin`, `api`, `yonetim`,
   `panel`, `static`, `media`, `mail`, `ftp`, `test`, `projeys` **yasaklı**)
2. `projeys_<sub>` veritabanı oluşturulur
3. Şema migrate edilir (router sayesinde `firmalar` app'i hariç)
4. Roller + ortak hesaplar kurulur (`kurulum --uretim`) — **demo veri yok**
5. `Firma` kaydı master'a yazılır

**Kabul edilen bedel:** admin ve TOKİ/UBM her firmaya **ayrı hesapla** girer; firmalar
arası tek oturum (SSO) yoktur.

### 2.4 Platform yönetim paneli (`/yonetim/`)

Çıplak alanda yaşar, hiçbir firmaya ait değildir. Yetki **veritabanında değil, git dışı
ayarda** tutulur:

```python
# santiye_takip/local_settings.py (sunucuda, git'e girmez)
PLATFORM_YONETICILERI = ['<kullanıcı_adı>']
```

**Neden süper kullanıcılık yetmez:** `admin` hesabı her firma DB'sinde aynı şifreyle
bulunduğu için, yetki `is_superuser`'a bağlansaydı o şifreyi bilen herkes tüm firmaların
listesine ve demo başvurularına ulaşırdı. Veritabanına erişen biri kendini bu listeye
**ekleyemez**. Liste boşsa panele **kimse** giremez (güvenli varsayılan).

---

## 3. Veri Tabanı ve Modeller

**Toplam 27 model** (+ Django'nun `User`'ı). 28 migration (`kusur_takip`) + 2 (`firmalar`).

### 3.1 İlişki haritası

```
User (Django)
 ├─1:1─ UserProfile ──FK──► SantiyeRolu
 │        ├──FK──► Santiye        (birincil şantiye)
 │        ├──M2M─► Santiye        (çalıştığı şantiyeler)
 │        └──FK──► User           (parent_manager = bağlı olduğu kısım şefi)
 ├─M2M── Santiye.sefler           (bir şantiyenin birden çok şefi olabilir)
 └─1:1─ AyrilanPersonel           (SET_NULL — arşiv hesap silinse de kalır)

Santiye
 ├──1:N─► Ada ──1:N─► Blok ──1:N─► Daire
 ├──1:N─► Mahal                    (şantiye düzeyinde ORTAK oda tipi listesi)
 ├──1:N─► Kusur / CimerSikayet / Puantaj
 └──1:N─► AtamaSuresi

Kusur                                   CimerSikayet  (İKİZ)
 ├─FK─► Santiye  (SET_NULL)              ├─FK─► Santiye
 ├─FK─► Ada/Blok/Daire/Mahal (PROTECT)   ├─FK─► Ada/Blok/Daire/Mahal (PROTECT)
 ├─FK─► created_by      (CASCADE)        ├─FK─► bildiren_sef   (CASCADE)
 ├─FK─► assigned_to     (CASCADE) ★      ├─FK─► atanan_usta    (CASCADE) ★
 ├─M2M► atanan_ustalar                   ├─M2M► atanan_ustalar
 ├─FK─► approved_by     (SET_NULL)       ├─FK─► approved_by    (SET_NULL)
 ├─FK─► talep_eden      (SET_NULL)       ├─FK─► talep_eden     (SET_NULL)
 ├─1:N► KusurIlkGorseli                  ├─1:N► CimerSikayetIlkGorseli
 ├─1:N► KusurBaslangicKaniti             ├─1:N► CimerSikayetBaslangicKaniti
 ├─1:N► KusurOnarimGorseli               ├─1:N► CimerSikayetOnarimGorseli
 ├─1:N► KusurKontrolGorseli              ├─1:N► CimerSikayetKontrolGorseli
 └─1:N► KusurGecmisi                     └─1:N► CimerSikayetGecmisi

Puantaj ──FK──► User (usta), Santiye
   └──1:N──► Mola

Bildirim ──FK──► User (alici)
PushAbonelik ──FK──► User

[projeys_master] Firma        (hiçbir uygulama modeliyle ilişkisi YOK)
[projeys_master] DemoTalebi
```

★ = "temsilci usta" (ilk atanan); **her zaman** `atanan_ustalar` M2M içindedir.

### 3.2 Model model — kritik alanlar

#### `Santiye` (şantiye)
| Alan | Tip | Not |
|---|---|---|
| `name` | CharField(200) | **unique** |
| `address` | CharField(300) | opsiyonel |
| `kapak` | ImageField | `santiyeler/kapak/` |
| `sefler` | **M2M → User** | bir şantiyenin **birden çok** şefi olabilir |
| `is_active` | Boolean | |
| `enlem` / `boylam` | Float | **geofence** — boşsa kural uygulanmaz |
| `yaricap_m` | PositiveInt | varsayılan 200 m |

Metotlar: `mesafe_metre()` (Haversine), `alanda_mi()`, `konum_tanimli`.
**Geofence hâlihazırda puantaj başlatmada kullanılır** ama koordinat girilmemişse
sessizce devre dışıdır.

#### `SantiyeRolu` (rol = yetki paketi)
Veritabanında yaşar, **ekrandan düzenlenebilir**. 11 boolean yetki alanı — §4'te tam liste.

#### `UserProfile`
| Alan | Tip | Not |
|---|---|---|
| `user` | **1:1 → User** | sinyalle otomatik oluşur (`post_save`) |
| `role` | FK → SantiyeRolu | SET_NULL |
| `parent_manager` | FK → User | **bağlı olduğu kısım şefi** — onay zincirinin temeli |
| `santiye` | FK → Santiye | **birincil** (yeni kayıt/puantaj varsayılanı) |
| `santiyeler` | **M2M → Santiye** | çoklu şantiye — ikinci hesap açılmaz |
| `telefon`, `foto` | | |

`santiye_ids` property: **şeflik + çoklu atama + birincil**'in birleşimi.
`has_perm(ad)`: yönetici (`is_superuser`/`is_staff`) tüm **yetenek** yetkilerine sahiptir;
`denetci_kurum` bir **kısıt** bayrağı olduğu için bundan hariç tutulur.

#### Konum master-data: `Ada` → `Blok` → `Daire`, ayrıca `Mahal`
- Hiyerarşi: `Santiye > Ada > Blok > Daire`
- `Mahal` (Mutfak/Banyo/Salon…) **şantiye düzeyinde ortak listedir** — `Daire`'ye değil
  `Santiye`'ye bağlıdır. Aksi hâlde her daireye tek tek oda girmek gerekirdi.
- Her seviyede **`UniqueConstraint`**: `(santiye, ad)`, `(ada, ad)`, `(blok, ad)`,
  `(santiye, ad)`. Aynı adlı adaların farklı şantiyelerde birleşmesi **yaşanmış bir
  hatadır**, kısıtla kapatılmıştır.
- Konum artık **serbest metin değildir** — kayıtlar bu tablolara FK ile bağlanır ve
  `on_delete=PROTECT` ile korunur (kullanımdaki bir daire silinemez).

#### `Kusur`
| Alan | Not |
|---|---|
| `status` | 7 durum (§1.3) |
| `santiye` | **SET_NULL** — şantiye silinse kayıt kalır |
| `ada/blok/daire/mahal` | **PROTECT** |
| `created_by` | CASCADE |
| `assigned_to` | CASCADE — **temsilci usta**, null olabilir (`PENDING_ASSIGN`) |
| `atanan_ustalar` | M2M — **çoklu usta**; "biri bitirince yeter" |
| `talep_eden` / `talep_red_nedeni` | kurum bildirimi akışı |
| `giris_notu` / `kapanis_notu` | iki aşamalı kanıt akışının zorunlu notları |
| `revizyon_no` | her redde artar |
| `initial_image` / `completed_image` | **eski alanlar**, geriye dönük uyumluluk için duruyor |

`location` property: `"{ada} - {blok} Blok - Daire {daire} - {mahal}"`.

**İndeksler** (sorgu desenlerinden çıkarılmış, gelişigüzel değil):
`(santiye, status)`, `(status, created_at)`, `(created_at)`, `(updated_at)`.

#### Medya modelleri (Kusur için 4, CİMER için 4 — ikiz)
| Model | Ne zaman | İçerik |
|---|---|---|
| `*IlkGorseli` | kayıt açılırken | foto (zorunlu değil) |
| `*BaslangicKaniti` | usta **işe başlarken** | foto **veya** video (her satır tek medya) |
| `*OnarimGorseli` | usta **işi bitirirken** | foto **veya** video + `revizyon` damgası |
| `*KontrolGorseli` | kısım şefi **onaylarken** | foto + `revizyon` damgası |

#### `KusurGecmisi` / `CimerSikayetGecmisi`
`old_status`, `new_status`, `changed_by`, `rejection_reason`, **`kapanis_notu`**
(redde o turun notu kopyalanır), `revizyon`, `created_at`.
İndeks: `(defect, new_status)` — İş Analizi'nin süre hesabı için.

#### `Puantaj` / `Mola`
- `giris`, `cikis`, `durum` (ACTIVE/PENDING/APPROVED/REJECTED), `onaylayan`
- `giris_enlem` / `giris_boylam` — geofence doğrulaması
- Hesaplanan property'ler: `toplam_mola_dakika`, `toplam_calisma_dakika` (brüt − mola)
- İndeksler: `(usta, giris)`, `(santiye, giris)`, `(durum, giris)` — puantaj kusurdan
  **çok daha hızlı büyür**

#### `Bildirim` / `PushAbonelik`
- `Bildirim`: `alici`, `mesaj`, `url`, `tur` (KUSUR/GOREV/CIMER/PUANTAJ/GENEL), `okundu`
- `PushAbonelik`: `endpoint` **unique** — cihaza/tarayıcıya özgüdür, kullanıcıya değil.
  Aynı tarayıcıda başka kullanıcı giriş yaparsa abonelik **devredilir**.

#### `AtamaSuresi`
Bir kişinin bir şantiyedeki görev bitiş tarihi. `unique_together (user, santiye)`.
**Süre dolunca kişi otomatik çıkarılmaz** — yöneticiye bildirim gider, karar ona kalır.

#### `AyrilanPersonel` — "personel silinmez, ayrılır"
`Kusur.assigned_to` **CASCADE** olduğu için kullanıcıyı gerçekten silmek onun tüm iş
geçmişini yok eder. Bunun yerine:
- Hesap kapanır (`is_active = False` → giriş yapamaz)
- Şantiye bağları kopar, açık mesai paydos edilir
- **İş geçmişi korunur**
- Kimlik bilgileri **metin olarak kopyalanır** (`ad_soyad`, `rol_adi`, `santiyeler_str`)
  → hesap sonradan silinse bile arşiv ayakta kalır
- "İşe İade" ile geri açılır (arşiv kaydı silinir, `is_active = True`)

#### `Firma` / `DemoTalebi` (yalnız `projeys_master`)
- `Firma`: `ad`, `subdomain` (unique), `veritabani_adi` (unique), `logo`, `aktif`
- `DemoTalebi`: vitrindeki formdan gelen başvuru. **Kendiliğinden hiçbir şey oluşturmaz** —
  firma açma işi elle (`yeni_firma`) yapılır.

---

## 4. Rol ve Yetkilendirme Sistemi

### 4.1 Temel ilke: yetki rol **nesnesinde**, kodda sabit değil

```python
# YANLIŞ — projede yasak
if user.userprofile.role.name == 'Şantiye Şefi': ...

# DOĞRU
if user.userprofile.can_close_defect: ...
```

Roller veritabanındadır ve **ekrandan düzenlenebilir**. Rol adına bakan kod, admin rolü
değiştirdiğinde sessizce yanlış davranır.

> **İstisna (bilinen tutarsızlık):** `kapsam.py` içinde `_kisim_sefi_mi()` ve
> `gorunur_cimerler()` hâlâ `role.name == 'Kısım Şefi'` / `'Şantiye Şefi'`
> karşılaştırması yapar. Bu, kendi kuralının ihlalidir ve teknik borç olarak
> kayıtlıdır (§8.2).

### 4.2 Yetki alanları (`SantiyeRolu`)

| Alan | Ne sağlar |
|---|---|
| `can_view_all_defects` | Şantiyesindeki **tüm** kusurları görür (yalnız kendine atananları değil) |
| `can_create_defect` | Kusur/CİMER kaydı açabilir |
| `can_upload_initial_image` | İlk tespit fotoğrafı yükleyebilir |
| `can_upload_completed_image` | **Saha işi yapabilir** — işe başla/işi bitir |
| `can_approve_defect_to_waiting` | Kısım şefi onayı → şantiye şefine gönderir |
| `can_close_defect` | Nihai kapatma |
| `can_reject_defect` | Red / revizyon isteme |
| `can_manage_team` | Ekip + rol yönetimi |
| `can_delete_defect` | Kaydı **kalıcı** siler |
| `can_view_all_santiyeler` | Şantiye kapsamı olmadan hepsini görür (denetçi) |
| `can_view_defects` | Kusur/CİMER **ekranlarını** görebilir (Personel'de `False`) |
| `denetci_kurum` | **Kısıt bayrağı** — kurum bildir/takip ekranlarına erişim |

### 4.3 Tohumlanan roller (`manage.py kurulum`)

| Rol | Görür | Saha işi | Onay | Kapatma | Yönetim | Silme |
|---|---|---|---|---|---|---|
| **Yönetici** (superuser/staff) | Her şey | — | ✓ | ✓ | ✓ | ✓ |
| **Şantiye Şefi** | Şantiyenin tamamı | ✗ | ✗ | ✓ | ✓ | ✓ |
| **Kısım Şefi** | Kendine bağlı ustaların işleri | ✗ | ✓ | ✗ | ✗ | ✗ |
| **Taşeron Usta** | Yalnız kendine atananlar | ✓ | ✗ | ✗ | ✗ | ✗ |
| **Personel** | **Hiçbir kusur** (yalnız puantaj) | ✓ | ✗ | ✗ | ✗ | ✗ |
| **TOKİ Yetkilisi** | Atandığı şantiyeler | ✗ | ✗ | ✓ | ✗ | ✗ |
| **UBM Yetkilisi** | Atandığı şantiyeler | ✗ | ✗ | ✓ | ✗ | ✗ |

### 4.4 Görünürlük — **TEK MERKEZ**: `views/kapsam.py`

Bu, projenin **en kritik dosyasıdır**. Kim neyi görür kararı yalnızca burada tanımlıdır:

| Yardımcı | Ne yapar |
|---|---|
| `gorunur_kusurlar(user, qs=None)` | Rol + şantiye kapsamına göre süzülmüş kusurlar |
| `gorunur_cimerler(user, qs=None)` | Aynısı, CİMER için |
| `apply_santiye_scope(qs, user)` | Şantiye izolasyonu |
| `can_access_record(user, record)` | Tekil kayıt erişimi |
| `visible_santiye_ids(user)` | `None` = hepsi, `[]` = hiçbiri, liste = bunlar |
| `yalnizca_kendi_isleri(user)` | Saha çalışanı mı? (panel sadeleştirme) |
| `disa_aktarabilir(user)` | Excel/PDF/CSV alabilir mi? |

Görünürlük mantığı:
```
Yönetici      → her şey
Şantiye Şefi  → kendi şantiyelerinin tamamı        (can_view_all_defects)
Kısım Şefi    → kendine bağlı ustaların işleri     (parent_manager = user)
Usta/Personel → YALNIZCA kendine atananlar         (FK assigned_to VEYA M2M üyeliği)
Personel      → HİÇBİRİ                            (can_view_defects = False)
```

> **⚠️ Yaşanmış güvenlik hatası:** Kusur CSV'si ve yazdırma raporu bir dönem yalnızca
> şantiye izolasyonu yapıyordu; usta panelde göremediği işleri **dosya olarak
> indirebiliyordu**. Bu yüzden kural şudur: **yeni ekran, liste, CSV/Excel/PDF/yazdırma
> çıktısı eklerken bu yardımcılar kullanılır**; doğrudan `Kusur.objects.all()` yazılmaz.
> Testlerle korunmaktadır.

**M2M tuzağı:** çoklu usta M2M join'i satır çoğaltır → `.distinct()` **şarttır**.
Bu da yaşanmış bir hata sınıfıdır.

### 4.5 Mixin'ler (view seviyesinde uygulama)

| Mixin | Kimi engeller | Nereye atar |
|---|---|---|
| `AdminRequiredMixin` | Yönetici olmayan | `dashboard` |
| `RoleRequiredMixin` | `required_permission` yetkisi olmayan | `dashboard` |
| `KusurEkraniMixin` | Personel (yalnız puantaj) | `puantaj` |
| `DisaAktarimMixin` | Saha çalışanı | `dashboard` / `puantaj` |
| `DenetciRequiredMixin` | Denetçi olmayan | `dashboard` |

> **⚠️ Yaşanmış hata:** `KusurRaporView`'da `DisaAktarimMixin`, `KusurEkraniMixin`'den
> **sonra** yazılmıştı. İkisi de `UserPassesTestMixin` ve Django yalnız MRO'daki **ilk**
> `test_func`'ı çalıştırır — denetim hiç çalışmıyordu. **Mixin sırası önemlidir.**

### 4.6 Kimlik doğrulama ve kaba kuvvet koruması

- Standart Django `ModelBackend` — özel backend yok
- `SinirliLoginView` (`giris_sinirlama.py`): IP + kullanıcı adı bazlı deneme sayacı,
  aşılınca geçici kilit
- **Sayaç `LocMemCache`'te tutulur** ve süreç başınadır; gunicorn 3 worker ile çalıştığı
  için etkin sınır kabaca 3 katına çıkar (settings.py'de açıkça belgelenmiş,
  kabul edilmiş bir yaklaşıklık)
- Şifre doğrulayıcıları: Django'nun standart 4'lüsü

---

## 5. Mevcut Modüller ve Özellikler

> **Önemli:** Kullanıcının sorusunda geçen **stok/malzeme** ve **finans/muhasebe**
> modülleri **YOKTUR**. Sistem kusur–şikâyet–mesai üçgenine odaklıdır.

### 5.1 Aktif modüller

| # | Modül | Ekranlar | Durum |
|---|---|---|---|
| 1 | **Kontrol Paneli** | Metrik kartları, kusur+CİMER birleşik liste, şantiye sekmeleri, arama, ada/durum filtresi, sayfalama | ✅ |
| 2 | **Kusur Yönetimi** | Kusur Ekle, Görev Ata, Detay, Durum güncelleme, Usta yönet, Silme | ✅ |
| 3 | **CİMER Yönetimi** | Liste, Ekle, Detay, Durum güncelleme, Usta yönet, **Tutanak** çıktısı, Silme | ✅ |
| 4 | **Kurum Bildirimi** | Sorun Bildir (kusur/CİMER), Bildirdiklerim, Bekleyen Talepler, Ata/Reddet | ✅ |
| 5 | **Puantaj** | Başlat/Mola/Devam/Paydos, Onay listesi, Onayla/Reddet | ✅ |
| 6 | **Şantiye Yönetimi** | Liste, Ekle, Düzenle, Detay, Personel ata/çıkar, Sil, Arşiv Excel/PDF | ✅ |
| 7 | **Konum Master-Data** | Ada/Blok/Daire/Mahal ekle-sil + cascading JSON uçları | ✅ |
| 8 | **Ekip & Rol** | Kullanıcı listele/ekle/düzenle/sil, Rol listele/ekle/düzenle | ✅ |
| 9 | **Personel** | Personel Durumu (kim hangi şantiyede), Ayrılanlar, Ayrıl/İade, Excel/PDF | ✅ |
| 10 | **Atama Süreleri** | Süresi dolan atamalar, yönetici onayı | ✅ |
| 11 | **İş Arşivi** | Tamamlanmış işler, filtre, Yazdır/Excel/PDF | ✅ |
| 12 | **İş Analizi** | Süre/performans analizi, grafikler | ✅ |
| 13 | **Bildirimler** | Uygulama içi 🔔 + **Web Push** | ✅ (iOS'ta sorunlu) |
| 14 | **Raporlama** | Kusur CSV, Puantaj CSV, yazdırılabilir raporlar | ✅ |
| 15 | **Vitrin + Platform Paneli** | Tanıtım sayfası, Demo talebi, `/yonetim/` | ✅ |

### 5.2 Öne çıkan iş kuralları

**İki aşamalı kanıt akışı**
Usta "İşe Başla" derken **giriş notu + en az 1 foto/video**, "İşi Bitir" derken
**kapanış notu + en az 1 foto/video** vermek zorundadır. Kısım şefi onaylarken
**en az 1 kontrol fotoğrafı** yüklemek zorundadır.

**Çoklu usta ("biri bitirince yeter")**
Bir göreve birden fazla usta atanabilir. Atananlardan **biri** işe başlar/bitirir, kayıt
kısım şefine gider. Sistem **farklı kısım şeflerine bağlı** ustaların aynı göreve
atanmasına izin vermez — onay merci tek kalsın diye.

**Aynı konuma tekrar giriş uyarısı**
Aynı ada-blok-daire-mahal'e yeni kayıt açılırken sistem **uyarır ama engellemez**:
"daha önce bu iş için şu ustalar gitti" der, eski kayıtları bağlantıyla listeler
(kapananlar dahil), "Yine de kaydet" sunar. Uyarı **görünürlükten geçer** — kullanıcı
panelde göremediği bir kaydın varlığını buradan öğrenemez.
*Bilinen sınır:* tarayıcı dosya alanını yeniden dolduramaz, uyarıdan sonraki gönderimde
seçili fotoğraf boş gider; uyarı bunu ekranda yazar.

**Doğal sıralama**
Daire/blok adları `1, 2, 3 … 10, 11` diye sıralanır (`dogal_anahtar`), alfabetik
`1, 10, 11, 2` değil.

**Kayıt silme (`can_delete_defect`)**
Yumuşak silme **yoktur**. GET onay ekranı gösterir (başlık + konum + "geri alınamaz"),
POST siler. **Medya dosyaları satırlardan ÖNCE** diskten silinir — sonra silinseydi
CASCADE ilişkileri boşaltmış olur ve dosyalar öksüz kalırdı.

### 5.3 PWA

Uygulama kurulabilir bir PWA'dır: `manifest.json`, `sw.js`, çevrimdışı sayfası.
Service worker stratejisi:
- **Gezinmeler (HTML): önce ağ**, ağ yoksa `/offline/` → bayat/oturum karışması olmaz
- **Statikler: önce önbellek, arkada tazele**
- **Dış kaynaklar atlanır** (`url.origin !== self.location.origin`)
- Sürüm (`SURUM`) artınca `activate` eski kabuk önbelleğini siler

---

## 6. Dosya ve Medya Yönetimi

### 6.1 Saklama

- **Yerel disk** — `MEDIA_ROOT = <proje>/media`. Bulut nesne depolama (S3 vb.) **yok**.
- Yollar iş alanına göre ayrılmıştır:

```
media/
├── santiyeler/kapak/
├── personel/                     (profil fotoğrafı)
├── kusurlar/baslangic/           (ilk tespit)
├── kusurlar/baslangic_kanit/     (usta işe başlarken - foto)
├── kusurlar/baslangic_video/     (usta işe başlarken - video)
├── kusurlar/tamamlanan/          (onarım - foto)
├── kusurlar/tamamlanan_video/    (onarım - video)
├── kusurlar/kontrol/             (kısım şefi kontrolü)
└── cimer/…                       (aynı yapının ikizi)
```

### 6.2 İşleme (`gorsel.py`)

Telefondan çekilen fotoğraf 4–8 MB olabildiği için **kaydetmeden önce küçültülür**:
- Uzun kenar **1.600 px**'e iner (kapak için 1600×900, profil için 400×400)
- **JPEG kalite 82**
- **EXIF dönüş bilgisi uygulanır** (fotoğraf yan yatmaz)
- Şeffaflık beyaz zemine düzleştirilir
- **Görsel açılamazsa dosya olduğu gibi kaydedilir** — yükleme, küçültme yüzünden
  asla başarısız olmaz

**Video sıkıştırılmaz.** Boyut/tip doğrulaması form katmanında yapılır; üst sınır form
tarafında ~200 MB, nginx `client_max_body_size 220M`.

### 6.3 Sunum — **açık bir güvenlik boşluğu**

```python
# santiye_takip/urls.py:20
re_path(r'^media/(?P<path>.*)$', media_serve, {'document_root': settings.MEDIA_ROOT}),
```

> ### ⚠️ `/media/` HİÇBİR YETKİ KONTROLÜNDEN GEÇMİYOR
> Yüklenen **tüm fotoğraf ve videolar**, adresi bilen herkes tarafından **giriş
> yapmadan** açılabilir. Çok kiracılı yapıda tek `MEDIA_ROOT` paylaşıldığı için bu
> **firmalar arası** da geçerlidir. Bilinen ve kayıtlı bir açıktır; "veriler gerçek"
> denildiği gün kapatılması zorunlu olarak işaretlenmiştir.
>
> Bu yüzden `/media/`, statikler nginx'e taşınırken **bilerek Django'da bırakılmıştır** —
> nginx doğrudan servis etseydi, yetki kontrolü eklendiğinde istek Django'ya hiç
> uğramayacağı için düzeltme **sessizce çalışmazdı**.

**Statikler** (`/static/`) 28 Tem 2026'dan beri **nginx'ten** sunulur: gzip + 30 gün
önbellek. Diskte bulunamayan istek `try_files → @django` ile Django'ya düşer — bu
sayede Django admin'in paket içi statikleri bozulmaz ve **`collectstatic` gerekmez**.

Tek gerçek CSS `static/css/styles.css`'tir. Depoda `staticfiles/` ve
`public_html/static/` klasörleri de bulunabilir (ikisi de `.gitignore`'da, hiçbir kod
okumaz) — bunlar eski `collectstatic` çıktılarıdır ve **bayattır**.

### 6.4 Çıktı üretimi (`export.py`, 383 satır)

| Biçim | Kütüphane | Not |
|---|---|---|
| **Excel** (.xlsx) | `openpyxl` | Sütun genişliği hesabı, hücre biçimlendirme, çok sayfa |
| **PDF** | `reportlab` | Künye tablosu, özet kartları, **görsel ızgarası**, imza alanı, sayfa numarası |
| **CSV** | stdlib | Basit dışa aktarım |
| **Yazdırma** | HTML şablon | Tarayıcıdan yazdırma |

> **Türkçe karakter tuzağı:** reportlab'ın varsayılan Helvetica'sı `ş/ğ/ı/İ` basamaz.
> `export.py` **Vera.ttf / VeraBd.ttf** gömer. Font değiştirilecekse Türkçe glyph
> içerdiğinden emin olunmalıdır.

---

## 7. Dış Entegrasyonlar ve API Durumu

### 7.1 REST API — **YOK**

- `djangorestframework` **kurulu değil**
- `APIView`, `Serializer`, `@api_view`, router **yok**
- Mobil uygulama, üçüncü parti tüketici veya webhook **yok**
- Uygulama tamamen **sunucu tarafında işlenen HTML** üretir

Var olan tek makine-okunur uçlar, **kendi arayüzünün kullandığı** iç JSON uçlarıdır
(oturum çerezi + CSRF ile korunur, genel API değildir):

| Uç | Amaç |
|---|---|
| `/konum/adalar/`, `/konum/bloklar/`, `/konum/daireler/`, `/konum/mahaller/` | Bağımlı dropdown (cascading select) |
| `/konum/{ada,blok,daire,mahal}/ekle/` ve `/sil/` | Konum yönetimi (yalnız yönetici) |
| `/bildirimler/sayi/` | Zil rozeti sayacı |
| `/push/abone/`, `/push/iptal/` | Web push abonelik yönetimi |

### 7.2 Üçüncü parti servisler

| Servis | Kullanım | Kritiklik |
|---|---|---|
| **Web Push (VAPID)** | `pywebpush` ile tarayıcı push servislerine (FCM/APNs köprüsü) | Anahtar yoksa **sessizce devre dışı** kalır; uygulama içi bildirim çalışmaya devam eder |
| **Let's Encrypt / certbot** | SSL sertifikası | Altyapı |
| **jsDelivr CDN** | `fancybox` (fotoğraf galerisi), `chart.js` (İş Analizi) | **Dış bağımlılık** — erişilemezse o ekranlarda işlev kaybı |
| ~~cdnjs~~ | ~~Font Awesome~~ | **28 Tem'de kaldırıldı**, kendi sunucumuza alındı |

**Ödeme, SMS, e-posta, muhasebe, ERP, harita servisi entegrasyonu YOKTUR.**
E-posta gönderimi hiç yapılandırılmamıştır (`EMAIL_BACKEND` ayarlanmamış) — demo
talebi bildirimi bu yüzden hâlâ bekleyen bir iştir.

### 7.3 Konum (geofence)

Tarayıcının **Geolocation API**'si kullanılır (dış servis değil). Puantaj başlatılırken
enlem/boylam alınır ve `Santiye.alanda_mi()` ile Haversine mesafesi hesaplanır.
Şantiyede koordinat tanımlı değilse kural uygulanmaz.

---

## 8. Mevcut Durum, Teknik Borç ve Riskler

*(Soruda istenmedi ama "ne durumdayız" sorusunun karşılığı budur.)*

### 8.1 Olgunluk göstergeleri — güçlü yanlar

| Gösterge | Durum |
|---|---|
| **Test** | **328 test**, 21 dosya, 4.982 satır. Proje kuralı: her grup **iki kez** koşulur |
| Test kapsamı | Görünürlük, çoklu firma izolasyonu, performans (N+1), yapı denetimi, silme, kanıt bütünlüğü |
| **Mimari denetimi otomatik** | `test_yapi.py` modül boyutunu, göreli import'ları, ikiz ayrışmasını, şablon yorumlarını denetler |
| Belgeleme | `CLAUDE.md` (mimari kurallar) + `YAPILACAKLAR.md` (canlı/kod ayrımı, karar geçmişi) |
| Performans borçları | N+1 (12.000 sorgu → 28), sayfalama, 13 indeks — **kapatıldı** |
| Yedek | Günlük otomatik (DB'ler + roller + medya), 14 gün saklama, başarı raporu |
| Migration | 28 + 2, veri taşıma migration'ları geri alınabilir yazılmış |

**Dikkat çekici bir kalite işareti:** kod yorumları yalnızca *ne yaptığını* değil,
**hangi hatanın yaşandığını ve neden böyle yazıldığını** anlatıyor. Örn.
`firma_db_ekle` içindeki `CONN_MAX_AGE = 0` satırının yanında ölçek hesabı yazılı.
Bu, dışarıdan gelen bir mimar için olağandışı derecede iyi bir devir teslim zemini.

### 8.2 Teknik borçlar

| # | Borç | Etki |
|---|---|---|
| 1 | **`/media/` yetkisiz** (§6.3) | 🔴 Güvenlik — gerçek veriye geçişte kapatılmalı |
| 2 | **`SECRET_KEY` kodda gömülü** (`settings.py:24`, `django-insecure-` öneki) | 🔴 Güvenlik — `local_settings.py`'ye taşınmalı |
| 3 | Rol **adına** göre kontrol kalıntısı (`kapsam.py`) | 🟡 Kendi kuralının ihlali |
| 4 | **Hata izleme yok** (Sentry kurulmamış) | 🟡 Canlıda hata kullanıcı söylemeden bilinmiyor |
| 5 | `LocMemCache` — worker'lar arası paylaşılmıyor | 🟡 Kaba kuvvet sınırı ~3× gevşek; sayfa önbelleği için kullanılamaz |
| 6 | **CI/CD yok**, uzak depo yok | 🟡 Kod tek diskte; testler elle koşuluyor |
| 7 | `is_analizi.html` 975 satır (440 CSS + 217 JS) | 🟢 Bakım zorluğu |
| 8 | İş Analizi bellek tavanı ölçülmemiş | 🟢 Büyük veride risk (söz verilmiş iş) |
| 9 | Ölçek varsayımları ölçülmemiş | 🟢 Kaç kullanıcı/firma kaldırdığı bilinmiyor |
| 10 | E-posta altyapısı yok | 🟢 Demo talebi bildirimi yapılamıyor |
| 11 | `initial_image`/`completed_image` ölü alanlar | 🟢 Geriye dönük uyumluluk yükü |
| 12 | `sw.js` `ignoreSearch: true` → `?v=` önbellek kırma SW üzerinden çalışmıyor | 🟡 Sürüm elle artırılmazsa değişiklik kullanıcıya ulaşmaz |

### 8.3 Bilinçli kararlar — "borç değil, tercih"

Bir mimarın bunları **düzeltilecek hata sanmaması** önemlidir:

1. **Kusur ↔ CİMER ikizliği birleştirilmeyecek.** Birleştirmek iki iş alanını birbirine
   kilitler ve CİMER'e özgü olanı (resmî süre, hak sahibi, tutanak) her yerde özel
   duruma çevirir. Bunun yerine **ayrışma teste bağlanmıştır** (`test_yapi.py`).
2. **`models.py` 1.065 satır ve bölünmeyecek.** 800 satır kuralı *mantık yoğun*
   dosyalar içindir; `models.py` bildirimseldir (tek konu, düşük yoğunluk).
3. **`collectstatic` kullanılmıyor** — statikler kaynak `static/` klasöründen sunulur.
4. **Firma başına ayrı veritabanı**, kabul edilen bedeli: admin/TOKİ her firmaya ayrı
   hesapla girer.
5. **SSL/Cloudflare/wildcard kapalı** — kullanıcı kararı.
6. **Sesli not istenmedi**, kapsam dışı.

### 8.4 Ölçek durumu

- **Canlıda 1 firma** (İntek Yapı), 2 şantiye, 976 daire, 61 blok, 6 ada, 24 mahal
- Sunucu: 4 GB RAM, 57 GB disk (%15 dolu), yük ortalaması 0.00 — **kapasite bol**
- Ürün **henüz yayınlanmadı**; sıradaki aşama gerçek kullanıcı testi

### 8.5 Bir mimarın ilk bakacağı yerler

| Öncelik | Dosya | Neden |
|---|---|---|
| 1 | `kusur_takip/views/kapsam.py` | Tüm yetki/görünürlük mantığı burada — sistemin kalbi |
| 2 | `kusur_takip/tenant.py` | Çok kiracılılığın tamamı 173 satırda |
| 3 | `kusur_takip/models.py` | Veri modeli + yorumlarda gerekçeler |
| 4 | `kusur_takip/views/ortak.py` | İkizlerin paylaştığı mantık; en yoğun dosya |
| 5 | `CLAUDE.md` + `YAPILACAKLAR.md` | Kuralların ve kararların gerekçeleri |
| 6 | `kusur_takip/tests/test_yapi.py` | Mimari kuralların otomatik denetimi |

---

## Ek: Hızlı komut referansı

```powershell
.\venv\Scripts\python.exe manage.py runserver
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py kurulum                # roller + demo kullanıcılar (idempotent)
.\venv\Scripts\python.exe manage.py test kusur_takip       # 328 test (~8 dk)
.\venv\Scripts\python.exe manage.py yeni_firma <sub> "<Ad>"
.\venv\Scripts\python.exe manage.py tum_firmalar_migrate   # TÜM firma DB'leri
```

Demo hesapları: `admin`, `sef`, `kisim`, `usta`, `personel`, `toki`, `ubm`.
