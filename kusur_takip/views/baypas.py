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
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.shortcuts import redirect

from ..forms import EkMedyaForm
from ..models import (
    CimerSikayet, CimerSikayetBaslangicKaniti, CimerSikayetKontrolGorseli,
    CimerSikayetOnarimGorseli, KusurBaslangicKaniti, KusurKontrolGorseli,
    KusurOnarimGorseli,
)
from .kapsam import can_access_record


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


def kanit_usta_yerine_mi(medya, kayit=None):
    """Bu kanıtı atanan usta DIŞINDA biri mi yükledi? (rozet için)

    Ekranda "usta yerine yüklendi" rozeti bunu gösterir. Kural, yüklendiği
    ANIN yetkisine değil BUGÜNKÜ atamaya bakar; atama sonradan değişirse rozet
    de değişir. Kabul edilebilir: rozet bir özet, KANITIN KENDİSİ geçmiş
    satırındadır (`BAYPAS — ...`) ve o hiç değişmez.

    ⚠️ `yukleyen` boşsa rozet ÇIKMAZ. G11 öncesi kayıtlarda bu bilgi yok ve
    uydurulamaz — "bilinmiyor"u "usta yükledi" ya da "şef yükledi" diye
    göstermek ikisi de yalan olurdu.

    Soru "yetkisi var mıydı" değil, "bu kişi işin ustalarından biri mi" —
    çoklu atamada (G9) ikinci usta yüklediyse bu baypas DEĞİLDİR. Bu yüzden
    temsilci FK'ya değil, ustaların TAMAMINA bakılır (bkz. kayit_usta_idleri).
    """
    if getattr(medya, 'yukleyen_id', None) is None:
        return False
    return medya.yukleyen_id not in kayit_usta_idleri(kayit if kayit is not None
                                                      else medya.defect)


def kayit_usta_idleri(kayit):
    """Kaydın ustalarının id kümesi — KAYIT NESNESİ ÜZERİNDE önbelleklenir.

    ⚡ N+1 kapatma (1 Ağu). Rozet aynı gün eklendiğinde her medya için
    `atanan_usta_mi` çağırıyordu; o da `atanan_ustalar.filter(...).exists()`
    ile veritabanına gidiyor. 10 fotoğraflı bir kayıtta 10 fazladan sorgu
    demekti — kendi eklediğim bir yavaşlık.

    Şimdi küme kayıt başına BİR kez hesaplanıyor. Şablon kaydı filtreye
    açıkça veriyor (`gorsel|usta_yerine:kusur`) çünkü `medya.defect`
    üzerinden gitmek Django'nun ilişki önbelleğine güvenmek olurdu —
    çalışır ama sessizce bozulabilir, bu da tam olarak kaçındığımız şey.
    """
    onbellek = getattr(kayit, '_baypas_usta_idleri', None)
    if onbellek is None:
        onbellek = set(kayit.atanan_ustalar.values_list('id', flat=True))
        temsilci = baypas_temsilcisi(kayit)
        if temsilci is not None:
            onbellek.add(temsilci.id)
        kayit._baypas_usta_idleri = onbellek
    return onbellek


# ---------------------------------------------------------------------------
#  G11 Bölüm 6 — DURUMU DEĞİŞTİRMEDEN kanıt ekleme
# ---------------------------------------------------------------------------
# Baypas "ustanın adımını onun yerine atmak"tır; bu ise "eksik kalmış bir
# fotoğrafı sonradan koymak". İş akışı ilerlemiş, hatta kapanmış olsa bile
# dosya tamamlanabilmeli — fotoğraflar TOKİ'ye karşı kanıt.
#
# YETKİ: baypasla AYNI kapı kullanılır (`baypas_edebilir_mi`). Gerekçe: yetkinin
# kendi adı zaten "Usta Yerine **Foto/Video Yükleyip** Kusuru Kapatabilir" —
# yani ustanın yerine medya yüklemeyi birebir kapsıyor. Ayrı bir rol alanı
# açmak ikinci bir migration ve ikinci bir "açmayı unutulan kutu" demekti.
# Kapsam kuralı da böylece tek yerde kalır: kısım şefi yalnız kendi ustasında.
#
# DURUM DEĞİŞMEZ. Bu bilinçli: ek medya bir onay/ilerleme değildir. Ama İZ
# BIRAKIR — geçmişe eski=yeni durumla bir satır düşer, yoksa kayda sessizce
# fotoğraf eklenebilirdi.
_EK_MEDYA_ALANLARI = {
    # tür: (video taşır mı, revizyon damgası var mı)
    'baslangic': (True, False),
    'onarim': (True, True),
    'kontrol': (False, True),
}

