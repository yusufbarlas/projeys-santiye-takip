from django.shortcuts import render, get_object_or_404, redirect
import csv
import math
import re
from datetime import datetime, timedelta
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from . import giris_sinirlama
from django.http import HttpResponse
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView, FormView
import json
from collections import defaultdict
from django.contrib import messages
from django.urls import reverse_lazy, reverse
from django.http import HttpResponseForbidden
from django.db.models.deletion import ProtectedError

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q, Min
from django.utils import timezone
from django.http import JsonResponse
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, PageBreak

from .models import Kusur, KusurGecmisi, UserProfile, SantiyeRolu, Santiye, Puantaj, Mola, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti, CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi, Bildirim, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, bildirim_gonder, bildirim_gonder_coklu, _sure_str
from .export import xlsx_response, pdf_response, pdf_stilleri, pdf_tablosu, kunye_tablosu, ozet_kartlari, imza_alani, pdf_gorsel_izgarasi
from .forms import KusurEkleForm, KusurBaslaForm, KusurTamamlaForm, KusurRedForm, EkipEkleForm, EkipDuzenleForm, SantiyeRoluForm, SantiyeForm, KusurKontrolForm, CimerSikayetEkleForm, CimerSikayetBaslaForm, CimerSikayetTamamlaForm, CimerSikayetRedForm, CimerSikayetKontrolForm, GorevAtaForm, PersonelAyrilForm, KurumKusurBildirimForm, KurumCimerBildirimForm, TalepAtamaForm, TalepRedForm


# --- ŞANTİYE KAPSAM (VERİ İZOLASYONU) YARDIMCILARI ---

def is_admin(user):
    """Yönetici mi? (Tüm şantiyeleri görür ve yönetir)"""
    return user.is_superuser or user.is_staff


def user_santiye(user):
    """Kullanıcının birincil şantiyesi (yeni kayıt/puantaj bunun üstüne açılır). Yoksa None.
    Birincil yoksa atandığı ilk şantiye, o da yoksa şeflik yaptığı ilk şantiye."""
    prof = getattr(user, 'userprofile', None)
    if prof and prof.santiye_id:
        return prof.santiye
    if prof:
        ilk = prof.santiyeler.first()
        if ilk:
            return ilk
    return user.sef_santiyeler.first() if user.is_authenticated else None


def tum_santiyeleri_gorur(user):
    """Şantiye kapsamı olmadan her şantiyeyi görebilen kullanıcı mı?
    Kural olarak yalnızca Yönetici. TOKİ/UBM artık YALNIZCA atandıkları şantiyeyi görür
    (can_view_all_santiyeler kapatıldı); denetçi olmaları can_view_all_defects/denetci_kurum
    bayraklarındandır, şantiye kapsamı değil. İleride bir denetim rolüne yeniden 'tümünü gör'
    verilmek istenirse can_view_all_santiyeler=True yeterlidir."""
    if is_admin(user):
        return True
    prof = getattr(user, 'userprofile', None)
    return bool(prof and prof.can_view_all_santiyeler)


def denetci_kurum_mu(user):
    """Denetçi kurum yetkilisi mi (TOKİ/UBM)? Kurum bildir/takip ekranlarına erişimi belirler.
    Yönetici de bu ekranlara erişebilir (geriye dönük uyumluluk)."""
    if is_admin(user):
        return True
    prof = getattr(user, 'userprofile', None)
    return bool(prof and prof.denetci_kurum)


def kusur_ekranlari_gorur(user):
    """Kusur/CİMER iş akışı ekranlarını görebilir mi?
    Personel (yalnızca puantaj) göremez — bu kişiler için tüm kusur/CİMER listeleri boş döner
    ve ilgili ekranlar puantaja yönlendirilir."""
    if is_admin(user):
        return True
    prof = getattr(user, 'userprofile', None)
    return bool(prof and prof.can_view_defects)


def visible_santiye_ids(user):
    """Kullanıcının görebileceği şantiye id'leri.
    None => tüm şantiyeler (admin/denetçi). [] => hiçbiri. Liste => bu id'ler.
    Bir kişi hem birden fazla şantiyenin şefi olabilir hem de birden fazla
    şantiyede çalışıyor olabilir (çoklu atama) — hepsinin birleşimi döner."""
    if tum_santiyeleri_gorur(user):
        return None
    ids = set(user.sef_santiyeler.values_list('id', flat=True))
    prof = getattr(user, 'userprofile', None)
    if prof:
        ids.update(prof.santiyeler.values_list('id', flat=True))
        if prof.santiye_id:
            ids.add(prof.santiye_id)
    return list(ids)


def santiye_calisanlari(santiye):
    """Bir şantiyede çalışan tüm kullanıcılar: çoklu atama + birincil şantiye + şeflik."""
    return User.objects.filter(
        Q(userprofile__santiyeler=santiye) | Q(userprofile__santiye=santiye) | Q(sef_santiyeler=santiye)
    ).distinct()


def secilebilir_santiyeler(user):
    """Kullanıcının panelde sekmeyle geçiş yapabileceği şantiyeler.
    Admin tümünü; şef/usta yalnızca çalıştığı şantiyeleri görür (veri izolasyonu korunur)."""
    ids = visible_santiye_ids(user)
    if ids is None:
        return Santiye.objects.all()
    return Santiye.objects.filter(id__in=ids)


# --- GÖRÜNÜRLÜK KURALI (TEK MERKEZ) ---
# Ekranlar, listeler, CSV/Excel/PDF çıktıları — hepsi bu iki yardımcıyı kullanır.
# Kural tek yerde tanımlı olduğu için yeni bir ekran/çıktı eklenince kapsam dışı kalamaz.
#
#   Yönetici      -> her şey
#   Şantiye Şefi  -> kendi şantiyelerinin tamamı
#   Kısım Şefi    -> kendine bağlı ustaların işleri
#   Usta/Personel -> YALNIZCA kendine atanan işler
#
# Not: Bu daha önce yalnızca ekranlarda uygulanıyordu; kusur CSV'si ve yazdırma raporu
# sadece şantiye izolasyonu yapıyordu ve usta, panelde göremediği işleri indirebiliyordu.

def _kisim_sefi_mi(profile):
    return bool(profile and profile.role and profile.role.name == 'Kısım Şefi')


def gorunur_kusurlar(user, qs=None):
    """Kullanıcının görmeye yetkili olduğu kusurlar (rol + şantiye kapsamı)."""
    qs = Kusur.objects.all() if qs is None else qs
    profile = getattr(user, 'userprofile', None)

    # Personel (yalnızca puantaj) hiçbir kusuru görmez.
    if not kusur_ekranlari_gorur(user):
        return qs.none()

    if not is_admin(user):
        if _kisim_sefi_mi(profile):
            qs = qs.filter(assigned_to__userprofile__parent_manager=user)
        elif not (profile and profile.can_view_all_defects):
            # Usta / personel: yalnızca kendi işleri
            qs = qs.filter(assigned_to=user)

    return apply_santiye_scope(qs, user)


def gorunur_cimerler(user, qs=None):
    """Kullanıcının görmeye yetkili olduğu CİMER şikayetleri (rol + şantiye kapsamı)."""
    qs = CimerSikayet.objects.all() if qs is None else qs
    profile = getattr(user, 'userprofile', None)

    # Personel (yalnızca puantaj) hiçbir CİMER şikayetini görmez.
    if not kusur_ekranlari_gorur(user):
        return qs.none()

    if not is_admin(user):
        sef = profile and profile.role and profile.role.name == 'Şantiye Şefi'
        if not (sef or (profile and profile.can_view_all_defects)):
            if _kisim_sefi_mi(profile):
                qs = qs.filter(atanan_usta__userprofile__parent_manager=user)
            else:
                qs = qs.filter(atanan_usta=user)

    return apply_santiye_scope(qs, user)


def apply_santiye_scope(qs, user):
    """Kusur/CimerSikayet/Puantaj queryset'ini kullanıcının şantiye(ler)ine göre süzer.
    Admin tümünü görür; şantiyesi olmayan kullanıcı hiçbir şey görmez."""
    ids = visible_santiye_ids(user)
    if ids is None:
        return qs
    if not ids:
        return qs.none()
    return qs.filter(santiye_id__in=ids)


def can_access_record(user, record):
    """Kullanıcı bu kayda şantiye açısından erişebilir mi?"""
    ids = visible_santiye_ids(user)
    if ids is None:
        return True
    return record.santiye_id in ids


def creatable_santiyeler(user):
    """Kullanıcının kayıt oluşturabileceği (aktif) şantiyeler."""
    ids = visible_santiye_ids(user)
    if ids is None:
        return Santiye.objects.filter(is_active=True)
    return Santiye.objects.filter(id__in=ids, is_active=True)


# Sadece Yönetici (admin) erişimi için Mixin
class AdminRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and is_admin(self.request.user)

    def handle_no_permission(self):
        messages.error(self.request, "Bu sayfa yalnızca yöneticiler içindir.")
        return redirect('dashboard')


# Rol ve Yetki Kontrolü için Custom Mixin
class RoleRequiredMixin(UserPassesTestMixin):
    allowed_roles = []
    required_permission = None

    def test_func(self):
        user = self.request.user
        if not user.is_authenticated or not hasattr(user, 'userprofile'):
            return False

        # Yönetici (admin) tüm rol korumalı sayfalara erişir
        if is_admin(user):
            return True

        profile = user.userprofile
        
        # Eğer bir yetki isteniyorsa öncelikli olarak onu sorgula
        if self.required_permission:
            return profile.has_perm(self.required_permission)
            
        # Geriye dönük uyumluluk için allowed_roles kontrolü (rol adı üzerinden)
        if self.allowed_roles:
            return profile.role and profile.role.name in self.allowed_roles
            
        return False

    def handle_no_permission(self):
        messages.error(self.request, "Bu sayfaya erişim yetkiniz bulunmamaktadır.")
        return redirect('dashboard')


# Kusur/CİMER ekranlarını personelden (yalnızca puantaj) gizler; puantaja yönlendirir.
class KusurEkraniMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and kusur_ekranlari_gorur(self.request.user)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            return redirect('puantaj')
        return redirect('login')


#: Birleşik listelerde (kusur + CİMER) bir sayfada gösterilen kayıt sayısı.
SAYFA_BOYUTU = 50


