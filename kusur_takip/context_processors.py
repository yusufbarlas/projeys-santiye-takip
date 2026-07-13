"""Her şablona bildirim (🔔) verilerini enjekte eden context processor."""
from django.utils import timezone

from .models import AtamaSuresi, Bildirim


def bildirimler(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    qs = Bildirim.objects.filter(alici=user)
    ctx = {
        'bildirim_okunmamis_sayisi': qs.filter(okundu=False).count(),
        'bildirim_son_liste': list(qs[:8]),
    }
    # Yöneticiye: onay bekleyen (süresi dolmuş) atama sayısı — menüde rozet olarak görünür
    if user.is_superuser or user.is_staff:
        ctx['suresi_dolan_atama_sayisi'] = AtamaSuresi.objects.filter(
            bitis_tarihi__lt=timezone.localdate(), user__is_active=True
        ).count()
    return ctx
