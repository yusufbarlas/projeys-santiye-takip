# Yapılacaklar

Bu dosya **sıradaki işleri, gerekçeleriyle** tutar. Terminal kapansa da burada durur.
Bir iş bitince satırı sil ve commit mesajına neden bittiğini yaz.

**Son güncelleme:** 1 Ağustos 2026 — canlı 502'den döndü, G11 Bölüm 2 yapıldı

## ⏭️ BURADAN DEVAM ET

> # 🔖 1 AĞU — CANLI 502'DEN DÖNDÜ, G11 Bölüm 2 BİTTİ
>
> ## 🔥 SABAH: canlı 2 saat 502 verdi — çözüldü (`9e03d2c`)
>
> `yayinla.sh`'in izin sweep'i `venv/`'i de tarıyordu → `venv/bin/gunicorn`'un
> **x biti silindi** → `status=203/EXEC`. 31 Tem deployu bitleri sildi ama site
> DÜŞMEDİ (çalışan master zaten exec edilmişti; `reload`/HUP yeni exec
> gerektirmez) — **1 Ağu 06:35 UTC'de `unattended-upgrades` servisleri restart
> edince** ilk gerçek exec denemesi yapıldı ve site düştü.
> Onarım: `chmod 755 /opt/santiye/venv/bin/*`. Kök neden düzeltildi: sweep artık
> `venv/`'i `-prune` ile atlıyor + `gunicorn --version` çalışmazsa deploy DURUYOR.
>
> ⭐ **KALICI DERS:** `reload` sonrası yeşil sağlık kontrolü, servisin
> **BAŞLATILABİLDİĞİNİ kanıtlamaz.** Riskli deploy sonrası bir kez gerçek
> `systemctl restart` ile sına.
>
> ⚠️ Silme emniyetiyle karıştırma: 4 katlı emniyet **silmeyi** korur ve görevini
> yaptı (`venv` `YASAKLI_DESENLER`'de, 0 dosya silindi). Bozulan **izinlerdi**.
>
> ## ✅ CANLI GÜNCEL — bekleyen commit YOK
> 4 commit indi (`377eb6b` · `18b7844` GÜVENLİK · `07b4642` migration `0029` ·
> `9e03d2c`). 214 dosya · 0 silme · `0029` **[X] uygulandı** · **gerçek `restart`
> ile exec kanıtlandı** · dışarıdan `projeys.com` 200, `intek/login/` 200.
>
> ## ✅ Bölüm 2 kapandı — mevcut akışlarda `yukleyen` doldu
> Üretim kodunda medya yaratan **15 yerin 15'i** artık `yukleyen` yazıyor
> (`kusur.py` 7 · `cimer.py` 6 · `talep.py` 2). Öncesinde **sıfırı** yazıyordu.
> **5 yeni test** (412 → 417): 4 akış testi + ⭐ **kaynak tarayan** bir test —
> yarın 16. bir yükleme yolu açılıp `yukleyen` unutulursa davranış testleri
> görmez, tarama testi görür. Bozma denemesi: bir yerden `yukleyen=` silindi,
> **ikisi de kırmızı** oldu.
>
> ## ✅ Bölüm 3 kapandı — baypas (kusur) çalışıyor
> Yeni modül **`views/baypas.py`** (86 satır; `ortak.py` 684'tü, baypas yeni iş
> alanı → CLAUDE.md gereği baştan kendi modülünde). Kayıt türünden bağımsız
> yazıldı, Bölüm 4'te CİMER ikizi aynı yerden geçecek.
>
> `baypas_edebilir_mi` üç koşul arar: ① rolde yetki açık ② kayda usta atanmış
> ③ kapsam — tümünü GÖREN (şantiye şefi) şantiyesindeki her işte, GÖRMEYEN
> (kısım şefi) yalnız kendine bağlı ustada.
> ⭐ 3. koşul rol ADINA değil yetki ALANINA bakar (`can_view_all_defects`) —
> mevcut onay kapısı `role.name == 'Kısım Şefi'` yazıyor ama CLAUDE.md bunu
> yasaklıyor (roller ekrandan düzenlenebilir). Sonuç aynı sınır.
>
> **12 test + ÜÇ bozma denemesi:** ustasız koruması kaldırıldı →
> `AttributeError: 'NoneType' object has no attribute 'userprofile'` (500'ü
> engelleyenin o koruma olduğu ÖLÇÜLDÜ) · kısım şefi sınırı kaldırıldı →
> kırmızı · geçmiş notu susturuldu → iki iz testi kırmızı.
> Ayrıca "usta kendi işini yapmaya DEVAM eder" ve "normal akışta geçmiş BAYPAS
> demez" testleri: asıl yol bozulmadı.
>
> ## ✅ Bölüm 4 kapandı — CİMER ikizi bağlandı
> Yeni mantık YAZILMADI: `cimer.py`'nin `basla`/`complete` dalları aynı iki
> yardımcıya bağlandı, kural hâlâ tek yerde. 8 test (12 → 20); ortak kurulum
> `BaypasKurulumu` sınıfına çıkarıldı (kural tek yerdeyse kurulum da tek
> yerde olmalı).
> **Bozma denemesi:** CİMER'de baypas bağlantısı koparıldı (`baypas = False`)
> → **yalnız CİMER testleri kırmızı** (4), kusur tarafı yeşil kaldı. Korunan
> sessiz hata tam da bu: kuralı doğru yazıp ikize bağlamayı unutmak.
>
> ## ✅ Bölüm 5 kapandı — G11 artık EKRANDA
> ⭐ **Buton koşulu görünümün kapısıyla AYNI FONKSİYONDAN gelir**: görünümler
> bağlama `baypas_edebilir` koyuyor, şablona ikinci kural yazılmadı. Ayrı
> yazılsaydı ikisi gün gelir ayrışır; ya görünen buton 403 verir ya da gizli
> butonun arkasında açık kapı kalırdı.
> Uyarı kutusu: *"X ustasının yerine yapıyorsunuz, kanıt sizin adınıza
> kaydedilir, geçmişe baypas olarak yazılır"* — sessizce yapılmasın diye.
> Rozet: yeni `templatetags/kanit_etiketleri.py`, karar mantığı yine
> `baypas.py`'de. `yukleyen` boşsa (G11 öncesi) rozet **ÇIKMAZ** —
> "bilinmiyor"u "şef yükledi" diye göstermek uydurma olurdu.
> ⚠️ Rozet bilerek **M2M'e bakan `atanan_usta_mi`** kullanır (kapsam
> kontrolünün aksine): soru "yetkisi var mıydı" değil "bu kişi işin
> ustalarından biri mi" — çoklu atamada 2. usta yüklediyse baypas DEĞİLDİR.
> CSS tasarım sistemine eklendi (amber `--status-pending`), şablona sabit
> renk yazılmadı.
> **9 test + iki bozma:** şablon kapısı kaldırıldı → kırmızı · rozet mantığı
> ters çevrildi → kırmızı.
>
> ### 🔧 Bölüm 5'te yapılan HATA (test yakaladı)
> Çok satırlı `{# ... #}` yazıldı. Django'da böyle bir yorum **YOKTUR**:
> metin sayfaya basılır ve içindeki etiketler çalışır.
> `test_yapi.SablonYorumuTest` yakaladı → `{% comment %}`'e çevrildi.
>
> ## ✅ Bölüm 6 kapandı — G11 BİTTİ
> Şef/kısım şefi kaydın **durumunu değiştirmeden** kanıt ekleyebiliyor; kayıt
> **kapanmış olsa bile**. Amaç: eksik kalmış fotoğraf sonradan konabilsin.
> Akış tek yerde (`baypas.ek_medya_akisi`), iki ince görünüm oradan geçiyor —
> `kayit_sil_akisi`/`usta_yonet_akisi` kalıbının aynısı. Şantiye izolasyonu
> akışın İÇİNDE (Bölüm 0'ın dersi: yeni veri-değiştiren uçta sormayı unutma).
>
> ⚖️ **VERİLEN KARAR:** plan *"baypastan bağımsız çalışır"* diyordu; bu "ayrı
> yetki" değil "baypas akışından bağımsız" diye okundu ve **aynı rol
> yetkisine** bağlandı. Gerekçe: yetkinin adı zaten *"Usta Yerine **Foto/Video
> Yükleyip** Kusuru Kapatabilir"*. Ayrı alan = ikinci migration + ikinci
> "açılması unutulan kutu". Kullanıcıya söylendi, itiraz gelmedi.
>
> 🔒 **Sessiz veri kaybı kapatıldı:** `KusurKontrolGorseli`'nde **video alanı
> YOK**. Form kontrol bölümüne video yüklenmesini reddediyor — yoksa kullanıcı
> videoyu yükledim sanır, kanıt sessizce kaybolurdu.
>
> **8 test + iki bozma:** geçmiş satırı kaldırıldı → kırmızı · video reddi
> kaldırıldı → kırmızı.
>
> ## ⚠️ CANLIDA YETKİ HÂLÂ KAPALI
> `usta_yerine_tamamlayip_kapatabilir` tüm rollerde **False** (migration
> `default=False` ekledi, deploy `kurulum` çalıştırmıyor). Baypas da ek kanıt
> da görünmez. `/roller/` → Şantiye Şefi (ve istenirse Kısım Şefi) → kutuyu
> işaretle. Bu fail-safe davranış bilinçli.
>
> ## ✅ G5 BİTTİ — FAZ 0 TAMAMEN KAPANDI
> Şef/kısım şefi/admin açılmış kaydı düzeltebiliyor: başlık, açıklama, konum,
> atanan ustalar (+ CİMER'de şikayet no, hak sahibi, telefon, resmi süre —
> yanlış girilmesi en muhtemel, resmi yazışmada kullanılan alanlar).
> Yeni rol yetkisi `can_edit_defect` + migration **`0030`** (yalnız ekleyen).
>
> ⭐ **ASIL KURAL — durum kilidi:** düzenleme yalnız `PENDING_ASSIGN`/`OPEN`.
> Sebebi yetki değil **kanıt bütünlüğü**: usta "İşe Başla" fotoğrafını
> yükledikten sonra kaydın tanımı değişirse o foto BAŞKA bir işi belgeliyor
> duruma düşer. **Admin bile geçemez** — yetki "düzeltebilir mi", durum
> "düzeltilebilir mi" sorusudur.
>
> 🔧 **BOZMA DENEMESİNDE YANILDIM, DÜZELTTİM:** şantiye kilidini (`disabled`)
> kaldırdım, testler YEŞİL kaldı. Sebep: `santiye` `Meta.fields` içinde değil,
> `save()` onu zaten hiç yazmıyor — `disabled` ikinci katmanmış. Yorum gerçeğe
> uyduruldu ve **yapısal bir test** eklendi: biri `santiye`'yi `Meta.fields`'a
> eklerse tek kalan koruma `disabled` olacak, o da artık kilitli.
>
> 13 test (468 toplam), iki tur yeşil.
>
> ## ⏭️ SIRADAKİ: FAZ 1 — KULLANICININ CANLI TESTİ
> ⚠️ Önce `/roller/` ekranından İKİ yetki açılmalı (ikisi de `default=False`):
> **"Usta Yerine Foto/Video Yükleyip Kusuru Kapatabilir"** (G11 — 1 Ağu'da
> kullanıcı Şantiye Şefi + Kısım Şefi için AÇTI) ve
> **"Kusur/CİMER Kaydını Düzenleyebilir"** (G5 — HENÜZ AÇILMADI).
>
> Deploy tek komut:
> ```
> cd /c/santiye_takip && git archive HEAD -o /tmp/s.tar && scp -i ~/.ssh/santiye_vds /tmp/s.tar root@185.22.184.182:/tmp/s.tar
> ssh -i ~/.ssh/santiye_vds root@185.22.184.182 "bash /opt/santiye/deploy/yayinla.sh /tmp/s.tar --kuru"   # once kuru
> ssh -i ~/.ssh/santiye_vds root@185.22.184.182 "bash /opt/santiye/deploy/yayinla.sh /tmp/s.tar"          # sonra gercek
> ```

---

# ✅ FAZ 1 — CANLI TEST LİSTESİ (1 Ağu 2026)

Kullanıcı isteği: *"köşede kalsın, gene bakacağım."* Çoğu 1 Ağu'da denendi;
işaretlenmeyenler gözden geçirilecek.

## A. G11 Baypas — şantiye şefi
1. `OPEN` kusurda **İşe Başla** formu + amber uyarı kutusu görünüyor mu
2. Uyarıda **doğru ustanın adı** yazıyor mu
3. Baypasla başla → durum **Usta Sahada** oldu mu
4. Yüklenen fotoğrafta **"usta yerine" rozeti** çıktı mı
5. Çizelgede `BAYPAS — <şef>, <usta> ustası yerine işe başladı` satırı var mı
6. `IN_PROGRESS`'te **İşi Tamamla** baypası çalışıyor mu
7. Aynı akış **CİMER**'de de çalışıyor mu

## B. G11 Baypas — SINIRLAR (en çok gözden kaçanlar)
8. Kısım şefi **kendi ustasında** baypas edebiliyor mu
9. Kısım şefi **başkasının ustasında** — buton GÖRÜNMEMELİ
10. **Atama Bekliyor** kayıtta baypas GÖRÜNMEMELİ (yerine geçilecek usta yok)
11. **TOKİ/UBM**'de GÖRÜNMEMELİ
12. **Usta kendi işini** eskisi gibi yapıyor, uyarı kutusu ÇIKMIYOR
13. Ustanın kendi yüklediği fotoğrafta rozet ÇIKMIYOR
14. G11 öncesi eski fotoğraflarda rozet ÇIKMIYOR

## C. G11 Ek kanıt (durum değişmez)
15. **"Ek kanıt ekle"** kutusu açılıyor mu
16. Seçilen bölüme mi yazıldı
17. **Durum değişmedi** mi
18. Çizelgede `EK KANIT — ...` satırı var mı
19. **Kapanmış** kayda eklenebiliyor mu
20. **Kontrol** bölümüne video → REDDEDİYOR mu

## D. G5 Düzenleme
21. `OPEN`/`Atama Bekliyor`'da **Kaydı Düzenle** butonu var mı
22. Başlık/açıklama/konum/usta değişikliği kaydediliyor mu
23. Çizelgede `DÜZENLEME — ... şu alanları düzeltti: ...` var mı
24. Hiçbir şey değiştirmeden kaydet → satır EKLENMİYOR mu
25. **Usta işe başlamışsa** buton GÖRÜNMEMELİ
26. **Kapanmışsa** buton GÖRÜNMEMELİ
27. Formda **şantiye kilitli** mi
28. CİMER'de şikayet no / hak sahibi / telefon / resmi süre düzenlenebiliyor mu

## E. Regresyon (bozulmadığından emin ol)
29. Usta: İşe Başla → İşi Bitir normal akışı
30. Kısım şefi onayı → şef onayı → kapanış
31. Red / revizyon akışı
32. Kusur ekleme · görev atama · kurum bildirimi (TOKİ/UBM)
33. Puantaj
34. Kayıt silme

## F. İzolasyon (bugünkü işin en riskli tarafı)
35. Başka şantiyenin kaydına adres yazarak girme → ENGELLENMELİ
36. Kısım şefi, kendi ustası olmayan kaydı listede GÖRMEMELİ

## G. PWA / cihaz
37. Telefonda aç-kapat-aç → yeni tasarım SİLMEDEN geldi mi
38. Baypas kutusu + rozet dar ekranda düzgün mü
39. Telefondan fotoğraf yükleme çalışıyor mu


---

# 🗂️ TAM İŞ LİSTESİ + SÜRE TAHMİNLERİ (1 Ağu 2026, oturum sonu)

> Süreler **tahmindir**, ölçüm değil. Sapma olursa söylenecek.

## ✅ 0. FAZ 1.5 BİTTİ ve CANLIDA (`019231b`) — ÖLÇÜLDÜ

470 test iki tur yeşil · deploy edildi · gerçek `restart` ile doğrulandı.
Ölçüm deploy SONRASI **üç kez** tekrarlandı (tek koşuya güvenilmedi).

| Rol / Ekran | ÖNCE | SONRA (3 koşu) | Değişim |
|---|---|---|---|
| **Şantiye Şefi `/gorev/ata/`** | **1938 ms** / 26 | **78–93 ms** / 28 | **~23 KAT** |
| Şantiye Şefi panel | 344 ms / **238** | 128–139 ms / **47** | süre 2,6× · sorgu 5× |
| ADMIN panel | 283 ms / **225** | 115–123 ms / **33** | süre 2,4× · sorgu 6,8× |
| Kısım Şefi panel | 128 ms / 77 | 85–90 ms / 35–37 | sorgu 2,1× |
| TOKİ / UBM panel | ~177 ms / 139 | 89–103 ms / 39 | sorgu 3,6× |
| Şantiye Şefi `/arsiv/` | 123 ms / 78 | 86–91 ms / 37–38 | sorgu 2,1× |

⭐ **Hiçbir sayfa artık 60 sorguyu geçmiyor** (önce 7 sayfa geçiyordu).
⭐ Görev Ata şefte artık **admin kadar hızlı** — kullanıcının şikâyeti kapandı.

### Yapılan üç düzeltme (üç AYRI hastalık)
1. `select_related('ada','blok','daire','mahal')` → **merkezî**
   `gorunur_kusurlar`/`gorunur_cimerler`'e (panel/arşiv/CİMER/detay birden)
2. `santiyelere_gore_filtrele` → üçlü OR+DISTINCT yerine **iki adımlı** `id__in`
3. Rozet N+1 (aynı gün eklenmişti) → usta id kümesi kayıt başına bir kez

## 🟠 0b. FAZ 1.5'TEN ÇIKAN AÇIK İŞ — `/analiz/` incelemesi · 15–20 dk

**Dürüst bulgu:** İş Analizi önce 58 ms, sonra **105–144 ms** — sorgu sayısı
ikisinde de **20**. Sorgu artmadığına göre bu, `select_related`'ın eklediği
**JOIN ağırlığı** olabilir. AMA "önce" değeri **tek ölçümdü**, gürültü de
olabilir. Emin değiliz.

Aynı desen usta panelinde de var: sorgu 61 → 37-39 indi ama süre 94 → 95-139 ms.

**Yapılacak:** o ekran `gorunur_kusurlar`'dan geleni nasıl kullanıyor bak;
kayıtları tek tek dolaşıyorsa `select_related(None)` ile oradaki JOIN'i kaldır
ya da yalnız gereken alanları al. Kayıt arttıkça fark büyür, şimdi bakmak ucuz.

⚠️ Rozet düzeltmesi ölçümde **görünmedi** (detay 81→87 ms, 53→51 sorgu) —
sebebi ölçülen kayıtta baypasla yüklenmiş medya olmaması. Düzeltme önleyici;
bu veriyle "işe yaradı" denemez.

## 🎯 1. FAZ 1 — canlı test (KULLANICIDA)
Yukarıdaki 39 maddelik liste. Kullanıcı çoğunu yaptı, kalanına bakacak. — kendi temposu

## 2. FAZ 2 — testten dönen geri bildirime göre
| İş | Süre |
|---|---|
| **O5** — CI (GitHub Actions): her push'ta 470 test | 1 sa |
| **C18** — yük testi ("1000 kullanıcı kaldırır mı", CEVAPSIZ) | 1 sa |

## 3. FAZ 3 — "veriler artık gerçek" günü (HEPSİ ZORUNLU)
| İş | Süre | Not |
|---|---|---|
| **Sentry** | 1 sa | ⚠️ tek başına bitmez: sentry.io hesabı + DSN kullanıcıdan |
| **O4** — yedeğin 2. kopyası sunucu DIŞINA | 1 sa | hedef CEVAPSIZ (bilgisayar / bulut / 2. sunucu) |
| **/security-review** | 30 dk | |
| **SECRET_KEY döndürme** | 20 dk | |
| **D3** — Gizlilik Politikası / Kullanım Şartları | 2 sa | 2. firmadan para alınmadan önce |

## 4. FAZ 4 — büyüme (tetikçisi gelince)
| İş | Süre |
|---|---|
| **G10b** — tam zaman tüneli | 3–4 sa |
| **Gerçek app** — TWA (~2 sa) / Capacitor (~1 gün) — ⚠️ CEVAPSIZ | 2 sa – 1 gün |
| **CLAUDE.md güncelleme** — borç BÜYÜDÜ: `forms/` paketi + `views/baypas.py` + `views/duzenle.py` + `templatetags/kanit_etiketleri.py` | 45 dk |
| **C2** — İş Analizi bellek tavanı (*söz verildi*: 2. büyük firmadan önce) | 2 sa |
| **C4** — `is_analizi.html` 975 satır, bölünecek | 1 sa |
| **C3** — ölçek varsayımları | 1 sa |
| **D4** — PWA adı firma başına | 1 sa |
| **D1** — vitrin metinleri + logo (⚠️ 1 Ağu'da listeden ATLANMIŞTI) | 1–2 sa |
| **D2** — demo talebi bildirimi | 1 sa |
| **D5** — ada benzersizliği regresyon testi | 30 dk |
| Sahipsiz 24 medya temizliği | 30 dk |
| Disk büyütme / depolama sunucusu | tetikçi: disk %60 (bugün %16) |

## 5. ERTELENDİ (silinmedi, tetikçisiyle)
PostgreSQL yavaş sorgu logu · django-debug-toolbar · coverage · pre-commit hook ·
staging ortamı · medya nesne depolama (gündemden düştü)

## 6. ❓ CEVAPSIZ / KARAR BEKLEYEN — 6 MADDE
*(1 Ağu'da önce "4 soru" yazılmıştı; dosya taranınca 2 tanesinin daha
atlandığı görüldü — aşağıdaki 5 ve 6.)*

1. 7 adet `db*.sqlite3` (~3 MB) silinsin mi? (git'te DEĞİL, geri alınamaz)
2. **O4** — yedeğin 2. kopyası nereye? (bilgisayar / şifreli bulut / 2. sunucu)
3. **Gerçek app** — TWA mı Capacitor mı? (kullanıcı *"es geçme"* dedi)
4. **C18** yük testi onayı ("listeye ekle ama gene konuşalım")
5. **Sahipsiz 24 medya dosyası** (~15 MB) silinsin mi? ⚠️ "veritabanında yok"
   ≠ "çöp" — silmeden önce KURU ÇALIŞMA şart
6. **G7 açık sorusu:** ustaya atanmış CİMER işleri onun kendi listesinde
   kalmaya devam etsin mi? (yalnız sayaç kalkmıştı; soruldu, cevap gelmedi)

## 7. 🟣 KULLANICININ ELLE YAPACAKLARI
- Telefona PWA + bildirim izni
- VS Code: Reload Window + PostgreSQL şifresi
- Yedeği ayda bir kendi bilgisayarına indir

## 8. ⚠️ BİLİNEN AÇIK
iPhone'a web push bildirimi düşmüyor (web push canlıda çalışıyor, iOS'ta değil)


---

# 🔴 G11 — BÖLÜM PLANI (31 Tem'de kullanıcı isteğiyle parçalandı)

Kullanıcının şartı: **"büyük işse bölümlere ayır, her bölüm sonu test + build,
sistemin herhangi bir yerindeki koda ve işleyişine engel olmamalı."**
Her bölüm sonunda: tam takım test + `manage.py check`, ancak yeşilse commit.

| Bölüm | İçerik | Durum |
|---|---|---|
| **0** | Şantiye izolasyonu açığı (aşağıda) | ✅ **BİTTİ** `18b7844` — 406 test, push edildi |
| **1** | Model + migration + roller | ✅ **BİTTİ** `07b4642` — 412 test, push edildi |
| **2** | Mevcut akışlarda `yukleyen` doldurulsun (davranış değişmez) | ✅ **BİTTİ** — 15/15 yer, 417 test |
| **3** | Baypas — **kusur** (`views/baypas.py` + view + `KusurGecmisi` satırı) | ✅ **BİTTİ** — 431 test |
| **4** | Baypas — **CİMER ikizi** | ✅ **BİTTİ** — 439 test |
| **5** | Şablonlar: baypas butonu + *"usta yerine yüklendi"* rozeti | ✅ **BİTTİ** — 447 test |
| **6** | Her adımda isteğe bağlı medya ekleme (şef/kısım şefi) | ✅ **BİTTİ** — 455 test |

> # 🎉 G11 TAMAMEN BİTTİ — altı bölümün altısı da canlıda.

## ✅ BÖLÜM 0 — BULUNAN GÜVENLİK AÇIĞI (kapatıldı)

G11'e başlarken baypasın üzerine oturacağı kod yolu sınandı. **Ölçülerek
doğrulandı, tahmin değil:**

> A şantiyesinin şefi, B şantiyesindeki onay bekleyen kusura
> `POST action=approve` attı → kayıt **CLOSED** oldu.

**Sebep:** `kusur_durum_guncelle` ve ikizi `cimer_durum_guncelle` kaydı `pk` ile
çekiyor ama `can_access_record`'a **hiç sormuyordu**. Detay sayfası soruyordu
(`kusur.py:124`, `cimer.py:96`) — yani kullanıcı kaydı **ekranda göremiyor ama
POST ile değiştirebiliyordu**. Klasik "arayüz gizliyor, uç nokta kontrol etmiyor".

Alt yetki kontrolleri yakalamıyordu çünkü hepsi *"bu kişi bu İŞLEMİ yapabilir mi"*
sorusunu soruyor; *"bu KAYDA erişebilir mi"* **ayrı** sorudur ve tek merkezde
yaşar (`views/kapsam.py`) — CLAUDE.md'deki en kritik kural.

**Düzeltme:** iki görünümün de başına `can_access_record` kapısı (ikiz kuralı → çift).
**Test:** 4 yeni test, `tests/test_durum_izolasyonu.py` (yeni dosya, kendi iş alanı).
Kapılar bilerek kaldırılıp **3 test kırmızı** oldu; 4. test (*kendi şantiyesinin
şefi kapatabilmeli*) **yeşil kaldı** = kapı gereğinden fazla kapatmıyor.
**402 → 406 test, tam takım OK.**

## ✅ BÖLÜM 1 — BİTTİ (1 Ağu, `07b4642`)

**1. `SantiyeRolu.usta_yerine_tamamlayip_kapatabilir`** (BooleanField, default=False)
Adı bilerek uzun — *"kapatabilir"* içinde geçiyor çünkü bu yetki
`can_close_defect=False` olan Kısım Şefi'ne **fiilen kapatma gücü** veriyor.
⚠️ `can_upload_completed_image`'e **BAĞLANMADI**: o bayrak "ben saha işçisiyim"
demek; şefe açılırsa şef usta havuzlarına sızar.

**2. `YukleyenliMedya` soyut tabanı** → 8 medya modeli ondan türüyor.
`yukleyen = FK(User, SET_NULL, null=True)`.
Gerekçe: bugüne kadar yükleyen **akıştan çıkarılabiliyordu** (onarım görselini
yalnız atanan usta koyabilirdi). G11 bunu **sessizce yalanlar** — şefin fotoğrafı
ile ustanınki ayırt edilemez olur. Fotoğraflar TOKİ'ye karşı kanıt.
Soyut taban seçildi çünkü 8 kopya biri gün gelir güncellenmeden kalırdı
(`izinleri_uygula` ile aynı gerekçe). Ayrı tablo/JOIN üretmez.

**3. Migration `0029_g11_baypas_ve_yukleyen`** — 9 değişikliğin hepsi **eklemeli**
(nullable sütun + varsayılanlı boolean) → ⭐ **geriye uyumlu**, yani G11
`restart` değil **`reload`** ile inebilir. O1'in bilinen sınırına takılmıyor.

**4. Roller** (1 Ağu'da tamamlandı): Şantiye Şefi=True · Kısım Şefi=True ·
Usta/Personel=False · **TOKİ/UBM=False** — denetçi baypas ederse *kendi denetlediği
işin kanıtını kendi üretmiş olur*.

**5. Rol formu + `rol_formu.html` + `rol_listesi.html`** — yetki ekrandan
düzenlenebilir olmalı (CLAUDE.md). Forma eklenmeseydi alan veritabanında var ama
**erişilemez** olurdu; kimse açamazdı.

**Testler:** yeni `tests/test_yukleyen.py` (6 test, kendi iş alanı) +
`test_gorunurluk.py` rol testi. **406 → 412, iki turda yeşil.**
⭐ Medya modelleri **sabit listeyle değil TARANARAK** sınanıyor
(`__name__.endswith(('Gorseli','Kaniti'))`): yarın dokuzuncu bir medya modeli
`YukleyenliMedya` yerine `models.Model`'den türerse kanıtın sahibi sessizce
kaybolurdu — sabit listeli test görmezdi, bu görür.

## ❓ BÖLÜM 3'ÜN CEVAPLANMIŞ SORUSU — `PENDING_ASSIGN`

Kullanıcı 31 Tem'de akışı anlattı: **TOKİ/UBM usta atayamaz** (ustaları bilmezler),
bildirim admin/şefe gider, **atamayı onlar yapar**, sonra usta görür.
→ O aşamada "yerine geçilecek usta" **yok**, baypas anlamsız.
**KARAR: `PENDING_ASSIGN`'da baypas KAPALI.** `assigned_to=None` koruması
yazılacak (bugün `kusur.py:254` bu durumda `AttributeError` verir).
Kullanıcının *"bir şeyler unutursak düzeltebilelim"* isteğini **G5** karşılıyor.

## ⚠️ BÖLÜM 3-4 İÇİN NOT — G9 çoklu usta

Mevcut kod kısım şefi kapısında `kusur.assigned_to.userprofile.parent_manager`
kullanıyor, yani yalnız **temsilci** ustaya bakıyor (`kusur.py:254`).
Baypas da **aynı kalıbı** izleyecek — tutarlılık için. Farklı yazılırsa baypas,
onaydan daha geniş yetki verir. (G9'un çoklu usta durumunda bu kapının
davranışı ayrı bir konudur, G11 kapsamında **değiştirilmiyor**.)

---

> # 🟢 FAZ 0 / OPERASYON BİTTİ — SIRADAKİ İŞ **G11**
>
> ### ✅ 31 TEM: 7 iş canlıya indi, hepsi ölçülerek doğrulandı
>
> Canlı **`7dfc483`** = yerel `main` = uzak `main`. **Üçü de aynı.**
> Uzak depo 10 commit geride kalmıştı, aynı gün push edildi (`ls-remote` ile teyit).
>
> ### 🎉 `yayinla.sh` CANLIDA GERÇEKTEN ÇALIŞTI — artık "denenmemiş" değil
>
> Belgede uzun süre *"betik canlıda hiç çalıştırılmadı"* uyarısı vardı. **Kalktı.**
> Kuru koşu + gerçek koşu yapıldı, ölçülen sonuçlar:
>
> | Adım | Sonuç |
> |---|---|
> | Paket bütünlüğü | 211 dosya, yereldeki tar ile aynı sayı |
> | İlk çalıştırma | 0 dosya silindi (beklenen), liste yazıldı (**211 satır**) |
> | DB yedeği | alındı (`/opt/backups`) |
> | `compileall` | **325 ms** ← "ölçülecek" denen sayı, artık elimizde |
> | Yeniden yükleme | **`reload` (HUP) — kesintisiz.** O1'in ilk gerçek kullanımı |
> | Doğrulama | servis `active` + HTTP **200** |
>
> ### ✅ O3 KABUL TESTİ GEÇTİ — TUZAK 2 kanıtlandı
>
> Kullanıcı usta hesabıyla girdi, **"İşe Başla" + fotoğraf yükledi, çalıştı.**
> Yani kod dizini `root:santiye` (uygulama kendi kodunu **yazamaz**) iken
> `media/` yazılabilir kaldı. O3'ün bedeli ödenmedi.
>
> | Yol | Önce | Sonra | `santiye` yazabiliyor mu |
> |---|---|---|---|
> | `/opt/santiye` (kod) | `santiye:santiye 755` | **`root:santiye 755`** | ❌ HAYIR ← istenen |
> | `media/` (157 dosya) | `santiye:santiye 755` | **`santiye:santiye 775`** | ✅ EVET ← istenen |
> | `local_settings.py` | `santiye:santiye 600` | **`root:santiye 640`** | — |
>
> Filesystem'de gerçek yazma denemesi yapıldı + **20 alt klasörün 20'si** yazılabilir.
> Medya **157 → 157**, tek dosya kaybolmadı.
> ⚠️ Belgede "81 dosya" yazıyordu, **bayatmış** — doğrusu 157.
>
> ### ✅ O7'nin bekleyen canlı doğrulaması da kapandı
>
> | | Ölçülen (`curl -I`) |
> |---|---|
> | `/sw.js` | `Cache-Control: max-age=300` ✅ |
> | `/manifest.json` | `Cache-Control: max-age=86400` ✅ |
>
> ### ✅ C17 canlıda ÖLÇÜLDÜ — göze görünmez, ölçüye görünür
>
> Kullanıcı haklı olarak *"bunlar zaten oluyordu, ne değişti"* dedi. Ölçüldü:
>
> | select | option | bayt |
> |---|---|---|
> | `ada` / `blok` / `daire` / `mahal` | **1 + 1 + 1 + 1 = 4** | **592 bayt** |
>
> Önce ~1.269 option / ~48 KB idi. **Sayfa kabaca yarıya indi.**
> Gözle görünmemesi tasarımın kendisi: o option'ları JS zaten siliyordu
> (`konum_cascading.html:25`), yani iniyor → ayrıştırılıyor → çöpe atılıyordu.
>
> ### 🔴 GÜVENLİK AÇIĞI KAPANDI VE CANLIDA DOĞRULANDI
> `/etc/systemd/system/santiye.service` artık **`root:root 644`**;
> `su -s /bin/sh santiye -c "test -w ..."` → **YAZAMIYOR**. Yetki yükseltme
> yolu kapandı, `yayinla.sh` her deployda bunu zorluyor.
>
> ### 🔧 İLK GERÇEK KOŞUDA BİR KUSUR BULUNDU VE DÜZELTİLDİ
>
> Deploy çıktısında `Warning: The unit file ... changed on disk` çıktı ve
> `NeedDaemonReload=yes` **kalıcı** kaldı. Sebep: `install` içerik aynı olsa bile
> dosyayı yeniden yazıyor → **mtime değişiyor**; systemd içeriğe değil mtime'a
> bakıyor. Betik ise `daemon-reload`'u `UNIT_DEGISTI`ye bağlamıştı.
> **Davranışsal zararı yok**, ama uyarı her deployda tekrar ederdi — C16 ile
> sustuğumuz gürültü sınıfının aynısı.
> **Düzeltme:** `daemon-reload` artık koşulsuz (`yayinla.sh:325`).
> 1 yeni test kilitledi (**402 test**), bilerek bozulup kırmızı olduğu kanıtlandı.
>
> ### 📌 KÜÇÜK BULGU — `.py` dosyaları sunucuda CRLF
> `core.autocrlf=true` + `.gitattributes` yalnız `deploy/*.sh|conf|service`'i
> LF'e zorluyor → `git archive` `.py`'leri **CRLF** paketliyor. Python CRLF'i
> sorunsuz okur, **gerçek sorun yok** ve hep böyleydi. Ama:
> ⚠️ **Doğrulama yaparken `.py` için ham sha256 karşılaştırma YANILTIR** —
> CR ayıklanarak karşılaştırılmalı (`tr -d '\r'`).
> ⚠️ `deploy/` dışına Linux'ta çalışacak bir betik konursa `.gitattributes`'a eklenmeli.
>
> ---
>
> ### 🗓️ SIRADAKİ: **G11** (4-6 sa) → **G5** (1,5 sa)
> G11 ayrıntısı aşağıda "G serisi" bölümünde. **Kısım şefi de baypas edince
> kusur DOĞRUDAN KAPANIR** (kullanıcı 31 Tem'de düzeltti).
> ⚠️ **G11'de migration var** → tek başına deploy edilecek.
> ⭐ Artık deploy tek komut: `yayinla.sh` (önce `--kuru`).
>
> ### ❓ CEVAPSIZ — kullanıcıya soruldu, cevap gelmedi
> **7 adet `db*.sqlite3` (~3 MB, 13-18 Tem) silinsin mi?** Git'te DEĞİLLER,
> silinmesi **geri alınamaz** — bu yüzden dokunulmadı. T4'ün kod kısmı bitti.

> ### ✅ CANLI = YEREL = UZAK — 31 Tem gecesi, üçü de aynı
>
> | | Durum |
> |---|---|
> | **Canlıdaki kod** | **`7dfc483`** — O2+O3+C16+T4+C17 indi (31 Tem akşamı) |
> | **Yerel `main`** | `7dfc483` — aynı |
> | **Uzak `main`** | `7dfc483` — aynı (`git ls-remote` ile teyit) |
> | **Testler** | **402**, iki turda yeşil (31 Tem) |
> | **Uzak depo** | ✅ `yusufbarlas/projeys-santiye-takip` (**private**) — 29 Tem kuruldu |
>
> ⚠️ **Ders:** uzak depo 10 commit geride kalmıştı ve bu belgede *"yerel ile
> senkron"* yazıyordu. Deploy'dan önce `git rev-list --count origin/main..HEAD`
> ile bakılmalı — belgedeki satır bayatlar.
>
> **Kanıtlar (302'ye güvenilmedi):** `sw.js` → `Cache-Control: max-age=300` ·
> `manifest.json` → `max-age=86400` · canlı `sw.js`'te `SURUM='st-v9'`,
> `eskiSurumleriBirak`×3, **kodda `ignoreSearch` 0** (yorumlardaki 5 geçiş ayıklandı —
> O6'nın uyardığı tuzağa düşülmedi) · `ExecReload` dolu ·
> unit dosyası artık `root:root 644`, `santiye` **yazamıyor**.
>
> ### 🎉 O1 CANLIDA SINANDI — kesintisizlik ÖLÇÜLDÜ, iddia değil
>
> 75 sn boyunca ~3,5 istek/sn akıtılırken `systemctl reload santiye` çalıştırıldı.
>
> | | `restart` (11:27:31) | `reload` (11:30:09) |
> |---|---|---|
> | Master | `Shutting down: Master` ❌ | **hayatta** (PID `210175`) ✅ |
> | Sinyal | `Handling signal: term` | `Handling signal: hup` |
> | Worker | önce ölür sonra doğar | **önce doğar** sonra eskiler çıkar |
>
> Reload anında akış 4-5/sn → 1/sn düştü, **2 sn sonra toparlandı, hiçbir saniye
> sıfıra inmedi.** 261 istekten 2'si `000` döndü ama **ikisi de sunucuya ULAŞMADI**
> (nginx o boşluklarda sıfır istek kaydetti) ve ikisi de tam 10 sn sürdü = istemci
> tarafındaki `--max-time 10` tavanı. **Birincisi reload'dan 40 sn ÖNCEYDİ** — yani
> hattın taban gürültüsü (aynı gün kullanıcının modem DNS'i ölmüştü, [[bkz. aşağıda]]).
>
> **Dürüst sınır:** "hiçbir zaman istek düşmez" ölçülmedi. Ölçülen: *sunucuya ulaşan
> hiçbir istek başarısız olmadı ve reload boyunca servis hiç durmadı.*
>
> ⚠️ **Bundan sonra deploy `systemctl reload santiye`.** `restart` yalnız iki durumda:
> unit dosyası değiştiyse, ya da geriye uyumsuz migration varsa (bkz. `deploy/DEPLOY.md`).
>
> ### Sıradaki iş: **O1** (~20 dk) — kullanıcı FAZ 0'ı ONAYLADI
>
> **31 Tem sırası (onaylandı):** O1 → **O7** → O2 → O3 → C16+T4 → C17 · **yarın:** G11 → G5
>
> O6 bitti ve commit'lendi ama **bilerek deploy edilmedi**: O1 ile aynı deploy'a
> binecek. Gerekçe — bugünkü deploy `restart` kullanıyor ve uçuşan istekleri
> düşürüyor; O1 tam da bunu düzeltiyor. İkisi birlikte inince **bu, kesinti içeren
> SON deploy olur.**
>
> **Deploy'u kullanıcı `!` ile Git Bash'ten çalıştırır** (Claude'un yazma yapan
> `ssh`'ı izin sınıflandırıcısınca bloklanıyor; salt-okunur `ssh` ve `curl` geçiyor —
> doğrulamayı Claude yapabiliyor). **`git push` de PowerShell'den ÇALIŞMAZ**
> ("Could not resolve host", DNS sağlamken) — Git Bash'ten yapılır.

### 🎯 29 Temmuz'da kararlaştırılan YÖN

Kullanıcı "devops" derken **iki şey** istedi: **güvenlik** ve **akıcılık** (kesintisiz
canlıya alma). 50 firma / çoklu kullanıcı ölçeği İSTEMEDİ. Bu yüzden:

**YAPILMAYACAK:** Docker · Kubernetes · ikinci sunucu · blue-green · Terraform ·
staging. Gerekçe: bunlar *çok sunucu* sorununu çözer; tek VDS'te karşılığı yok ve
istenen kesintisizlik tek satırla (O1) elde ediliyor. Bunlar "5. firma" işleridir.

**YAPILACAK:** O1-O6 (Operasyon serisi, aşağıda). Yeni seri açıldı çünkü
**numaralar kimliktir** — mevcut C ve D numaraları bozulmadı.

### 📏 28 Tem'de ÖLÇÜLEN GERÇEK SAYILAR (tahmin değil)

Canlı veri (**28 Tem** sayımı, DB'den): **1.078 daire · 69 blok · 6 ada · 31 mahal ·
32 kullanıcı · 34 kusur.** Medyanın 24 dosyası **sahipsiz** (hiçbir kayıt göstermiyor;
C10'dan sonra açılamıyor da).

### 🔄 31 Tem'de YENİDEN ÖLÇÜLDÜ — medya rakamı BAYATTI

Burada "Medya 24 MB / 48 dosya" yazıyordu. **31 Tem'de sunucudan sayıldı:**

| | 28 Tem | **31 Tem** |
|---|---|---|
| Medya (türev hariç) | 24 MB / 48 dosya | 113 MB / 81 dosya (**31 Tem gecesi: 157**) |
| Türevler | 240 KB / 24 | 680 KB / 58 |
| Video | 0 | **0** (hâlâ) |
| Disk | %15 | **%16** (47 GB boş) |

Günlük dağılım: 21 Tem→18 · 22→7 · 23→2 · 25→1 · 27→1 · 28→18 · **29→19 · 30→15**.
Yani 29-30 Tem'de **34 dosya / ~89 MB** eklendi — dosya başına ~2,6 MB, "medya asla
küçültülmez" kararıyla tutarlı (ham telefon fotoğrafı).

⚠️ **Projeksiyon YAPILMIYOR** (28 Tem dersi): bu hız gösterimlik kullanımın hızıdır,
gerçek kullanımınki değil. Bugünkü tek somut sonuç: disk hâlâ %16, C11'in %60 eşiği uzak.
**Video hâlâ 0** — tek bir 200 MB'lık video, iki günlük fotoğraf birikimine denk.

⚠️ Not: 81 dosyanın 58'inin türevi var, **23'ünün yok**. Sebebi araştırılmadı
(sahipsiz dosyalar / türev üretilmeyen tipler olabilir) — iş açılmadı, yalnız gözlem.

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

# 🚦 FAZ PLANI — 29 Tem'de kullanıcıyla kararlaştırıldı

Sıra ölçütü: **güvenlik + akıcılık**, hedef **canlı test**.

## FAZ 0 — canlı testten ÖNCE ✅ ONAYLANDI

**31 Tem'de büyüdü:** O7 (yeni, ölçüldü) + G11 (yeni özellik) eklendi, G5 FAZ 2'den buraya
taşındı. Toplam ~4,5 sa değil **~10 saat** → kullanıcıyla **iki güne bölündü** (aşağıda).

### ✅ 31 TEM — operasyon yarısı BİTTİ ve CANLIDA

| Sıra | İş | Durum | Sağlamlık |
|---|---|---|---|
| 1 | **O6** — PWA önbellek düzeltmesi | ✅ **CANLIDA**, doğrulandı | 🟢 8 test korur |
| 2 | **O1** — `ExecReload` + HUP | ✅ **CANLIDA** — ilk gerçek `reload` deploy'u yapıldı | 🟢 5 test korur |
| 3 | **O7** — PWA kabuk önbelleği | ✅ **CANLIDA** — `curl -I` ile doğrulandı | 🟢 4 test korur |
| 4 | **O2** — `yayinla.sh` | ✅ **CANLIDA GERÇEKTEN ÇALIŞTI** — kuru + gerçek koşu | 🟢 8 test korur |
| 5 | **O3** — sahiplik ayrımı | ✅ **CANLIDA** — **kabul testi GEÇTİ** (usta foto yükledi) | 🟢 3 test korur |
| 6 | **C16** + **T4** | ✅ **CANLIDA** | 🟢 |
| 7 | **C17** — Görev Ata option | ✅ **CANLIDA** — canlıda ölçüldü: **4 option / 592 bayt** | 🟢 5 test korur |

### ✅ C17 — ÖLÇÜLEN SONUÇ (31 Tem)

1.080 daire · 72 blok · 6 ada · 31 mahal ile:

| | Önce | Sonra |
|---|---|---|
| Çizilen `<option>` | ~1.269 | **4** |
| HTML boyutu | ~48 KB | **614 bayt** |
| `daire` queryset | 1.080 | **1.080** (doğrulama için GENİŞ kaldı) |
| Hatalı POST'ta seçili daire | — | **HTML'de ✅** (2 option) |

**Sebep kesinleşti:** `parts/konum_cascading.html:25` her sayfa yüklemesinde
(`:59 yenileAdaMahal()`) her select'in `innerHTML`'ini siliyor ve AJAX'tan
yeniden dolduruyor. Yani sunucunun bastığı option'lar **indiriliyor,
ayrıştırılıyor ve anında çöpe atılıyordu** — dördü de, her koşulda.

**Yalnız Görev Ata değil:** `KusurEkleForm` ve ikizi `CimerSikayetEkleForm`
de aynı `KonumAlanlariMixin`'i kullanıyor → **üç ekran birden** düzeldi.

**Testle kilitlendi (5 test).** Bilerek bozularak kırmızı oldukları kanıtlandı:
C17 kapatıldı → 1 FAIL · **queryset de daraltıldı (yanlış çözüm) → 3 FAIL**
(geçerli daire reddedilir ve seçim kaybolur) · seçili kayıt basılmadı → 1 FAIL.

> ✅ **O2/O3 ARTIK CANLIDA ÇALIŞTI** (31 Tem akşamı). Bu satırda uzun süre
> *"canlıda hiç çalıştırılmadı"* uyarısı vardı — **kalktı.** Kuru koşu okundu,
> gerçek koşu yapıldı, O3 kabul testi (usta foto yükleme) **geçti.**
> Sonuçlar yukarıda "BURADAN DEVAM ET" bölümünde.

### 🗓️ SIRADAKİ (1 Ağu) — özellik, ~6-8 sa

| Sıra | İş | Süre | Ne işe yarar |
|---|---|---|---|
| 1 | **G11** — şef/kısım şefi usta yerine medya + baypas | 🆕 **4-6 sa** | Aşağıda ayrıntı. **Migration var** → ayrı deploy |
| 2 | **G5** — Kayıt düzenleme | 1,5 sa | FAZ 2'den taşındı |

**Neden bu sıra (31 Tem kararı):** G11 migration içeriyor ve **O1 migration kesintisini
ÇÖZMÜYOR** (bu sınır zaten yazılıydı). O2'nin dört katlı emniyeti önce hazır olsun ki
G11'in migration'ı güvenli betikle insin. Kullanıcı bu gerekçeyle "operasyon bugün,
G11 yarın"ı seçti.

## FAZ 1 — 🎯 CANLI TEST

Kullanıcının kendi elleriyle gerçek kullanım denemesi. **Ön koşul:** FAZ 0.

## FAZ 2 — testten dönen geri bildirime göre

| İş | Süre | Ne işe yarar |
|---|---|---|
| **O5** — CI (GitHub Actions) | 1 sa | Her push'ta 402 test otomatik; kırmızıysa deploy yok. **Ön koşulu O2 artık HAZIR** |
| **C18** — Yük testi | 1 sa | *"1000 kullanıcı kaldırır mı?"* — **cevabı BİLMİYORUZ** |

*(**G5** 31 Tem'de buradan **FAZ 0 / yarın**a taşındı — kullanıcı isteği.)*

## FAZ 3 — 🔐 "artık veriler gerçek" günü (hepsi ZORUNLU)

Sentry · **O4** (yedek dışarı) · `/security-review` · `SECRET_KEY` döndür · D3 Gizlilik/Şartlar

## FAZ 4 — büyüme (tetikçisi gelince)

G10b · gerçek app (TWA/Capacitor) · sahipsiz 24 medya · C2 · C3 · C4 · D4 · D5 · D2 ·
disk büyütme (%60'ta) · CLAUDE.md güncelleme

---

# 🔧 O SERİSİ — Operasyon (29 Tem'de açıldı)

## O6 — PWA önbelleği ✅ BİTTİ (`b0c33ac`) — **CANLIDA** (31 Tem)

**Sorun:** `sw.js`'te `cache.match(istek, { ignoreSearch: true })`. `static_v` her
statiğe `?v=<mtime>` damgası basıyor — dosya değişince ADRES değişiyor. Ama
`ignoreSearch` damgayı **yok saydığı** için service worker eski kopyayı "aynı dosya"
sanıp vermeye devam ediyordu. **Kalıcı bayatlama.** Tek çıkış yolu `SURUM`'u elle
artırıp TÜM kabuğu silmekti → *"her yeni şeyde PWA'yı yeniden indiriyoruz"* şikâyetinin
sebebi buydu. Sessiz tarafı: sürümü artırmayı unutan kişi, değişikliğin kullanıcıya
**hiç ulaşmadığını** fark etmiyordu.

**Çözüm:** `ignoreSearch` kaldırıldı (birebir eşleşme) · `CEKIRDEK` artık `static_v`
kullanıyor · damgalı adres → önce önbellek, damgasız → önbelleği ver + arkada tazele ·
`eskiSurumleriBirak()` eski damgalı kopyaları düşürüyor · damga yayıldı
(apple-touch-icon, `offline.html`, manifest ikonları, push ikonu).

**Kazanç:** ⭐ **`SURUM` artık kendi kendine ilerliyor.** Damgalar `sw.js`'in İÇİNDE
olduğu için varlık değişince `sw.js`'in baytları değişiyor → tarayıcı yeni SW'yi
kendiliğinden kuruyor. Elle artırma zorunluluğu **bitti**, unutma hatası **bitti**,
bir dosya değişince **yalnız o dosya** iniyor.

**⚠️ `SURUM` st-v8 → st-v9 yapıldı, BİLEREK:** `ignoreSearch` döneminden kalan bozuk
kopyalar cihazlarda duruyor. Bu sürüm inince **bir kez daha** tam kabuk yenilenmesi
olacak — **sonuncusu.** Kullanıcıya söylendi.

**Sağlamlık:** 8 yeni test (`OnbellekSurumlemeTest`). `ignoreSearch` geri gelirse ya da
bir statik damgasız kalırsa test kırmızı olur. Testler açıklama satırlarını ayıklar
(`_sw_kod()`) — yoksa hatayı ANLATAN yorum, hatanın kendisi sanılırdı.

## O7 — PWA kabuk istekleri önbelleklensin ✅ BİTTİ (31 Tem) — ÖLÇÜLDÜ

**Nasıl bulundu:** kullanıcı "130 istek fazla, bu kadar işlem yapılmadı" dedi ve haklı
çıktı. **28 Tem'in 1. dersinin aynısı** — log satırı sayısı iş hacmi değildir.
Bir hafta içinde ikinci kez aynı yere çarpıldı; bu yüzden kullanıcı "çözmemiz şart" dedi.

**Ölçüm (31 Tem, tek kullanıcı 1 saat, canlı nginx log'undan):**

| İstek | Adet | |
|---|---|---|
| `GET /sw.js` | **36** | 🔴 israf |
| `GET /manifest.json` | **36** | 🔴 israf |
| `GET /` (panel) | 29 | gerçek sayfa görüntüleme |
| `GET /bildirimler/sayi/` | 15 | tasarım gereği |
| diğer hepsi | ~14 | |

**29 sayfa görüntüleme → 72 ek istek. Sayfa başına 1 değil 3 Django isteği.**

**Kök neden:** `kusur_takip/urls.py:10,12` — `manifest.json` ve `sw.js` birer **Django
`TemplateView` rotası**, `/static/` altında DEĞİL. Bu yüzden 28 Tem'de kurulan nginx
30 günlük önbellek kuralı bunlara **hiç dokunmuyor.** Ölçülen başlıklar:

| | `Cache-Control` | `ETag` | `Vary` |
|---|---|---|---|
| `/static/css/styles.css` | ✅ `max-age=2592000` | ✅ | `Accept-Encoding` |
| `/sw.js` | ❌ **yok** | ❌ **yok** | `Cookie` |
| `/manifest.json` | ❌ **yok** | ❌ **yok** | `Cookie` |

**Bedeli 670 bayt değil:** `tenant.py:186-207` her istekte çalışıyor ve
`Firma.objects.using("projeys_master").filter(...)` ile **master DB'ye sorgu atıyor.**
Yani tek kullanıcının bir saatinde **72 gereksiz gunicorn isteği + 72 gereksiz master-DB
sorgusu**. Kullanıcı sayısıyla doğrusal büyür.

**Çözüm:** iki yanıta `Cache-Control` ver, `Vary: Cookie`'yi kaldır (bu iki dosya tüm
kullanıcılar için AYNI).

**⚠️ TUZAK — `sw.js`'i uzun önbelleklersen O6'yı sırtından vurursun.** O6 tam da
"değişiklik cihaza kendiliğinden ulaşsın" diye yapıldı. Tarayıcılar `sw.js` için
`max-age`'i **en fazla 24 saat** onurlandırır. Bu yüzden:
- `sw.js` → **kısa** (~300 sn): israfın çoğu gider, güncelleme gecikmesi 5 dk'yı geçmez
- `manifest.json` → **uzun** (D4 "firma başına PWA adı" gelene kadar sorun yok)

### ✅ NASIL YAPILDI (31 Tem)

Görünümler `urls.py`'deki çıplak `TemplateView`'dan **`views/pwa.py`**'ye alındı
(gerekçe ve süreler orada yazılı). Uygulanan değerler, yerel olarak **ölçüldü**:

| Adres | `Cache-Control` |
|---|---|
| `/manifest.json` | `max-age=86400` (1 gün) |
| `/sw.js` | `max-age=300` (5 dk) |
| `/offline/` | (yok — zaten SW önbelleğinde) |

**`manifest.json` doğrulaması YAPILDI:** şablon okundu, kullanıcıya özel **hiçbir veri
yok** (sabit metin + ikon yolları) → uzun önbellek güvenli.

**⚠️ `Vary: Cookie` KALDIRILMADI — kapsam bilerek daraltıldı.** Sebep: `SessionMiddleware`
view'dan SONRA çalışıp başlığı geri ekliyor; silmek için global middleware gerekirdi —
her isteğin maliyetini düşürmek için her isteğe maliyet eklemek olurdu. Kazancı da
marjinal: `Vary: Cookie` önbelleği çerez DEĞERİNE göre böler, çerez bir oturum boyunca
sabittir. Asıl engel `Cache-Control`'ün yokluğuydu ve o çözüldü (~%82'si).

**Sağlamlık:** 4 test (`OnbellekSurumlemeTest` değil — `OnbellekBasligiTest`).
Bilerek bozularak kırmızı olduğu kanıtlandı: `cache_control` kaldırıldı → 3 FAIL + 1 ERROR;
`sw.js` süresi 6 saate çıkarıldı → FAIL (**O6'yı koruyan test**).

**⚠️ Kalan:** canlıda `curl -I` ile doğrulanacak — deploy indikten SONRA (302 yetmez).

## O1 — `ExecReload` + HUP ✅ BİTTİ (31 Tem)

**Sorun:** `deploy/santiye.service`'te **`ExecReload` YOK** → tek seçenek `restart` →
uçuşan istekler düşer. Bu yüzden *"kullanıcı veri girişindeyken deploy YAPILMAZ"* notu
var. Canlı test tam da "kullanırken hata çıkacak, hemen düzeltilecek" demek.

**Çözüm:** `ExecReload=/bin/kill -s HUP $MAINPID`. gunicorn master dinleyen soketi
bırakmaz, eski worker'lar işini bitirir, yeniler yeni kodla açılır. **Kesinti pratikte sıfır.**

**Ön koşul DOĞRULANDI:** `--preload` **yok** (`santiye.service:33-40`) → HUP yeni kodu
alır. `--preload` olsaydı çalışmazdı. `--graceful-timeout 30` zaten var.

**Sınırı (dürüstlük):** Bu, **migration kaynaklı** kesintiyi çözmez. Geriye uyumsuz
şema değişikliğinde (sütun silme/ad değiştirme) eski worker'lar çöker. Çözümü betik
değil **disiplin**: migration'ı ikiye böl (önce ekle → kod geçsin → sonra sil).
✅ `DEPLOY.md`'ye **yazıldı** (yeni "Güncelleme (deploy)" bölümü).

### ✅ NASIL YAPILDI (31 Tem)

`deploy/santiye.service` → `ExecReload=/bin/kill -s HUP $MAINPID` + gerekçe/sınır yorumları.
`deploy/DEPLOY.md` → yeni bölüm: `reload` yordamı, `reload`'un YETMEDİĞİ iki durum
(unit dosyası değişimi → `daemon-reload`+`restart`; migration → üçe bölme disiplini),
doğrulama komutları.

**Canlıda doğrulananlar (tahmin değil, `ssh` ile okundu):**
- Canlı unit dosyası depodakiyle **birebir aynı** → nginx'teki "canlı ≠ şablon" tuzağı burada YOK
- `/etc/systemd/system/santiye.service.d/` **drop-in yok**
- `--preload` hem unit dosyasında hem **çalışan süreçte** (`ps`) yok → HUP yeni kodu alır

**Sağlamlık:** 5 test (`kusur_takip/tests/test_deploy.py` — yeni dosya, kendi iş alanı).
Testler unit dosyasının **yorumlarını ayıklar**; yoksa `--preload`'u ANLATAN yorum,
`--preload`'un kendisi sanılırdı (O6'da yaşanan hatanın aynısı).
Bilerek bozularak kırmızı olduğu kanıtlandı: `--preload` eklendi → FAIL ·
`ExecReload` silindi → 2 FAIL · `HUP`→`TERM` → FAIL.

## O2 — `yayinla.sh` ✅ BİTTİ (31 Tem) — TEK KOMUTLA DEPLOY

### ✅ NASIL YAPILDI + KUM HAVUZU SONUÇLARI

`deploy/yayinla.sh` (330+ satır) yazıldı. Sunucuda root ile çalışır, yerelden çağrılır.
**O gün sunucuda denenmemişti** — yazan tarafın yazma izni yok. Bunun yerine yollar ortam
değişkeniyle ezilebilir yapıldı (`APP=...`) ve **en tehlikeli mantık yerel kum havuzunda
tek tek sınandı.** `--kuru` modu root istemez, çünkü hiçbir şey değiştirmez.

| Senaryo | Beklenen | Sonuç |
|---|---|---|
| İlk çalıştırma (liste yok) | hiçbir şey silinmez | ✅ 0 silme, uyarı verdi |
| **Bekçi:** listeye `media/`+`venv/`+`local_settings.py` sızdırıldı | **deploy DURUR** | ✅ üçünü de yakaladı, **çıkış kodu 1** |
| Normal: pakette olmayan 2 dosya | tam o 2 dosya | ✅ ikisini de doğru buldu |
| Tavan: 60 dosya silinecek | durur | ✅ durdu, **çıkış kodu 1** |
| Bozuk paket | durur | ✅ çıkış kodu 1 |
| Temiz kuru çalışma | devam | ✅ çıkış kodu 0 |

**Çıkış kodları ayrıca doğrulandı** — bekçi tripinde `1` dönüyor. (İlk ölçümde `0`
görünmüştü ama o `grep`'in kodu; boru hattında `$?` yanıltır.)

### ⚠️ ÇÖZÜLEN EK TUZAK — BETİK KENDİNİ EZİYORDU

Betik `/opt/santiye/deploy/` içinde yaşıyor ama `/opt/santiye`'yi açıyor. **Bash betiği
baştan sona okumaz, çalıştırdıkça okur** — dosya altından değişirse yorumlayıcı yarım
kalmış satırlar okur ve öngörülemez davranır. Çözüm: betik `$APP` içinden çalıştığını
anlarsa kendini `/tmp`'ye kopyalayıp oradan `exec` eder (`KENDINI_KURTAR`), çıkışta
kopyayı siler. Kum havuzunda doğrulandı: `exec bash /tmp/yayinla.GURBu0.sh`, kalan
geçici dosya **0**.

### 📋 İLK GERÇEK KULLANIM — YORDAM (kullanıcıyla birlikte)

```
git archive HEAD -o /tmp/s.tar
scp -i ~/.ssh/santiye_vds /tmp/s.tar root@185.22.184.182:/tmp/s.tar
ssh -i ~/.ssh/santiye_vds root@185.22.184.182 'bash /opt/santiye/deploy/yayinla.sh /tmp/s.tar --kuru'
```
**Kuru çıktı birlikte okunacak.** Silme listesi beklenen dosyalarsa `--kuru` kaldırılır.

## O2 — ÖZGÜN PLAN (referans)

Akış: **yedek al → gönder → temizleyerek aç → `compileall` → migrate → HUP →
gerçekten indi mi doğrula → bozuksa otomatik geri al.**

### ⚠️⚠️ TUZAK 1 — "silinenleri temizle" ÖLÜMCÜL olabilir

`/opt/santiye` içinde **git'te olmayan** üç şey yaşıyor:

```
/opt/santiye/media/                       ← MEDIA_ROOT (settings.py:164) — TÜM foto/video kanıtı
/opt/santiye/venv/                        ← 68 MB sanal ortam
/opt/santiye/santiye_takip/local_settings.py  ← DB şifresi + SECRET_KEY + VAPID
```

Dikkatsiz bir `rsync --delete` bunları **çöp sayıp siler**: 1.078 dairenin tüm
fotoğrafları gider, site veritabanına bağlanamaz.

**ÇÖZÜM — dışlama listesi DEĞİL, ters mantık.** Dışlama yetersizdir; bir gün birini
yazmayı unutursun ve fark etmezsin.

> **Kural: betik yalnızca KENDİ indirdiği dosyayı silebilir.**

Her deploy indirdiği dosyaların listesini sunucuda saklar (`.deploy-listesi`):
`silinecekler = (önceki liste) − (bu liste)`. `media/`, `venv/`, `local_settings.py`
hiçbir zaman listede olmadı → **matematiksel olarak** silme kümesine giremezler.

**4 kat emniyet:**
1. **İlk çalıştırma:** önceki liste yok → hiçbir şey silmez, sadece listeyi yazar
2. **`--kuru` modu:** hiçbir şeye dokunmaz, "şunları silecektim" der. **İlk gerçek
   kullanımdan ÖNCE kullanıcıyla birlikte okunacak**
3. **Bekçi deseni:** silme kümesinde `media/`, `venv/`, `local_settings*`, `*.sql.gz`
   geçerse **deploy tamamen durur** (olmaması gereken şey; olduysa bir hata var)
4. **Sayı tavanı:** 50'den fazla dosya silinecekse durur ve sorar (normalde 0-3)

Ayrıca **her deploy kendinden önce DB yedeği alır.**

### ⚠️ TUZAK 2 — bkz. O3

### `.pyc` ayrıntısı — `compileall` NEDEN var

Kod dizini yazılamaz olunca Python `.pyc` yazamaz: **hata vermez, uyarı vermez,
sessizce atlar.** Kötü olan yavaşlık değil **sessizliği** (bkz. `yedek.sh`'nin
"SESSİZ BAŞARISIZLIK YASAK" kuralı). Sizde özellikle önemli çünkü
`santiye.service:37` `--max-requests 1000` ile worker'ları düzenli yeniliyor →
maliyet her gün ödenir.

**Çözüm:** deploy sırası **1.** kod açılır (root) → **2.** `python -m compileall -q`
(root) → **3.** izinler kilitlenir → **4.** HUP. `.pyc`'ler root tarafından üretilir,
uygulama sadece okur.

**Yanlış `.pyc` riski YOK:** Python her `.pyc`'ye kaynağın damgasını yazar; tutmazsa
`.pyc`'yi yok sayıp kaynaktan derler → en kötü ihtimalle *yavaş*, **asla eski kod
çalışmaz.** Öksüz `.pyc`'ler Python 3'te import edilmez (zararsız), yine de temizlenecek.

**Alternatif `PYTHONDONTWRITEBYTECODE=1` ELENDİ:** sessizliği bitirir ama önbelleği
kalıcı olarak kapatır — sorunu çözmek yerine kabullenmek olurdu.

**⚠️ ÖLÇÜLMEDİ:** `compileall`'lı/`compileall`'sız worker açılış farkı **ölçülecek**,
tahmin söylenmeyecek (28 Tem dersi).

## O3 — Sahiplik ayrımı ✅ BİTTİ (31 Tem, betiğe işlendi)

### ✅ NASIL YAPILDI

`yayinla.sh` içinde `izinleri_uygula()` fonksiyonu — **tek yerde**, hem normal yolda
hem geri alma yolunda çağrılıyor (iki kopya olsaydı biri gün gelir güncellenmeden
kalır, geri alma sonrası izinler sessizce yanlış olurdu):

| Yol | Sahip | İzin |
|---|---|---|
| `/opt/santiye` (kod) | `root:santiye` | dizin 755 · dosya 644 · `*.sh` 755 |
| `/opt/santiye/media/` | **`santiye:santiye`** | dizin 775 · dosya 664 |
| `venv/` | `root:santiye` | — |
| `local_settings.py` | `root:santiye` | **640** |

**`compileall` sırası:** kod açılır → `compileall` (kod hâlâ yazılabilirken) → izinler
kilitlenir → HUP. Süre **ölçülüp yazdırılıyor**, tahmin edilmiyor (28 Tem dersi).

**Testle kilitlendi (3 test):** `media/`'nın santiye'ye geri verildiği ·
`compileall`'ın kilitlemeden ÖNCE olduğu · izin mantığının tek yerde durduğu.
`media` koruması bilerek bozulunca kırmızı olduğu kanıtlandı.

### ✅ KABUL TESTİ YAPILDI VE GEÇTİ (31 Tem)

Betik canlıda ilk gerçek koşusunu yaptıktan hemen sonra kullanıcı **usta hesabıyla
girdi, "İşe Başla" + fotoğraf yükledi — çalıştı.** TUZAK 2'nin gerçek kanıtı bu.
Ayrıca filesystem seviyesinde de doğrulandı: `media/` ve **20 alt klasörünün 20'si**
`santiye` tarafından yazılabilir, kod dizini **yazılamaz**, medya **157 → 157**
(kayıp yok). Bozulsaydı geri alma: `chown -R santiye:santiye /opt/santiye`.

## O3 — ÖZGÜN PLAN (referans)

### 🔴 31 Tem'de BULUNAN AÇIK — unit dosyası `santiye` tarafından YAZILABİLİR

O1 çalışılırken tesadüfen bulundu, **ölçüldü ve doğrulandı**:

```
-rw-rw-r--  santiye:santiye  /etc/systemd/system/santiye.service
su -s /bin/sh santiye -c "test -w /etc/systemd/system/santiye.service"  ->  EVET-YAZABILIR
```
Kıyas: `nginx.service` → `root:root 644`. Bu, `/etc/systemd/system` altındaki
**tek root-dışı sahipli dosya** (`find ... ! -user root` ile tarandı).

**Neden önemli — YETKİ YÜKSELTME yolu:** servis `User=santiye` ile koşuyor. Uygulama
bir gün ele geçirilirse (yükleme açığı, bağımlılık zafiyeti…) saldırgan `santiye`
yetkisiyle bu dosyayı yeniden yazar, `User=santiye` satırını siler ve **bir sonraki
restart/yeniden başlatmada kodu root olarak** çalışır.

**Dürüst şiddet değerlendirmesi:** tek başına uzaktan sömürülebilir DEĞİL — önce
uygulamada kod çalıştırma gerekir. Ama tam olarak O3'ün var oluş sebebi olan sınırı
(uygulama ≠ root) ortadan kaldırıyor: "uygulama ele geçti" → "sunucu ele geçti".

**Nasıl oluştu:** `setup2.sh:123` `install -m 644` kullanıyor (bu doğru, `root:root 644`
üretir). Demek ki dosya sonradan **santiye kullanıcısıyla** elle kopyalanmış (664 umask
izi). Yani betik değil, elle deploy alışkanlığı üretmiş — **O2'nin çözmesi gereken
sınıftan bir hata.**

**Düzeltme (tek satır, restart GEREKTİRMEZ):**
```bash
chown root:root /etc/systemd/system/santiye.service && chmod 644 /etc/systemd/system/santiye.service
```
⚠️ **O2'ye şart:** `yayinla.sh` unit dosyasını `install -o root -g root -m 644` ile
kurmalı; yoksa bu açık her deploy'da geri gelir.
⚠️ Bu komut **yazma** işlemi → Claude çalıştıramaz, kullanıcı `!` ile Git Bash'ten yapar.

### ⚠️ TUZAK 2 — toptan `chown -R root` foto yüklemeyi KIRAR

`media/` bu klasörün İÇİNDE ve Django oraya **yazmak zorunda**. Toptan chown →
usta işi bitirir, foto yükler → "Permission denied" → kanıt yüklenemez, iş kapanamaz.

**ÇÖZÜM — "kod okunur, veri yazılır" ayrımı:**

| Yol | Sahip | İzin | Neden |
|---|---|---|---|
| `/opt/santiye/` (kod) | `root:santiye` | `755` — okur, **yazamaz** | Açık bulan kalıcı arka kapı bırakamaz |
| `/opt/santiye/media/` | `santiye:santiye` | `775` — **yazar** | Yükleme çalışmaya devam eder |
| `local_settings.py` | `root:santiye` | `640` — dünyaya kapalı | DB şifresi + SECRET_KEY + VAPID |
| `venv/` | `root:santiye` | `755` | gunicorn buradan koşar |

**Kabul testi:** `chown` sonrası ilk iş **fotoğraf yükleme denemesi**. Çalışmazsa geri alınır.

## O4 — Yedeğin ikinci kopyası sunucu DIŞINA → FAZ 3

**Kanıtlanmış bulgu:** `deploy/yedek.sh` çok iyi yazılmış (gzip bütünlüğü doğrulanıyor,
sessiz başarısızlık yasak, temizlik yalnız her şey başarılıysa) **ama tek bir `rsync`/
`rclone`/`scp` satırı yok** — yedekler `/opt/backups`'ta kalıyor. Tek çıkış yolu
`DEPLOY.md:95`'teki **elle** komut.

**⚠️ 29 Tem'de FİKİR DEĞİŞTİ — sebebiyle birlikte:** Sabah "en büyük risk, hemen yap"
denmişti. İki şey bunu değiştirdi: (1) kod GitHub'a alındı → riskin *kod* yarısı kapandı,
(2) veri kullanıcının kendi ifadesiyle **göstermelik** ("sadece sunum için"). Bugün
sunucu ölse kaybedilen şey yeniden girilebilir demo verisi. Bu yüzden **FAZ 3'e**
(Sentry ile aynı kapı) taşındı. Veri gerçekleşirse **derhal öne alınır.**

### ❓ CEVAPSIZ SORU — O4 bunu bekliyor

**Yedeğin ikinci kopyası nereye?** Seçenekler sunuldu, kullanıcı **cevaplamadı**:
1. **Kendi bilgisayarına** — bedava, KVKK sorunu yok; ama bilgisayar açıkken çalışır
2. **Şifreli bulut deposu** — tam otomatik, ayda birkaç dolar; şifreli olduğu için
   KVKK riski büyük ölçüde kapanır
3. **Türkiye'de ikinci sunucu** — en temiz, veri yurt dışına hiç çıkmaz, ek ücret

**KVKK bağlamı:** fotoğraflarda daire adresi + hak sahibi adı + telefon var.
TOKİ ile çalışan sistemde bu **hukuki** karar, teknik değil.

## O5 — CI (GitHub Actions) → FAZ 2

Her push'ta sanal makinede PostgreSQL + 402 test; kırmızıysa deploy adımı hiç çalışmaz.
Kullanıcının kendi *"iki tur yeşil görmeden commit yok"* kuralını otomatikleştirir.
**Ön koşulu O2** — CI'ın çağıracağı betiğin önce var olması gerekir.
Private repo GitHub Free'de aylık 2.000 dakika Actions veriyor; test takımı ~7 dk.

**⚠️ Risk:** yanlış kurulan CI **yanlış güven** verir (yeşil görünüp aslında koşmamak).

---

# 📋 TAM LİSTE — diğer işler

## 🔴 KARAR BEKLEYEN

| İş | Ne zaman | Ne işe yarar |
|---|---|---|
| **O4 yedek yeri** | ⬅️ **CEVAPSIZ** — yukarıdaki 3 seçenek | Sunucu ölse bile veri dursun |
| **Gerçek app** (App Store/Play) | ⬅️ **CEVAPSIZ** — TWA mı Capacitor mı | Kullanıcı **"es geçme"** dedi. Bkz. memory `gercek-app-plani`. Şu an PWA |
| **C18 — Yük testi** | 💬 KONUŞULACAK — "listeye ekle ama gene konuşalım", ONAY YOK | *"1000 kullanıcı işlem yapsa sorun olur mu?"* **CEVABI BİLMİYORUZ.** En yoğun an 2 kişiydi. C7 tavanı 3→12 yaptı ama bu **hesap, ölçüm değil**. ~1 sa. **Not:** 1000 kayıtlı ≠ 1000 eşzamanlı (tepede %5-10). Ertelenen **C3** ile aynı konu |
| **Sahipsiz 24 medya dosyası** | Karar sende | ~15 MB, hiçbir kayıt göstermiyor. Silme DİKKATLİ: "veritabanında yok" ≠ "çöp" — önce kuru çalışma |
| **Sentry** | FAZ 3'te ZORUNLU | Hataları kullanıcı söylemeden yakalamak. **Her oturum hatırlatılacak** |
| ~~C5 yavaşlık~~ ✅ | BİTTİ 28 Tem | nginx gzip/önbellek + FA içeri + C6/C7/C8/C10/C14 |
| ~~C12 video sıkıştırma~~ ❌ | İPTAL — kullanıcı kararı | Medya kanıttır, bozulmaz. Kullanıcı istemedikçe **gündeme GETİRME** |

## 🟢 KÜÇÜK İŞLER

| İş | Ne zaman | Ne işe yarar |
|---|---|---|
| ~~**C16 — gunicorn log gürültüsü**~~ ✅ | **BİTTİ 31 Tem.** `--no-control-socket` eklendi. Bayrağın gerçekten var olduğu canlıda doğrulandı (gunicorn **26.0.0**, `--help`: *"Disable control socket"*). Sebep de netleşti: gunicorn 26 kontrol soketini `/run/user/<uid>` altına açmaya çalışıyor, servis kullanıcısının oturumu olmadığı için orası YOK ve `$HOME`'a (`/home/santiye`) düşüyor. Davranış değişikliği sıfır. ⚠️ Unit dosyası değiştiği için sonraki deploy `reload` değil **`restart`** ister — `yayinla.sh` bunu kendi anlıyor |
| ~~**T4 — SQLite kalıntıları**~~ ✅ | **BİTTİ 31 Tem.** `apps.py` 88 → **58 satır**: `_sqlite_pragmalari_uygula` + `_immediate_transaction_yamasi` + `ready()`'deki iki dal silindi, `SqliteEszamanlilikTest` kaldırıldı. Ölü olduğu **kanıtlandı**: yerel, canlı ve firma DB'lerinin hepsi PostgreSQL (`FIRMA_DB_SABLON = dict(_PG_ORTAK)`). O test, koşulardaki **"skipped=1"in tek kaynağıydı** — hiçbir şey doğrulamıyor ama sürekli görünüyordu. ⚠️ Depodaki 7 adet `db*.sqlite3` (~3 MB) **SİLİNMEDİ** — git'te değiller, silinmesi geri alınamaz, karar kullanıcıda |
| **C16 — (özgün not)** | FAZ 0, T4 ile aynı deploy | Her restart'ta journald'a "Control server error: /home/santiye" düşüyor (21 Tem'den beri). Zararsız ama C6'dan sonra erişim kayıtları da journald'da — sürekli kırmızı satır gerçek hatayı gizler. Çözüm `--no-control-socket`. **Davranış değişikliği SIFIR.** `/home/santiye` açmak tercih EDİLMEDİ (kapalı bir özelliği AÇAR). 10 dk |
| **T4 — SQLite kalıntıları** | FAZ 0, C16 ile birlikte | `apps.py:4-16` WAL pragma sinyali + `apps.py:21-34` SQLite sürücü yaması + `apps.py:84-86` bağlantı + `SqliteEszamanlilikTest` + depodaki `db*.sqlite3`. Hepsi "SQLite değilse atla" korumalı → **bugün hiçbiri çalışmıyor**, ölü kod. Kazanç: `apps.py` küçülür, "atlandı" satırı kaybolur, yeni gelen SQLite kullanıldığını sanmaz. **20 dk, davranış değişikliği sıfır** |
| **C17 — Görev Ata 1.269 option** | ⬅️ FAZ 0 son. **31 Tem'de SEBEBİ KESİNLEŞTİ:** `templates/parts/konum_cascading.html:25` her sayfa yüklemesinde (`:59 yenileAdaMahal()`) `sel.innerHTML = '<option…>'` ile **sunucunun bastığı TÜM option'ları siliyor** ve AJAX'tan yeniden dolduruyor. Yani 1.269 option indiriliyor → ayrıştırılıyor (174 ms) → **anında çöpe atılıyor**. %100 israf, dördü de (ada/blok/daire/mahal) her koşulda siliniyor. **Çözüm:** `field.queryset` GENİŞ kalır (POST doğrulaması; JS bypass edilirse başka şantiyenin dairesi yine reddedilir), yalnız `widget.choices` daraltılır → boş etiket + varsa SEÇİLİ kayıt. Seçim korunması zaten `:21`'deki `sel.value`'dan geliyor (silmeden önce okunuyor), o yüzden seçili option'ın HTML'de bulunması yeterli. ⚠️ **Kabul edilen bedel:** JS kapalıysa bu dört alan boş kalır (bugün doluydu). Uygulama zaten PWA/JS bağımlı. | *(özgün not aşağıda)* |
| **C17 — (özgün not)** | FAZ 0 son | Sunucu bitti (0,221 sn) ama tarayıcı 1.269 `<option>` çiziyor (48 KB, 174 ms). Queryset POST doğrulaması için geniş KALMALI; daraltmayı JS zaten yapıyor. **Tuzak:** form hatayla dönünce seçili daire kaybolmamalı (testle korunacak). ~1 sa |

## 🟡 PLANLI GELİŞTİRME (G serisi)

| İş | Ne zaman | Ne işe yarar |
|---|---|---|
| **G11 — Usta yerine medya + baypas** | 🆕 **FAZ 0 / yarın (1 Ağu)**, 4-6 sa | Aşağıda tam ayrıntı. **Migration var** |
| **G5 — Kayıt düzenleme** | **FAZ 0 / yarın (1 Ağu)**, 1,5 sa | Şef + kısım şefi, açılmış kusuru/CİMER'i (usta işe başlamadan) düzeltebilsin. 29 Tem'de FAZ 2'ye alınmıştı, **31 Tem'de kullanıcı isteğiyle FAZ 0'a geri geldi** |
| **G10b — Tam zaman tüneli** | En son (additive) | Kusur altında ilk tespitten son cevaba her şey forum gibi; hiçbir şey silinmez |

### G11 — Şef/Kısım Şefi usta yerine foto/video yükleyip baypas eder 🆕 (31 Tem, 4-6 sa)

**Kullanıcının isteği (birebir):** kısım şefi ustanın yanındaysa ya da ustadan haber
aldıysa, **usta onarımın son hâlini koymamış olsa bile** kendi foto/videosunu ekleyip
baypas edebilsin. Şef de aynısını yapabilsin — **ama şef DİREKT baypas eder.**

**⚠️ Bu, CLAUDE.md'deki bir TEMEL KURALI değiştirir — bilerek, kullanıcı kararıyla:**
> *"Şef kontrol eder, usta/personel iş yapar. Şef saha işi yapmaz (tamamlanma fotoğrafı
> yüklemez)."*

Kural bugün üç yerde kilitli: `kurulum.py:32,40` (`can_upload_completed_image=False`),
`test_gorunurluk.py:389` (`assertFalse`), `views/kusur.py:190,219` (`atanan_usta_mi`).

#### Durum akışına eklenen İKİ geçiş

```
BUGÜN:
  OPEN --(usta: basla)--> IN_PROGRESS --(usta: complete)--> MASTER_CONTROL
       --(kısım şefi: approve + kontrol fotoğrafı)--> AWAITING_APPROVAL
       --(şef: approve)--> CLOSED
  MASTER_CONTROL --(şef: direct_close)--> CLOSED         ← baypas ZATEN var (kusur.py:330)

G11 İLE — İKİSİ DE DOĞRUDAN KAPATIR:
  OPEN / IN_PROGRESS --(KISIM ŞEFİ: baypas + onarım foto/video)--> CLOSED
  OPEN / IN_PROGRESS --(ŞEF:        baypas + onarım foto/video)--> CLOSED
```

**⚠️ 31 Tem'de bir kez YANLIŞ yazıldı, kullanıcı düzeltti — eski hâline dönme.**
Claude, kullanıcının *"şef direk baypas edebiliyor"* cümlesinden "kısım şefi şef onayına
gönderir" diye okumuştu. Kullanıcının cevabı: **"hayır, kısım şefi baypas ederse komple
iş kapanır."** İkisi de `CLOSED`.

**Bunun kabul edilen bedeli:** kısım şefi bugün `can_close_defect=False` olmasına rağmen
baypas yoluyla **fiilen kusur kapatabilir hâle gelir** ve kayıt **tek imzayla** kapanır
(şef onayı devreye girmez). Kullanıcı bunu bilerek seçti — gerekçesi: kısım şefi zaten
yalnız kendi şantiyesinde, yalnız kendine bağlı ustaların kayıtlarını görüyor; ustanın
yanındayken ya da ustadan haber aldığında işi orada bitirebilmeli.

⚠️ **Yetki alanının ADI bunu dürüstçe söylemeli**, yoksa rol ekranında
`can_close_defect=False` gören yönetici kısım şefinin kapatamadığını sanır:
`usta_yerine_tamamlayip_kapatabilir` → *"Usta Yerine Foto/Video Yükleyip Kusuru
Kapatabilir"*.

#### Yetki kapıları — YENİSİ GEREKMİYOR, hepsi kodda var

| Rol | Kapı | Kaynak |
|---|---|---|
| Kısım Şefi | `kusur.assigned_to.userprofile.parent_manager == user` | `kusur.py:254` — kullanıcının dediği "kendine bağlı ustalar" sınırı |
| Kısım Şefi | + şantiye izolasyonu | `can_access_record` |
| Şef | `can_close_defect` veya rol `Şantiye Şefi` | `kusur.py:275, 334` |

Tek yeni şey rol yetkisi (**rol adına sabitleme yok**, ekrandan açılıp kapansın):
```python
usta_yerine_tamamlayip_kapatabilir = BooleanField(default=False,
    verbose_name="Usta Yerine Foto/Video Yükleyip Kusuru Kapatabilir")
# kurulum.py: Şantiye Şefi=True, Kısım Şefi=True, Usta/Personel=False
```
Adı uzun ama **kapatma yetkisi verdiğini gizlemiyor** (yukarıdaki uyarı).
⚠️ **`can_upload_completed_image`'i şefe AÇMA.** O bayrak "ben saha işçisiyim" demek;
açılırsa şef usta havuzlarına ve akışın her yerine sızar. Ayrı alan şart.

#### İkinci parça: her adımda isteğe bağlı medya
Şef + kısım şefi, **durumu değiştirmeden** kayda foto/video ekleyebilir (başlangıç
kanıtı, onarım, kontrol). Baypastan bağımsız çalışır.

#### ⚠️ EN KRİTİK — kanıtın kimin olduğu kaybolur

`KusurOnarimGorseli`, `KusurBaslangicKaniti`, `KusurKontrolGorseli`, `KusurIlkGorseli`
(ve CİMER ikizleri) modellerinin hiçbirinde **yükleyen alanı YOK**. Bugün sorun değil,
çünkü kimin yüklediği **akıştan belli**: onarım görselini yalnız atanan usta koyabiliyor.

**G11 bu çıkarımı SESSİZCE yalanlar** — şefin koyduğu foto ile ustanın koyduğu foto
veritabanında ayırt edilemez hâle gelir. Fotoğraflar TOKİ'ye karşı kanıt; bir yıl sonra
kapanmış kusura bakan kişi işi ustanın mı yaptığını, şefin mi baypas ettiğini bilemez.

**Çözüm (G11'e dahil):** 8 medya modeline `yukleyen = FK(User, null=True, SET_NULL)` +
detay sayfasında *"şef tarafından usta yerine yüklendi"* rozeti + `KusurGecmisi`'ne
baypas satırı. Kullanıcı bu eklemeye itiraz etmedi.

#### Dokunulan yerler (ikiz kuralı gereği ÇİFT)
`models.py` (8 model + `SantiyeRolu` + migration) · `views/kusur.py` + `views/cimer.py` ·
`forms/kusur.py` + `forms/cimer.py` · `kusur_detay.html` + `cimer_detay.html` ·
`kurulum.py` · **`test_gorunurluk.py:389` DEĞİŞECEK** + ~12 yeni test.

#### Açık uç (yarın netleşecek)
`PENDING_ASSIGN` (usta hiç atanmamış, TOKİ/UBM bildirimi) baypas edilebilir mi?
Orada "usta yerine" diyecek usta yok — muhtemelen kapsam dışı, ama `assigned_to=None`
koruması yazılmalı (bugün `kusur.py:254` bu durumda `AttributeError` verir).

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
| CI — GitHub Actions (**O5**) | 🔓 Ön koşul açıldı (uzak depo 29 Tem) → **FAZ 2** | Her push'ta 402 testi otomatik koşmak. Kilidi açılan ikinci iş: pre-commit hook |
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
| ~~Gözle bak: G7, G6, G8, G9~~ ✅ | **BİTTİ — 28 Tem, kullanıcı baktı.** Dördü de canlıda çalışıyor |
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
| **Canlıdaki uygulama** | **`7dfc483`** — 31 Tem gecesi. O6+O1+O7+O2+O3+C16+T4+C17, hepsi indi ve **ölçülerek** doğrulandı |
| **Yerel `main`** | `7dfc483` — **aynı**, fark yok |
| **Testler** | **402**, iki turda da yeşil (31 Tem) |
| **Uzak depo** | ✅ `yusufbarlas/projeys-santiye-takip` (private), `ls-remote` ile teyit edildi |

### 📦 31 TEM DEPLOY — planlanan 3 aşama 2'ye indirildi (sebebiyle)

Plan A/B/C şeklindeydi (görünmezler → betiğin kuru koşusu → C17 ayrı). Uygulanan:

| # | Ne yapıldı | Neden |
|---|---|---|
| **1** | **HEAD tek seferde**, eski yöntem + `restart` | Migration YOK, çalışma anını etkileyen yalnız 2 dosya (`apps.py`, `forms/ortak.py`). Unit dosyası değiştiği için (C16) `restart` zaten şarttı |
| **2** | `yayinla.sh` **kuru**, sonra **gerçek** — aynı paketle | ⭐ Kod o an değişmiyor (birebir aynı sürüm) → betik bir şey bozarsa **sebebi tartışmasız betiktir**. Betiğin ilk gerçek koşusu için mümkün olan en küçük patlama yarıçapı |

**Neden özgün plandan sapıldı:** özgün plan betiğin ilk gerçek koşusunu C17 ile
birlikte yapacaktı — bozulursa iki şüpheli olurdu. Yukarıdaki sıra hem daha az
komut hem tek şüpheli. Kullanıcı onayladı.

**Deploy kuralı korunuyor:** görünür değişiklik gözle kontrol edildi (C17 →
Görev Ata açılırları), migration olsaydı ayrı inerdi (**G11 öyle inecek**).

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

**✅ Canlıda gözle DENENDİ (28 Tem, kullanıcı):** G7, G6, G8, G9 — dördü de çalışıyor.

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
→ ⭐ **Bu kısıt O1 ile KALKIYOR** (FAZ 0, sıradaki iş). O1'den sonra deploy `HUP` ile
yapılacak ve uçuşan istekler düşmeyecek.

#### Sonraki adımlar (henüz yapılmadı)

- **Diğer dış bağımlılıklar:** `fancybox` (kusur/CİMER detayı — sunumda gösterilecek
  fotoğraf galerisi!) ve `chart.js` (İş Analizi) hâlâ jsdelivr'dan geliyor.
- ~~**`sw.js` gizli tuzağı:** `ignoreSearch: true`~~ ✅ **ÇÖZÜLDÜ — O6, 29 Tem
  (`b0c33ac`).** Yukarıdaki O6 bölümüne bak. Bu madde 28 Tem'de "sonraki adım" olarak
  not düşülmüştü; kullanıcı 29 Tem'de *"her yeni şeyde PWA indiremeyiz, saçmalık"*
  deyince önceliklendirildi ve kökten düzeltildi. **`SURUM`'u elle artırma zorunluluğu
  da bu düzeltmeyle ortadan kalktı.** ⚠️ Deploy BEKLİYOR.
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