def _birlesik_sayfa(kusur_qs, cimer_qs, sayfa_no, kusur_sirala, cimer_sirala,
                    boyut=SAYFA_BOYUTU):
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

    Döner: (kalemler, sayfa_no, toplam, sayfa_sayisi)
    kalemler = [(nesne, tarih), ...] — çağıran bunu kendi biçimine dönüştürür.
    """
    toplam = kusur_qs.count() + cimer_qs.count()
    sayfa_sayisi = max(1, math.ceil(toplam / boyut))
    sayfa_no = min(max(sayfa_no, 1), sayfa_sayisi)

    ust_sinir = sayfa_no * boyut          # offset + boyut
    parcalar = [(k, getattr(k, kusur_sirala)) for k in kusur_qs[:ust_sinir]]
    parcalar += [(c, getattr(c, cimer_sirala)) for c in cimer_qs[:ust_sinir]]
    parcalar.sort(key=lambda x: x[1], reverse=True)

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


# Dashboard Görünümü
class DashboardView(LoginRequiredMixin, KusurEkraniMixin, ListView):
    model = Kusur
    template_name = 'dashboard.html'
    context_object_name = 'kusurlar'

    def get_queryset(self):
        user = self.request.user
        # Rol + şantiye kapsamı tek merkezden (bkz. gorunur_kusurlar)
        qs = gorunur_kusurlar(user)
        # Aktif şantiye sekmesi seçiliyse ona daralt
        sel = self.request.GET.get('santiye')
        if sel and sel.isdigit() and secilebilir_santiyeler(user).filter(id=sel).exists():
            qs = qs.filter(santiye_id=sel)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        user = self.request.user

        # 1. Rol + şantiye kapsamı tek merkezden gelir (usta yalnızca kendi işlerini görür)
        kusur_qs = gorunur_kusurlar(user)
        cimer_qs = gorunur_cimerler(user)

        # 1c. Şantiye sekmeleri (?santiye=<id>): admin tümünü, diğerleri yalnızca
        # çalıştıkları şantiyeleri seçebilir. Birden fazla şantiyede çalışan bir usta/şef
        # sekmelerle şantiyeler arasında geçiş yapar.
        secilebilir = secilebilir_santiyeler(user)
        active_santiye_id = 'all'
        sel = self.request.GET.get('santiye')
        if sel and sel.isdigit() and secilebilir.filter(id=sel).exists():
            kusur_qs = kusur_qs.filter(santiye_id=sel)
            cimer_qs = cimer_qs.filter(santiye_id=sel)
            active_santiye_id = sel
        # Sekme şeridi yalnızca birden fazla şantiyede çalışanlara gösterilir
        context['santiye_list'] = secilebilir if secilebilir.count() > 1 else Santiye.objects.none()
        context['active_santiye_id'] = active_santiye_id
        context['is_admin'] = is_admin(user)
        context['current_santiye'] = user_santiye(user)

        # 1d. Dinamik ada listesi (filtre butonları için) — kapsamdaki adalar.
        # Değer ada KİMLİĞİDİR, adı değil (bkz. _ada_secenekleri: aynı adlı
        # adalar farklı şantiyelerde birleşmesin diye).
        context['ada_list'], ada_adlari = _ada_secenekleri(kusur_qs, cimer_qs)

        # 2. Ada Filtresi
        kusur_qs, cimer_qs, ada_filter, ada_adi = _ada_filtresi(
            self.request, kusur_qs, cimer_qs, ada_adlari)
        context['active_ada'] = ada_filter
        # Bağlantı/karşılaştırma değeri kimlik, EKRANDA GÖRÜNEN ise addır.
        # İkisi karıştırılırsa başlıkta ada adı yerine numara basılır — bu hata
        # bu projede bir kez yaşandı (ada serbest metinden FK'ye dönerken).
        context['active_ada_adi'] = ada_adi

        # İstatistik Sayıları normal Kusurlar için (seçilen adaya göre süzülmüş)
        context['total_count'] = kusur_qs.count()
        context['open_count'] = kusur_qs.filter(status='OPEN').count()
        context['master_control_count'] = kusur_qs.filter(status='MASTER_CONTROL').count()
        context['awaiting_approval_count'] = kusur_qs.filter(status='AWAITING_APPROVAL').count()
        context['closed_count'] = kusur_qs.filter(status='CLOSED').count()
        # Kurum bildirimi: henüz ustası atanmamış kayıtlar ("açık iş" sayılmaz, ayrı kart).
        # Reddedilen talepler uç durumdur; İş Arşivi'ne girmez (yapılmış iş değil),
        # panelde kendi filtresiyle görünür.
        context['pending_assign_count'] = (
            kusur_qs.filter(status='PENDING_ASSIGN').count()
            + cimer_qs.filter(durum='PENDING_ASSIGN').count()
        )
        context['talep_red_count'] = (
            kusur_qs.filter(status='TALEP_RED').count()
            + cimer_qs.filter(durum='TALEP_RED').count()
        )

        # 3. Durum Filtresi
        status_filter = self.request.GET.get('status')
        if status_filter in ['PENDING_ASSIGN', 'OPEN', 'MASTER_CONTROL', 'AWAITING_APPROVAL', 'CLOSED', 'TALEP_RED']:
            kusur_qs = kusur_qs.filter(status=status_filter)

            # Cimer durum eşleme
            cimer_status = {
                'MASTER_CONTROL': 'IN_PROGRESS',
                'AWAITING_APPROVAL': 'CONTROL',
                'CLOSED': 'CLOSED',
                'PENDING_ASSIGN': 'PENDING_ASSIGN',
                'TALEP_RED': 'TALEP_RED',
            }.get(status_filter, 'OPEN')

            cimer_qs = cimer_qs.filter(durum=cimer_status)
            context['active_filter'] = status_filter
        else:
            context['active_filter'] = 'all'

        # Tag and Combine (kapak fotoğrafı + usta için prefetch/select — N+1 önlenir)
        # SAYFALAMA: eskiden kapsamdaki TÜM kusur ve CİMER kayıtları belleğe alınıp
        # Python'da sıralanıyor ve şablonda tek sayfada basılıyordu. 10 bin kayıtlık
        # bir şantiyede her panel açılışı 10 bin nesne demekti.
        kalemler, sayfa_no, toplam_kayit, sayfa_sayisi = _birlesik_sayfa(
            kusur_qs.select_related('assigned_to').prefetch_related('ilk_gorseller'),
            cimer_qs.select_related('atanan_usta').prefetch_related('ilk_gorseller'),
            _sayfa_no(self.request), 'created_at', 'created_at')

        cimer_status_map = {
            'PENDING_ASSIGN': 'PENDING_ASSIGN',
            'OPEN': 'OPEN',
            'IN_PROGRESS': 'MASTER_CONTROL',
            'CONTROL': 'AWAITING_APPROVAL',
            'CLOSED': 'CLOSED',
            'TALEP_RED': 'TALEP_RED',
        }
        tum_isler = []
        for nesne, _tarih in kalemler:
            if isinstance(nesne, CimerSikayet):
                nesne.is_cimer = True
                nesne.status = cimer_status_map.get(nesne.durum, 'OPEN')
            else:
                nesne.is_cimer = False
            tum_isler.append(nesne)

        context['tum_isler'] = tum_isler
        context['kusurlar'] = tum_isler  # Geriye dönük uyum için
        context['sayfa_no'] = sayfa_no
        context['sayfa_sayisi'] = sayfa_sayisi
        context['toplam_kayit'] = toplam_kayit
        context['sayfa_baglantisi'] = _sayfa_baglantisi(self.request)
        
        # CİMER Şikayet İstatistikleri (Ada Filtreli ve Genel) — kapsam yine tek merkezden
        cimer_stats_qs = gorunur_cimerler(user)
        # Seçili şantiye sekmesi herkes için geçerli (yalnızca admin için değil).
        if active_santiye_id != 'all':
            cimer_stats_qs = cimer_stats_qs.filter(santiye_id=active_santiye_id)

        # Ada filtresi burada da KİMLİKLE uygulanır; ada adına düşülürse bu
        # sayaç yukarıdaki listeyle çelişir (liste bir şantiyeyi gösterir,
        # sayaç iki şantiyeyi sayar).
        if ada_filter and ada_filter != 'all':
            if ada_filter.isdigit():
                cimer_stats_qs = cimer_stats_qs.filter(ada_id=ada_filter)
            else:
                cimer_stats_qs = cimer_stats_qs.filter(ada__ad=ada_filter)

        context['cimer_total_count'] = cimer_stats_qs.count()
        # "Bekleyen" = sonuçlanmamış (kapatılmamış ve reddedilmemiş)
        context['cimer_pending_count'] = cimer_stats_qs.exclude(durum__in=['CLOSED', 'TALEP_RED']).count()

        return context


# Kusur Bildirimi Ekleme Görünümü
def _admin_kullanicilar():
    """Aktif yönetici (superuser/staff) kullanıcıları."""
    return list(User.objects.filter(is_active=True).filter(Q(is_superuser=True) | Q(is_staff=True)))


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
    yöneticiler + o şantiyenin şef(ler)i 'yeni sorun bildirildi', atanan usta ise 'git bak'.
    Atama bekleyen (kurum bildirimi) kayıtta usta olmadığı için yalnızca amirlere gider."""
    cimer, url, baslik, usta = _kayit_bilgi(kayit)
    santiye_adi = kayit.santiye.name if kayit.santiye else '—'
    tur = 'CIMER' if cimer else 'KUSUR'
    etiket = 'CİMER şikayeti' if cimer else 'sorun'

    bildirim_gonder_coklu(
        _amirler(kayit, actor),
        f"Yeni {etiket} bildirildi: {kayit.location} — {baslik} ({santiye_adi})"[:300],
        url, tur
    )

    if usta and usta != actor:
        bildirim_gonder(
            usta,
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
    """Admin/şef ustayı atadı -> ustaya iş bildirimi, bildiren kuruma 'atandı' bilgisi."""
    _, url, baslik, usta = _kayit_bilgi(kayit)
    if usta and usta != actor:
        bildirim_gonder(
            usta,
            f"Sana yeni bir iş atandı: {kayit.location} — {baslik}. Lütfen git bak."[:300],
            url, 'GOREV'
        )
    if kayit.talep_eden and kayit.talep_eden != actor and usta:
        usta_adi = usta.get_full_name() or usta.username
        bildirim_gonder(
            kayit.talep_eden,
            f"Bildiriminiz {usta_adi} ustaya atandı: {kayit.location} — {baslik}"[:300],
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


class KusurEkleView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    model = Kusur
    form_class = KusurEkleForm
    template_name = 'kusur_ekle.html'
    success_url = reverse_lazy('dashboard')
    required_permission = 'can_create_defect'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['santiye_qs'] = creatable_santiyeler(self.request.user)
        return kwargs

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        form.instance.status = 'OPEN'
        # Kayıt seçilen şantiyeye (yoksa kullanıcının şantiyesine) bağlanır
        form.instance.santiye = form.cleaned_data.get('santiye') or user_santiye(self.request.user)
        response = super().form_valid(form)

        # Çoklu başlangıç resimlerini kaydet
        files = self.request.FILES.getlist('initial_image')
        for f in files:
            KusurIlkGorseli.objects.create(defect=self.object, image=f)
        
        # İlk log kaydını ekle
        KusurGecmisi.objects.create(
            defect=self.object,
            old_status='OPEN',
            new_status='OPEN',
            changed_by=self.request.user,
            rejection_reason="Kusur kaydı şantiye şefi tarafından oluşturuldu."
        )

        # İlgililere anlık bildirim (yönetici + şef + atanan usta)
        _bildir_yeni_is(self.object, self.request.user)

        messages.success(self.request, "Kusur kaydı başarıyla oluşturuldu ve ustaya atandı.")
        return response


class GorevAtaView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    """Admin veya Şantiye Şefi: bir usta/personele doğrudan görev (sorunlu daire) atar.
    Görev bir Kusur olarak açılır ve dashboard'daki sorunlu dairelerde görünür.
    Şef yalnızca kendi şantiye(ler)indeki kişilere atayabilir."""
    model = Kusur
    form_class = GorevAtaForm
    template_name = 'gorev_ata.html'
    success_url = reverse_lazy('dashboard')
    required_permission = 'can_manage_team'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request_user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        form.instance.status = 'OPEN'
        response = super().form_valid(form)  # form.save() şantiyeyi atanan kişiden belirler

        # Varsa ek fotoğrafları kaydet
        for f in self.request.FILES.getlist('initial_image'):
            KusurIlkGorseli.objects.create(defect=self.object, image=f)

        KusurGecmisi.objects.create(
            defect=self.object,
            old_status='OPEN',
            new_status='OPEN',
            changed_by=self.request.user,
            rejection_reason="Görev yönetici tarafından doğrudan atandı."
        )

        # Atanan kişiye + şef(ler)e anlık bildirim
        _bildir_yeni_is(self.object, self.request.user)

        kisi = self.object.assigned_to.get_full_name() or self.object.assigned_to.username
        messages.success(self.request, f"Görev oluşturuldu ve {kisi} kişisine atandı. Bildirim gönderildi.")
        return response


# ---------------------------------------------------------------------------
# KONUM CASCADING — bağımlı dropdown AJAX uçları (Ada→Blok→Daire, + Mahal)
# ---------------------------------------------------------------------------
# Tüm uçlar kullanıcının OLUŞTURABİLECEĞİ şantiyelerle sınırlıdır — başka şantiyenin
# adası/bloğu/dairesi çekilemez (izolasyon; daha önce yaşanmış güvenlik hatası sınıfı).

def _kapsam_santiye_ids(user):
    return set(creatable_santiyeler(user).values_list('id', flat=True))


def _int_param(request, ad):
    try:
        return int(request.GET.get(ad, 0))
    except (TypeError, ValueError):
        return 0


@login_required
def adalar_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Ada.objects.filter(santiye_id__in=ids)
    santiye_id = _int_param(request, 'santiye')
    if santiye_id:
        if santiye_id not in ids:
            return JsonResponse({'sonuclar': []})
        qs = qs.filter(santiye_id=santiye_id)
    return JsonResponse({'sonuclar': [{'id': a.id, 'ad': a.ad} for a in qs.order_by('ad')]})


@login_required
def mahaller_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Mahal.objects.filter(santiye_id__in=ids)
    santiye_id = _int_param(request, 'santiye')
    if santiye_id:
        if santiye_id not in ids:
            return JsonResponse({'sonuclar': []})
        qs = qs.filter(santiye_id=santiye_id)
    return JsonResponse({'sonuclar': [{'id': m.id, 'ad': m.ad} for m in qs.order_by('ad')]})


@login_required
def bloklar_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Blok.objects.filter(ada_id=_int_param(request, 'ada'), ada__santiye_id__in=ids)
    return JsonResponse({'sonuclar': [{'id': b.id, 'ad': b.ad} for b in qs.order_by('ad')]})


@login_required
def daireler_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Daire.objects.filter(blok_id=_int_param(request, 'blok'), blok__ada__santiye_id__in=ids)
    return JsonResponse({'sonuclar': [{'id': d.id, 'ad': d.ad} for d in qs.order_by('ad')]})


# --- KONUM YÖNETİMİ (Ada/Blok/Daire/Mahal ekle-sil) — yalnızca yönetici ---
# Listeleme için yukarıdaki *_json uçları kullanılır; buradakiler yalnızca ekleme/silme yapar.

class KonumYonetimiView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    template_name = 'konum_yonetimi.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['santiyeler'] = Santiye.objects.all().order_by('name')
        return context


def _konum_yetki(request):
    """Konum ekle/sil uçları yalnızca yöneticiye ve POST'a açıktır."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    if request.method != 'POST':
        return HttpResponseForbidden("Geçersiz istek.")
    return None


def _post_int(request, ad):
    try:
        return int(request.POST.get(ad, 0))
    except (TypeError, ValueError):
        return 0


def _konum_sil(request, model, pk, tur_adi):
    """Ortak silme: PROTECT nedeniyle kullanımda olan konum silinemez — çökmeden uyarı döner."""
    engel = _konum_yetki(request)
    if engel:
        return engel
    obj = model.objects.filter(pk=pk).first()
    if not obj:
        return JsonResponse({'ok': False, 'hata': f'{tur_adi} bulunamadı.'}, status=404)
    try:
        obj.delete()
    except ProtectedError:
        return JsonResponse(
            {'ok': False, 'hata': f'Bu {tur_adi.lower()} bir kusur/CİMER kaydında kullanıldığı için silinemez.'},
            status=409,
        )
    return JsonResponse({'ok': True})


@login_required
def ada_ekle(request):
    engel = _konum_yetki(request)
    if engel:
        return engel
    ad = (request.POST.get('ad') or '').strip()
    santiye = Santiye.objects.filter(pk=_post_int(request, 'santiye')).first()
    if not santiye or not ad:
        return JsonResponse({'ok': False, 'hata': 'Şantiye ve ada adı zorunlu.'}, status=400)
    obj, olusturuldu = Ada.objects.get_or_create(santiye=santiye, ad=ad)
    if not olusturuldu:
        return JsonResponse({'ok': False, 'hata': 'Bu ada zaten var.'}, status=400)
    return JsonResponse({'ok': True, 'id': obj.id, 'ad': obj.ad})


@login_required
def ada_sil(request, pk):
    return _konum_sil(request, Ada, pk, 'Ada')


@login_required
def blok_ekle(request):
    engel = _konum_yetki(request)
    if engel:
        return engel
    ad = (request.POST.get('ad') or '').strip()
    ada = Ada.objects.filter(pk=_post_int(request, 'ada')).first()
    if not ada or not ad:
        return JsonResponse({'ok': False, 'hata': 'Ada ve blok adı zorunlu.'}, status=400)
    obj, olusturuldu = Blok.objects.get_or_create(ada=ada, ad=ad)
    if not olusturuldu:
        return JsonResponse({'ok': False, 'hata': 'Bu blok zaten var.'}, status=400)
    return JsonResponse({'ok': True, 'id': obj.id, 'ad': obj.ad})


@login_required
def blok_sil(request, pk):
    return _konum_sil(request, Blok, pk, 'Blok')


DAIRE_TOPLU_AZAMI = 500  # tek seferde eklenebilecek en fazla daire


@login_required
def daire_ekle(request):
    engel = _konum_yetki(request)
    if engel:
        return engel
    ham = (request.POST.get('ad') or '').strip()
    blok = Blok.objects.filter(pk=_post_int(request, 'blok')).first()
    if not blok or not ham:
        return JsonResponse({'ok': False, 'hata': 'Blok ve daire adı/aralığı zorunlu.'}, status=400)

    # Toplu ekleme (esnek): girdi yalnızca sayı ve ayraçlardan (nokta, virgül, tire, boşluk,
    # üç nokta) oluşuyorsa numaralı daire aralığı üretilir. İçindeki sayılar çıkarılır:
    #   "16" -> 1..16 ; "1...16" / "1,2,..,16" -> 1..16 ; "5-12" / "5...12" -> 5..12
    # Harf içeriyorsa (ör. "Dükkan", "A5") tek daire olarak eklenir (düz ad).
    if re.fullmatch(r'[\d\s.,\-]+', ham):
        sayilar = [int(x) for x in re.findall(r'\d+', ham)]
        if sayilar:
            bas, son = (1, sayilar[0]) if len(sayilar) == 1 else (min(sayilar), max(sayilar))
            if bas < 1:
                return JsonResponse({'ok': False, 'hata': 'Daire numarası 1’den küçük olamaz.'}, status=400)
            if son - bas + 1 > DAIRE_TOPLU_AZAMI:
                return JsonResponse({'ok': False, 'hata': f'Tek seferde en fazla {DAIRE_TOPLU_AZAMI} daire eklenebilir.'}, status=400)
            eklenen = 0
            for no in range(bas, son + 1):
                _, olustu = Daire.objects.get_or_create(blok=blok, ad=str(no))
                if olustu:
                    eklenen += 1
            return JsonResponse({'ok': True, 'eklenen': eklenen, 'toplam': son - bas + 1})

    # Harf/metin içeren ad: tek daire
    obj, olusturuldu = Daire.objects.get_or_create(blok=blok, ad=ham)
    if not olusturuldu:
        return JsonResponse({'ok': False, 'hata': 'Bu daire zaten var.'}, status=400)
    return JsonResponse({'ok': True, 'eklenen': 1, 'id': obj.id, 'ad': obj.ad})


@login_required
def daire_sil(request, pk):
    return _konum_sil(request, Daire, pk, 'Daire')


@login_required
def mahal_ekle(request):
    engel = _konum_yetki(request)
    if engel:
        return engel
    ad = (request.POST.get('ad') or '').strip()
    santiye = Santiye.objects.filter(pk=_post_int(request, 'santiye')).first()
    if not santiye or not ad:
        return JsonResponse({'ok': False, 'hata': 'Şantiye ve mahal adı zorunlu.'}, status=400)
    obj, olusturuldu = Mahal.objects.get_or_create(santiye=santiye, ad=ad)
    if not olusturuldu:
        return JsonResponse({'ok': False, 'hata': 'Bu mahal zaten var.'}, status=400)
    return JsonResponse({'ok': True, 'id': obj.id, 'ad': obj.ad})


@login_required
def mahal_sil(request, pk):
    return _konum_sil(request, Mahal, pk, 'Mahal')


# Kusur Detay Görünümü
class KusurDetailView(LoginRequiredMixin, KusurEkraniMixin, DetailView):
    model = Kusur
    template_name = 'kusur_detay.html'
    context_object_name = 'kusur'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
            
        kusur = self.get_object()
        user = request.user
        profile = user.userprofile
        
        # 0. Şantiye izolasyonu: admin değilse yalnızca kendi şantiyesindeki kaydı görebilir
        if not can_access_record(user, kusur):
            messages.error(request, "Bu kusur kaydını görüntüleme yetkiniz yok.")
            return redirect('dashboard')

        # 1. Şantiye şefi veya tümünü görme yetkisine sahip amirler
        if profile.can_view_all_defects:
            return super().dispatch(request, *args, **kwargs)

        # 2. Kısım şefi (kendi ustalarının kusurlarını görebilir)
        if profile.role and profile.role.name == 'Kısım Şefi':
            if kusur.assigned_to.userprofile.parent_manager == user:
                return super().dispatch(request, *args, **kwargs)

        # 3. Taşeron usta (kendisine atanan kusurları görebilir)
        if kusur.assigned_to == user:
            return super().dispatch(request, *args, **kwargs)

        messages.error(request, "Bu kusur kaydını görüntüleme yetkiniz yok.")
        return redirect('dashboard')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Kronolojik geçmiş
        context['gecmis'] = self.object.history.all().order_index_by_created_at() if hasattr(self.object.history.all(), 'order_index_by_created_at') else self.object.history.all().order_by('created_at')
        
        # Formları ekle
        context['basla_form'] = KusurBaslaForm()
        context['tamamla_form'] = KusurTamamlaForm()
        context['red_form'] = KusurRedForm()
        context['kontrol_form'] = KusurKontrolForm()
        return context


# Durum Güncelleme Görünümü
@login_required
def kusur_durum_guncelle(request, pk):
    kusur = get_object_or_404(Kusur, pk=pk)
    user = request.user
    profile = user.userprofile

    if request.method != 'POST':
        return redirect('kusur_detay', pk=pk)

    action = request.POST.get('action')
    old_status = kusur.status
    new_status = old_status
    rejection_reason = None

    # 1a. USTANIN İŞE BAŞLAMASI (OPEN -> IN_PROGRESS): giriş notu + foto/video zorunlu
    if action == 'basla':
        if old_status != 'OPEN':
            return HttpResponseForbidden("Bu kusur şu anda başlama aşamasında değil.")
        if not profile.can_upload_completed_image:
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
        if kusur.assigned_to != user:
            return HttpResponseForbidden("Bu kusur size atanmamış.")

        form = KusurBaslaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'IN_PROGRESS'
            kusur.status = new_status
            kusur.giris_notu = form.cleaned_data['giris_notu']
            kusur.save()

            for f in request.FILES.getlist('baslangic_foto'):
                KusurBaslangicKaniti.objects.create(defect=kusur, image=f)
            for v in request.FILES.getlist('baslangic_video'):
                KusurBaslangicKaniti.objects.create(defect=kusur, video=v)

            messages.success(request, "İşe başlama kaydedildi. İşi bitirince tamamlama fotoğrafı ve kapanış notu ekleyin.")
        else:
            hata = form.non_field_errors() or form.errors.get('giris_notu')
            messages.error(request, hata[0] if hata else "İşe başlamak için giriş notu ve en az bir fotoğraf/video zorunludur.")
            return redirect('kusur_detay', pk=pk)

    # 1b. USTANIN İŞİ TAMAMLAMASI (IN_PROGRESS -> MASTER_CONTROL): bitmiş foto + kapanış notu zorunlu
    elif action == 'complete':
        # İki aşamalı akış: usta önce işe başlamış (IN_PROGRESS) olmalı
        if old_status != 'IN_PROGRESS':
            return HttpResponseForbidden("İşi bitirebilmek için önce 'İşe Başla' adımını tamamlamalısınız.")
        # Kullanıcının completed image yükleme yetkisi var mı ve kusur ona mı atanmış?
        if not profile.can_upload_completed_image:
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
        if kusur.assigned_to != user:
            return HttpResponseForbidden("Bu kusur size atanmamış.")

        form = KusurTamamlaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'MASTER_CONTROL'
            kusur.status = new_status
            kusur.kapanis_notu = form.cleaned_data['kapanis_notu']

            # Gelen tüm dosyaları alalım
            files = request.FILES.getlist('completed_image')
            if files:
                kusur.completed_image = files[0] # Geriye dönük uyumluluk için ilk görseli tamamlanma fotoğrafı olarak kaydet
            kusur.save()

            # Tüm dosyaları KusurOnarimGorseli olarak kaydet
            for f in files:
                KusurOnarimGorseli.objects.create(defect=kusur, image=f)

            messages.success(request, "İş tamamlandı olarak işaretlendi ve kısım şefi kontrolüne gönderildi.")
        else:
            messages.error(request, "Tamamlanma fotoğrafı ve kapanış notu yüklenmesi zorunludur.")
            return redirect('kusur_detay', pk=pk)

    # 2. ONAYLAMA İŞLEMLERİ (Kısım Şefi veya Şantiye Şefi)
    elif action == 'approve':
        if old_status == 'MASTER_CONTROL':
            # Sadece o ustanın bağlı olduğu Kısım Şefi onaylayabilir!
            if not profile.role or profile.role.name != 'Kısım Şefi':
                return HttpResponseForbidden("Bu aşamada sadece Kısım Şefi onay verebilir.")
            if kusur.assigned_to.userprofile.parent_manager != user:
                return HttpResponseForbidden("Bu usta size bağlı değil.")
            
            # Kısım şefi kontrol fotoğrafları formu
            form = KusurKontrolForm(request.POST, request.FILES)
            if form.is_valid():
                # Onay görsellerini kaydet
                files = request.FILES.getlist('kontrol_gorseli')
                for f in files:
                    KusurKontrolGorseli.objects.create(defect=kusur, image=f)
                
                new_status = 'AWAITING_APPROVAL'
                kusur.status = new_status
                kusur.save()
                messages.success(request, "İş onaylandı ve Şantiye Şefi onayına gönderildi.")
            else:
                messages.error(request, "En az bir kontrol fotoğrafı yüklenmesi zorunludur.")
                return redirect('kusur_detay', pk=pk)
            
        elif old_status == 'AWAITING_APPROVAL':
            # Şantiye şefinin veya yetkilinin kapatma yetkisi var mı?
            is_authorized = profile.can_close_defect or (profile.role and profile.role.name == 'Şantiye Şefi')
            if not is_authorized:
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
            new_status = 'CLOSED'
            kusur.status = new_status
            kusur.approved_by = user
            kusur.save()
            messages.success(request, "Kusur kaydı başarıyla onaylandı ve kapatıldı.")
        else:
            messages.error(request, "Bu aşamada onay işlemi yapılamaz.")

    # 3. REDDETME / REVİZYON İŞLEMLERİ (Kısım Şefi veya Şantiye Şefi)
    elif action == 'reject':
        form = KusurRedForm(request.POST)
        if form.is_valid():
            if old_status == 'MASTER_CONTROL':
                # Sadece bağlı olduğu Kısım Şefi reddedebilir!
                if not profile.role or profile.role.name != 'Kısım Şefi':
                    return HttpResponseForbidden("Bu aşamada sadece Kısım Şefi red işlemi yapabilir.")
                if kusur.assigned_to.userprofile.parent_manager != user:
                    return HttpResponseForbidden("Bu usta size bağlı değil.")
                
                # İki aşamalı akış: iş zaten başlamış olduğundan IN_PROGRESS'e döner
                # (giriş notu + başlangıç kanıtı korunur, usta yalnızca tamamlamayı yineler).
                new_status = 'IN_PROGRESS'
                rejection_reason = form.cleaned_data['rejection_reason']
                kusur.status = new_status
                kusur.completed_image = None
                kusur.kapanis_notu = ''
                kusur.save()
                kusur.onarim_gorselleri.all().delete() # Galeriyi temizle
                kusur.kontrol_gorselleri.all().delete() # Kontrol fotoğraflarını temizle
                messages.success(request, "İş reddedildi ve ustaya revizyon talebi gönderildi.")
                
            elif old_status == 'AWAITING_APPROVAL':
                # Şantiye Şefi/Yetkili red yetkisi
                is_authorized = profile.can_close_defect or (profile.role and profile.role.name == 'Şantiye Şefi')
                if not is_authorized:
                    return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
                
                new_status = 'IN_PROGRESS'
                rejection_reason = form.cleaned_data['rejection_reason']
                kusur.status = new_status
                kusur.completed_image = None
                kusur.kapanis_notu = ''
                kusur.save()
                kusur.onarim_gorselleri.all().delete() # Galeriyi temizle
                kusur.kontrol_gorselleri.all().delete() # Kontrol fotoğraflarını temizle
                messages.success(request, "İş reddedildi ve tekrar düzeltilmesi için ustaya gönderildi.")
            else:
                messages.error(request, "Bu aşamada red işlemi yapılamaz.")
        else:
            messages.error(request, "Red gerekçesi yazılması zorunludur.")
            return redirect('kusur_detay', pk=pk)

    elif action == 'direct_close':
        if old_status != 'MASTER_CONTROL':
            return HttpResponseForbidden("Sadece Kısım Şefi Kontrolündeki kusurlar doğrudan kapatılabilir.")
        
        is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
        is_admin = user.is_superuser or user.is_staff
        
        if not (is_site_manager or is_admin):
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok. Sadece Şantiye Şefi veya Yönetici doğrudan kapatabilir.")
        
        new_status = 'CLOSED'
        kusur.status = new_status
        kusur.approved_by = user
        kusur.save()
        rejection_reason = "İş Şantiye Şefi tarafından doğrudan onaylandı ve kapatıldı."
        messages.success(request, "Kusur kaydı doğrudan onaylandı ve kapatıldı.")

    else:
        return HttpResponseForbidden("Geçersiz işlem.")

    # Durum değiştiyse log kaydı oluştur
    if new_status != old_status:
        KusurGecmisi.objects.create(
            defect=kusur,
            old_status=old_status,
            new_status=new_status,
            changed_by=user,
            rejection_reason=rejection_reason
        )
        # İş kapandıysa, bildirimi yapan kurum yetkilisine olumlu sonuç bildirimi
        if new_status == 'CLOSED':
            _bildir_sonuc(kusur, olumlu=True)

    return redirect('kusur_detay', pk=pk)


from django.contrib.auth import logout

@login_required
def logout_view(request):
    logout(request)
    messages.success(request, "Başarıyla çıkış yaptınız.")
    return redirect('login')


class SinirliLoginView(auth_views.LoginView):
    """Firma paneli girişi + kaba kuvvet sınırı (bkz. giris_sinirlama).

    Django'nun kendi LoginView'ında deneme sınırı YOKTUR; her subdomain'de
    /login/ tahmin edilebilir bir adres olduğu için sınırsız şifre denemesi
    açık kapıdır. Platform panelindeki sayaçla aynı mantık kullanılır.
    """
    template_name = 'login.html'

    def post(self, request, *args, **kwargs):
        kullanici_adi = (request.POST.get("username") or "").strip()
        # Kilit kontrolü şifre doğrulamasından ÖNCE: kilitliyken doğru şifre de
        # kabul edilmemeli.
        dakika = giris_sinirlama.kilitli_mi(request, kullanici_adi)
        if dakika:
            form = self.get_form()
            form.add_error(None, giris_sinirlama.kilit_mesaji(dakika))
            # form_invalid() DEĞİL, doğrudan render: form_invalid başarısız denemeyi
            # sayar, oysa bu istek şifre kontrolüne hiç ulaşmadı. Kilitli bir IP'nin
            # sayfayı tazelemesi kilidi uzatmamalı.
            return self.render_to_response(self.get_context_data(form=form))
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        giris_sinirlama.basarili_giris(self.request, form.get_user().get_username())
        return super().form_valid(form)

    def form_invalid(self, form):
        giris_sinirlama.basarisiz_deneme(
            self.request, (self.request.POST.get("username") or "").strip())
        return super().form_invalid(form)


# --- EKİP YÖNETİMİ MODÜLÜ GÖRÜNÜMLERİ ---

class EkipListeleView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    model = User
    template_name = 'ekip_listesi.html'
    context_object_name = 'ekip'
    required_permission = 'can_manage_team'

    def get_queryset(self):
        # İşten ayrılanlar (devre dışı hesaplar) ekip listesinde görünmez.
        qs = User.objects.filter(is_active=True).select_related('userprofile').order_by('-date_joined')
        # Admin tüm personeli görür; Şantiye Şefi yalnızca kendi şantiye(ler)indekileri
        if not is_admin(self.request.user):
            ids = visible_santiye_ids(self.request.user)
            if not ids:
                return qs.none()
            qs = qs.filter(
                Q(userprofile__santiyeler__id__in=ids)
                | Q(userprofile__santiye_id__in=ids)
                | Q(sef_santiyeler__id__in=ids)
            ).distinct()
        return qs


class EkipEkleView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    model = User
    form_class = EkipEkleForm
    template_name = 'ekip_ekle.html'
    success_url = reverse_lazy('ekip_listesi')
    required_permission = 'can_manage_team'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request_user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"'{self.object.username}' kullanıcısı başarıyla oluşturuldu ve ekip listesine eklendi.")
        return response


@login_required
def ekip_sil(request, pk):
    """Eski 'sil' rotası. Gerçek silme, kişinin tüm kusur/CİMER/puantaj geçmişini de
    CASCADE ile yok ederdi; artık güvenli ayrılma (arşivle + hesabı kapat) akışına yönlendirir."""
    return redirect('personel_ayril', pk=pk)


class EkipDuzenleView(LoginRequiredMixin, RoleRequiredMixin, UpdateView):
    model = User
    form_class = EkipDuzenleForm
    template_name = 'ekip_ekle.html'
    success_url = reverse_lazy('ekip_listesi')
    required_permission = 'can_manage_team'

    def dispatch(self, request, *args, **kwargs):
        # Yönetici (superuser/staff) hesabının bilgi/yetkilerine yalnızca bir yönetici
        # karışabilir; can_manage_team'i olan şef bile yöneticiyi düzenleyemez.
        if request.user.is_authenticated:
            hedef = get_object_or_404(User, pk=kwargs.get('pk'))
            if (hedef.is_superuser or hedef.is_staff) and not is_admin(request.user):
                messages.error(request, "Yönetici hesabını yalnızca bir yönetici düzenleyebilir.")
                return redirect('ekip_listesi')
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request_user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"'{self.object.username}' kullanıcısının bilgileri ve yetkileri başarıyla güncellendi.")
        return response


# --- ROL YÖNETİMİ MODÜLÜ GÖRÜNÜMLERİ ---

class RolListeleView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    model = SantiyeRolu
    template_name = 'rol_listesi.html'
    context_object_name = 'roller'
    required_permission = 'can_manage_team'


class RolEkleView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    model = SantiyeRolu
    form_class = SantiyeRoluForm
    template_name = 'rol_formu.html'
    success_url = reverse_lazy('rol_listesi')
    required_permission = 'can_manage_team'

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"'{self.object.name}' rolü başarıyla oluşturuldu.")
        return response


class RolDuzenleView(LoginRequiredMixin, RoleRequiredMixin, UpdateView):
    model = SantiyeRolu
    form_class = SantiyeRoluForm
    template_name = 'rol_formu.html'
    success_url = reverse_lazy('rol_listesi')
    required_permission = 'can_manage_team'

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"'{self.object.name}' rolünün yetkileri başarıyla güncellendi.")
        return response


# --- İŞ ANALİZİ VE İSTATİSTİK MODÜLÜ ---

def _ilk_gecis_zamanlari(gecmis_modeli, kayit_qs, durum):
    """kayıt id -> o duruma İLK geçişin zamanı. TEK sorgu.

    Süre hesapları bunu döngü içinde `kayit.history.filter(...)` ile arıyordu;
    `prefetch_related('history')` bunu KURTARMAZ, çünkü önceden çekilmiş bir
    ilişkide `.filter()` çağırmak önbelleği atlayıp yeni sorgu açar. Geçmiş bir
    kez boşuna toplu çekilip sonra kayıt kayıt yeniden sorgulanıyordu.

    DAVRANIŞ BİRLEŞTİRİLDİ: kapanış zamanı sayfanın iki yerinde iki farklı
    şekilde bulunuyordu. Ada bazlı ortalama `order_by('created_at').first()` ile
    İLK 'CLOSED' kaydını alıyordu; trend grafiği ve genel ortalama ise düz
    `.first()` ile — model `ordering = ['-created_at']` olduğu için — SON
    kaydını. Aynı sayfa aynı soruya iki cevap veriyordu. Artık her yerde İLK
    geçiş kullanılır: "iş ne zaman çözüldü"nün cevabı ilk çözümdür. Tek
    kapanışlı normal akışta iki tanım da aynı sonucu verir.
    """
    return dict(
        gecmis_modeli.objects
        .filter(defect__in=kayit_qs, new_status=durum)
        .values('defect_id')
        .annotate(ilk=Min('created_at'))
        .values_list('defect_id', 'ilk')
    )


def _gecen_saat(baslangic, bitis):
    """İki zaman arası saat; geriye giden (bozuk) kayıtlarda 0."""
    return max((bitis - baslangic).total_seconds(), 0) / 3600.0


class IsAnaliziView(LoginRequiredMixin, RoleRequiredMixin, TemplateView):
    template_name = 'is_analizi.html'
    required_permission = 'can_manage_team'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Etkileşimli Filtreler
        ada_filter = self.request.GET.get('ada', 'all')
        timeframe = self.request.GET.get('timeframe', 'all')
        
        user = self.request.user

        # Base querysets — şantiye izolasyonu uygulanmış
        kusur_qs = apply_santiye_scope(Kusur.objects.all(), user)
        cimer_qs = apply_santiye_scope(CimerSikayet.objects.all(), user)

        # Şantiye sekmeleri: admin tümünü, çoklu şantiyedeki şef/usta kendi şantiyelerini seçer
        secilebilir = secilebilir_santiyeler(user)
        active_santiye_id = 'all'
        sel = self.request.GET.get('santiye')
        if sel and sel.isdigit() and secilebilir.filter(id=sel).exists():
            kusur_qs = kusur_qs.filter(santiye_id=sel)
            cimer_qs = cimer_qs.filter(santiye_id=sel)
            active_santiye_id = sel
        context['santiye_list'] = secilebilir if secilebilir.count() > 1 else Santiye.objects.none()
        context['active_santiye_id'] = active_santiye_id
        context['is_admin'] = is_admin(user)
        context['current_santiye'] = user_santiye(user)

        # Bu kapsamdaki adalar (ada filtresi uygulanmadan önce) — dinamik grafikler için.
        # GRUPLAMA ANAHTARI ADA KİMLİĞİDİR, adı değil: aynı adlı adalar farklı
        # şantiyelerde bulunabilir ve ada adına göre gruplanırsa iki ayrı adanın
        # sayıları tek çubukta toplanır (bkz. _ada_secenekleri).
        secenekler, ada_adlari = _ada_secenekleri(kusur_qs, cimer_qs)
        ada_keys = [ada_id for ada_id, _etiket in secenekler]
        ada_labels = [etiket for _id, etiket in secenekler]
        context['ada_list'] = secenekler

        kusur_qs, cimer_qs, ada_filter, ada_adi = _ada_filtresi(
            self.request, kusur_qs, cimer_qs, ada_adlari)
        context['active_ada'] = ada_filter
        context['active_ada_adi'] = ada_adi
            
        # Zaman aralığı filtreleme
        from django.utils import timezone
        from datetime import timedelta
        if timeframe == '30':
            start_date = timezone.now() - timedelta(days=30)
            kusur_qs = kusur_qs.filter(created_at__gte=start_date)
            cimer_qs = cimer_qs.filter(created_at__gte=start_date)
            context['active_timeframe'] = '30'
        elif timeframe == '90':
            start_date = timezone.now() - timedelta(days=90)
            kusur_qs = kusur_qs.filter(created_at__gte=start_date)
            cimer_qs = cimer_qs.filter(created_at__gte=start_date)
            context['active_timeframe'] = '90'
        else:
            context['active_timeframe'] = 'all'

        # ------------------------------------------------------------------
        # VERİ TOPLAMA — sayfanın bütün sayımları ve süre hesapları buradan çıkar.
        #
        # Eskiden her bölüm kendi sorgularını atıyordu: ada başına 12, usta
        # başına 6 `count()` ve üstüne her kayıt için ayrı bir geçmiş sorgusu.
        # Sorgu sayısı ≈ 10 × ada + kapalı kayıt sayısı; 10 bin kayıtlık bir
        # şantiyede ~12.000 sorgu, yani gunicorn zaman aşımı demekti.
        #
        # Şimdi kayıtlar TEK sorguda çekilip gruplama Python'da yapılıyor.
        # Toplam sorgu sabit (~10) ve veri büyüdükçe DEĞİŞMİYOR. Kayıtlar model
        # nesnesi olarak değil `values_list` demetleri olarak geldiği için
        # bellek yükü küçük — bu sayfa zaten tüm kümenin ortalamasını almak
        # zorunda, sayfalanabilir bir liste değil.
        # ------------------------------------------------------------------
        # order_by(): sıralama burada işe yaramaz (hepsi gruplanacak), ama model
        # Meta'sından gelen '-created_at' DB'ye gereksiz bir sıralama yaptırır.
        kusur_kayitlari = list(kusur_qs.order_by().values_list(
            'id', 'assigned_to_id', 'ada_id', 'status',
            'created_at', 'updated_at', 'completed_image'))
        cimer_kayitlari = list(cimer_qs.order_by().values_list(
            'id', 'atanan_usta_id', 'ada_id', 'durum', 'created_at'))

        kusur_mc_zamani = _ilk_gecis_zamanlari(KusurGecmisi, kusur_qs, 'MASTER_CONTROL')
        kusur_kapanis_zamani = _ilk_gecis_zamanlari(KusurGecmisi, kusur_qs, 'CLOSED')
        cimer_kapanis_zamani = _ilk_gecis_zamanlari(CimerSikayetGecmisi, cimer_qs, 'CLOSED')

        # Ada / usta / durum kırılımları ve süre birikimleri — hepsi tek geçişte.
        kusur_ada_sayisi = defaultdict(int)
        cimer_ada_sayisi = defaultdict(int)
        kusur_durum_sayisi = defaultdict(int)
        cimer_durum_sayisi = defaultdict(int)
        ada_kusur_durum = defaultdict(lambda: defaultdict(int))
        ada_cimer_durum = defaultdict(lambda: defaultdict(int))
        usta_kusur_durum = defaultdict(lambda: defaultdict(int))
        usta_cimer_durum = defaultdict(lambda: defaultdict(int))
        usta_sure = defaultdict(lambda: [0.0, 0])   # usta_id -> [toplam saat, adet]
        ada_sure = defaultdict(lambda: [0.0, 0])    # ada KİMLİĞİ -> [toplam saat, adet]

        for kid, usta_id, ada_id, durum, olusma, guncelleme, tamamlama_foto in kusur_kayitlari:
            kusur_ada_sayisi[ada_id] += 1
            kusur_durum_sayisi[durum] += 1
            ada_kusur_durum[ada_id][durum] += 1
            usta_kusur_durum[usta_id][durum] += 1

            # Usta hızı: işin ustadan çıktığı an = usta kontrolüne ilk geçiş.
            # Geçmiş kaydı yoksa tamamlanma fotoğrafı varsa son güncelleme
            # kabul edilir (eski kayıtlar için tolerans). OPEN sayılmaz.
            if durum != 'OPEN':
                bitis = kusur_mc_zamani.get(kid) or (guncelleme if tamamlama_foto else None)
                if bitis:
                    usta_sure[usta_id][0] += _gecen_saat(olusma, bitis)
                    usta_sure[usta_id][1] += 1

            # Ada hızı: yalnızca kapanmış işler.
            if durum == 'CLOSED':
                ada_sure[ada_id][0] += _gecen_saat(
                    olusma, kusur_kapanis_zamani.get(kid, guncelleme))
                ada_sure[ada_id][1] += 1

        for cid, usta_id, ada_id, durum, olusma in cimer_kayitlari:
            cimer_ada_sayisi[ada_id] += 1
            cimer_durum_sayisi[durum] += 1
            ada_cimer_durum[ada_id][durum] += 1
            usta_cimer_durum[usta_id][durum] += 1

        # 1. Ada Bazında Kusur Dağılımı (Yoğunluk) - Normal Kusur ve CİMER Ayrı Veri Setleri
        # ada_labels / ada_keys yukarıda dinamik olarak hesaplandı (bu kapsamdaki gerçek adalar)
        ada_values_defect = [kusur_ada_sayisi[k] for k in ada_keys]
        ada_values_cimer = [cimer_ada_sayisi[k] for k in ada_keys]
        ada_values = [d + c for d, c in zip(ada_values_defect, ada_values_cimer)]

        context['ada_labels'] = json.dumps(ada_labels)
        context['ada_values_defect'] = json.dumps(ada_values_defect)
        context['ada_values_cimer'] = json.dumps(ada_values_cimer)
        context['ada_values'] = json.dumps(ada_values)

        # 2. Usta Sorumluluk, Başarı ve Performansı (Birleşik)
        subcontractors = User.objects.filter(userprofile__role__name='Taşeron Usta').select_related('userprofile')
        usta_names = []
        usta_open = []
        usta_closed = []
        usta_avg_hours = []

        fastest_usta_name = "Yok"
        fastest_usta_time = float('inf')
        slowest_usta_name = "Yok"
        slowest_usta_time = 0.0
        
        leaderboard = []

        for sub in subcontractors:
            name = sub.get_full_name() or sub.username
            usta_names.append(name)

            # Sayımlar yukarıdaki tek geçişten okunuyor (eskiden usta başına 6 sorgu).
            k_durum = usta_kusur_durum[sub.id]
            c_durum = usta_cimer_durum[sub.id]

            def_total = sum(k_durum.values())
            def_open = k_durum['OPEN']
            def_closed = k_durum['CLOSED']

            cim_total = sum(c_durum.values())
            cim_open = c_durum['OPEN'] + c_durum['IN_PROGRESS'] + c_durum['CONTROL']
            cim_closed = c_durum['CLOSED']

            total_assigned = def_total + cim_total
            total_open = def_open + cim_open
            total_closed = def_closed + cim_closed

            usta_open.append(total_open)
            usta_closed.append(total_closed)

            sub_total_hours, sub_completed_count = usta_sure[sub.id]
            avg_h = round(sub_total_hours / sub_completed_count, 1) if sub_completed_count > 0 else 0.0
            usta_avg_hours.append(avg_h)
            
            if sub_completed_count > 0:
                if avg_h < fastest_usta_time:
                    fastest_usta_time = avg_h
                    fastest_usta_name = name
                if avg_h > slowest_usta_time:
                    slowest_usta_time = avg_h
                    slowest_usta_name = name
                    
            completion_rate = round((total_closed / total_assigned * 100), 1) if total_assigned > 0 else 0.0
            leaderboard.append({
                'name': name,
                'total': total_assigned,
                'closed': total_closed,
                'open': total_open,
                'rate': completion_rate,
                'avg_hours': avg_h
            })

        if fastest_usta_time == float('inf'):
            fastest_usta_time = 0.0

        # Liderlik Tablosunu Sırala: Tamamlama oranına göre azalan, ardından çözüm süresine göre artan
        leaderboard.sort(key=lambda x: (-x['rate'], x['avg_hours'] if x['avg_hours'] > 0 else 9999))
        context['leaderboard'] = leaderboard

        context['usta_names'] = json.dumps(usta_names)
        context['usta_open'] = json.dumps(usta_open)
        context['usta_closed'] = json.dumps(usta_closed)
        context['usta_avg_hours'] = json.dumps(usta_avg_hours)
        
        context['fastest_usta_name'] = fastest_usta_name
        context['fastest_usta_time'] = fastest_usta_time
        context['slowest_usta_name'] = slowest_usta_name
        context['slowest_usta_time'] = slowest_usta_time

        # 3. Ada Bazında Çözüm Süresi Kıyaslaması ve Detaylı Analiz (Birleşik)
        ada_analytics = []
        ada_closed_times = []
        
        fastest_ada_name = "Yok"
        fastest_ada_time = float('inf')
        slowest_ada_name = "Yok"
        slowest_ada_time = 0.0

        for key, name in zip(ada_keys, ada_labels):
            # Eskiden ada başına 10 count + kapalı kayıt başına 1 geçmiş sorgusu vardı.
            k_durum = ada_kusur_durum[key]
            c_durum = ada_cimer_durum[key]

            total_c = sum(k_durum.values()) + sum(c_durum.values())
            open_c = k_durum['OPEN'] + c_durum['OPEN']
            master_c = k_durum['MASTER_CONTROL'] + c_durum['IN_PROGRESS']
            awaiting_c = k_durum['AWAITING_APPROVAL'] + c_durum['CONTROL']
            closed_c = k_durum['CLOSED'] + c_durum['CLOSED']

            ada_total_hours, ada_closed_count = ada_sure[key]
            avg_h = round(ada_total_hours / ada_closed_count, 1) if ada_closed_count > 0 else 0.0
            ada_closed_times.append(avg_h)
            
            ada_analytics.append({
                'name': name,
                'total': total_c,
                'open': open_c,
                'master': master_c,
                'awaiting': awaiting_c,
                'closed': closed_c,
                'avg_hours': avg_h
            })

            if ada_closed_count > 0:
                if avg_h < fastest_ada_time:
                    fastest_ada_time = avg_h
                    fastest_ada_name = name
                if avg_h > slowest_ada_time:
                    slowest_ada_time = avg_h
                    slowest_ada_name = name

        if fastest_ada_time == float('inf'):
            fastest_ada_time = 0.0

        context['ada_closed_times'] = json.dumps(ada_closed_times)
        context['ada_analytics'] = ada_analytics
        context['fastest_ada_name'] = fastest_ada_name
        context['fastest_ada_time'] = fastest_ada_time
        context['slowest_ada_name'] = slowest_ada_name
        context['slowest_ada_time'] = slowest_ada_time

        # 4. Zaman İçindeki Kusur Eğilimi (Birleşik)
        created_by_month = defaultdict(int)
        closed_by_month = defaultdict(int)
        total_days = 0.0
        closed_count = 0
        months_set = set()
        
        for kid, _usta, _ada, durum, olusma, guncelleme, _foto in kusur_kayitlari:
            c_month = olusma.strftime('%Y-%m')
            created_by_month[c_month] += 1
            months_set.add(c_month)

            if durum == 'CLOSED':
                closed_time = kusur_kapanis_zamani.get(kid, guncelleme)
                cl_month = closed_time.strftime('%Y-%m')
                closed_by_month[cl_month] += 1
                months_set.add(cl_month)

                total_days += max((closed_time - olusma).total_seconds(), 0) / 86400.0
                closed_count += 1

        for cid, _usta, _ada, durum, olusma in cimer_kayitlari:
            c_month = olusma.strftime('%Y-%m')
            created_by_month[c_month] += 1
            months_set.add(c_month)

            if durum == 'CLOSED':
                # Geçmiş kaydı yoksa oluşma anı: süre 0 çıkar (eski davranış korundu).
                closed_time = cimer_kapanis_zamani.get(cid, olusma)
                cl_month = closed_time.strftime('%Y-%m')
                closed_by_month[cl_month] += 1
                months_set.add(cl_month)

                total_days += max((closed_time - olusma).total_seconds(), 0) / 86400.0
                closed_count += 1

        sorted_months = sorted(list(months_set))
        if not sorted_months:
            from django.utils import timezone
            sorted_months = [timezone.now().strftime('%Y-%m')]
            
        trend_created = [created_by_month[m] for m in sorted_months]
        trend_closed = [closed_by_month[m] for m in sorted_months]
        
        context['trend_months'] = json.dumps(sorted_months)
        context['trend_created'] = json.dumps(trend_created)
        context['trend_closed'] = json.dumps(trend_closed)
        
        # Genel Metrikler (Birleşik ve Filtrelenmiş)
        # Hepsi yukarıdaki tek geçişten; eskiden burada 12 ayrı count() sorgusu vardı.
        kusur_toplam = len(kusur_kayitlari)
        cimer_toplam = len(cimer_kayitlari)
        kusur_acik = kusur_toplam - kusur_durum_sayisi['CLOSED']
        cimer_acik = cimer_toplam - cimer_durum_sayisi['CLOSED']

        context['avg_days'] = round(total_days / closed_count, 1) if closed_count > 0 else 0.0
        context['total_defects'] = kusur_toplam + cimer_toplam
        context['closed_defects'] = kusur_durum_sayisi['CLOSED'] + cimer_durum_sayisi['CLOSED']
        context['open_defects'] = kusur_durum_sayisi['OPEN'] + cimer_durum_sayisi['OPEN']
        context['master_control_defects'] = kusur_durum_sayisi['MASTER_CONTROL'] + cimer_durum_sayisi['IN_PROGRESS']
        context['awaiting_approval_defects'] = kusur_durum_sayisi['AWAITING_APPROVAL'] + cimer_durum_sayisi['CONTROL']
        context['cimer_active_count'] = cimer_acik

        # Proje Sağlık Skoru
        total_issues = kusur_toplam + cimer_toplam

        if total_issues == 0:
            health_score = 100
        else:
            deductions = (kusur_acik * 3) + (cimer_acik * 8)
            health_score = max(100 - deductions, 0)
            
        if health_score >= 90:
            health_label = "Mükemmel (A+)"
            health_color = "#10b981"
        elif health_score >= 75:
            health_label = "İyi (B)"
            health_color = "#34d399"
        elif health_score >= 50:
            health_label = "Orta (C)"
            health_color = "#f59e0b"
        else:
            health_label = "Kritik (D)"
            health_color = "#f43f5e"
            
        context['health_score'] = health_score
        context['health_label'] = health_label
        context['health_color'] = health_color

        # CİMER Başarı Oranı
        cimer_closed_total = cimer_durum_sayisi['CLOSED']
        cimer_total_all = cimer_toplam
        context['cimer_success_rate'] = round((cimer_closed_total / cimer_total_all * 100), 1) if cimer_total_all > 0 else 100.0
        
        return context


# CİMER Şikayet Listesi Görünümü
class CimerSikayetListView(LoginRequiredMixin, KusurEkraniMixin,
                           TekModelSayfalamaMixin, ListView):
    model = CimerSikayet
    template_name = 'cimer_listesi.html'
    context_object_name = 'sikayetler'

    def get_queryset(self):
        # Rol + şantiye kapsamı tek merkezden (bkz. gorunur_cimerler)
        return gorunur_cimerler(self.request.user)


# CİMER Şikayet Bildirimi Ekleme Görünümü
class CimerSikayetEkleView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    model = CimerSikayet
    form_class = CimerSikayetEkleForm
    template_name = 'cimer_ekle.html'
    success_url = reverse_lazy('cimer_listesi')
    required_permission = 'can_create_defect'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['santiye_qs'] = creatable_santiyeler(self.request.user)
        return kwargs

    def form_valid(self, form):
        form.instance.bildiren_sef = self.request.user
        form.instance.durum = 'OPEN'
        # Kayıt seçilen şantiyeye (yoksa kullanıcının şantiyesine) bağlanır
        form.instance.santiye = form.cleaned_data.get('santiye') or user_santiye(self.request.user)
        response = super().form_valid(form)
        
        # Çoklu başlangıç resimlerini kaydet
        files = self.request.FILES.getlist('initial_image')
        for f in files:
            CimerSikayetIlkGorseli.objects.create(defect=self.object, image=f)
        
        # Log kaydı oluştur
        CimerSikayetGecmisi.objects.create(
            defect=self.object,
            old_status='OPEN',
            new_status='OPEN',
            changed_by=self.request.user,
            rejection_reason="CİMER şikayet kaydı sisteme girildi ve ustaya atandı."
        )

        # İlgililere anlık bildirim (yönetici + şef + atanan usta)
        _bildir_yeni_is(self.object, self.request.user)

        messages.success(self.request, "CİMER şikayet kaydı başarıyla oluşturuldu ve ustaya atandı.")
        return response


# CİMER Şikayet Detay Görünümü
class CimerSikayetDetailView(LoginRequiredMixin, KusurEkraniMixin, DetailView):
    model = CimerSikayet
    template_name = 'cimer_detay.html'
    context_object_name = 'sikayet'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        
        sikayet = self.get_object()
        user = request.user
        profile = user.userprofile

        # Şantiye izolasyonu
        if not can_access_record(user, sikayet):
            return HttpResponseForbidden("Bu şikayet kaydını görmeye yetkiniz yok.")

        is_authorized = (
            user.is_superuser or
            user.is_staff or
            profile.can_view_all_defects or
            (profile.role and profile.role.name == 'Şantiye Şefi') or
            (profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta.userprofile.parent_manager == user) or
            sikayet.atanan_usta == user or
            sikayet.bildiren_sef == user
        )
        if not is_authorized:
            return HttpResponseForbidden("Bu şikayet kaydını görmeye yetkiniz yok.")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['gecmis'] = self.object.history.all().order_by('created_at')
        context['basla_form'] = CimerSikayetBaslaForm()
        context['tamamla_form'] = CimerSikayetTamamlaForm()
        context['red_form'] = CimerSikayetRedForm()
        context['kontrol_form'] = CimerSikayetKontrolForm()
        return context


# CİMER Durum Güncelleme Görünümü
@login_required
def cimer_durum_guncelle(request, pk):
    sikayet = get_object_or_404(CimerSikayet, pk=pk)
    user = request.user
    profile = user.userprofile

    if request.method != 'POST':
        return redirect('cimer_detay', pk=pk)

    action = request.POST.get('action')
    old_status = sikayet.durum
    new_status = old_status
    rejection_reason = None

    # 1a. USTANIN İŞE BAŞLAMASI (OPEN -> IN_PROGRESS): giriş notu + foto/video zorunlu
    if action == 'basla':
        if old_status != 'OPEN':
            return HttpResponseForbidden("Bu şikayet şu anda başlama aşamasında değil.")
        if not profile.role or not profile.role.can_upload_completed_image:
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
        if sikayet.atanan_usta != user:
            return HttpResponseForbidden("Bu şikayet size atanmamış.")

        form = CimerSikayetBaslaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'IN_PROGRESS'
            sikayet.durum = new_status
            sikayet.giris_notu = form.cleaned_data['giris_notu']
            sikayet.save()

            for f in request.FILES.getlist('baslangic_foto'):
                CimerSikayetBaslangicKaniti.objects.create(defect=sikayet, image=f)
            for v in request.FILES.getlist('baslangic_video'):
                CimerSikayetBaslangicKaniti.objects.create(defect=sikayet, video=v)

            messages.success(request, "İşe başlama kaydedildi. İşi bitirince tamamlama fotoğrafı ve kapanış notu ekleyin.")
        else:
            hata = form.non_field_errors() or form.errors.get('giris_notu')
            messages.error(request, hata[0] if hata else "İşe başlamak için giriş notu ve en az bir fotoğraf/video zorunludur.")
            return redirect('cimer_detay', pk=pk)

    # 1b. USTANIN İŞİ TAMAMLAMASI (IN_PROGRESS -> CONTROL): bitmiş foto + kapanış notu zorunlu
    elif action == 'complete':
        if old_status != 'IN_PROGRESS':
            return HttpResponseForbidden("İşi bitirebilmek için önce 'İşe Başla' adımını tamamlamalısınız.")
        if not profile.role or not profile.role.can_upload_completed_image:
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
        if sikayet.atanan_usta != user:
            return HttpResponseForbidden("Bu şikayet size atanmamış.")

        form = CimerSikayetTamamlaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'CONTROL'
            sikayet.durum = new_status
            sikayet.kapanis_notu = form.cleaned_data['kapanis_notu']
            sikayet.save()

            # Çoklu görselleri kaydet
            files = request.FILES.getlist('completed_image')
            for f in files:
                CimerSikayetOnarimGorseli.objects.create(defect=sikayet, image=f)

            messages.success(request, "İş tamamlandı olarak işaretlendi ve kontrol için şefe gönderildi.")
        else:
            messages.error(request, "Tamamlanma fotoğrafı ve kapanış notu yüklenmesi zorunludur.")
            return redirect('cimer_detay', pk=pk)

    # 2. ŞEF ONAY/KONTROLÜ
    elif action == 'approve':
        if old_status == 'CONTROL':
            is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
            is_part_manager = profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta.userprofile.parent_manager == user
            is_admin = user.is_superuser or user.is_staff
            
            if not (is_site_manager or is_part_manager or is_admin):
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")

            form = CimerSikayetKontrolForm(request.POST, request.FILES)
            if form.is_valid():
                files = request.FILES.getlist('kontrol_gorseli')
                for f in files:
                    CimerSikayetKontrolGorseli.objects.create(defect=sikayet, image=f)

                new_status = 'CLOSED'
                sikayet.durum = new_status
                sikayet.approved_by = user
                sikayet.save()
                messages.success(request, "CİMER şikayeti başarıyla onaylandı ve kapatıldı.")
            else:
                messages.error(request, "Kontrol fotoğrafı yüklenmesi zorunludur.")
                return redirect('cimer_detay', pk=pk)
        else:
            messages.error(request, "Bu aşamada onay işlemi yapılamaz.")

    # 3. REDDETME / REVİZYON İŞLEMLERİ
    elif action == 'reject':
        form = CimerSikayetRedForm(request.POST)
        if form.is_valid():
            if old_status == 'CONTROL':
                is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
                is_part_manager = profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta.userprofile.parent_manager == user
                is_admin = user.is_superuser or user.is_staff

                if not (is_site_manager or is_part_manager or is_admin):
                    return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")

                new_status = 'IN_PROGRESS'
                rejection_reason = form.cleaned_data['rejection_reason']
                sikayet.durum = new_status
                sikayet.kapanis_notu = ''
                sikayet.save()
                # Görselleri temizle
                sikayet.onarim_gorselleri.all().delete()
                sikayet.kontrol_gorselleri.all().delete()
                messages.success(request, "CİMER şikayeti reddedildi ve düzeltilmesi için ustaya geri gönderildi.")
            else:
                messages.error(request, "Bu aşamada red işlemi yapılamaz.")
        else:
            messages.error(request, "Red gerekçesi yazılması zorunludur.")
            return redirect('cimer_detay', pk=pk)

    # 4. ŞANTİYE ŞEFİ VEYA ADMİN DOĞRUDAN KAPATMA (Bypass)
    elif action == 'direct_close':
        if old_status not in ['OPEN', 'IN_PROGRESS']:
            return HttpResponseForbidden("Sadece Açık veya Usta İşlemindeki CİMER şikayetleri doğrudan kapatılabilir.")

        is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
        is_admin = user.is_superuser or user.is_staff

        if not (is_site_manager or is_admin):
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok. Sadece Şantiye Şefi veya Yönetici doğrudan kapatabilir.")

        new_status = 'CLOSED'
        sikayet.durum = new_status
        sikayet.approved_by = user
        sikayet.save()
        rejection_reason = "Şikayet Şantiye Şefi tarafından doğrudan onaylandı ve kapatıldı (Bypass)."
        messages.success(request, "CİMER şikayeti doğrudan onaylandı ve kapatıldı.")

    else:
        return HttpResponseForbidden("Geçersiz işlem.")

    # Log kaydı oluştur
    if new_status != old_status:
        CimerSikayetGecmisi.objects.create(
            defect=sikayet,
            old_status=old_status,
            new_status=new_status,
            changed_by=user,
            rejection_reason=rejection_reason
        )
        # İş kapandıysa, bildirimi yapan kurum yetkilisine olumlu sonuç bildirimi
        if new_status == 'CLOSED':
            _bildir_sonuc(sikayet, olumlu=True)

    return redirect('cimer_detay', pk=pk)


# CİMER Şikayet Tutanak Çıktı Görünümü
class CimerSikayetTutanakView(LoginRequiredMixin, DetailView):
    model = CimerSikayet
    template_name = 'cimer_tutanak.html'
    context_object_name = 'sikayet'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        
        sikayet = self.get_object()
        user = request.user
        profile = user.userprofile
        
        # Sadece Çözüldü/Kapatıldı durumundaki şikayetler için tutanak alınabilir!
        if sikayet.durum != 'CLOSED':
            return HttpResponseForbidden("Tutanak çıktısı alabilmek için şikayetin Çözüldü/Kapatıldı durumunda olması gerekir.")

        # Şantiye izolasyonu
        if not can_access_record(user, sikayet):
            return HttpResponseForbidden("Bu şikayetin tutanağını görmeye yetkiniz yok.")

        # Yetki kontrolü
        is_authorized = (
            user.is_superuser or
            user.is_staff or
            profile.can_view_all_defects or
            (profile.role and profile.role.name == 'Şantiye Şefi') or
            (profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta.userprofile.parent_manager == user) or
            sikayet.atanan_usta == user or
            sikayet.bildiren_sef == user
        )
        if not is_authorized:
            return HttpResponseForbidden("Bu şikayetin tutanağını görmeye yetkiniz yok.")
        return super().dispatch(request, *args, **kwargs)


# --- ŞANTİYE YÖNETİMİ MODÜLÜ (Sadece Yönetici) ---

class SantiyeListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    model = Santiye
    template_name = 'santiye_listesi.html'
    context_object_name = 'santiyeler'

    def get_queryset(self):
        santiyeler = list(Santiye.objects.all().prefetch_related('sefler'))
        # Listede personel sayısını göster (çoklu atama + birincil + şeflik birleşimi)
        for s in santiyeler:
            s.personel_sayisi = santiye_calisanlari(s).filter(is_active=True).count()
        return santiyeler


class SantiyeEkleView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    model = Santiye
    form_class = SantiyeForm
    template_name = 'santiye_formu.html'
    success_url = reverse_lazy('santiye_listesi')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"'{self.object.name}' şantiyesi başarıyla oluşturuldu.")
        return response


class SantiyeDuzenleView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = Santiye
    form_class = SantiyeForm
    template_name = 'santiye_formu.html'
    success_url = reverse_lazy('santiye_listesi')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"'{self.object.name}' şantiyesi başarıyla güncellendi.")
        return response


# --- ŞANTİYE DETAY: PERSONEL LİSTESİ + TEK TUŞLA ATAMA (SADECE ADMIN) ---

# Personelin şantiye detayında hangi başlık altında listeleneceği (sıra önemli)
PERSONEL_GRUP_SIRASI = [
    ('Şantiye Şefi', 'fa-user-tie'),
    ('Kısım Şefi', 'fa-user-gear'),
    ('Taşeron Usta', 'fa-screwdriver-wrench'),
    ('Personel', 'fa-helmet-safety'),
    ('Diğer Personel', 'fa-user'),
]


def _grup_adi(user, sef_ids):
    """Kişinin şantiye detayında görüneceği başlık."""
    if user.id in sef_ids:
        return 'Şantiye Şefi'
    prof = getattr(user, 'userprofile', None)
    rol = prof.role.name if (prof and prof.role) else ''
    for baslik, _ in PERSONEL_GRUP_SIRASI:
        if rol == baslik:
            return baslik
    return 'Diğer Personel'


class SantiyeDetayView(LoginRequiredMixin, AdminRequiredMixin, DetailView):
    """Şantiyenin personel kartı: rol başlıklarına göre gruplu liste (ad, telefon,
    e-posta, kısım şefi, mesai durumu) + mevcut personeli tek tuşla bu şantiyeye atama."""
    model = Santiye
    template_name = 'santiye_detay.html'
    context_object_name = 'santiye'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        santiye = self.object
        sef_ids = set(santiye.sefler.values_list('id', flat=True))
        mesaideki_ids = set(Puantaj.objects.filter(durum='ACTIVE').values_list('usta_id', flat=True))

        calisanlar = santiye_calisanlari(santiye).filter(is_active=True).select_related(
            'userprofile__role', 'userprofile__parent_manager', 'userprofile__santiye'
        )

        # Bu şantiyedeki süreli atamalar (kişi id -> AtamaSuresi)
        sureler = {a.user_id: a for a in AtamaSuresi.objects.filter(santiye=santiye)}

        gruplar = {baslik: [] for baslik, _ in PERSONEL_GRUP_SIRASI}
        for u in calisanlar:
            prof = getattr(u, 'userprofile', None)
            diger = prof.diger_santiyeler(santiye) if prof else []
            gruplar[_grup_adi(u, sef_ids)].append({
                'user': u,
                'ad': u.get_full_name() or u.username,
                'telefon': (prof.telefon if prof else '') or '',
                'email': u.email or '',
                'rol': prof.role.name if (prof and prof.role) else 'Tanımsız',
                'kisim_sefi': (prof.parent_manager.get_full_name() or prof.parent_manager.username)
                              if (prof and prof.parent_manager) else '',
                'birincil': bool(prof and prof.santiye_id == santiye.id),
                'diger_santiyeler': diger,
                'mesaide': u.id in mesaideki_ids,
                'sure': sureler.get(u.id),
            })

        ctx['gruplar'] = [
            {'baslik': baslik, 'ikon': ikon, 'kisiler': sorted(gruplar[baslik], key=lambda k: k['ad'])}
            for baslik, ikon in PERSONEL_GRUP_SIRASI
        ]
        ctx['toplam_kisi'] = calisanlar.count()
        ctx['mesaideki_sayi'] = sum(1 for u in calisanlar if u.id in mesaideki_ids)

        # Atanabilecek kişiler: bu şantiyede olmayan aktif personel (başka şantiyede çalışıyor olabilir)
        adaylar = []
        mevcut_ids = set(calisanlar.values_list('id', flat=True))
        aday_qs = (User.objects.filter(is_active=True, is_superuser=False, is_staff=False)
                   .exclude(id__in=mevcut_ids)
                   .select_related('userprofile__role')
                   .order_by('first_name', 'username'))
        for u in aday_qs:
            prof = getattr(u, 'userprofile', None)
            mevcut_santiyeler = prof.diger_santiyeler(santiye) if prof else []
            adaylar.append({
                'user': u,
                'ad': u.get_full_name() or u.username,
                'rol': prof.role.name if (prof and prof.role) else 'Tanımsız',
                'telefon': (prof.telefon if prof else '') or '',
                'mevcut_santiyeler': mevcut_santiyeler,
            })
        ctx['adaylar'] = adaylar
        return ctx


@login_required
def santiye_personel_ata(request, pk):
    """Mevcut bir personeli (başka şantiyede çalışıyor olsa bile) bu şantiyeye ek olarak atar.
    Yeni hesap açılmaz; kişi eski şantiyesinden kopmaz.
    İsteğe bağlı 'bitis_tarihi' verilirse görev süreli olur — süre dolunca yönetici onayına düşer."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    santiye = get_object_or_404(Santiye, pk=pk)
    if request.method != 'POST':
        return redirect('santiye_detay', pk=pk)

    kisi = get_object_or_404(User, pk=request.POST.get('user_id'), is_active=True)
    prof, _ = UserProfile.objects.get_or_create(user=kisi)
    ad = kisi.get_full_name() or kisi.username

    if santiye.id in prof.santiye_ids:
        messages.info(request, f"{ad} zaten '{santiye.name}' şantiyesinde çalışıyor.")
        return redirect('santiye_detay', pk=pk)

    prof.santiyeler.add(santiye)
    # Hiç birincil şantiyesi yoksa bu şantiye birincil olsun
    if not prof.santiye_id:
        prof.santiye = santiye
        prof.save(update_fields=['santiye'])
    # Rolü Şantiye Şefi ise şantiyenin şef listesine de eklenir
    if prof.role and prof.role.name == 'Şantiye Şefi':
        santiye.sefler.add(kisi)

    # İsteğe bağlı görev bitiş tarihi
    sure_notu = ''
    bitis = _tarih_ayikla(request.POST.get('bitis_tarihi'))
    if bitis:
        AtamaSuresi.objects.update_or_create(
            user=kisi, santiye=santiye,
            defaults={'bitis_tarihi': bitis, 'bildirildi': False, 'olusturan': request.user},
        )
        sure_notu = f" Görev bitiş tarihi: {bitis:%d.%m.%Y}."

    bildirim_gonder(
        kisi,
        f"'{santiye.name}' şantiyesine atandınız." + (f" Görev bitişi: {bitis:%d.%m.%Y}" if bitis else ""),
        reverse('dashboard'),
        'GENEL',
    )
    messages.success(request, f"{ad} '{santiye.name}' şantiyesine atandı.{sure_notu}")
    return redirect('santiye_detay', pk=pk)


# --- ATAMA SÜRESİ: SÜRE DOLUNCA YÖNETİCİ ONAYI ---

def _tarih_ayikla(metin):
    """'2026-09-30' -> date. Geçersizse None."""
    if not metin:
        return None
    try:
        return datetime.strptime(metin.strip(), '%Y-%m-%d').date()
    except (ValueError, AttributeError):
        return None


def suresi_dolan_atamalar():
    """Bitiş tarihi geçmiş, hâlâ kaldırılmamış atamalar."""
    return (AtamaSuresi.objects
            .filter(bitis_tarihi__lt=timezone.localdate(), user__is_active=True)
            .select_related('user', 'user__userprofile__role', 'santiye'))


def suresi_dolanlari_bildir():
    """Süresi yeni dolan atamalar için yöneticilere bir kez bildirim gönderir.
    Kişi otomatik çıkarılmaz — yalnızca yönetici onayına düşer."""
    yeni = suresi_dolan_atamalar().filter(bildirildi=False)
    if not yeni.exists():
        return 0
    yoneticiler = list(_admin_kullanicilar())
    url = reverse('atama_sureleri')
    for atama in yeni:
        ad = atama.user.get_full_name() or atama.user.username
        bildirim_gonder_coklu(
            yoneticiler,
            f"{ad} kişisinin '{atama.santiye.name}' şantiyesindeki görev süresi doldu. Onayınız bekleniyor.",
            url, 'GENEL',
        )
    return yeni.update(bildirildi=True)


class AtamaSureleriView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    """Süresi dolan atamalar: yönetici kaldırır, uzatır ya da süresiz yapar."""
    template_name = 'atama_sureleri.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        suresi_dolanlari_bildir()

        ctx['dolanlar'] = list(suresi_dolan_atamalar())
        # Yaklaşan bitişler (30 gün içinde) — bilgi amaçlı
        bugun = timezone.localdate()
        ctx['yaklasanlar'] = list(
            AtamaSuresi.objects
            .filter(bitis_tarihi__gte=bugun, bitis_tarihi__lte=bugun + timedelta(days=30), user__is_active=True)
            .select_related('user', 'santiye')
        )
        ctx['bugun'] = bugun
        return ctx


@login_required
def atama_suresi_islem(request, pk):
    """Süresi dolan atama için yönetici kararı: kaldır / uzat / süresiz yap."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    atama = get_object_or_404(AtamaSuresi, pk=pk)
    if request.method != 'POST':
        return redirect('atama_sureleri')

    islem = request.POST.get('islem')
    kisi, santiye = atama.user, atama.santiye
    ad = kisi.get_full_name() or kisi.username
    prof, _ = UserProfile.objects.get_or_create(user=kisi)

    if islem == 'kaldir':
        # Kişiyi bu şantiyeden çıkar (hesabı silinmez, diğer şantiyelerinde kalır)
        prof.santiyeler.remove(santiye)
        santiye.sefler.remove(kisi)
        if prof.santiye_id == santiye.id:
            kalan = Santiye.objects.filter(id__in=prof.santiye_ids).exclude(id=santiye.id).first()
            prof.santiye = kalan
            prof.save(update_fields=['santiye'])
        atama.delete()
        bildirim_gonder(kisi, f"'{santiye.name}' şantiyesindeki göreviniz sona erdi.", reverse('dashboard'), 'GENEL')
        messages.success(request, f"{ad}, süresi dolduğu için '{santiye.name}' şantiyesinden çıkarıldı. Hesabı açık kaldı.")

    elif islem == 'uzat':
        yeni = _tarih_ayikla(request.POST.get('yeni_tarih'))
        if not yeni:
            messages.error(request, "Geçerli bir yeni bitiş tarihi seçmelisiniz.")
            return redirect('atama_sureleri')
        if yeni <= timezone.localdate():
            messages.error(request, "Yeni bitiş tarihi bugünden ileri olmalı.")
            return redirect('atama_sureleri')
        atama.bitis_tarihi = yeni
        atama.bildirildi = False
        atama.save(update_fields=['bitis_tarihi', 'bildirildi'])
        bildirim_gonder(kisi, f"'{santiye.name}' şantiyesindeki göreviniz {yeni:%d.%m.%Y} tarihine uzatıldı.",
                        reverse('dashboard'), 'GENEL')
        messages.success(request, f"{ad} için '{santiye.name}' görevi {yeni:%d.%m.%Y} tarihine uzatıldı.")

    elif islem == 'suresiz':
        atama.delete()   # süre kaydı yoksa atama süresizdir
        messages.success(request, f"{ad} için '{santiye.name}' görevi süresiz yapıldı. Şantiyede çalışmaya devam ediyor.")

    else:
        messages.error(request, "Geçersiz işlem.")

    return redirect('atama_sureleri')


@login_required
def santiye_personel_cikar(request, pk):
    """Personeli bu şantiyeden çıkarır. Hesap silinmez — kişi diğer şantiyelerinde çalışmaya devam eder."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    santiye = get_object_or_404(Santiye, pk=pk)
    if request.method != 'POST':
        return redirect('santiye_detay', pk=pk)

    kisi = get_object_or_404(User, pk=request.POST.get('user_id'))
    prof, _ = UserProfile.objects.get_or_create(user=kisi)

    prof.santiyeler.remove(santiye)
    santiye.sefler.remove(kisi)
    if prof.santiye_id == santiye.id:
        # Birincil şantiyesiydi: kalan şantiyelerden birine kaydır
        kalan = Santiye.objects.filter(id__in=prof.santiye_ids).exclude(id=santiye.id).first()
        prof.santiye = kalan
        prof.save(update_fields=['santiye'])

    ad = kisi.get_full_name() or kisi.username
    kalan_sayi = len(prof.santiye_ids)
    if kalan_sayi:
        messages.success(request, f"{ad} '{santiye.name}' şantiyesinden çıkarıldı. Diğer {kalan_sayi} şantiyesinde çalışmaya devam ediyor.")
    else:
        messages.warning(request, f"{ad} '{santiye.name}' şantiyesinden çıkarıldı. Artık hiçbir şantiyeye bağlı değil.")
    return redirect('santiye_detay', pk=pk)


# --- PUANTAJ (MESAİ / MOLA) MODÜLÜ ---

class PuantajView(LoginRequiredMixin, TemplateView):
    """Ustanın kendi mesai/mola takip ekranı (İşe Başla / Mola / Devam / Paydos)."""
    template_name = 'puantaj.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        aktif = Puantaj.objects.filter(usta=user, durum='ACTIVE').order_by('-giris').first()
        ctx['aktif'] = aktif
        ctx['acik_mola'] = aktif.acik_mola if aktif else None
        ctx['gecmis'] = Puantaj.objects.filter(usta=user).exclude(durum='ACTIVE').order_by('-giris')[:30]
        santiye = user_santiye(user)
        ctx['santiye'] = santiye
        # Şantiyenin konumu tanımlıysa işe başlamadan önce tarayıcıdan konum alınır (geofence)
        ctx['konum_gerekli'] = bool(santiye and santiye.konum_tanimli)
        return ctx


def _konum_oku(request):
    """POST'tan enlem/boylam okur. Geçerli sayı değilse (None, None) döner."""
    try:
        return float(request.POST['enlem']), float(request.POST['boylam'])
    except (KeyError, TypeError, ValueError):
        return None, None


@login_required
def puantaj_baslat(request):
    if request.method != 'POST':
        return redirect('puantaj')
    user = request.user
    if Puantaj.objects.filter(usta=user, durum='ACTIVE').exists():
        messages.error(request, "Zaten devam eden bir mesainiz var.")
        return redirect('puantaj')

    santiye = user_santiye(user)
    enlem, boylam = _konum_oku(request)

    # Geofence: şantiyenin konumu tanımlıysa yalnızca alan içinde başlanabilir.
    # Konum tanımlı değilse kısıt yok (eski akış korunur).
    if santiye and santiye.konum_tanimli:
        if enlem is None or boylam is None:
            messages.error(request, "Konumunuz alınamadı; işe başlanamadı. Telefonunuzda konum iznini "
                                    "açıp tekrar deneyin (işe yalnızca şantiyede başlayabilirsiniz).")
            return redirect('puantaj')
        if not santiye.alanda_mi(enlem, boylam):
            uzaklik = int(santiye.mesafe_metre(enlem, boylam))
            messages.error(request, f"Şantiye alanının dışındasınız (yaklaşık {uzaklik} m uzakta). "
                                    f"İşe ancak şantiyede başlayabilirsiniz.")
            return redirect('puantaj')

    Puantaj.objects.create(usta=user, santiye=santiye, giris=timezone.now(), durum='ACTIVE',
                           giris_enlem=enlem, giris_boylam=boylam)
    messages.success(request, "İşe başlama kaydedildi. İyi çalışmalar!")
    return redirect('puantaj')


@login_required
def puantaj_mola(request):
    if request.method != 'POST':
        return redirect('puantaj')
    p = Puantaj.objects.filter(usta=request.user, durum='ACTIVE').first()
    if p and not p.acik_mola:
        Mola.objects.create(puantaj=p, baslangic=timezone.now())
        messages.success(request, "Mola başladı.")
    return redirect('puantaj')


@login_required
def puantaj_devam(request):
    if request.method != 'POST':
        return redirect('puantaj')
    p = Puantaj.objects.filter(usta=request.user, durum='ACTIVE').first()
    if p and p.acik_mola:
        m = p.acik_mola
        m.bitis = timezone.now()
        m.save()
        messages.success(request, "Moladan dönüldü, çalışmaya devam.")
    return redirect('puantaj')


@login_required
def puantaj_paydos(request):
    if request.method != 'POST':
        return redirect('puantaj')
    p = Puantaj.objects.filter(usta=request.user, durum='ACTIVE').first()
    if p:
        if p.acik_mola:
            m = p.acik_mola
            m.bitis = timezone.now()
            m.save()
        p.cikis = timezone.now()
        p.durum = 'PENDING'
        p.save()
        messages.success(request, "Paydos edildi. Puantaj kaydınız şef onayına gönderildi.")
    return redirect('puantaj')


class PuantajOnayListView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    """Şef/Admin: kendi şantiye(ler)indeki puantaj kayıtlarını görür ve onaylar."""
    model = Puantaj
    template_name = 'puantaj_onay.html'
    context_object_name = 'puantajlar'
    required_permission = 'can_manage_team'

    def get_queryset(self):
        qs = Puantaj.objects.select_related('usta', 'santiye').exclude(durum='ACTIVE')
        qs = apply_santiye_scope(qs, self.request.user)
        durum = self.request.GET.get('durum')
        if durum in dict(Puantaj.DURUM_CHOICES):
            qs = qs.filter(durum=durum)
        return qs.order_by('-giris')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['active_durum'] = self.request.GET.get('durum', '')
        ctx['pending_count'] = apply_santiye_scope(Puantaj.objects.filter(durum='PENDING'), self.request.user).count()
        return ctx


def _puantaj_yetki(request, p):
    return (is_admin(request.user) or getattr(request.user.userprofile, 'can_manage_team', False)) and can_access_record(request.user, p)


@login_required
def puantaj_onayla(request, pk):
    p = get_object_or_404(Puantaj, pk=pk)
    if request.method != 'POST' or not _puantaj_yetki(request, p):
        return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
    p.durum = 'APPROVED'
    p.onaylayan = request.user
    p.save()
    messages.success(request, f"{p.usta.get_full_name() or p.usta.username} puantajı onaylandı.")
    return redirect('puantaj_onay')


@login_required
def puantaj_reddet(request, pk):
    p = get_object_or_404(Puantaj, pk=pk)
    if request.method != 'POST' or not _puantaj_yetki(request, p):
        return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
    p.durum = 'REJECTED'
    p.onaylayan = request.user
    p.aciklama = request.POST.get('aciklama', '') or p.aciklama
    p.save()
    messages.success(request, "Puantaj reddedildi.")
    return redirect('puantaj_onay')


# --- DIŞA AKTARMA (EXCEL/CSV + YAZDIRILABİLİR PDF RAPORU) ---

def _csv_response(filename, header, rows):
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    resp.write('﻿')  # Excel'in Türkçe karakterleri doğru açması için BOM
    w = csv.writer(resp, delimiter=';')
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    return resp


def _puantaj_scope(request):
    """Puantaj kapsamı: şef/admin şantiyesindekiler, usta kendi kayıtları."""
    user = request.user
    if is_admin(user) or getattr(user.userprofile, 'can_manage_team', False):
        qs = apply_santiye_scope(Puantaj.objects.all(), user)
    else:
        qs = Puantaj.objects.filter(usta=user)
    return qs.select_related('usta', 'santiye').exclude(durum='ACTIVE').order_by('-giris')


@login_required
def kusur_export_csv(request):
    if not kusur_ekranlari_gorur(request.user):
        return redirect('puantaj')
    # Rol kapsamı şart: usta, panelde göremediği işleri dosya olarak da indirememeli
    qs = gorunur_kusurlar(
        request.user, Kusur.objects.select_related('santiye', 'assigned_to', 'ada', 'blok', 'daire', 'mahal')
    ).order_by('-created_at')
    rows = [[
        k.title, k.santiye.name if k.santiye else '', k.ada.ad, k.blok.ad, f"{k.daire.ad} / {k.mahal.ad}",
        # Atama bekleyen kurum bildiriminde usta henüz yoktur
        (k.assigned_to.get_full_name() or k.assigned_to.username) if k.assigned_to else 'Atanmadı',
        k.get_status_display(), k.created_at.strftime('%d.%m.%Y %H:%M'),
    ] for k in qs]
    return _csv_response('kusurlar.csv',
                         ['Başlık', 'Şantiye', 'Ada', 'Blok', 'Daire/Mahal', 'Atanan Usta', 'Durum', 'Oluşturulma'],
                         rows)


@login_required
def puantaj_export_csv(request):
    qs = _puantaj_scope(request)
    rows = [[
        (p.usta.get_full_name() or p.usta.username),
        p.santiye.name if p.santiye else '',
        p.giris.strftime('%d.%m.%Y'),
        p.giris.strftime('%H:%M'),
        p.cikis.strftime('%H:%M') if p.cikis else '-',
        p.calisma_str, p.mola_str, p.get_durum_display(),
    ] for p in qs]
    return _csv_response('puantaj.csv',
                         ['Usta', 'Şantiye', 'Tarih', 'Giriş', 'Çıkış', 'Çalışma', 'Mola', 'Durum'],
                         rows)


class KusurRaporView(LoginRequiredMixin, KusurEkraniMixin, ListView):
    """Yazdırılabilir (PDF olarak kaydedilebilir) kusur raporu."""
    template_name = 'rapor_kusur.html'
    context_object_name = 'kusurlar'

    def get_queryset(self):
        # Rol kapsamı şart: usta yalnızca kendi işlerini yazdırabilir
        return gorunur_kusurlar(
            self.request.user, Kusur.objects.select_related('santiye', 'assigned_to')
        ).order_by('-created_at')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['now'] = timezone.now()
        return ctx


class PuantajRaporView(LoginRequiredMixin, ListView):
    """Yazdırılabilir puantaj raporu."""
    template_name = 'rapor_puantaj.html'
    context_object_name = 'puantajlar'

    def get_queryset(self):
        return _puantaj_scope(self.request)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['now'] = timezone.now()
        return ctx


# --- GENEL İŞ ARŞİVİ (TAMAMLANMIŞ İŞLER) ---

def _arsiv_filtreleri(request, ada_haric=False):
    """Arşiv ekranının ortak kapsamı ve filtreleri.
    Kapsam: admin tümünü, şef kendi şantiyelerini, usta kendi işlerini görür.

    `ada_haric=True` ada filtresini ATLAR — ada açılır listesini kurarken
    kullanılır. Liste ada filtresi uygulanmış kümeden türetilseydi, kullanıcı
    bir ada seçtiği anda listede yalnız o ada kalır ve başka adaya geçemezdi.
    """
    user = request.user

    # Rol + şantiye kapsamı tek merkezden; arşiv yalnızca tamamlanmış işleri gösterir
    kusur_qs = gorunur_kusurlar(user, Kusur.objects.filter(status='CLOSED'))
    cimer_qs = gorunur_cimerler(user, CimerSikayet.objects.filter(durum='CLOSED'))

    secilebilir = secilebilir_santiyeler(user)
    f = {
        'santiye': request.GET.get('santiye', ''),
        'ada': request.GET.get('ada', ''),
        'usta': request.GET.get('usta', ''),
        'tur': request.GET.get('tur', ''),
        'bas': request.GET.get('bas', ''),
        'bit': request.GET.get('bit', ''),
    }

    if f['santiye'].isdigit() and secilebilir.filter(id=f['santiye']).exists():
        kusur_qs = kusur_qs.filter(santiye_id=f['santiye'])
        cimer_qs = cimer_qs.filter(santiye_id=f['santiye'])
    if f['ada'] and not ada_haric:
        # Ada KİMLİĞİ ile süzülür: aynı adlı adalar farklı şantiyelerde
        # bulunabilir ve ada adına göre süzmek onları birleştirir
        # (bkz. _ada_secenekleri). Sayısal olmayan değer eski kaydedilmiş
        # bağlantılardan gelir; o yol çalışmaya devam eder.
        if f['ada'].isdigit():
            kusur_qs = kusur_qs.filter(ada_id=f['ada'])
            cimer_qs = cimer_qs.filter(ada_id=f['ada'])
        else:
            kusur_qs = kusur_qs.filter(ada__ad=f['ada'])
            cimer_qs = cimer_qs.filter(ada__ad=f['ada'])
    if f['usta'].isdigit():
        kusur_qs = kusur_qs.filter(assigned_to_id=f['usta'])
        cimer_qs = cimer_qs.filter(atanan_usta_id=f['usta'])

    bas = _tarih_ayikla(f['bas'])
    bit = _tarih_ayikla(f['bit'])
    if bas:
        kusur_qs = kusur_qs.filter(updated_at__date__gte=bas)
        cimer_qs = cimer_qs.filter(created_at__date__gte=bas)
    if bit:
        kusur_qs = kusur_qs.filter(updated_at__date__lte=bit)
        cimer_qs = cimer_qs.filter(created_at__date__lte=bit)

    if f['tur'] == 'KUSUR':
        cimer_qs = cimer_qs.none()
    elif f['tur'] == 'CIMER':
        kusur_qs = kusur_qs.none()

    kusur_qs = kusur_qs.select_related('santiye', 'assigned_to', 'approved_by').order_by('-updated_at')
    cimer_qs = cimer_qs.select_related('santiye', 'atanan_usta', 'approved_by').order_by('-created_at')
    return kusur_qs, cimer_qs, f, secilebilir


def _arsiv_kalemi_kusur(k):
    return {
        'tur': 'Kusur',
        'baslik': k.title,
        'santiye': k.santiye.name if k.santiye else '—',
        'ada': k.ada.ad,
        'konum': k.location,
        'yapan': (k.assigned_to.get_full_name() or k.assigned_to.username) if k.assigned_to else '—',
        'onaylayan': (k.approved_by.get_full_name() or k.approved_by.username) if k.approved_by else '—',
        'acilis': k.created_at,
        'kapanis': k.updated_at,
        'aciklama': k.description,
        'obj': k,
    }


def _arsiv_kalemi_cimer(c):
    return {
        'tur': 'CİMER',
        'baslik': c.baslik,
        'santiye': c.santiye.name if c.santiye else '—',
        'ada': c.ada.ad,
        'konum': c.location,
        'yapan': (c.atanan_usta.get_full_name() or c.atanan_usta.username) if c.atanan_usta else '—',
        'onaylayan': (c.approved_by.get_full_name() or c.approved_by.username) if c.approved_by else '—',
        'acilis': c.created_at,
        'kapanis': c.created_at,
        'aciklama': c.detay,
        'obj': c,
    }


def _arsiv_kalemleri(kusur_qs, cimer_qs):
    """Kusur ve CİMER kayıtlarını ortak bir listede birleştirir (tarihe göre).

    SAYFALANMAZ — çağıranı Excel/PDF dışa aktarımı ve yazdırma ekranıdır, hepsi
    kümenin TAMAMINI ister. Ekranda listeleme için `_birlesik_sayfa` kullanılır.
    """
    kalemler = ([_arsiv_kalemi_kusur(k) for k in kusur_qs]
                + [_arsiv_kalemi_cimer(c) for c in cimer_qs])
    kalemler.sort(key=lambda x: x['kapanis'], reverse=True)
    return kalemler


class IsArsiviView(LoginRequiredMixin, KusurEkraniMixin, TemplateView):
    """Tamamlanmış işlerin arşivi: kapatılmış kusurlar + çözülmüş CİMER şikayetleri."""
    template_name = 'is_arsivi.html'

    #: Yazdırma sürümü bunu False yapar — kâğıda basılan liste bölünmemeli.
    sayfalanir = True

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        kusur_qs, cimer_qs, f, secilebilir = _arsiv_filtreleri(self.request)

        if self.sayfalanir:
            sayfa_kalemleri, sayfa_no, toplam, sayfa_sayisi = _birlesik_sayfa(
                kusur_qs, cimer_qs, _sayfa_no(self.request), 'updated_at', 'created_at')
            kalemler = [
                _arsiv_kalemi_kusur(n) if isinstance(n, Kusur) else _arsiv_kalemi_cimer(n)
                for n, _tarih in sayfa_kalemleri
            ]
            ctx['sayfa_no'] = sayfa_no
            ctx['sayfa_sayisi'] = sayfa_sayisi
            ctx['toplam_kayit'] = toplam
            ctx['sayfa_baglantisi'] = _sayfa_baglantisi(self.request)
        else:
            kalemler = _arsiv_kalemleri(kusur_qs, cimer_qs)
            toplam = len(kalemler)

        ctx['kalemler'] = kalemler
        # SAYAÇLAR VE FİLTRE LİSTELERİ KÜMENİN TAMAMINDAN gelir, sayfadan değil.
        # Sayfadan hesaplanırsa kullanıcı "3 kayıt" görür ama arşivde 3.000 vardır;
        # ada/usta açılır listeleri de yalnızca o sayfadakileri gösterirdi, yani
        # filtreyle ulaşılabilir veri sayfaya göre değişirdi.
        ctx['toplam'] = toplam
        ctx['kusur_sayisi'] = kusur_qs.count()
        ctx['cimer_sayisi'] = cimer_qs.count()
        ctx['filtre'] = f
        ctx['santiye_list'] = secilebilir
        # (id, etiket) çiftleri — filtre ada kimliğiyle çalışır (bkz. _ada_secenekleri).
        # Kapsam: filtre UYGULANMIŞ queryset'ten değil, ada filtresiz kümeden
        # türetilmeli ki kullanıcı bir ada seçtikten sonra diğerlerine geçebilsin.
        ada_kusur_qs, ada_cimer_qs, _f2, _s2 = _arsiv_filtreleri(self.request, ada_haric=True)
        ctx['ada_list'] = _ada_secenekleri(ada_kusur_qs, ada_cimer_qs)[0]
        # Filtre listesi: arşivde işi görünen kişiler
        ctx['usta_list'] = sorted(
            User.objects.filter(
                Q(assigned_kusurlar__in=kusur_qs) | Q(assigned_cimer_sikayetleri__in=cimer_qs)
            ).distinct(),
            key=lambda u: (u.get_full_name() or u.username),
        )
        ctx['sorgu'] = self.request.GET.urlencode()
        ctx['now'] = timezone.now()
        return ctx


class IsArsiviYazdirView(IsArsiviView):
    """Arşivin yazdırılabilir (temiz) sürümü. Kâğıda TÜM kayıtlar basılır."""
    template_name = 'is_arsivi_yazdir.html'
    sayfalanir = False


@login_required
def is_arsivi_excel(request):
    if not kusur_ekranlari_gorur(request.user):
        return redirect('puantaj')
    kusur_qs, cimer_qs, f, _ = _arsiv_filtreleri(request)
    kalemler = _arsiv_kalemleri(kusur_qs, cimer_qs)
    satirlar = [[
        k['tur'], k['baslik'], k['santiye'], k['ada'], k['konum'], k['yapan'], k['onaylayan'],
        k['acilis'].strftime('%d.%m.%Y'), k['kapanis'].strftime('%d.%m.%Y'), k['aciklama'],
    ] for k in kalemler]

    return xlsx_response('is_arsivi.xlsx', [
        ('İş Arşivi',
         ['Tür', 'Başlık', 'Şantiye', 'Ada', 'Konum', 'İşi Yapan', 'Onaylayan', 'Açılış', 'Kapanış', 'Açıklama'],
         satirlar),
    ])


@login_required
def is_arsivi_pdf(request):
    if not kusur_ekranlari_gorur(request.user):
        return redirect('puantaj')
    kusur_qs, cimer_qs, f, _ = _arsiv_filtreleri(request)
    kalemler = _arsiv_kalemleri(kusur_qs, cimer_qs)
    kusur_sayisi = sum(1 for k in kalemler if k['tur'] == 'Kusur')
    cimer_sayisi = len(kalemler) - kusur_sayisi

    # Aktif filtreleri okunur biçimde yaz
    notlar = []
    if f['santiye'].isdigit():
        st = Santiye.objects.filter(id=f['santiye']).first()
        if st:
            notlar.append(f"Şantiye: {st.name}")
    if f['ada']:
        notlar.append(f"Ada: {f['ada']}")
    if f['usta'].isdigit():
        u = User.objects.filter(id=f['usta']).first()
        if u:
            notlar.append(f"İşi Yapan: {u.get_full_name() or u.username}")
    if f['tur']:
        notlar.append(f"Tür: {f['tur']}")
    if f['bas'] or f['bit']:
        notlar.append(f"Tarih: {f['bas'] or '...'} — {f['bit'] or '...'}")

    s = pdf_stilleri()
    akis = [
        Paragraph("TAMAMLANMIŞ İŞLER ARŞİVİ", s['baslik']),
        Paragraph(f"{'  ·  '.join(notlar) if notlar else 'Tüm kayıtlar'}  ·  "
                  f"Rapor tarihi: {timezone.now():%d.%m.%Y %H:%M}", s['altbaslik']),
        ozet_kartlari([
            ('Toplam Kayıt', len(kalemler)),
            ('Kapatılan Kusur', kusur_sayisi),
            ('Çözülen CİMER', cimer_sayisi),
        ]),
        Spacer(1, 6 * mm),
    ]

    if kalemler:
        satirlar = [[
            k['tur'], k['baslik'], k['santiye'], k['konum'], k['yapan'],
            k['kapanis'].strftime('%d.%m.%Y'),
        ] for k in kalemler]
        akis.append(pdf_tablosu(
            ['Tür', 'İş Başlığı', 'Şantiye', 'Konum', 'İşi Yapan', 'Kapanış'],
            satirlar,
            genislikler=[16 * mm, 42 * mm, 26 * mm, 38 * mm, 28 * mm, 20 * mm],
        ))
    else:
        akis.append(Paragraph("Seçilen ölçütlere uyan tamamlanmış iş bulunmuyor.", s['metin']))

    akis += [Spacer(1, 10 * mm), imza_alani(('Hazırlayan', 'Şantiye Şefi', 'Onaylayan'))]

    return pdf_response('is_arsivi.pdf', akis,
                        baslik='Tamamlanmış İşler Arşivi',
                        altbilgi='Şantiye Takip · İş Arşivi')


# --- BİLDİRİM (UYGULAMA İÇİ 🔔) MODÜLÜ ---

class BildirimListView(LoginRequiredMixin, ListView):
    """Kullanıcının tüm bildirimlerini listeler."""
    model = Bildirim
    template_name = 'bildirim_listesi.html'
    context_object_name = 'bildirimler'
    paginate_by = 50

    def get_queryset(self):
        return Bildirim.objects.filter(alici=self.request.user)


@login_required
def bildirim_ac(request, pk):
    """Bildirimi okundu işaretler ve bağlı olduğu kayda yönlendirir."""
    b = get_object_or_404(Bildirim, pk=pk, alici=request.user)
    if not b.okundu:
        b.okundu = True
        b.save(update_fields=['okundu'])
    return redirect(b.url or 'dashboard')


@login_required
def bildirim_tumunu_oku(request):
    """Kullanıcının tüm okunmamış bildirimlerini okundu yapar."""
    if request.method == 'POST':
        Bildirim.objects.filter(alici=request.user, okundu=False).update(okundu=True)
        messages.success(request, "Tüm bildirimler okundu olarak işaretlendi.")
    return redirect('bildirim_listesi')


@login_required
def bildirim_sayisi_json(request):
    """Okunmamış bildirim sayısını JSON döner (üst bar zilinin otomatik yenilenmesi için)."""
    sayi = Bildirim.objects.filter(alici=request.user, okundu=False).count()
    return JsonResponse({'okunmamis': sayi})


# --- WEB PUSH ABONELİĞİ (uygulama kapalıyken bildirim) ---

@login_required
def push_abone_ol(request):
    """Tarayıcının push aboneliğini O AN girişli kullanıcıya bağlar.

    `endpoint` benzersizdir (cihaza özgü): aynı endpoint başka kullanıcıya kayıtlıysa
    update_or_create onu şimdiki kullanıcıya DEVREDER. Böylece bir cihazda hesap değişince
    bildirim her zaman girişli kişiye gider (admin test için hesap değiştirdiğinde kritik)."""
    if request.method != 'POST':
        return HttpResponseForbidden()
    try:
        veri = json.loads(request.body.decode('utf-8'))
        endpoint = veri['endpoint']
        p256dh = veri['keys']['p256dh']
        auth = veri['keys']['auth']
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'ok': False, 'hata': 'Geçersiz abonelik verisi'}, status=400)
    from .models import PushAbonelik
    # Bu abonelik her sayfa yüklemesinde POST edilir; hiçbir şey değişmediyse (aynı
    # kullanıcı + aynı anahtarlar) YAZMA yapma — gereksiz DB kilidi baskısını önler.
    mevcut = PushAbonelik.objects.filter(endpoint=endpoint).first()
    if mevcut and mevcut.user_id == request.user.id and mevcut.p256dh == p256dh and mevcut.auth == auth:
        return JsonResponse({'ok': True, 'degisiklik': False})
    PushAbonelik.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            'user': request.user,
            'p256dh': p256dh,
            'auth': auth,
            'tarayici': request.META.get('HTTP_USER_AGENT', '')[:200],
        },
    )
    return JsonResponse({'ok': True})