_EK_MEDYA_BASLIKLARI = {
    'baslangic': 'İşe Başlama Kanıtı',
    'onarim': 'Onarım',
    'kontrol': 'Kontrol',
}


def _ek_medya_modeli(kayit, tur):
    """Kayıt türü + bölüm -> medya modeli. İkizler tek yerden çözülür."""
    cimer = isinstance(kayit, CimerSikayet)
    tablo = {
        'baslangic': CimerSikayetBaslangicKaniti if cimer else KusurBaslangicKaniti,
        'onarim': CimerSikayetOnarimGorseli if cimer else KusurOnarimGorseli,
        'kontrol': CimerSikayetKontrolGorseli if cimer else KusurKontrolGorseli,
    }
    return tablo[tur]


def ek_medya_kaydet(kayit, tur, fotolar, videolar, yukleyen):
    """Seçilen bölüme medyayı yazar. Kaç satır oluştuğunu döndürür."""
    model = _ek_medya_modeli(kayit, tur)
    video_var, revizyonlu = _EK_MEDYA_ALANLARI[tur]
    ortak = {'defect': kayit, 'yukleyen': yukleyen}
    if revizyonlu:
        ortak['revizyon'] = kayit.revizyon_no

    sayi = 0
    for f in fotolar or []:
        model.objects.create(image=f, **ortak)
        sayi += 1
    if video_var:
        for v in videolar or []:
            model.objects.create(video=v, **ortak)
            sayi += 1
    return sayi


def ek_medya_gecmis_notu(user, tur, adet):
    """Durum değişmediği için geçmişteki TEK iz bu satırdır."""
    yapan = user.get_full_name() or user.username
    return (f"EK KANIT — {yapan}, {_EK_MEDYA_BASLIKLARI[tur]} bölümüne "
            f"{adet} medya ekledi (durum değişmedi).")


def kayit_durumu(kayit):
    """İkizlerde durum alanının adı farklı: Kusur.status ↔ CimerSikayet.durum."""
    return kayit.durum if isinstance(kayit, CimerSikayet) else kayit.status


def ek_medya_akisi(request, kayit, detay_url):
    """Ek kanıt yükleme akışı — ikizlerin İKİSİ de buradan geçer.

    Tek kopya olması şart: yetki kapısı, doğrulama ve geçmiş satırı iki yerde
    yazılsaydı biri gün gelir güncellenmeden kalırdı (bkz. `kayit_sil_akisi`
    ve `usta_yonet_akisi` — aynı kalıp).

    ⚠️ Şantiye izolasyonu BURADA sorulur. Bölüm 0'da öğrenilen ders: yeni bir
    durum/veri değiştiren uç açarken `can_access_record`'u sormayı unutmak,
    kullanıcının GÖREMEDİĞİ kayda yazmasına yol açar.
    """
    if request.method != 'POST':
        return redirect(detay_url, pk=kayit.pk)
    if not can_access_record(request.user, kayit):
        return HttpResponseForbidden("Bu kayda erişim yetkiniz yok.")
    if not baypas_edebilir_mi(request.user, kayit):
        return HttpResponseForbidden("Bu kayda kanıt ekleme yetkiniz yok.")

    form = EkMedyaForm(request.POST, request.FILES)
    if not form.is_valid():
        hata = form.non_field_errors()
        messages.error(request, hata[0] if hata else
                       "Ek kanıt eklenemedi: en az bir fotoğraf veya video seçin.")
        return redirect(detay_url, pk=kayit.pk)

    tur = form.cleaned_data['tur']
    adet = ek_medya_kaydet(kayit, tur, form.cleaned_data.get('foto'),
                           form.cleaned_data.get('video'), request.user)

    # Durum DEĞİŞMEZ (eski = yeni). Satır yine de yazılır: yoksa kayda sessizce
    # fotoğraf eklenebilirdi ve kimin eklediği yalnız medya satırında kalırdı.
    durum = kayit_durumu(kayit)
    kayit.history.create(
        old_status=durum, new_status=durum, changed_by=request.user,
        rejection_reason=ek_medya_gecmis_notu(request.user, tur, adet),
        revizyon=kayit.revizyon_no)

    messages.success(
        request, f"{adet} medya {_EK_MEDYA_BASLIKLARI[tur]} bölümüne eklendi. "
                 "Kaydın durumu değişmedi.")
    return redirect(detay_url, pk=kayit.pk)
