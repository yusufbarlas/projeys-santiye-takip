"""Her şablona bildirim (🔔) verilerini enjekte eden context processor."""
from django.conf import settings
from django.utils import timezone

from .models import AtamaSuresi, Bildirim


def aktif_firma(request):
    """Panelde hangi firmada olunduğunu gösterir (kenar menüde logo altında).

    Kaynak: SubdomainFirmaMiddleware'in isteğe iliştirdiği Firma kaydı. Şablon bunu
    kendi başına sorgulayamaz — Firma yalnız 'projeys_master'da yaşar, panelin
    çalıştığı firma veritabanında böyle bir tablo yoktur.

    Çıplak alan ve yerel geliştirmede boştur; şablon o durumda hiçbir şey basmaz.
    """
    firma = getattr(request, "firma", None)
    return {"aktif_firma": firma}


def bildirimler(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    qs = Bildirim.objects.filter(alici=user)
    ctx = {
        'bildirim_okunmamis_sayisi': qs.filter(okundu=False).count(),
        'bildirim_son_liste': list(qs[:8]),
        # Web push: tarayıcı aboneliği için sunucunun VAPID public anahtarı
        'vapid_public_key': getattr(settings, 'VAPID_PUBLIC_KEY', ''),
    }
    profile = getattr(user, 'userprofile', None)
    yonetici = user.is_superuser or user.is_staff

    # Denetçi kurum yetkilisi (TOKİ/UBM): menüde "Sorun Bildir" / "Bildirdiklerim" görünür.
    # Not: denetci_kurum artık şantiye kapsamından bağımsız (TOKİ/UBM yalnızca atandığı şantiyeyi görür).
    ctx['denetci_mi'] = bool(profile and profile.denetci_kurum) and not yonetici
    # Personel yalnızca puantaj görür: kusur/CİMER/arşiv menü öğeleri gizlenir.
    ctx['kusur_ekrani_gorur'] = yonetici or bool(profile and profile.can_view_defects)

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
