# -*- coding: utf-8 -*-
"""Ekip (kullanıcı) ve rol yönetimi.

Yetkiler rol NESNESİNDE tutulur, kodda sabit değildir: kontrolü rol adına göre
değil yetki alanına göre yaz — roller ekrandan düzenlenebiliyor."""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView, FormView
from django.contrib import messages
from django.urls import reverse_lazy, reverse
from django.contrib.auth.models import User
from django.db.models import Q, Min
from ..models import Kusur, KusurGecmisi, UserProfile, SantiyeRolu, Santiye, Puantaj, Mola, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti, CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi, Bildirim, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, bildirim_gonder, bildirim_gonder_coklu, _sure_str
from ..forms import KusurEkleForm, KusurBaslaForm, KusurTamamlaForm, KusurRedForm, EkipEkleForm, EkipDuzenleForm, SantiyeRoluForm, SantiyeForm, KusurKontrolForm, CimerSikayetEkleForm, CimerSikayetBaslaForm, CimerSikayetTamamlaForm, CimerSikayetRedForm, CimerSikayetKontrolForm, GorevAtaForm, PersonelAyrilForm, KurumKusurBildirimForm, KurumCimerBildirimForm, TalepAtamaForm, TalepRedForm

from .kapsam import RoleRequiredMixin, is_admin, visible_santiye_ids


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
