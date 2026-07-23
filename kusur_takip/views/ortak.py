# -*- coding: utf-8 -*-
"""Ekranlar arası paylaşılan yardımcılar: sayfalama, ada filtresi,
iş bildirimleri, tarih ayıklama.

Birden fazla modülün kullandığı her şey buraya konur; böylece kusur ve CİMER
gibi ikiz akışlar aynı davranışı iki kez tanımlamaz."""
import math
from datetime import datetime
from collections import defaultdict
from django.urls import reverse
from django.contrib.auth.models import User
from django.db.models import Q
from ..models import CimerSikayet, bildirim_gonder, bildirim_gonder_coklu


#: Birleşik listelerde (kusur + CİMER) bir sayfada gösterilen kayıt sayısı.
SAYFA_BOYUTU = 50


def _birlesik_sayfa(kusur_qs, cimer_qs, sayfa_no, kusur_sirala, cimer_sirala,
                    boyut=SAYFA_BOYUTU, artan=False):
    """İki AYRI modelden tek sayfalık birleşik dilim + gerçek toplam.

    Django'nun Paginator'ı tek queryset ister. Burada iki model tek listede
    birleşiyor; "hepsini belleğe al, Python'da sırala, dilimle" ise tam da
    kaçtığımız şey (10 bin kayıt her sayfa isteğinde belleğe gelirdi).

    DOĞRU VE TAM: her modelden yalnızca ilk (offset + boyut) kaydı çek,
    birleştir, sırala, dilimle. Birleşik listenin ilk (offset + boyut) kaydının
    HEPSİ mutlaka bu iki alt kümenin içindedir — bir model o aralığın tamamını
    verse bile kendi ilk (offset + boyut) kaydı yeter. Yaklaşık değil, tam sonuç.

    Sıralama alanları ayrı verilir çünkü iki modelde aynı ad taşımayabilir
    (arşivde kusur `updated_at`, CİMER `created_at` ile sıralanır).

    `artan=True` → eskiden yeniye (ilk giren en üstte). Panelde bu kullanılır:
    bir iş bitene kadar araya yeni iş girmesin, sıra gözden kaçmasın.

    Sıralamayı queryset'lere BURADA uyguluyoruz. Çağıranın verdiği sıra ile
    aşağıdaki Python sıralaması ayrı ayrı belirlenseydi ve biri değişip diğeri
    unutulsaydı, dilimleme yanlış kayıtları getirirdi — hata vermeden, yalnızca
    eksik/fazla satır olarak. Tek kaynak olsun diye ikisi de `artan`dan türüyor.

    Döner: (kalemler, sayfa_no, toplam, sayfa_sayisi)
    kalemler = [(nesne, tarih), ...] — çağıran bunu kendi biçimine dönüştürür.
    """
    onek = '' if artan else '-'
    kusur_qs = kusur_qs.order_by(f'{onek}{kusur_sirala}')
    cimer_qs = cimer_qs.order_by(f'{onek}{cimer_sirala}')

    toplam = kusur_qs.count() + cimer_qs.count()
    sayfa_sayisi = max(1, math.ceil(toplam / boyut))
    sayfa_no = min(max(sayfa_no, 1), sayfa_sayisi)

    ust_sinir = sayfa_no * boyut          # offset + boyut
    parcalar = [(k, getattr(k, kusur_sirala)) for k in kusur_qs[:ust_sinir]]
    parcalar += [(c, getattr(c, cimer_sirala)) for c in cimer_qs[:ust_sinir]]
    parcalar.sort(key=lambda x: x[1], reverse=not artan)

    baslangic = (sayfa_no - 1) * boyut
    return parcalar[baslangic:ust_sinir], sayfa_no, toplam, sayfa_sayisi


def _sayfa_no(request):
    """?sayfa=N -> N (bozuk/eksik değerde 1)."""
    ham = request.GET.get('sayfa', '1')
    return int(ham) if ham.isdigit() and int(ham) > 0 else 1


def _sayfa_baglantisi(request):
    """Sayfa bağlantılarında korunacak GET parametreleri ('sayfa' hariç).

    Filtreler (şantiye/ada/durum) sayfa değişince kaybolmamalı."""
    parametreler = request.GET.copy()
    parametreler.pop('sayfa', None)
    return parametreler.urlencode()


