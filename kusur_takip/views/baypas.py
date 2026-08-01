# -*- coding: utf-8 -*-
"""G11 — usta YERİNE iş yapma (baypas).

Neden ayrı modül: bu, sistemin temel iş bölümünü (**şef kontrol eder, usta iş
yapar**) bilerek delen tek yerdir. Kendi iş alanı olduğu için baştan kendi
modülünde açıldı (CLAUDE.md — modül boyutu kuralı); `ortak.py` zaten 684
satırdı. Bölüm 4'te CİMER ikizi de buradan geçecek, o yüzden kayıt türünden
bağımsız yazıldı.

NEDEN VAR: usta sahada fotoğrafı çekemiyor/yükleyemiyorsa iş fiilen bittiği
hâlde sistemde kilitli kalıyor. Şef veya kısım şefi ustanın yerine kanıtı
yükleyip işi ilerletebilmeli.

BUNUN BEDELİ VE KARŞILIĞI: baypas, "bu fotoğrafı atanan usta koymuştur"
çıkarımını yalanlar. Karşılığı Bölüm 2'de ödendi — her medya artık `yukleyen`
yazıyor — ve burada geçmişe düşen satırla tamamlanır. Fotoğraflar TOKİ'ye karşı
kanıttır; bir yıl sonra kapanmış kayda bakan kişi işi ustanın mı yaptığını,
şefin mi baypas ettiğini görebilmelidir.
"""
from ..models import CimerSikayet
from .ortak import atanan_usta_mi


def baypas_temsilcisi(kayit):
    """Yerine geçilecek usta (temsilci FK). İkizler için tek yerden çözülür."""
    return kayit.atanan_usta if isinstance(kayit, CimerSikayet) else kayit.assigned_to


def baypas_edebilir_mi(user, kayit):
    """Bu kullanıcı bu kayıtta ustanın yerine iş yapabilir mi?

    Üç koşul birden aranır:

    1. **Rolde yetki açık olmalı** (`usta_yerine_tamamlayip_kapatabilir`).
       Varsayılanı False; ekrandan açılır. Yetki `can_upload_completed_image`'e
       BAĞLANMAZ — o bayrak "ben saha işçisiyim" demektir ve şefe açılırsa şef
       usta havuzlarına sızar (bkz. models.SantiyeRolu).

    2. **Kayda usta atanmış olmalı.** `PENDING_ASSIGN` (Atama Bekliyor)
       aşamasında yerine geçilecek kimse yoktur: TOKİ/UBM usta atayamaz
       (ustaları bilmezler), bildirim admin/şefe gider, atamayı onlar yapar.
       Bu kontrol aynı zamanda bir ÇÖKME korumasıdır — aşağıdaki `parent_manager`
       okuması `None.userprofile` olurdu ve kullanıcı temiz bir ret yerine
       500 hata sayfası görürdü.

    3. **Kapsam.** Tüm işleri görme yetkisi olan (şantiye şefi) şantiyesindeki
       her işte baypas edebilir; olmayan (kısım şefi) YALNIZ kendine bağlı
       ustanın işinde. Kural rol ADINA değil yetki ALANINA bakar (CLAUDE.md):
       "gördüğün işte baypas edebilirsin, göremediğinde edemezsin."

    ⚠️ Şantiye izolasyonu burada TEKRAR sorulmaz — çağıran görünüm en başta
    `can_access_record` ile sorar (Bölüm 0'da kapatılan açık). Buraya ikinci bir
    kopya konulsaydı ikisi gün gelir ayrışırdı.

    ⚠️ G9 çoklu usta: kapsam kontrolü `atanan_usta_mi` gibi M2M'e DEĞİL,
    temsilci FK'ya bakar — kısım şefinin onay kapısıyla birebir aynı kalıp.
    Farklı yazılsaydı baypas, onaydan daha geniş yetki verirdi. O kapının
    çoklu usta davranışı ayrı bir konudur ve G11'de değiştirilmiyor.
    """
    if not (user and user.is_authenticated):
        return False

    profile = getattr(user, 'userprofile', None)
    rol = profile.role if profile else None
    if not (rol and rol.usta_yerine_tamamlayip_kapatabilir):
        return False

    temsilci = baypas_temsilcisi(kayit)
    if temsilci is None:
        return False

    if rol.can_view_all_defects:
        return True

    return temsilci.userprofile.parent_manager_id == user.id


def baypas_gecmis_notu(user, kayit, eylem):
    """Geçmişe düşecek satır: kim, kimin yerine, ne yaptı.

    İz bırakmayan baypas, baypasın kendisinden tehlikelidir: kayıt normal
    akışla kapanmış GİBİ görünür. `eylem` insan diliyle verilir
    ("işe başladı", "işi tamamladı")."""
    temsilci = baypas_temsilcisi(kayit)
    yapan = user.get_full_name() or user.username
    yerine = (temsilci.get_full_name() or temsilci.username) if temsilci else 'atanmamış usta'
    return f"BAYPAS — {yapan}, {yerine} ustası yerine {eylem}."


def kanit_usta_yerine_mi(medya):
    """Bu kanıtı atanan usta DIŞINDA biri mi yükledi? (rozet için)

    Ekranda "usta yerine yüklendi" rozeti bunu gösterir. Kural, yüklendiği
    ANIN yetkisine değil BUGÜNKÜ atamaya bakar; atama sonradan değişirse rozet
    de değişir. Kabul edilebilir: rozet bir özet, KANITIN KENDİSİ geçmiş
    satırındadır (`BAYPAS — ...`) ve o hiç değişmez.

    ⚠️ `yukleyen` boşsa rozet ÇIKMAZ. G11 öncesi kayıtlarda bu bilgi yok ve
    uydurulamaz — "bilinmiyor"u "usta yükledi" ya da "şef yükledi" diye
    göstermek ikisi de yalan olurdu.

    Burada M2M'e bakan `atanan_usta_mi` kullanılır (kapsam kontrolünün aksine):
    soru "yetkisi var mıydı" değil, "bu kişi işin ustalarından biri mi" —
    çoklu atamada ikinci usta yüklediyse bu baypas DEĞİLDİR.
    """
    if getattr(medya, 'yukleyen_id', None) is None:
        return False
    return not atanan_usta_mi(medya.defect, medya.yukleyen)