@login_required
def push_abonelik_iptal(request):
    """Aboneliği siler (kullanıcı bildirimi kapatınca ya da çıkış yaparken).
    Endpoint kime kayıtlıysa onu siler — logout'ta bu cihaza artık push gitmez."""
    if request.method != 'POST':
        return HttpResponseForbidden()
    try:
        endpoint = json.loads(request.body.decode('utf-8')).get('endpoint', '')
    except ValueError:
        endpoint = ''
    if endpoint:
        from .models import PushAbonelik
        PushAbonelik.objects.filter(endpoint=endpoint).delete()
    return JsonResponse({'ok': True})


# --- PERSONEL DURUMU: KİM HANGİ ŞANTİYEDE (SADECE ADMIN) ---

class PersonelDurumView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    """Her şantiye altında o şantiyedeki kişileri (usta/kısım şefi/şantiye şefi/personel)
    rolleriyle listeler. Puantaj ve iş bölümü için referans ekran."""
    template_name = 'personel_durum.html'

    def _kisi(self, u, sef_ids, aktif_ids):
        prof = getattr(u, 'userprofile', None)
        if prof and prof.role:
            rol = prof.role.name
        elif u.id in sef_ids:
            rol = 'Şantiye Şefi'
        else:
            rol = 'Personel'
        kisim = None
        if prof and prof.parent_manager:
            pm = prof.parent_manager
            kisim = pm.get_full_name() or pm.username
        return {
            'ad': u.get_full_name() or u.username,
            'kullanici_adi': u.username,
            'telefon': (prof.telefon if prof else '') or '',
            'rol': rol,
            'kisim_sefi': kisim,
            'sef': u.id in sef_ids,
            'mesaide': u.id in aktif_ids,
            'aktif': u.is_active,
        }

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        aktif_ids = set(Puantaj.objects.filter(durum='ACTIVE').values_list('usta_id', flat=True))

        gruplar = []
        atanmis_ids = set()
        for st in Santiye.objects.all().prefetch_related('sefler'):
            sef_ids = set(st.sefler.values_list('id', flat=True))
            # Çoklu atama dahil: bu şantiyede çalışan herkes (ayrılanlar hariç)
            uyeler = santiye_calisanlari(st).filter(is_active=True).select_related(
                'userprofile__role', 'userprofile__parent_manager'
            )
            kisiler = []
            for u in uyeler:
                atanmis_ids.add(u.id)
                kisiler.append(self._kisi(u, sef_ids, aktif_ids))
            # Şefler önce, sonra role ve ada göre sırala
            kisiler.sort(key=lambda k: (not k['sef'], k['rol'], k['ad']))
            gruplar.append({'santiye': st, 'kisiler': kisiler, 'sayi': len(kisiler)})

        # Hiçbir şantiyeye bağlı olmayan (yönetici olmayan) kullanıcılar
        santiyesiz = []
        for u in User.objects.filter(is_superuser=False, is_staff=False, is_active=True).select_related('userprofile__role').exclude(id__in=atanmis_ids):
            santiyesiz.append(self._kisi(u, set(), aktif_ids))
        santiyesiz.sort(key=lambda k: (k['rol'], k['ad']))

        ctx['gruplar'] = gruplar
        ctx['santiyesiz'] = santiyesiz
        ctx['toplam_kisi'] = len(atanmis_ids)
        ctx['mesaideki_sayi'] = len(aktif_ids)
        return ctx