# --- ARAMA ---
#
# Arama eskiden TARAYICIDA çalışıyordu: JS satırların metnine bakıp eşleşmeyeni
# gizliyordu. Sayfalama geldiğinde bu sessizce bozuldu — tarayıcıda yalnızca AÇIK
# SAYFANIN satırları var, dolayısıyla arama da yalnızca o 50 kaydı tarıyordu.
# Kullanıcı 3.000 kayıtlık arşivde arama yapıp "kayıt yok" görebiliyordu; hiçbir
# hata da verilmiyordu. Artık süzme veritabanında yapılır.
#
# TÜRKÇE BÜYÜK/KÜÇÜK HARF: karşılaştırma bilerek DB'ye bırakılır. Django'nun
# `icontains` lookup'ı PostgreSQL'de iki tarafa da UPPER() uygular; Türkçe
# yerelde UPPER('ı')='I' ve UPPER('i')='İ' olduğundan noktalı/noktasız i ayrımı
# korunur — Türkçede bunlar ZATEN ayrı harftir, yani doğru davranış budur.
# Python'da lower()/upper() yapılırsa bu tutarlılık bozulur (bkz. CLAUDE.md).

#: Arama kutusunun taradığı alanlar. `Kusur` ve `CimerSikayet` aynı bilgiyi farklı
#: adlarla tutar (title/baslik, description/detay, assigned_to/atanan_usta); bu fark
#: burada tek yerde çözülür ki her ekran kendi alan listesini yazmasın.
#: Hepsi ileri yönlü FK (many-to-one) — satır çoğaltmaz, bu yüzden distinct() gerekmez.
#:
#: KONUM DİKKAT: `location` bir DB alanı DEĞİL, `ada - blok - daire - mahal`
#: birleşiminden üretilen bir property'dir (bkz. models.py). `location__icontains`
#: yazmak FieldError verir; konum araması dört FK'nin adına ayrı ayrı bakar.
KUSUR_ARAMA_ALANLARI = (
    'title', 'description', 'santiye__name',
    'ada__ad', 'blok__ad', 'daire__ad', 'mahal__ad',
    'assigned_to__first_name', 'assigned_to__last_name', 'assigned_to__username',
)
CIMER_ARAMA_ALANLARI = (
    'baslik', 'detay', 'sikayet_no', 'hak_sahibi', 'santiye__name',
    'ada__ad', 'blok__ad', 'daire__ad', 'mahal__ad',
    'atanan_usta__first_name', 'atanan_usta__last_name', 'atanan_usta__username',
)


def _arama_terimi(request, parametre='ara'):
    """?ara=... -> temizlenmiş metin (yoksa '')."""
    return (request.GET.get(parametre) or '').strip()


def _arama_uygula(qs, terim, alanlar):
    """Verilen alanların herhangi birinde `terim` geçen kayıtlar."""
    if not terim:
        return qs
    kosul = Q()
    for alan in alanlar:
        kosul |= Q(**{f'{alan}__icontains': terim})
    return qs.filter(kosul)


def _arama_temiz_baglantisi(request, parametre='ara'):
    """Aramayı temizleyen bağlantının sorgu dizesi.

    Diğer filtreler (şantiye/ada/durum/tarih) KORUNUR, yalnızca arama düşer —
    kullanıcı aramayı iptal edince filtrelerini de kaybetmemeli. 'sayfa' da
    düşer: terimsiz liste daha uzundur, eski sayfa numarası anlamsız kalır.
    """
    parametreler = request.GET.copy()
    parametreler.pop(parametre, None)
    parametreler.pop('sayfa', None)
    return parametreler.urlencode()


def _arama_filtresi(request, kusur_qs, cimer_qs, parametre='ara'):
    """İkiz listelerde arama. Döner: (kusur_qs, cimer_qs, terim).

    Terim boşsa queryset'ler DEĞİŞMEDEN döner — arama kutusuna dokunulmamış
    ekranlarda fazladan hiçbir koşul eklenmez.
    """
    terim = _arama_terimi(request, parametre)
    return (_arama_uygula(kusur_qs, terim, KUSUR_ARAMA_ALANLARI),
            _arama_uygula(cimer_qs, terim, CIMER_ARAMA_ALANLARI),
            terim)


