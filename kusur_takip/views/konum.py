# -*- coding: utf-8 -*-
"""Ada / Blok / Daire / Mahal master-data'sı ve bağımlı açılır liste
(cascading dropdown) JSON uçları."""
import re
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView
from django.http import HttpResponseForbidden
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse
from ..models import Santiye, Ada, Blok, Daire, Mahal

from .kapsam import AdminRequiredMixin, creatable_santiyeler, is_admin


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


def dogal_anahtar(ad):
    """Doğal (insan) sıralama anahtarı. Saf metin sıralamasında daireler
    '1, 10, 11, 2, 3' diye karışır; bu anahtar sayısal parçaları sayı olarak
    karşılaştırır → '1, 2, 3, 10, 11'. Karışık adlarda da çalışır ('A10', 'Zemin').

    Her parça (tür, değer) demeti: sayılar (0, int), metinler (1, str). Böylece
    sayı ile metin asla doğrudan karşılaştırılmaz (int/str TypeError'ı önlenir);
    sayılar metinlerden önce gelir."""
    return [(0, int(p)) if p.isdigit() else (1, p.casefold())
            for p in re.split(r'(\d+)', ad or '') if p]


@login_required
def adalar_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Ada.objects.filter(santiye_id__in=ids)
    santiye_id = _int_param(request, 'santiye')
    if santiye_id:
        if santiye_id not in ids:
            return JsonResponse({'sonuclar': []})
        qs = qs.filter(santiye_id=santiye_id)
    return JsonResponse({'sonuclar': [{'id': a.id, 'ad': a.ad}
                                      for a in sorted(qs, key=lambda o: dogal_anahtar(o.ad))]})


@login_required
def mahaller_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Mahal.objects.filter(santiye_id__in=ids)
    santiye_id = _int_param(request, 'santiye')
    if santiye_id:
        if santiye_id not in ids:
            return JsonResponse({'sonuclar': []})
        qs = qs.filter(santiye_id=santiye_id)
    return JsonResponse({'sonuclar': [{'id': m.id, 'ad': m.ad}
                                      for m in sorted(qs, key=lambda o: dogal_anahtar(o.ad))]})


@login_required
def bloklar_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Blok.objects.filter(ada_id=_int_param(request, 'ada'), ada__santiye_id__in=ids)
    return JsonResponse({'sonuclar': [{'id': b.id, 'ad': b.ad}
                                      for b in sorted(qs, key=lambda o: dogal_anahtar(o.ad))]})


@login_required
def daireler_json(request):
    ids = _kapsam_santiye_ids(request.user)
    qs = Daire.objects.filter(blok_id=_int_param(request, 'blok'), blok__ada__santiye_id__in=ids)
    return JsonResponse({'sonuclar': [{'id': d.id, 'ad': d.ad}
                                      for d in sorted(qs, key=lambda o: dogal_anahtar(o.ad))]})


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
