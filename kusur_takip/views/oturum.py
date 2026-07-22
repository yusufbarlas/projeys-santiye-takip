# -*- coding: utf-8 -*-
"""Giriş ve çıkış. Giriş, kaba kuvvet sınırlıdır (bkz. giris_sinirlama)."""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from .. import giris_sinirlama
from django.contrib import messages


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