def _ada_secenekleri(kusur_qs, cimer_qs):
    """Kapsamdaki adalar: ([(id, etiket), ...], {id: ada_adi}).

    ADI DEĞİL KİMLİĞİ taşır ve sebebi şu: `Ada` benzersizliği (santiye, ad)
    olduğundan iki şantiyede aynı adlı ada olabilir — "1. Ada" pratikte her
    şantiyede vardır. Filtre ada ADINA göre kurulursa, şantiye sekmesi 'tümü'
    iken (çok şantiyeli şef ve TÜM TOKİ/UBM kullanıcıları için varsayılan) bu
    iki ayrı ada tek adaymış gibi birleşir ve sayılar şişer. Kimlik benzersizdir.

    Aynı ad birden fazla şantiyede geçiyorsa etikete şantiye adı eklenir; yoksa
    kullanıcı listede iki özdeş "1. Ada" görür ve hangisini seçtiğini bilemez.
    """
    ciftler = set(kusur_qs.order_by()
                  .values_list('ada_id', 'ada__ad', 'ada__santiye__name').distinct())
    ciftler |= set(cimer_qs.order_by()
                   .values_list('ada_id', 'ada__ad', 'ada__santiye__name').distinct())
    ciftler = {(i, ad, st) for i, ad, st in ciftler if i and ad}

    kac_kez = defaultdict(int)
    for _i, ad, _st in ciftler:
        kac_kez[ad] += 1

    secenekler = []
    adlar = {}
    for ada_id, ad, santiye_adi in ciftler:
        adlar[str(ada_id)] = ad
        etiket = f"{ad} ({santiye_adi})" if kac_kez[ad] > 1 and santiye_adi else ad
        secenekler.append((ada_id, etiket))
    return sorted(secenekler, key=lambda x: x[1]), adlar


def _ada_filtresi(request, kusur_qs, cimer_qs, adlar, parametre='ada'):
    """?ada=<id> ile süzer. Döner: (kusur_qs, cimer_qs, aktif_deger, aktif_ad).

    Kimlik KAPSAM İÇİNDEKİ adalardan doğrulanır (`adlar` sözlüğü): başka bir
    şantiyenin ada kimliği yazılırsa filtre yok sayılır ve o adanın adı da
    sızmaz.
    """
    ham = (request.GET.get(parametre) or '').strip()
    if not ham or ham == 'all':
        return kusur_qs, cimer_qs, 'all', ''

    if ham.isdigit():
        if ham not in adlar:
            return kusur_qs, cimer_qs, 'all', ''
        return (kusur_qs.filter(ada_id=ham), cimer_qs.filter(ada_id=ham),
                ham, adlar[ham])

    # ESKİ BAĞLANTILAR: değer ada adıysa ada adına göre süzülür. Bu yol
    # şantiyeler arası birleştirme hatasını hâlâ taşır ve YALNIZCA kaydedilmiş
    # eski linkler çalışsın diye duruyor; ekranlar artık her zaman kimlik üretir.
    return (kusur_qs.filter(ada__ad=ham), cimer_qs.filter(ada__ad=ham), ham, ham)


class TekModelSayfalamaMixin:
    """Tek modelli ListView'lar için sayfalama.

    Django'nun kendi sayfalaması burada yeterlidir (iki model birleşmiyor);
    bu mixin yalnızca onu ortak `_sayfalama.html`'in beklediği adlara çevirir
    ve sayfa parametresini `?sayfa=` yapar — birleşik listelerle aynı olsun,
    kullanıcı iki farklı adres biçimi görmesin.
    """
    paginate_by = SAYFA_BOYUTU
    page_kwarg = 'sayfa'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        sayfa = ctx.get('page_obj')
        if sayfa is not None:
            ctx['sayfa_no'] = sayfa.number
            ctx['sayfa_sayisi'] = sayfa.paginator.num_pages
            ctx['toplam_kayit'] = sayfa.paginator.count
            ctx['sayfa_baglantisi'] = _sayfa_baglantisi(self.request)
        return ctx



#: Bir kaydın görsellerini toplarken kullanılan ilişkiler — `prefetch_related`
#: ile birlikte verilirse çıktı başına kayıt × 4 sorgu yerine sabit sayıda kalır.
GORSEL_ILISKILERI = ('ilk_gorseller', 'baslangic_kanitlari',
                     'onarim_gorselleri', 'kontrol_gorselleri')


