# -*- coding: utf-8 -*-
"""Kurum bildirimi (TOKİ / UBM) ve talep akışı.

Yetkili ustasız bildirir, ustayı admin/şef atar, sonuç yetkiliye bildirim
olarak döner (PENDING_ASSIGN / TALEP_RED dalları)."""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView, FormView
from django.contrib import messages
from django.urls import reverse_lazy, reverse
from django.http import HttpResponseForbidden
from ..models import Kusur, KusurGecmisi, UserProfile, SantiyeRolu, Santiye, Puantaj, Mola, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti, CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi, Bildirim, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, bildirim_gonder, bildirim_gonder_coklu, _sure_str
from ..forms import KusurEkleForm, KusurBaslaForm, KusurTamamlaForm, KusurRedForm, EkipEkleForm, EkipDuzenleForm, SantiyeRoluForm, SantiyeForm, KusurKontrolForm, CimerSikayetEkleForm, CimerSikayetBaslaForm, CimerSikayetTamamlaForm, CimerSikayetRedForm, CimerSikayetKontrolForm, GorevAtaForm, PersonelAyrilForm, KurumKusurBildirimForm, KurumCimerBildirimForm, TalepAtamaForm, TalepRedForm

from .kapsam import DenetciRequiredMixin, RoleRequiredMixin, creatable_santiyeler, gorunur_cimerler, gorunur_kusurlar, is_admin, user_santiye
from .ortak import _bildir_atama, _bildir_kurum_talebi, _bildir_sonuc


# =============================================================================
# KURUM BİLDİRİMİ (TOKİ / UBM)
#
# Denetçi kurum yetkilisi tüm şantiyeleri görür ve gördüğü sorunu bildirir.
# Bildirim "Atama Bekliyor" olarak düşer; ustayı YÖNETİCİ veya ŞANTİYE ŞEFİ atar.
# Yetkili işin aşamasını "Bildirdiklerim" ekranından takip eder ve iş sonuçlanınca
# (kapatıldı = olumlu, talep reddedildi = olumsuz) bildirim alır.
# =============================================================================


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
