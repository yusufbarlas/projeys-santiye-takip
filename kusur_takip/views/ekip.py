# -*- coding: utf-8 -*-
"""Ekip (kullanıcı) ve rol yönetimi.

Yetkiler rol NESNESİNDE tutulur, kodda sabit değildir: kontrolü rol adına göre
değil yetki alanına göre yaz — roller ekrandan düzenlenebiliyor."""
from django.shortcuts import get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, CreateView, UpdateView
from django.contrib import messages
from django.urls import reverse_lazy
from django.contrib.auth.models import User
from django.db.models import Q
from ..models import SantiyeRolu
from ..forms import EkipEkleForm, EkipDuzenleForm, SantiyeRoluForm

from .kapsam import RoleRequiredMixin, is_admin, visible_santiye_ids


# --- EKİP YÖNETİMİ MODÜLÜ GÖRÜNÜMLERİ ---

def yonetilebilir_kullanicilar(user):
    """Ekip LİSTESİNDE görünecek aktif hesaplar.

    Admin hepsini; Şantiye Şefi yalnızca kendi şantiye(ler)indekileri listede görür.
    Not: düzenleme/şifre sıfırlama erişimi ayrıca `can_manage_team` yetkisine ve
    "yöneticiye dokunulamaz" kuralına bağlıdır (bkz. EkipDuzenleView)."""
    qs = User.objects.filter(is_active=True).select_related('userprofile')
    if is_admin(user):
        return qs
    ids = visible_santiye_ids(user)
    if not ids:
        return qs.none()
    return qs.filter(
        Q(userprofile__santiyeler__id__in=ids)
        | Q(userprofile__santiye_id__in=ids)
        | Q(sef_santiyeler__id__in=ids)
    ).distinct()


class EkipListeleView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    model = User
    template_name = 'ekip_listesi.html'
    context_object_name = 'ekip'
    required_permission = 'can_manage_team'

    def get_queryset(self):
        # İşten ayrılanlar (devre dışı hesaplar) ekip listesinde görünmez.
        return yonetilebilir_kullanicilar(self.request.user).order_by('-date_joined')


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