def _gorsel_kaynaklari(kalem):
    """Bir kusur/CİMER kaydının tüm görselleri: [(dosya_yolu, altyazı), ...].

    Kusur ve CİMER'de ilişki adları AYNI olduğu için tek yardımcı ikisine de
    yeter. Dosyası okunamayanlar export tarafında sessizce atlanır.

    santiye.py'deki tutanak çıktılarıyla iş arşivi PDF'i bunu paylaşır; ikisi
    ayrı kopya olsaydı bir kayıt türüne eklenen yeni görsel alanı diğerinde
    sessizce eksik kalırdı.
    """
    seri = []
    for g in kalem.ilk_gorseller.all():
        seri.append((g.image, 'İlk durum'))
    # İşe başlama (1. aşama) foto kanıtları — video PDF'e gömülemez, atlanır.
    for k in kalem.baslangic_kanitlari.all():
        if k.image:
            seri.append((k.image, 'İşe başlama'))
    # Onarım kanıtı da foto VEYA video olabilir; video PDF'e gömülemez, atlanır.
    for g in kalem.onarim_gorselleri.all():
        if g.image:
            seri.append((g.image, 'Onarım / yapılan iş'))
    for g in kalem.kontrol_gorselleri.all():
        seri.append((g.image, 'Kontrol'))
    kaynaklar = []
    for alan, altyazi in seri:
        try:
            yol = alan.path
        except Exception:
            continue
        kaynaklar.append((yol, altyazi))
    return kaynaklar


def _dosyayi_sil(alan):
    """ImageField/FileField dosyasını depolamadan (diskten) siler.
    Boşsa ya da dosya yoksa sessizce geçer."""
    if alan and alan.name:
        try:
            alan.delete(save=False)
        except Exception:
            pass


def _medyalari_sil(kalem):
    """Bir kusur/CİMER kaydının TÜM medya dosyalarını diskten siler.

    İlişki adları iki modelde de aynı olduğu için tek yardımcı ikisine yeter
    (bkz. GORSEL_ILISKILERI). Başlangıç ve onarım kanıtlarında satır başına foto
    VEYA video bulunabilir; ikisi de denenir, boş olan sessizce geçilir.

    ÖNEMLİ: satırlar CASCADE ile gider ama DOSYALAR diskte kalır. Kayıt silen
    her yol (şantiye silme, G6 kayıt silme) bunu ÖNCE çağırmalı — sonra çağırırsa
    ilişkiler zaten boşalmış olur ve dosyalar öksüz kalır.
    """
    for ad in GORSEL_ILISKILERI:
        for g in getattr(kalem, ad).all():
            _dosyayi_sil(getattr(g, 'image', None))
            _dosyayi_sil(getattr(g, 'video', None))


#: Kullanıcı uyarıyı görüp yine de kaydetmek istediğinde formun gönderdiği alan.
TEKRAR_ONAY_ALANI = 'tekrar_onay'


def ayni_konum_kayitlari(form, user):
    """G8 — aynı ada/blok/daire/mahal'e daha önce açılmış kayıtlar.

    KAPSAM: her durum, **kapanmışlar dahil** (kullanıcı kararı). Amaç "bu iş
    için daha önce kim gitti"yi göstermek; kapanmış bir kayıt bu soruya en az
    açık olan kadar cevap verir.

    Görünürlük yardımcılarından geçer — kullanıcı, panelde göremediği bir kaydın
    varlığını bu uyarı üzerinden öğrenemez.

    Dönen: ekranda gösterilecek [(etiket, url, durum, usta_adi, tarih), ...]
    """
    from .kapsam import gorunur_cimerler, gorunur_kusurlar

    konum = {ad: form.cleaned_data.get(ad) for ad in ('ada', 'blok', 'daire', 'mahal')}
    if not all(konum.values()):
        return []

    kusurlar = gorunur_kusurlar(user).filter(**konum).select_related('assigned_to')
    cimerler = gorunur_cimerler(user).filter(**konum).select_related('atanan_usta')

    kalemler = []
    for k in kusurlar:
        kisi = k.assigned_to
        kalemler.append({
            'baslik': k.title, 'cimer': False, 'pk': k.pk,
            'durum': k.get_status_display(),
            'usta': (kisi.get_full_name() or kisi.username) if kisi else 'Atanmadı',
            'tarih': k.created_at,
        })
    for c in cimerler:
        kisi = c.atanan_usta
        kalemler.append({
            'baslik': c.baslik, 'cimer': True, 'pk': c.pk,
            'durum': c.get_durum_display(),
            'usta': (kisi.get_full_name() or kisi.username) if kisi else 'Atanmadı',
            'tarih': c.created_at,
        })
    kalemler.sort(key=lambda x: x['tarih'], reverse=True)
    return kalemler


