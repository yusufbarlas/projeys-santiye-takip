# -*- coding: utf-8 -*-
"""Şantiye yönetimi: tanımlama, personel atama, atama süreleri,
şantiye arşivi ve silme."""
from django.shortcuts import render, get_object_or_404, redirect
from datetime import datetime, timedelta
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView, FormView
from django.contrib import messages
from django.urls import reverse_lazy, reverse
from django.http import HttpResponseForbidden
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, PageBreak
from ..models import Kusur, KusurGecmisi, UserProfile, SantiyeRolu, Santiye, Puantaj, Mola, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti, CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi, Bildirim, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, bildirim_gonder, bildirim_gonder_coklu, _sure_str
from ..export import xlsx_response, pdf_response, pdf_stilleri, pdf_tablosu, kunye_tablosu, ozet_kartlari, imza_alani, pdf_gorsel_izgarasi
from ..forms import KusurEkleForm, KusurBaslaForm, KusurTamamlaForm, KusurRedForm, EkipEkleForm, EkipDuzenleForm, SantiyeRoluForm, SantiyeForm, KusurKontrolForm, CimerSikayetEkleForm, CimerSikayetBaslaForm, CimerSikayetTamamlaForm, CimerSikayetRedForm, CimerSikayetKontrolForm, GorevAtaForm, PersonelAyrilForm, KurumKusurBildirimForm, KurumCimerBildirimForm, TalepAtamaForm, TalepRedForm

from .kapsam import AdminRequiredMixin, is_admin, santiye_calisanlari
from .ortak import _admin_kullanicilar, _tarih_ayikla
from .personel import _dosya_adi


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
