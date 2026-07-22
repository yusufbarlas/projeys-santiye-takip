# -*- coding: utf-8 -*-
"""Uygulama içi bildirimler ve web push abonelikleri."""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, TemplateView, FormView
import json
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.http import JsonResponse
from ..models import Kusur, KusurGecmisi, UserProfile, SantiyeRolu, Santiye, Puantaj, Mola, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti, CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi, Bildirim, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, bildirim_gonder, bildirim_gonder_coklu, _sure_str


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
    from ..models import PushAbonelik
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
        from ..models import PushAbonelik
        PushAbonelik.objects.filter(endpoint=endpoint).delete()
    return JsonResponse({'ok': True})