def tekrar_uyarisi_gerek(view, form):
    """G8 — kayıt açılmadan önce uyarı gösterilmeli mi?

    UYARIR, ENGELLEMEZ (kullanıcı kararı): kullanıcı "Yine de kaydet" derse
    form ikinci gönderimde TEKRAR_ONAY_ALANI ile gelir ve buradan False döner.

    Uyarı gösterilecekse view'ın bağlamına `tekrar_kayitlari` konur.
    """
    if view.request.POST.get(TEKRAR_ONAY_ALANI):
        return False
    kalemler = ayni_konum_kayitlari(form, view.request.user)
    if not kalemler:
        return False
    view.tekrar_kayitlari = kalemler
    return True


class TekrarUyarisiMixin:
    """G8 — tekrar uyarısını şablona taşır. Kayıt açan CreateView'lar kullanır.

    `tekrar_uyarisi_gerek()` uyarı gerektiğinde view üzerine `tekrar_kayitlari`
    yazar; form_invalid ile aynı sayfa yeniden basılır ve şablon bu listeyi
    gösterip "Yine de kaydet" düğmesini sunar.
    """
    tekrar_kayitlari = None

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['tekrar_kayitlari'] = self.tekrar_kayitlari
        ctx['tekrar_onay_alani'] = TEKRAR_ONAY_ALANI
        return ctx


def kayit_sil_akisi(request, kayit, liste_url):
    """G6 — kusur/CİMER kaydını KALICI olarak siler. İkizler ortak kullanır.

    Akış: GET onay ekranını gösterir, POST siler. Yumuşak silme YOKTUR
    (kullanıcı kararı) — kayıt gerçekten gider.

    İki koruma birlikte çalışır:
      1. `can_delete_defect` yetkisi (rol ekranından açılır/kapanır)
      2. şantiye izolasyonu — başka şantiyenin kaydı silinemez

    Medya dosyaları satırlardan ÖNCE silinir; sonra silinseydi CASCADE
    ilişkileri boşaltmış olur ve dosyalar diskte öksüz kalırdı.
    """
    from django.shortcuts import get_object_or_404, redirect, render
    from django.contrib import messages
    from .kapsam import can_access_record, is_admin

    user = request.user
    profile = getattr(user, 'userprofile', None)
    yetkili = is_admin(user) or bool(profile and profile.can_delete_defect)
    if not yetkili:
        messages.error(request, "Kayıt silme yetkiniz bulunmuyor.")
        return redirect(liste_url)
    if not can_access_record(user, kayit):
        messages.error(request, "Bu kaydı silme yetkiniz bulunmuyor.")
        return redirect(liste_url)

    cimer, _url, baslik, _usta = _kayit_bilgi(kayit)

    if request.method == 'POST':
        _medyalari_sil(kayit)   # ÖNCE dosyalar, sonra satırlar
        kayit.delete()
        messages.success(request, f"\"{baslik}\" kalıcı olarak silindi.")
        return redirect(liste_url)

    return render(request, 'kayit_sil_onay.html', {
        'kayit': kayit,
        'baslik': baslik,
        'cimer': cimer,
        'geri_url': _url,
    })