# --- İŞTEN AYRILAN PERSONEL (HESABI KAPAT + ARŞİVLE) ---

class PersonelAyrilView(LoginRequiredMixin, AdminRequiredMixin, FormView):
    """İşten ayrılan kişiyi arşive alır ve hesabını kapatır.
    Hesap SİLİNMEZ: kişinin açtığı/üstlendiği kusur, CİMER ve puantaj geçmişi korunur;
    kişi bir daha sisteme giriş yapamaz ve atama listelerinde çıkmaz."""
    form_class = PersonelAyrilForm
    template_name = 'personel_ayril.html'
    success_url = reverse_lazy('ayrilanlar')

    def dispatch(self, request, *args, **kwargs):
        self.kisi = get_object_or_404(User, pk=kwargs['pk'])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        prof = getattr(self.kisi, 'userprofile', None)
        ctx['kisi'] = self.kisi
        ctx['ad'] = self.kisi.get_full_name() or self.kisi.username
        ctx['rol'] = prof.rol_adi if prof else 'Tanımsız'
        ctx['telefon'] = (prof.telefon if prof else '') or ''
        ctx['santiyeler'] = Santiye.objects.filter(id__in=prof.santiye_ids) if prof else []
        # Sonuçlanmamış (kapatılmamış ve reddedilmemiş) işler
        ctx['acik_kusur_sayisi'] = Kusur.objects.filter(assigned_to=self.kisi).exclude(
            status__in=['CLOSED', 'TALEP_RED']).count()
        return ctx

    def form_valid(self, form):
        kisi = self.kisi
        if kisi == self.request.user:
            messages.error(self.request, "Kendi hesabınızı ayrılan personel olarak işaretleyemezsiniz.")
            return redirect('ekip_listesi')
        if not kisi.is_active:
            messages.info(self.request, "Bu hesap zaten kapalı.")
            return redirect('ayrilanlar')

        prof, _ = UserProfile.objects.get_or_create(user=kisi)
        santiye_adlari = ", ".join(Santiye.objects.filter(id__in=prof.santiye_ids).values_list('name', flat=True))

        AyrilanPersonel.objects.create(
            user=kisi,
            ad_soyad=kisi.get_full_name() or kisi.username,
            kullanici_adi=kisi.username,
            telefon=prof.telefon or '',
            email=kisi.email or '',
            rol_adi=prof.role.name if prof.role else '',
            santiyeler_str=santiye_adlari,
            neden=form.cleaned_data['neden'],
            aciklama=form.cleaned_data.get('aciklama', '') or '',
            ise_giris=kisi.date_joined,
            ayrilma_tarihi=timezone.now(),
            islemi_yapan=self.request.user,
        )

        # Açık mesaisi varsa paydos edip şef onayına düşür (süre sonsuza kadar işlemesin)
        acik = Puantaj.objects.filter(usta=kisi, durum='ACTIVE')
        for p in acik:
            Mola.objects.filter(puantaj=p, bitis__isnull=True).update(bitis=timezone.now())
            p.cikis = timezone.now()
            p.durum = 'PENDING'
            p.aciklama = (p.aciklama or '') + " [İşten ayrılma nedeniyle otomatik paydos]"
            p.save()

        # Şantiye bağlarını kopar: artık hiçbir şantiyede görünmesin
        prof.santiyeler.clear()
        prof.santiye = None
        prof.save(update_fields=['santiye'])
        for st in Santiye.objects.filter(sefler=kisi):
            st.sefler.remove(kisi)

        # Hesabı kapat: bir daha giriş yapamaz
        kisi.is_active = False
        kisi.save(update_fields=['is_active'])

        ad = kisi.get_full_name() or kisi.username
        messages.success(
            self.request,
            f"{ad} işten ayrılan personel olarak kaydedildi. Hesabı kapatıldı, artık giriş yapamaz. "
            f"Geçmiş iş kayıtları korundu."
        )
        return super().form_valid(form)


class AyrilanlarListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    """İşten ayrılan personel arşivi."""
    model = AyrilanPersonel
    template_name = 'ayrilanlar.html'
    context_object_name = 'ayrilanlar'

    def get_queryset(self):
        qs = AyrilanPersonel.objects.select_related('user', 'islemi_yapan')
        neden = self.request.GET.get('neden')
        if neden:
            qs = qs.filter(neden=neden)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['neden_secenekleri'] = AyrilanPersonel.NEDEN_CHOICES
        ctx['aktif_neden'] = self.request.GET.get('neden', '')
        ctx['toplam'] = AyrilanPersonel.objects.count()
        return ctx


@login_required
def personel_iade(request, pk):
    """İşe iade: kapatılan hesabı yeniden açar ve arşiv kaydını kaldırır.
    Şantiye ataması yapılmaz — Şantiye Yönetimi'nden yeniden atanmalıdır."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    kayit = get_object_or_404(AyrilanPersonel, pk=pk)
    if request.method != 'POST':
        return redirect('ayrilanlar')

    if not kayit.user:
        messages.error(request, "Bu kişinin hesabı artık sistemde yok, iade edilemez.")
        return redirect('ayrilanlar')

    kisi = kayit.user
    kisi.is_active = True
    kisi.save(update_fields=['is_active'])
    ad = kayit.ad_soyad
    kayit.delete()
    messages.success(
        request,
        f"{ad} işe iade edildi, hesabı yeniden açıldı. Şantiye Yönetimi'nden bir şantiyeye atamayı unutmayın."
    )
    return redirect('ekip_listesi')


# --- AYRILAN PERSONEL: EXCEL (.xlsx) VE PDF DOSYASI ---

def _dosya_adi(metin, uzanti):
    """'Ali Usta' -> 'ali_usta_ayrilma_raporu.xlsx' benzeri güvenli dosya adı."""
    temiz = ''.join(c if c.isalnum() else '_' for c in metin.lower()).strip('_')
    return f"{temiz or 'personel'}.{uzanti}"


def _ayrilan_puantajlari(kayit):
    if not kayit.user:
        return Puantaj.objects.none()
    return Puantaj.objects.filter(usta=kayit.user).select_related('santiye').prefetch_related('molalar').order_by('giris')


def _ayrilan_isleri(kayit):
    """Kişiye atanmış kusurlar + CİMER şikayetleri (yaptığı işler)."""
    if not kayit.user:
        return [], []
    kusurlar = (Kusur.objects.filter(assigned_to=kayit.user)
                .select_related('santiye', 'created_by').order_by('-created_at'))
    cimerler = (CimerSikayet.objects.filter(atanan_usta=kayit.user)
                .select_related('santiye').order_by('-created_at'))
    return kusurlar, cimerler


def _ayrilan_ozet(kayit, puantajlar, kusurlar, cimerler):
    """Çağıranlar listeleri hazır geçirir (queryset değil) — len() güvenli."""
    toplam_calisma = sum(p.toplam_calisma_dakika for p in puantajlar)
    toplam_mola = sum(p.toplam_mola_dakika for p in puantajlar)
    return {
        'gun_sayisi': len(puantajlar),
        'toplam_calisma': _sure_str(toplam_calisma),
        'toplam_mola': _sure_str(toplam_mola),
        'kapanan_is': sum(1 for k in kusurlar if k.status == 'CLOSED'),
        'acik_is': sum(1 for k in kusurlar if k.status != 'CLOSED'),
        'toplam_is': len(kusurlar) + len(cimerler),
        'cimer_sayisi': len(cimerler),
    }


@login_required
def ayrilan_excel(request, pk):
    """Ayrılan personelin künyesi + puantajı + yaptığı işler → çok sekmeli Excel."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    kayit = get_object_or_404(AyrilanPersonel, pk=pk)
    puantajlar = list(_ayrilan_puantajlari(kayit))
    kusurlar, cimerler = _ayrilan_isleri(kayit)
    kusurlar, cimerler = list(kusurlar), list(cimerler)
    ozet = _ayrilan_ozet(kayit, puantajlar, kusurlar, cimerler)

    kunye = [
        ['Ad Soyad', kayit.ad_soyad],
        ['Kullanıcı Adı', kayit.kullanici_adi],
        ['Telefon', kayit.telefon],
        ['E-posta', kayit.email],
        ['Rolü', kayit.rol_adi],
        ['Çalıştığı Şantiyeler', kayit.santiyeler_str],
        ['İşe Giriş Tarihi', kayit.ise_giris.strftime('%d.%m.%Y') if kayit.ise_giris else ''],
        ['Ayrılma Tarihi', kayit.ayrilma_tarihi.strftime('%d.%m.%Y %H:%M')],
        ['Ayrılma Nedeni', kayit.get_neden_display()],
        ['Açıklama', kayit.aciklama],
        ['İşlemi Yapan', (kayit.islemi_yapan.get_full_name() or kayit.islemi_yapan.username) if kayit.islemi_yapan else ''],
        ['', ''],
        ['ÖZET', ''],
        ['Toplam Mesai Günü', ozet['gun_sayisi']],
        ['Toplam Çalışma', ozet['toplam_calisma']],
        ['Toplam Mola', ozet['toplam_mola']],
        ['Kapatılan İş', ozet['kapanan_is']],
        ['Açık Kalan İş', ozet['acik_is']],
        ['CİMER Şikayeti', ozet['cimer_sayisi']],
    ]

    puantaj_satirlari = [[
        p.giris.strftime('%d.%m.%Y'),
        p.santiye.name if p.santiye else '',
        p.giris.strftime('%H:%M'),
        p.cikis.strftime('%H:%M') if p.cikis else '—',
        p.calisma_str,
        p.mola_str,
        p.molalar.count(),
        p.get_durum_display(),
        p.aciklama or '',
    ] for p in puantajlar]

    is_satirlari = [[
        'Kusur', k.title, k.santiye.name if k.santiye else '', k.ada.ad, k.blok.ad, f"{k.daire.ad} / {k.mahal.ad}",
        k.get_status_display(), k.created_at.strftime('%d.%m.%Y'),
        k.updated_at.strftime('%d.%m.%Y'), k.description,
    ] for k in kusurlar] + [[
        'CİMER', c.baslik, c.santiye.name if c.santiye else '', c.ada.ad, c.blok.ad, f"{c.daire.ad} / {c.mahal.ad}",
        c.get_durum_display(), c.created_at.strftime('%d.%m.%Y'), '', c.detay,
    ] for c in cimerler]

    return xlsx_response(_dosya_adi(f"{kayit.ad_soyad}_ayrilma_raporu", 'xlsx'), [
        ('Künye', ['Alan', 'Değer'], kunye),
        ('Puantaj', ['Tarih', 'Şantiye', 'Giriş', 'Çıkış', 'Çalışma', 'Mola', 'Mola Sayısı', 'Durum', 'Açıklama'], puantaj_satirlari),
        ('Yaptığı İşler', ['Tür', 'Başlık', 'Şantiye', 'Ada', 'Blok', 'Daire/Mahal', 'Durum', 'Açılış', 'Son Güncelleme', 'Açıklama'], is_satirlari),
    ])


