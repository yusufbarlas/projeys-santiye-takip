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
    profile = getattr(user, 'userprofile', None)
    yonetici = user.is_superuser or user.is_staff

    # Denetçi kurum yetkilisi (TOKİ/UBM): menüde "Sorun Bildir" / "Bildirdiklerim" görünür
    ctx['denetci_mi'] = bool(profile and profile.can_view_all_santiyeler) and not yonetici

    # Yöneticiye: onay bekleyen (süresi dolmuş) atama sayısı — menüde rozet olarak görünür
    if yonetici:
        ctx['suresi_dolan_atama_sayisi'] = AtamaSuresi.objects.filter(
            bitis_tarihi__lt=timezone.localdate(), user__is_active=True
        ).count()

    # Yönetici + şantiye şefi: usta ataması bekleyen kurum bildirimi sayısı (menü rozeti)
    if yonetici or (profile and profile.can_manage_team):
        from .views import bekleyen_talepler  # döngüsel import olmasın diye burada
        kusur_qs, cimer_qs = bekleyen_talepler(user)
        ctx['bekleyen_talep_sayisi'] = kusur_qs.count() + cimer_qs.count()

    return ctx