def _revizyon_baglami(kayit):
    """Detay ekranı için tur ayrımı: {güncel tur, önceki turlar}.

    Kusur ve CİMER'de ilişki adları AYNI (`onarim_gorselleri`, `kontrol_gorselleri`,
    `history`, `revizyon_no`), bu yüzden tek yardımcı ikisine de yeter — ikizler
    ayrışmasın diye bilerek tek kopya.

    Eskiden red işlemi bu medyayı SİLİYORDU; artık her satır `revizyon` damgası
    taşıyor ve geçmiş turlar ekranda ayrı bloklarda gösteriliyor.
    """
    guncel = kayit.revizyon_no
    onarim, kontrol = {}, {}
    for g in kayit.onarim_gorselleri.all():
        onarim.setdefault(g.revizyon, []).append(g)
    for g in kayit.kontrol_gorselleri.all():
        kontrol.setdefault(g.revizyon, []).append(g)

    # Redde ustanın o turdaki kapanış notu geçmişe kopyalanmıştı; turla eşleştir.
    notlar, gerekceler = {}, {}
    for h in kayit.history.all():
        if h.new_status == 'IN_PROGRESS' and h.rejection_reason:
            gerekceler[h.revizyon] = h.rejection_reason
            if h.kapanis_notu:
                notlar[h.revizyon] = h.kapanis_notu

    onceki = []
    for no in range(guncel):
        if not (onarim.get(no) or kontrol.get(no)):
            continue
        onceki.append({
            'no': no + 1,  # kullanıcıya 1'den başlayarak gösterilir
            'onarim': onarim.get(no, []),
            'kontrol': kontrol.get(no, []),
            'kapanis_notu': notlar.get(no, ''),
            'red_gerekcesi': gerekceler.get(no, ''),
        })

    return {
        'onarim_guncel': onarim.get(guncel, []),
        'kontrol_guncel': kontrol.get(guncel, []),
        'onceki_turlar': onceki,
    }


def _acik_durum(kayit):
    """Kaydın durumu (kusur.status / cimer.durum) — ikiz erişim."""
    return kayit.durum if isinstance(kayit, CimerSikayet) else kayit.status


def usta_yonetilebilir_mi(user, kayit):
    """G9 — bu kullanıcı bu görevin ustalarını sonradan düzenleyebilir mi?

    Koşullar (usta_yonet_akisi ile AYNI; ayrışırsa buton görünür ama işlem
    reddedilir): atama yetkisi (can_manage_team / admin) + şantiye erişimi +
    kayıt hâlâ açık (OPEN/IN_PROGRESS). İş kısım şefine gittikten sonra
    (MASTER_CONTROL+) usta değiştirilmez — akış bozulmasın.
    """
    from .kapsam import can_access_record, is_admin
    profile = getattr(user, 'userprofile', None)
    yetkili = is_admin(user) or bool(profile and profile.can_manage_team)
    return (yetkili and can_access_record(user, kayit)
            and _acik_durum(kayit) in ('OPEN', 'IN_PROGRESS'))


def usta_yonet_akisi(request, kayit, liste_url):
    """G9 — açık bir göreve sonradan usta ekle/çıkar. İkizler ortak kullanır.

    GET yönetim ekranını gösterir (mevcut ustalar işaretli), POST günceller.
    Yetki + şantiye izolasyonu + durum kontrolü usta_yonetilebilir_mi ile aynı.
    Temsilci (assigned_to/atanan_usta) yeni kümenin ilkine senkronlanır; yeni
    eklenen ustalara 'git bak' bildirimi gider.
    """
    from django.shortcuts import redirect, render
    from django.contrib import messages
    from ..forms import UstaYonetForm

    _cimer, detay_url, baslik, _usta = _kayit_bilgi(kayit)

    if not usta_yonetilebilir_mi(request.user, kayit):
        messages.error(request, "Bu görevin ustalarını düzenleme yetkiniz yok "
                                "ya da görev artık kontrol aşamasında.")
        return redirect(liste_url)

    if request.method == 'POST':
        form = UstaYonetForm(request.POST, santiye=kayit.santiye)
        if form.is_valid():
            ustalar = list(form.cleaned_data['ustalar'])
            onceki = set(kayit.atanan_ustalar.values_list('id', flat=True))
            kayit.atanan_ustalar.set(ustalar)
            temsilci = ustalar[0]  # form en az bir usta garanti eder
            if isinstance(kayit, CimerSikayet):
                kayit.atanan_usta = temsilci
            else:
                kayit.assigned_to = temsilci
            kayit.save()

            yeni = [u for u in ustalar if u.id not in onceki and u != request.user]
            if yeni:
                bildirim_gonder_coklu(
                    yeni,
                    f"Sana yeni bir iş atandı: {kayit.location} — {baslik}. Lütfen git bak."[:300],
                    detay_url, 'GOREV')
            messages.success(request, "Atanan ustalar güncellendi.")
            return redirect(detay_url)
    else:
        form = UstaYonetForm(santiye=kayit.santiye,
                             initial={'ustalar': kayit.atanan_ustalar.all()})

    return render(request, 'gorev_usta_yonet.html', {
        'form': form, 'kayit': kayit, 'baslik': baslik, 'detay_url': detay_url,
    })


