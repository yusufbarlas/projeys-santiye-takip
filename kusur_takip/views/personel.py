# -*- coding: utf-8 -*-
"""Personel durumu ve işten ayrılan personel arşivi.

Personel SİLİNMEZ, ayrılır: Kusur.assigned_to CASCADE olduğu için kullanıcıyı
gerçekten silmek onun tüm iş geçmişini yok eder."""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView, FormView
from django.contrib import messages
from django.urls import reverse_lazy, reverse
from django.http import HttpResponseForbidden
from django.contrib.auth.models import User
from django.utils import timezone
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, PageBreak
from ..models import Kusur, KusurGecmisi, UserProfile, SantiyeRolu, Santiye, Puantaj, Mola, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti, CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi, Bildirim, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, bildirim_gonder, bildirim_gonder_coklu, _sure_str
from ..export import xlsx_response, pdf_response, pdf_stilleri, pdf_tablosu, kunye_tablosu, ozet_kartlari, imza_alani, pdf_gorsel_izgarasi
from ..forms import KusurEkleForm, KusurBaslaForm, KusurTamamlaForm, KusurRedForm, EkipEkleForm, EkipDuzenleForm, SantiyeRoluForm, SantiyeForm, KusurKontrolForm, CimerSikayetEkleForm, CimerSikayetBaslaForm, CimerSikayetTamamlaForm, CimerSikayetRedForm, CimerSikayetKontrolForm, GorevAtaForm, PersonelAyrilForm, KurumKusurBildirimForm, KurumCimerBildirimForm, TalepAtamaForm, TalepRedForm

from .kapsam import AdminRequiredMixin, is_admin, santiye_calisanlari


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
