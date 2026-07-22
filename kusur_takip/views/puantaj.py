# -*- coding: utf-8 -*-
"""Puantaj (mesai / mola) takibi — kusur ve CİMER'den ayrı üçüncü iş alanı."""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView, FormView
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.utils import timezone
from ..models import Kusur, KusurGecmisi, UserProfile, SantiyeRolu, Santiye, Puantaj, Mola, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti, CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi, Bildirim, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, bildirim_gonder, bildirim_gonder_coklu, _sure_str

from .kapsam import RoleRequiredMixin, apply_santiye_scope, can_access_record, is_admin, user_santiye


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