def silebilir_mi(user, kayit):
    """G6 — bu kullanıcı bu kaydı silebilir mi? Detay ekranı butonu buna bakar.
    Kayıt SİLEN görünümle aynı koşul (bkz. kayit_sil_akisi); ikisi ayrışırsa
    kullanıcı görünen bir butona basıp yetkisizlik hatası alır."""
    from .kapsam import can_access_record, is_admin
    profile = getattr(user, 'userprofile', None)
    yetkili = is_admin(user) or bool(profile and profile.can_delete_defect)
    return yetkili and can_access_record(user, kayit)


def _admin_kullanicilar():
    """Aktif yönetici (superuser/staff) kullanıcıları."""
    return list(User.objects.filter(is_active=True).filter(Q(is_superuser=True) | Q(is_staff=True)))


def atanan_usta_mi(kayit, user):
    """G9 — kullanıcı bu göreve atanmış ustalardan biri mi?

    "Biri bitirince yeter": göreve birden fazla usta atanabilir, hepsi tek kayıt
    üzerinde çalışır. Yetki, temsilci FK (assigned_to/atanan_usta) YA DA M2M
    (atanan_ustalar) üyeliğiyle verilir — böylece hem eski tekli kayıtlar hem yeni
    çoklu atamalar tek koşuldan geçer. İkizler (kusur ↔ CİMER) bu yardımcıyı paylaşır.
    """
    if not (user and user.is_authenticated):
        return False
    temsilci = kayit.atanan_usta if isinstance(kayit, CimerSikayet) else kayit.assigned_to
    if temsilci_id_esit(temsilci, user):
        return True
    return kayit.atanan_ustalar.filter(pk=user.pk).exists()


def temsilci_id_esit(temsilci, user):
    """FK karşılaştırması (None güvenli)."""
    return temsilci is not None and temsilci.pk == user.pk


def usta_adlari(kayit, bos='Atanmadı'):
    """G9 — kaydın atanan ustalarının adları, virgülle birleşik (yoksa `bos`).

    Liste, CSV, PDF ve detay çıktıları bunu paylaşır — bir görevde birden fazla
    usta olabilir, "yapan" tek isim değildir. `prefetch_related('atanan_ustalar')`
    verilmiş bir queryset'te N+1 üretmez."""
    adlar = [u.get_full_name() or u.username for u in kayit.atanan_ustalar.all()]
    return ", ".join(adlar) if adlar else bos


# Kusur ve CimerSikayet'in alan adları farklı (title/baslik, assigned_to/atanan_usta) ama
# bildirim akışı aynı; bu fark tek yerde, aşağıdaki yardımcıda çözülür.
def _kayit_bilgi(kayit):
    """(cimer_mi, detay_url, baslik, atanan_usta) — iki model için ortak erişim."""
    cimer = isinstance(kayit, CimerSikayet)
    try:
        url = reverse('cimer_detay' if cimer else 'kusur_detay', kwargs={'pk': kayit.pk})
    except Exception:
        url = '/'
    baslik = kayit.baslik if cimer else kayit.title
    usta = kayit.atanan_usta if cimer else kayit.assigned_to
    return cimer, url, baslik, usta


def _amirler(kayit, actor):
    """Yöneticiler + kaydın şantiyesinin şefleri (işlemi yapan hariç)."""
    sefler = list(kayit.santiye.sefler.all()) if kayit.santiye else []
    return [u for u in (_admin_kullanicilar() + sefler) if u and u != actor]