@login_required
def ayrilan_pdf(request, pk):
    """Ayrılan personelin ayrıntılı PDF dosyası: künye, özet, puantaj dökümü,
    iş dökümü (durum geçmişiyle), ayrılma gerekçesi ve imza alanı."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    kayit = get_object_or_404(AyrilanPersonel, pk=pk)
    puantajlar = list(_ayrilan_puantajlari(kayit))
    kusurlar, cimerler = _ayrilan_isleri(kayit)
    kusurlar, cimerler = list(kusurlar), list(cimerler)
    ozet = _ayrilan_ozet(kayit, puantajlar, kusurlar, cimerler)

    s = pdf_stilleri()
    akis = [
        Paragraph("AYRILAN PERSONEL RAPORU", s['baslik']),
        Paragraph(f"{kayit.ad_soyad} · {kayit.rol_adi or 'Rol tanımsız'} · "
                  f"Rapor tarihi: {timezone.now():%d.%m.%Y %H:%M}", s['altbaslik']),

        Paragraph("1. Personel Künyesi", s['bolum']),
        kunye_tablosu([
            ('Ad Soyad', kayit.ad_soyad),
            ('Kullanıcı Adı', kayit.kullanici_adi),
            ('Telefon', kayit.telefon),
            ('E-posta', kayit.email),
            ('Rolü', kayit.rol_adi),
            ('Çalıştığı Şantiyeler', kayit.santiyeler_str),
            ('İşe Giriş', kayit.ise_giris.strftime('%d.%m.%Y') if kayit.ise_giris else '—'),
            ('Ayrılma Tarihi', kayit.ayrilma_tarihi.strftime('%d.%m.%Y %H:%M')),
            ('Ayrılma Nedeni', kayit.get_neden_display()),
            ('Açıklama', kayit.aciklama or '—'),
            ('İşlemi Yapan', (kayit.islemi_yapan.get_full_name() or kayit.islemi_yapan.username)
             if kayit.islemi_yapan else '—'),
            ('Hesap Durumu', 'Kapalı — sisteme giriş yapamaz'),
        ]),

        Spacer(1, 5 * mm),
        Paragraph("2. Çalışma Özeti", s['bolum']),
        ozet_kartlari([
            ('Mesai Günü', ozet['gun_sayisi']),
            ('Toplam Çalışma', ozet['toplam_calisma']),
            ('Toplam Mola', ozet['toplam_mola']),
            ('Kapatılan İş', ozet['kapanan_is']),
            ('Açık Kalan İş', ozet['acik_is']),
        ]),
    ]

    # 3. Puantaj dökümü
    akis += [Spacer(1, 5 * mm), Paragraph("3. Puantaj Dökümü (Mesai / Mola)", s['bolum'])]
    if puantajlar:
        satirlar = [[
            p.giris.strftime('%d.%m.%Y'),
            p.santiye.name if p.santiye else '—',
            p.giris.strftime('%H:%M'),
            p.cikis.strftime('%H:%M') if p.cikis else '—',
            p.calisma_str,
            f"{p.mola_str} ({p.molalar.count()})",
            p.get_durum_display(),
        ] for p in puantajlar]
        satirlar.append(['', '', '', Paragraph('<b>TOPLAM</b>', s['hucre']),
                         Paragraph(f"<b>{ozet['toplam_calisma']}</b>", s['hucre']),
                         Paragraph(f"<b>{ozet['toplam_mola']}</b>", s['hucre']), ''])
        akis.append(pdf_tablosu(
            ['Tarih', 'Şantiye', 'Giriş', 'Çıkış', 'Çalışma', 'Mola (adet)', 'Durum'],
            satirlar,
            genislikler=[22 * mm, 32 * mm, 16 * mm, 16 * mm, 24 * mm, 30 * mm, 30 * mm],
        ))
    else:
        akis.append(Paragraph("Puantaj kaydı bulunmuyor.", s['metin']))

    # 4. İş dökümü — her işin durum geçmişiyle
    akis += [Spacer(1, 5 * mm), Paragraph("4. Yaptığı İşler (Kusur / Görev)", s['bolum'])]
    if kusurlar:
        satirlar = []
        for k in kusurlar:
            gecmis = k.history.select_related('changed_by').order_by('created_at')
            gecmis_metni = '<br/>'.join(
                f"{h.created_at:%d.%m.%Y} · {h.get_new_status_display()} "
                f"({h.changed_by.get_full_name() or h.changed_by.username})"
                for h in gecmis
            ) or '—'
            satirlar.append([
                k.title,
                k.santiye.name if k.santiye else '—',
                k.location,
                k.get_status_display(),
                k.created_at.strftime('%d.%m.%Y'),
                Paragraph(gecmis_metni, s['hucre']),
            ])
        akis.append(pdf_tablosu(
            ['İş Başlığı', 'Şantiye', 'Konum', 'Durum', 'Açılış', 'Durum Geçmişi'],
            satirlar,
            genislikler=[32 * mm, 24 * mm, 32 * mm, 22 * mm, 18 * mm, 42 * mm],
        ))
    else:
        akis.append(Paragraph("Üzerine atanmış iş kaydı bulunmuyor.", s['metin']))

    # 5. CİMER
    if cimerler:
        akis += [Spacer(1, 5 * mm), Paragraph("5. CİMER Şikayetleri", s['bolum'])]
        akis.append(pdf_tablosu(
            ['Konu', 'Şikayet No', 'Şantiye', 'Konum', 'Durum', 'Kayıt'],
            [[c.baslik, c.sikayet_no or '—', c.santiye.name if c.santiye else '—',
              c.location, c.get_durum_display(), c.created_at.strftime('%d.%m.%Y')] for c in cimerler],
            genislikler=[40 * mm, 24 * mm, 26 * mm, 34 * mm, 24 * mm, 22 * mm],
        ))

    akis += [
        Spacer(1, 6 * mm),
        Paragraph(
            "Bu belge Şantiye Takip sistemi tarafından otomatik üretilmiştir. "
            "Personelin hesabı kapatılmış olup sisteme erişimi bulunmamaktadır; "
            "geçmiş iş ve puantaj kayıtları sistemde korunmaktadır.",
            s['kucuk']),
        Spacer(1, 10 * mm),
        imza_alani(('Hazırlayan', 'Şantiye Şefi', 'Onaylayan')),
    ]

    return pdf_response(
        _dosya_adi(f"{kayit.ad_soyad}_ayrilma_raporu", 'pdf'),
        akis,
        baslik=f"Ayrılan Personel Raporu — {kayit.ad_soyad}",
        altbilgi=f"Şantiye Takip · {kayit.ad_soyad} · Ayrılma: {kayit.ayrilma_tarihi:%d.%m.%Y}",
    )


@login_required
def ayrilanlar_excel(request):
    """Tüm ayrılan personelin tek sayfalık listesi (Excel)."""
    if not is_admin(request.user):
        return HttpResponseForbidden("Bu işlem yalnızca yöneticiler içindir.")
    qs = AyrilanPersonel.objects.select_related('islemi_yapan')
    neden = request.GET.get('neden')
    if neden:
        qs = qs.filter(neden=neden)

    satirlar = [[
        a.ad_soyad, a.kullanici_adi, a.telefon, a.email, a.rol_adi, a.santiyeler_str,
        a.ise_giris.strftime('%d.%m.%Y') if a.ise_giris else '',
        a.ayrilma_tarihi.strftime('%d.%m.%Y'),
        a.get_neden_display(), a.aciklama,
        (a.islemi_yapan.get_full_name() or a.islemi_yapan.username) if a.islemi_yapan else '',
    ] for a in qs]

    return xlsx_response('ayrilan_personel_listesi.xlsx', [
        ('Ayrılan Personel',
         ['Ad Soyad', 'Kullanıcı Adı', 'Telefon', 'E-posta', 'Rolü', 'Çalıştığı Şantiyeler',
          'İşe Giriş', 'Ayrılma Tarihi', 'Ayrılma Nedeni', 'Açıklama', 'İşlemi Yapan'],
         satirlar),
    ])


# =============================================================================
# ŞANTİYE SİLME + ZORUNLU ARŞİVLEME
#
# Çok şantiye · çok veri birikince uygulama şişmesin diye şantiye tamamen
# silinebilir: kusur/CİMER/puantaj kayıtları ve tüm fotoğraf dosyaları diskten
# de temizlenir. Silme GERİ ALINAMAZ; bu yüzden önce Excel (tablosal) VE PDF
# (fotoğraflar ilgili kaydın altında gömülü) arşivi indirilmeden silme açılmaz.
# Personel hesapları silinmez (bkz. "Personel silinmez, ayrılır"): yalnızca bu
# şantiyeyle bağları koparılır.
# =============================================================================

def _santiye_kalemleri(santiye):
    """Şantiyeye bağlı tüm veriyi tek yerde toplar (arşiv + silme aynı kaynağı kullanır)."""
    kusurlar = (Kusur.objects.filter(santiye=santiye)
                .select_related('assigned_to', 'created_by', 'approved_by', 'talep_eden')
                .prefetch_related('ilk_gorseller', 'onarim_gorselleri', 'kontrol_gorselleri',
                                  'history__changed_by')
                .order_by('created_at'))
    cimerler = (CimerSikayet.objects.filter(santiye=santiye)
                .select_related('atanan_usta', 'bildiren_sef', 'approved_by', 'talep_eden')
                .prefetch_related('ilk_gorseller', 'onarim_gorselleri', 'kontrol_gorselleri',
                                  'history__changed_by')
                .order_by('created_at'))
    puantajlar = (Puantaj.objects.filter(santiye=santiye)
                  .select_related('usta', 'onaylayan').prefetch_related('molalar')
                  .order_by('giris'))
    calisanlar = santiye_calisanlari(santiye).select_related('userprofile__role').order_by('first_name', 'username')
    return kusurlar, cimerler, puantajlar, calisanlar


def _ad(user):
    return (user.get_full_name() or user.username) if user else '—'


# --- Arşiv indirme durumu (silme kilidini açan oturum bayrağı) ---

def _arsiv_durumu(request, pk):
    """Bu şantiye için oturum boyunca indirilen arşiv türleri: {'excel': True, 'pdf': True}."""
    return request.session.get('santiye_arsiv', {}).get(str(pk), {})


def _arsiv_isaretle(request, pk, tur):
    tum = request.session.get('santiye_arsiv', {})
    d = tum.get(str(pk), {})
    d[tur] = True
    tum[str(pk)] = d
    request.session['santiye_arsiv'] = tum
    request.session.modified = True


@login_required
def santiye_arsiv_excel(request, pk):
    """Silmeden önce indirilen tablosal arşiv (Kusurlar / CİMER / Puantaj / Personel)."""
    if not is_admin(request.user):
        messages.error(request, "Bu işlem yalnızca yöneticiler içindir.")
        return redirect('dashboard')
    santiye = get_object_or_404(Santiye, pk=pk)
    kusurlar, cimerler, puantajlar, calisanlar = _santiye_kalemleri(santiye)

    kusur_satirlari = [[
        k.title, k.ada.ad, k.blok.ad, f"{k.daire.ad} / {k.mahal.ad}", k.get_status_display(),
        _ad(k.assigned_to), _ad(k.created_by), _ad(k.talep_eden), _ad(k.approved_by),
        timezone.localtime(k.created_at).strftime('%d.%m.%Y'),
        timezone.localtime(k.updated_at).strftime('%d.%m.%Y'),
        k.description,
        k.ilk_gorseller.count() + k.onarim_gorselleri.count() + k.kontrol_gorselleri.count(),
    ] for k in kusurlar]

    cimer_satirlari = [[
        c.baslik, c.sikayet_no or '', c.hak_sahibi or '', c.telefon or '',
        c.ada.ad, c.location, c.get_durum_display(), _ad(c.atanan_usta), _ad(c.bildiren_sef),
        c.resmi_sure_sonu.strftime('%d.%m.%Y') if c.resmi_sure_sonu else '',
        timezone.localtime(c.created_at).strftime('%d.%m.%Y'), c.detay,
        c.ilk_gorseller.count() + c.onarim_gorselleri.count() + c.kontrol_gorselleri.count(),
    ] for c in cimerler]

    puantaj_satirlari = [[
        _ad(p.usta), timezone.localtime(p.giris).strftime('%d.%m.%Y %H:%M'),
        timezone.localtime(p.cikis).strftime('%d.%m.%Y %H:%M') if p.cikis else '—',
        p.get_durum_display(), p.calisma_str, p.mola_str, _ad(p.onaylayan), p.aciklama or '',
    ] for p in puantajlar]

    personel_satirlari = []
    for u in calisanlar:
        prof = getattr(u, 'userprofile', None)
        personel_satirlari.append([
            _ad(u), u.username, prof.role.name if (prof and prof.role) else 'Tanımsız',
            (prof.telefon if prof else '') or '', u.email or '',
            'Evet' if (prof and prof.santiye_id == santiye.id) else 'Hayır',
        ])

    _arsiv_isaretle(request, pk, 'excel')
    return xlsx_response(_dosya_adi(f"{santiye.name}_arsiv", 'xlsx'), [
        ('Kusurlar',
         ['Başlık', 'Ada', 'Blok', 'Daire/Mahal', 'Durum', 'İşi Yapan', 'Bildiren Şef',
          'Kurum Yetkilisi', 'Onaylayan', 'Açılış', 'Son Güncelleme', 'Açıklama', 'Görsel Sayısı'],
         kusur_satirlari),
        ('CİMER',
         ['Başvuru', 'Şikayet No', 'Hak Sahibi', 'Telefon', 'Ada', 'Konum', 'Durum', 'İşi Yapan',
          'Bildiren Şef', 'Resmi Süre', 'Açılış', 'Şikayet Metni', 'Görsel Sayısı'],
         cimer_satirlari),
        ('Puantaj',
         ['Usta', 'Giriş', 'Paydos', 'Durum', 'Çalışma', 'Mola', 'Onaylayan', 'Açıklama'],
         puantaj_satirlari),
        ('Personel',
         ['Ad Soyad', 'Kullanıcı Adı', 'Rol', 'Telefon', 'E-posta', 'Birincil Şantiye mi'],
         personel_satirlari),
    ])


def _gorsel_kaynaklari(kalem):
    """Bir kusur/CİMER kaydının tüm görsellerini (kaynak, altyazı) olarak sırayla verir.
    Dosyası okunamayanlar export tarafında sessizce atlanır."""
    seri = []
    for g in kalem.ilk_gorseller.all():
        seri.append((g.image, 'İlk durum'))
    # İşe başlama (1. aşama) foto kanıtları — video PDF'e gömülemez, atlanır.
    for k in kalem.baslangic_kanitlari.all():
        if k.image:
            seri.append((k.image, 'İşe başlama'))
    for g in kalem.onarim_gorselleri.all():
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


def _arsiv_kusur_akisi(kusur, s):
    """Tek kusuru: künye + durum geçmişi + ALTINDA yan yana gömülü fotoğraflar."""
    kunye = [
        ('Konum', kusur.location),
        ('Durum', kusur.get_status_display()),
        ('İşi Yapan', _ad(kusur.assigned_to)),
        ('Bildiren', _ad(kusur.created_by)),
        ('Onaylayan', _ad(kusur.approved_by)),
        ('Açılış', timezone.localtime(kusur.created_at).strftime('%d.%m.%Y %H:%M')),
        ('Açıklama', kusur.description),
    ]
    if kusur.giris_notu:
        kunye.append(('Giriş Notu', kusur.giris_notu))
    if kusur.kapanis_notu:
        kunye.append(('Kapanış Notu', kusur.kapanis_notu))
    akis = [
        Paragraph(f"KUSUR · {kusur.title}", s['bolum']),
        kunye_tablosu(kunye),
    ]
    gecmis = list(kusur.history.all())
    if gecmis:
        satirlar = [[
            timezone.localtime(h.created_at).strftime('%d.%m.%Y %H:%M'),
            f"{h.get_old_status_display()} → {h.get_new_status_display()}",
            _ad(h.changed_by), h.rejection_reason or '',
        ] for h in sorted(gecmis, key=lambda x: x.created_at)]
        akis += [Spacer(1, 2 * mm), Paragraph("Durum Geçmişi", s['metin']),
                 pdf_tablosu(['Tarih', 'Değişim', 'İşlemi Yapan', 'Gerekçe'], satirlar,
                             genislikler=[30 * mm, 55 * mm, 40 * mm, 45 * mm])]
    izgara = pdf_gorsel_izgarasi(_gorsel_kaynaklari(kusur))
    if izgara is not None:
        akis += [Spacer(1, 2 * mm), Paragraph("Fotoğraflar", s['metin']), izgara]
    akis.append(Spacer(1, 5 * mm))
    return akis


def _arsiv_cimer_akisi(cimer, s):
    """Tek CİMER şikayeti: künye + durum geçmişi + ALTINDA yan yana gömülü fotoğraflar."""
    kunye = [
        ('Şikayet No', cimer.sikayet_no or '—'),
        ('Hak Sahibi', cimer.hak_sahibi or '—'),
        ('Telefon', cimer.telefon or '—'),
        ('Konum', cimer.location),
        ('Durum', cimer.get_durum_display()),
        ('İşi Yapan', _ad(cimer.atanan_usta)),
        ('Bildiren Şef', _ad(cimer.bildiren_sef)),
        ('Resmi Süre', cimer.resmi_sure_sonu.strftime('%d.%m.%Y') if cimer.resmi_sure_sonu else '—'),
        ('Şikayet Metni', cimer.detay),
    ]
    if cimer.giris_notu:
        kunye.append(('Giriş Notu', cimer.giris_notu))
    if cimer.kapanis_notu:
        kunye.append(('Kapanış Notu', cimer.kapanis_notu))
    akis = [
        Paragraph(f"CİMER · {cimer.baslik}", s['bolum']),
        kunye_tablosu(kunye),
    ]
    gecmis = list(cimer.history.all())
    if gecmis:
        satirlar = [[
            timezone.localtime(h.created_at).strftime('%d.%m.%Y %H:%M'),
            f"{h.get_old_status_display()} → {h.get_new_status_display()}",
            _ad(h.changed_by), h.rejection_reason or '',
        ] for h in sorted(gecmis, key=lambda x: x.created_at)]
        akis += [Spacer(1, 2 * mm), Paragraph("Durum Geçmişi", s['metin']),
                 pdf_tablosu(['Tarih', 'Değişim', 'İşlemi Yapan', 'Not'], satirlar,
                             genislikler=[30 * mm, 55 * mm, 40 * mm, 45 * mm])]
    izgara = pdf_gorsel_izgarasi(_gorsel_kaynaklari(cimer))
    if izgara is not None:
        akis += [Spacer(1, 2 * mm), Paragraph("Fotoğraflar", s['metin']), izgara]
    akis.append(Spacer(1, 5 * mm))
    return akis


@login_required
def santiye_arsiv_pdf(request, pk):
    """Silmeden önceki görsel arşiv: her kusur/CİMER kaydının ALTINDA fotoğrafları gömülü."""
    if not is_admin(request.user):
        messages.error(request, "Bu işlem yalnızca yöneticiler içindir.")
        return redirect('dashboard')
    santiye = get_object_or_404(Santiye, pk=pk)
    kusurlar, cimerler, puantajlar, calisanlar = _santiye_kalemleri(santiye)

    s = pdf_stilleri()
    akis = [
        Paragraph(f"ŞANTİYE ARŞİVİ · {santiye.name}", s['baslik']),
        Paragraph(f"{santiye.address or 'Adres girilmemiş'}  ·  "
                  f"Rapor tarihi: {timezone.now():%d.%m.%Y %H:%M}", s['altbaslik']),
        ozet_kartlari([
            ('Kusur', kusurlar.count()),
            ('CİMER', cimerler.count()),
            ('Puantaj', puantajlar.count()),
            ('Personel', calisanlar.count()),
        ]),
        Spacer(1, 6 * mm),
    ]

    if kusurlar:
        akis.append(Paragraph("KUSUR KAYITLARI", s['bolum']))
        for k in kusurlar:
            akis += _arsiv_kusur_akisi(k, s)
    if cimerler:
        akis += [PageBreak() if kusurlar else Spacer(1, 2 * mm),
                 Paragraph("CİMER ŞİKAYETLERİ", s['bolum'])]
        for c in cimerler:
            akis += _arsiv_cimer_akisi(c, s)
    if not kusurlar and not cimerler:
        akis.append(Paragraph("Bu şantiyede kayıtlı kusur veya CİMER şikayeti bulunmuyor.", s['metin']))

    _arsiv_isaretle(request, pk, 'pdf')
    return pdf_response(_dosya_adi(f"{santiye.name}_arsiv", 'pdf'), akis,
                        baslik=f"Şantiye Arşivi · {santiye.name}",
                        altbilgi=f"Şantiye Takip · {santiye.name} Arşivi")


def _dosyayi_sil(alan):
    """ImageField dosyasını depolamadan (diskten) siler. Boşsa ya da dosya yoksa sessizce geçer."""
    if alan and alan.name:
        try:
            alan.delete(save=False)
        except Exception:
            pass


@login_required
def santiye_sil(request, pk):
    """Şantiyeyi ve ona bağlı tüm veriyi (fotoğraflar dahil) kalıcı olarak siler.
    Silme, Excel VE PDF arşivi indirilmeden açılmaz (oturum bayrağıyla korunur)."""
    if not is_admin(request.user):
        messages.error(request, "Bu işlem yalnızca yöneticiler içindir.")
        return redirect('dashboard')

    santiye = get_object_or_404(Santiye, pk=pk)
    kusurlar, cimerler, puantajlar, calisanlar = _santiye_kalemleri(santiye)
    durum = _arsiv_durumu(request, pk)
    arsiv_hazir = bool(durum.get('excel')) and bool(durum.get('pdf'))

    if request.method == 'POST':
        if not arsiv_hazir:
            messages.error(request, "Silmeden önce hem Excel hem de fotoğraflı PDF arşivini indirmelisiniz.")
            return redirect('santiye_sil', pk=pk)
        if request.POST.get('onay') != 'evet':
            messages.error(request, "Silme işlemini onaylamanız gerekiyor.")
            return redirect('santiye_sil', pk=pk)

        ad = santiye.name
        with transaction.atomic():
            # 1) Fotoğraf dosyalarını diskten temizle (satırlar silinince dosyalar kalırdı)
            for k in kusurlar:
                _dosyayi_sil(k.initial_image)
                _dosyayi_sil(k.completed_image)
                for g in list(k.ilk_gorseller.all()) + list(k.onarim_gorselleri.all()) + list(k.kontrol_gorselleri.all()):
                    _dosyayi_sil(g.image)
            for c in cimerler:
                for g in list(c.ilk_gorseller.all()) + list(c.onarim_gorselleri.all()) + list(c.kontrol_gorselleri.all()):
                    _dosyayi_sil(g.image)
            _dosyayi_sil(santiye.kapak)

            # 2) Personeli ayır — hesaplar SİLİNMEZ, yalnızca bu şantiyeyle bağı kopar
            for prof in UserProfile.objects.filter(santiyeler=santiye):
                prof.santiyeler.remove(santiye)
            for prof in UserProfile.objects.filter(santiye=santiye):
                prof.santiye = prof.santiyeler.exclude(id=santiye.id).first()
                prof.save(update_fields=['santiye'])

            # 3) Veri satırlarını sil (görsel/geçmiş/mola CASCADE ile gider)
            Kusur.objects.filter(santiye=santiye).delete()
            CimerSikayet.objects.filter(santiye=santiye).delete()
            Puantaj.objects.filter(santiye=santiye).delete()
            AtamaSuresi.objects.filter(santiye=santiye).delete()
            santiye.delete()

        # Oturum bayrağını temizle
        tum = request.session.get('santiye_arsiv', {})
        tum.pop(str(pk), None)
        request.session['santiye_arsiv'] = tum
        request.session.modified = True

        messages.success(request, f"'{ad}' şantiyesi ve tüm kayıtları kalıcı olarak silindi.")
        return redirect('santiye_listesi')

    return render(request, 'santiye_sil.html', {
        'santiye': santiye,
        'kusur_sayisi': kusurlar.count(),
        'cimer_sayisi': cimerler.count(),
        'puantaj_sayisi': puantajlar.count(),
        'personel_sayisi': calisanlar.count(),
        'excel_indi': bool(durum.get('excel')),
        'pdf_indi': bool(durum.get('pdf')),
        'arsiv_hazir': arsiv_hazir,
    })


# =============================================================================
# KURUM BİLDİRİMİ (TOKİ / UBM)
#
# Denetçi kurum yetkilisi tüm şantiyeleri görür ve gördüğü sorunu bildirir.
# Bildirim "Atama Bekliyor" olarak düşer; ustayı YÖNETİCİ veya ŞANTİYE ŞEFİ atar.
# Yetkili işin aşamasını "Bildirdiklerim" ekranından takip eder ve iş sonuçlanınca
# (kapatıldı = olumlu, talep reddedildi = olumsuz) bildirim alır.
# =============================================================================

class DenetciRequiredMixin(UserPassesTestMixin):
    """Yalnızca denetçi kurum rolleri (TOKİ/UBM) ve yöneticiler."""

    def test_func(self):
        return self.request.user.is_authenticated and denetci_kurum_mu(self.request.user)

    def handle_no_permission(self):
        messages.error(self.request, "Bu sayfa yalnızca kurum yetkilileri içindir.")
        return redirect('dashboard')


class KurumKusurBildirView(LoginRequiredMixin, DenetciRequiredMixin, CreateView):
    model = Kusur
    form_class = KurumKusurBildirimForm
    template_name = 'kurum_bildirim.html'
    success_url = reverse_lazy('taleplerim')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['santiye_qs'] = creatable_santiyeler(self.request.user)
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tur'] = 'kusur'
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        form.instance.talep_eden = self.request.user
        form.instance.assigned_to = None
        form.instance.status = 'PENDING_ASSIGN'
        form.instance.santiye = form.cleaned_data.get('santiye') or user_santiye(self.request.user)
        response = super().form_valid(form)

        for f in self.request.FILES.getlist('initial_image'):
            KusurIlkGorseli.objects.create(defect=self.object, image=f)

        KusurGecmisi.objects.create(
            defect=self.object,
            old_status='PENDING_ASSIGN',
            new_status='PENDING_ASSIGN',
            changed_by=self.request.user,
            rejection_reason="Kurum yetkilisi tarafından bildirildi — usta ataması bekleniyor.",
        )

        _bildir_kurum_talebi(self.object, self.request.user)
        messages.success(self.request, "Bildiriminiz yöneticiye ve şantiye şefine iletildi. Usta ataması bekleniyor.")
        return response


class KurumCimerBildirView(LoginRequiredMixin, DenetciRequiredMixin, CreateView):
    model = CimerSikayet
    form_class = KurumCimerBildirimForm
    template_name = 'kurum_bildirim.html'
    success_url = reverse_lazy('taleplerim')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['santiye_qs'] = creatable_santiyeler(self.request.user)
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tur'] = 'cimer'
        return context

    def form_valid(self, form):
        form.instance.bildiren_sef = self.request.user
        form.instance.talep_eden = self.request.user
        form.instance.atanan_usta = None
        form.instance.durum = 'PENDING_ASSIGN'
        form.instance.santiye = form.cleaned_data.get('santiye') or user_santiye(self.request.user)
        response = super().form_valid(form)

        for f in self.request.FILES.getlist('initial_image'):
            CimerSikayetIlkGorseli.objects.create(defect=self.object, image=f)

        CimerSikayetGecmisi.objects.create(
            defect=self.object,
            old_status='PENDING_ASSIGN',
            new_status='PENDING_ASSIGN',
            changed_by=self.request.user,
            rejection_reason="Kurum yetkilisi tarafından bildirildi — usta ataması bekleniyor.",
        )

        _bildir_kurum_talebi(self.object, self.request.user)
        messages.success(self.request, "CİMER bildiriminiz yöneticiye ve şantiye şefine iletildi. Usta ataması bekleniyor.")
        return response


class TaleplerimView(LoginRequiredMixin, DenetciRequiredMixin, TemplateView):
    """Kurum yetkilisinin bildirdiği işler ve güncel durumları."""
    template_name = 'taleplerim.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        kusurlar = list(
            Kusur.objects.filter(talep_eden=user).select_related('santiye', 'assigned_to')
        )
        cimerler = list(
            CimerSikayet.objects.filter(talep_eden=user).select_related('santiye', 'atanan_usta')
        )
        for k in kusurlar:
            k.is_cimer = False
        for c in cimerler:
            c.is_cimer = True
            # Şablon tek listeyi tek isimle bassın diye ortak takma adlar
            c.title = c.baslik
            c.status = c.durum
            c.assigned_to = c.atanan_usta

        isler = kusurlar + cimerler
        isler.sort(key=lambda x: x.created_at, reverse=True)

        durum = self.request.GET.get('durum')
        if durum:
            isler = [i for i in isler if i.status == durum]

        context['isler'] = isler
        context['active_durum'] = durum or 'all'
        context['bekleyen_sayi'] = sum(1 for i in isler if i.status == 'PENDING_ASSIGN')
        context['sonuclanan_sayi'] = sum(1 for i in isler if i.status in ('CLOSED', 'TALEP_RED'))
        return context


def bekleyen_talepler(user):
    """Ustası atanmamış kurum bildirimleri (kullanıcının kapsamına göre)."""
    return (
        gorunur_kusurlar(user).filter(status='PENDING_ASSIGN'),
        gorunur_cimerler(user).filter(durum='PENDING_ASSIGN'),
    )


class BekleyenTaleplerView(LoginRequiredMixin, RoleRequiredMixin, TemplateView):
    """Yönetici/şantiye şefi için atama bekleyen kurum bildirimleri kuyruğu."""
    template_name = 'bekleyen_talepler.html'
    required_permission = 'can_manage_team'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        kusur_qs, cimer_qs = bekleyen_talepler(self.request.user)

        satirlar = []
        for k in kusur_qs.select_related('santiye', 'talep_eden'):
            satirlar.append({
                'kayit': k, 'is_cimer': False, 'baslik': k.title,
                'form': TalepAtamaForm(santiye=k.santiye, prefix=f'k{k.pk}'),
            })
        for c in cimer_qs.select_related('santiye', 'talep_eden'):
            satirlar.append({
                'kayit': c, 'is_cimer': True, 'baslik': c.baslik,
                'form': TalepAtamaForm(santiye=c.santiye, prefix=f'c{c.pk}'),
            })
        satirlar.sort(key=lambda s: s['kayit'].created_at, reverse=True)

        context['satirlar'] = satirlar
        return context


def _talep_getir(user, tur, pk):
    """Atama bekleyen kaydı kapsam kontrolüyle getirir. Yetki yoksa None."""
    if tur == 'cimer':
        qs = gorunur_cimerler(user).filter(durum='PENDING_ASSIGN')
    else:
        qs = gorunur_kusurlar(user).filter(status='PENDING_ASSIGN')
    return qs.filter(pk=pk).first()


@login_required
def talep_ata(request, tur, pk):
    """Atama bekleyen kurum bildirimine usta atar -> kayıt normal akışa girer (OPEN)."""
    if request.method != 'POST':
        return redirect('bekleyen_talepler')

    profile = getattr(request.user, 'userprofile', None)
    if not (is_admin(request.user) or (profile and profile.can_manage_team)):
        return HttpResponseForbidden("Atama yapma yetkiniz yok.")

    kayit = _talep_getir(request.user, tur, pk)
    if not kayit:
        messages.error(request, "Kayıt bulunamadı veya bu kayda erişim yetkiniz yok.")
        return redirect('bekleyen_talepler')

    cimer = (tur == 'cimer')
    form = TalepAtamaForm(request.POST, santiye=kayit.santiye, prefix=f"{'c' if cimer else 'k'}{pk}")
    if not form.is_valid():
        messages.error(request, "Lütfen bu şantiyede çalışan bir usta seçin.")
        return redirect('bekleyen_talepler')

    usta = form.cleaned_data['usta']
    if cimer:
        kayit.atanan_usta = usta
        kayit.durum = 'OPEN'
        kayit.save()
        CimerSikayetGecmisi.objects.create(
            defect=kayit, old_status='PENDING_ASSIGN', new_status='OPEN',
            changed_by=request.user,
            rejection_reason=f"Kurum bildirimi {usta.get_full_name() or usta.username} ustaya atandı.",
        )
    else:
        kayit.assigned_to = usta
        kayit.status = 'OPEN'
        kayit.save()
        KusurGecmisi.objects.create(
            defect=kayit, old_status='PENDING_ASSIGN', new_status='OPEN',
            changed_by=request.user,
            rejection_reason=f"Kurum bildirimi {usta.get_full_name() or usta.username} ustaya atandı.",
        )

    _bildir_atama(kayit, request.user)
    messages.success(request, f"İş {usta.get_full_name() or usta.username} ustaya atandı.")
    return redirect('bekleyen_talepler')


@login_required
def talep_reddet(request, tur, pk):
    """Kurum bildirimini reddeder (uç durum) -> bildiren yetkiliye olumsuz sonuç bildirimi."""
    if request.method != 'POST':
        return redirect('bekleyen_talepler')

    profile = getattr(request.user, 'userprofile', None)
    if not (is_admin(request.user) or (profile and profile.can_manage_team)):
        return HttpResponseForbidden("Red yetkiniz yok.")

    kayit = _talep_getir(request.user, tur, pk)
    if not kayit:
        messages.error(request, "Kayıt bulunamadı veya bu kayda erişim yetkiniz yok.")
        return redirect('bekleyen_talepler')

    form = TalepRedForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Red nedeni zorunludur.")
        return redirect('bekleyen_talepler')

    neden = form.cleaned_data['neden']
    kayit.talep_red_nedeni = neden
    if tur == 'cimer':
        kayit.durum = 'TALEP_RED'
        kayit.save()
        CimerSikayetGecmisi.objects.create(
            defect=kayit, old_status='PENDING_ASSIGN', new_status='TALEP_RED',
            changed_by=request.user, rejection_reason=neden,
        )
    else:
        kayit.status = 'TALEP_RED'
        kayit.save()
        KusurGecmisi.objects.create(
            defect=kayit, old_status='PENDING_ASSIGN', new_status='TALEP_RED',
            changed_by=request.user, rejection_reason=neden,
        )

    _bildir_sonuc(kayit, olumlu=False, neden=neden)
    messages.success(request, "Bildirim reddedildi ve bildiren kuruma iletildi.")
    return redirect('bekleyen_talepler')