def _bildir_yeni_is(kayit, actor):
    """Yeni kusur/CİMER kaydında ilgililere anlık bildirim:
    yöneticiler + o şantiyenin şef(ler)i 'yeni sorun bildirildi', atanan usta(lar) ise 'git bak'.
    Atama bekleyen (kurum bildirimi) kayıtta usta olmadığı için yalnızca amirlere gider.

    G9: bir göreve birden fazla usta atanabilir — 'git bak' bildirimi ATANAN TÜM
    ustalara (işlemi yapan hariç) gider."""
    cimer, url, baslik, _usta = _kayit_bilgi(kayit)
    santiye_adi = kayit.santiye.name if kayit.santiye else '—'
    tur = 'CIMER' if cimer else 'KUSUR'
    etiket = 'CİMER şikayeti' if cimer else 'sorun'

    bildirim_gonder_coklu(
        _amirler(kayit, actor),
        f"Yeni {etiket} bildirildi: {kayit.location} — {baslik} ({santiye_adi})"[:300],
        url, tur
    )

    ustalar = [u for u in kayit.atanan_ustalar.all() if u and u != actor]
    if ustalar:
        bildirim_gonder_coklu(
            ustalar,
            f"Sana yeni bir iş atandı: {kayit.location} — {baslik}. Lütfen git bak."[:300],
            url, 'GOREV'
        )


# --- KURUM BİLDİRİMİ (TOKİ / UBM) ---

def _bildir_kurum_talebi(kayit, actor):
    """Kurum yetkilisi sorun bildirdi -> yönetici + o şantiyenin şefleri.
    Kayıt henüz atanmadığı için ustaya bildirim gitmez."""
    cimer, url, baslik, _ = _kayit_bilgi(kayit)
    santiye_adi = kayit.santiye.name if kayit.santiye else '—'
    prof = getattr(actor, 'userprofile', None)
    rol = prof.role.name if prof and prof.role else 'Kurum yetkilisi'
    etiket = 'CİMER şikayeti' if cimer else 'sorun'
    bildirim_gonder_coklu(
        _amirler(kayit, actor),
        f"{rol} yeni {etiket} bildirdi — atama bekliyor: "
        f"{kayit.location} — {baslik} ({santiye_adi})"[:300],
        url, 'CIMER' if cimer else 'KUSUR'
    )


def _bildir_atama(kayit, actor):
    """Admin/şef usta(ları) atadı -> ustalara iş bildirimi, bildiren kuruma 'atandı' bilgisi.
    G9: kurum bildirimine birden fazla usta atanabilir — hepsine 'git bak' gider."""
    _, url, baslik, _usta = _kayit_bilgi(kayit)
    ustalar = [u for u in kayit.atanan_ustalar.all() if u and u != actor]
    if ustalar:
        bildirim_gonder_coklu(
            ustalar,
            f"Sana yeni bir iş atandı: {kayit.location} — {baslik}. Lütfen git bak."[:300],
            url, 'GOREV'
        )
    if kayit.talep_eden and kayit.talep_eden != actor and ustalar:
        bildirim_gonder(
            kayit.talep_eden,
            f"Bildiriminiz {usta_adlari(kayit)} ustalarına atandı: {kayit.location} — {baslik}"[:300],
            url, 'GOREV'
        )


def _bildir_sonuc(kayit, olumlu, neden=''):
    """İş sonuçlandı -> bildirimi yapan kurum yetkilisine sonuç bildirimi.
    olumlu=True  -> iş tamamlandı ve onaylandı (kapatıldı)
    olumlu=False -> talep reddedildi (nedeniyle birlikte)"""
    if not kayit.talep_eden:
        return
    cimer, url, baslik, _ = _kayit_bilgi(kayit)
    if olumlu:
        mesaj = f"✅ Bildirdiğiniz iş tamamlandı ve onaylandı: {kayit.location} — {baslik}"
    else:
        mesaj = f"❌ Bildiriminiz reddedildi: {kayit.location} — {baslik}"
        if neden:
            mesaj += f" — Neden: {neden}"
    bildirim_gonder(kayit.talep_eden, mesaj[:300], url, 'CIMER' if cimer else 'KUSUR')


def _tarih_ayikla(metin):
    """'2026-09-30' -> date. Geçersizse None."""
    if not metin:
        return None
    try:
        return datetime.strptime(metin.strip(), '%Y-%m-%d').date()
    except (ValueError, AttributeError):
        return None
