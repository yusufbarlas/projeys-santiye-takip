# -*- coding: utf-8 -*-
"""Kim neyi görür — PROJENİN EN KRİTİK KURALI, TEK MERKEZ.

Şantiye kapsamı, rol yetkileri ve tekil kayıt erişimi burada tanımlıdır.
Yeni ekran, liste, CSV/Excel/PDF/yazdırma çıktısı eklerken BURADAKİ
yardımcıları kullan. Doğrudan Kusur.objects.all() / CimerSikayet.objects.all()
üzerinden sorgu yazmak, kullanıcının panelde göremediği veriyi dosya olarak
indirebilmesine yol açar — bu daha önce yaşanmış bir güvenlik hatasıdır ve
testlerle korunmaktadır."""
from django.shortcuts import redirect
from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Q
from ..models import Kusur, Santiye, CimerSikayet


# --- ŞANTİYE KAPSAM (VERİ İZOLASYONU) YARDIMCILARI ---

def is_admin(user):
    """Yönetici mi? (Tüm şantiyeleri görür ve yönetir)"""
    return user.is_superuser or user.is_staff


def user_santiye(user):
    """Kullanıcının birincil şantiyesi (yeni kayıt/puantaj bunun üstüne açılır). Yoksa None.
    Birincil yoksa atandığı ilk şantiye, o da yoksa şeflik yaptığı ilk şantiye."""
    prof = getattr(user, 'userprofile', None)
    if prof and prof.santiye_id:
        return prof.santiye
    if prof:
        ilk = prof.santiyeler.first()
        if ilk:
            return ilk
    return user.sef_santiyeler.first() if user.is_authenticated else None


def tum_santiyeleri_gorur(user):
    """Şantiye kapsamı olmadan her şantiyeyi görebilen kullanıcı mı?
    Kural olarak yalnızca Yönetici. TOKİ/UBM artık YALNIZCA atandıkları şantiyeyi görür
    (can_view_all_santiyeler kapatıldı); denetçi olmaları can_view_all_defects/denetci_kurum
    bayraklarındandır, şantiye kapsamı değil. İleride bir denetim rolüne yeniden 'tümünü gör'
    verilmek istenirse can_view_all_santiyeler=True yeterlidir."""
    if is_admin(user):
        return True
    prof = getattr(user, 'userprofile', None)
    return bool(prof and prof.can_view_all_santiyeler)


def denetci_kurum_mu(user):
    """Denetçi kurum yetkilisi mi (TOKİ/UBM)? Kurum bildir/takip ekranlarına erişimi belirler.
    Yönetici de bu ekranlara erişebilir (geriye dönük uyumluluk)."""
    if is_admin(user):
        return True
    prof = getattr(user, 'userprofile', None)
    return bool(prof and prof.denetci_kurum)


def kusur_ekranlari_gorur(user):
    """Kusur/CİMER iş akışı ekranlarını görebilir mi?
    Personel (yalnızca puantaj) göremez — bu kişiler için tüm kusur/CİMER listeleri boş döner
    ve ilgili ekranlar puantaja yönlendirilir."""
    if is_admin(user):
        return True
    prof = getattr(user, 'userprofile', None)
    return bool(prof and prof.can_view_defects)


def visible_santiye_ids(user):
    """Kullanıcının görebileceği şantiye id'leri.
    None => tüm şantiyeler (admin/denetçi). [] => hiçbiri. Liste => bu id'ler.
    Bir kişi hem birden fazla şantiyenin şefi olabilir hem de birden fazla
    şantiyede çalışıyor olabilir (çoklu atama) — hepsinin birleşimi döner."""
    if tum_santiyeleri_gorur(user):
        return None
    ids = set(user.sef_santiyeler.values_list('id', flat=True))
    prof = getattr(user, 'userprofile', None)
    if prof:
        ids.update(prof.santiyeler.values_list('id', flat=True))
        if prof.santiye_id:
            ids.add(prof.santiye_id)
    return list(ids)


def santiye_calisanlari(santiye):
    """Bir şantiyede çalışan tüm kullanıcılar: çoklu atama + birincil şantiye + şeflik."""
    return User.objects.filter(
        Q(userprofile__santiyeler=santiye) | Q(userprofile__santiye=santiye) | Q(sef_santiyeler=santiye)
    ).distinct()


def secilebilir_santiyeler(user):
    """Kullanıcının panelde sekmeyle geçiş yapabileceği şantiyeler.
    Admin tümünü; şef/usta yalnızca çalıştığı şantiyeleri görür (veri izolasyonu korunur)."""
    ids = visible_santiye_ids(user)
    if ids is None:
        return Santiye.objects.all()
    return Santiye.objects.filter(id__in=ids)


# --- GÖRÜNÜRLÜK KURALI (TEK MERKEZ) ---
# Ekranlar, listeler, CSV/Excel/PDF çıktıları — hepsi bu iki yardımcıyı kullanır.
# Kural tek yerde tanımlı olduğu için yeni bir ekran/çıktı eklenince kapsam dışı kalamaz.
#
#   Yönetici      -> her şey
#   Şantiye Şefi  -> kendi şantiyelerinin tamamı
#   Kısım Şefi    -> kendine bağlı ustaların işleri
#   Usta/Personel -> YALNIZCA kendine atanan işler
#
# Not: Bu daha önce yalnızca ekranlarda uygulanıyordu; kusur CSV'si ve yazdırma raporu
# sadece şantiye izolasyonu yapıyordu ve usta, panelde göremediği işleri indirebiliyordu.

def _kisim_sefi_mi(profile):
    return bool(profile and profile.role and profile.role.name == 'Kısım Şefi')


def gorunur_kusurlar(user, qs=None):
    """Kullanıcının görmeye yetkili olduğu kusurlar (rol + şantiye kapsamı)."""
    qs = Kusur.objects.all() if qs is None else qs
    profile = getattr(user, 'userprofile', None)

    # Personel (yalnızca puantaj) hiçbir kusuru görmez.
    if not kusur_ekranlari_gorur(user):
        return qs.none()

    if not is_admin(user):
        if _kisim_sefi_mi(profile):
            qs = qs.filter(assigned_to__userprofile__parent_manager=user)
        elif not (profile and profile.can_view_all_defects):
            # Usta / personel: yalnızca kendi işleri. G9: bir göreve birden fazla
            # usta atanabilir; temsilci FK YA DA M2M üyeliği yeterli. M2M join
            # satır çoğaltır → distinct() ŞART (projede yaşanmış hata sınıfı).
            qs = qs.filter(Q(assigned_to=user) | Q(atanan_ustalar=user)).distinct()

    return apply_santiye_scope(qs, user)


def gorunur_cimerler(user, qs=None):
    """Kullanıcının görmeye yetkili olduğu CİMER şikayetleri (rol + şantiye kapsamı)."""
    qs = CimerSikayet.objects.all() if qs is None else qs
    profile = getattr(user, 'userprofile', None)

    # Personel (yalnızca puantaj) hiçbir CİMER şikayetini görmez.
    if not kusur_ekranlari_gorur(user):
        return qs.none()

    if not is_admin(user):
        sef = profile and profile.role and profile.role.name == 'Şantiye Şefi'
        if not (sef or (profile and profile.can_view_all_defects)):
            if _kisim_sefi_mi(profile):
                qs = qs.filter(atanan_usta__userprofile__parent_manager=user)
            else:
                # G9 ikizi: temsilci FK YA DA M2M üyeliği (bkz. gorunur_kusurlar).
                qs = qs.filter(Q(atanan_usta=user) | Q(atanan_ustalar=user)).distinct()

    return apply_santiye_scope(qs, user)


def yalnizca_kendi_isleri(user):
    """Saha çalışanı mı — yalnızca kendine atanan işleri gören usta/personel?

    Rol ADINA göre değil yetkiye göre karar verir (roller ekrandan düzenlenebilir):
    yönetici değil, "tümünü gör" yetkisi yok ve kısım şefi değilse bu kişi
    yalnızca kendi işlerini görüyordur — gorunur_kusurlar'daki "temsilci FK ya da
    M2M üyeliği" (G9) dalıyla AYNI rol koşulu, bilerek tek yerde.

    Panelin sadeleşmesi (metrik kartları, filtreler, CİMER şeridi) ve dışa
    aktarımın kapatılması bu yardımcıya bakar.
    """
    if is_admin(user):
        return False
    profile = getattr(user, 'userprofile', None)
    if not profile:
        return False
    if profile.can_view_all_defects or _kisim_sefi_mi(profile):
        return False
    return True


def disa_aktarabilir(user):
    """Excel/CSV/PDF/yazdırma çıktısı alabilir mi?

    Saha çalışanı ALAMAZ. Butonu gizlemek yetmez — gizli adres elle yazılabilir,
    bu yüzden view'ların kendisi de bu yardımcıyı çağırır (bkz. raporlar.py).
    """
    return kusur_ekranlari_gorur(user) and not yalnizca_kendi_isleri(user)


def apply_santiye_scope(qs, user):
    """Kusur/CimerSikayet/Puantaj queryset'ini kullanıcının şantiye(ler)ine göre süzer.
    Admin tümünü görür; şantiyesi olmayan kullanıcı hiçbir şey görmez."""
    ids = visible_santiye_ids(user)
    if ids is None:
        return qs
    if not ids:
        return qs.none()
    return qs.filter(santiye_id__in=ids)


def can_access_record(user, record):
    """Kullanıcı bu kayda şantiye açısından erişebilir mi?"""
    ids = visible_santiye_ids(user)
    if ids is None:
        return True
    return record.santiye_id in ids


def creatable_santiyeler(user):
    """Kullanıcının kayıt oluşturabileceği (aktif) şantiyeler."""
    ids = visible_santiye_ids(user)
    if ids is None:
        return Santiye.objects.filter(is_active=True)
    return Santiye.objects.filter(id__in=ids, is_active=True)


# Sadece Yönetici (admin) erişimi için Mixin
class AdminRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and is_admin(self.request.user)

    def handle_no_permission(self):
        messages.error(self.request, "Bu sayfa yalnızca yöneticiler içindir.")
        return redirect('dashboard')


# Rol ve Yetki Kontrolü için Custom Mixin
class RoleRequiredMixin(UserPassesTestMixin):
    allowed_roles = []
    required_permission = None

    def test_func(self):
        user = self.request.user
        if not user.is_authenticated or not hasattr(user, 'userprofile'):
            return False

        # Yönetici (admin) tüm rol korumalı sayfalara erişir
        if is_admin(user):
            return True

        profile = user.userprofile
        
        # Eğer bir yetki isteniyorsa öncelikli olarak onu sorgula
        if self.required_permission:
            return profile.has_perm(self.required_permission)
            
        # Geriye dönük uyumluluk için allowed_roles kontrolü (rol adı üzerinden)
        if self.allowed_roles:
            return profile.role and profile.role.name in self.allowed_roles
            
        return False

    def handle_no_permission(self):
        messages.error(self.request, "Bu sayfaya erişim yetkiniz bulunmamaktadır.")
        return redirect('dashboard')


# Kusur/CİMER ekranlarını personelden (yalnızca puantaj) gizler; puantaja yönlendirir.
class KusurEkraniMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and kusur_ekranlari_gorur(self.request.user)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            return redirect('puantaj')
        return redirect('login')


class DisaAktarimMixin(UserPassesTestMixin):
    """Yazdırılabilir/indirilebilir çıktı view'ları için: saha çalışanını engeller.
    Şablonda butonu gizlemek yetmez, adres elle yazılabilir (bkz. disa_aktarabilir)."""

    def test_func(self):
        return self.request.user.is_authenticated and disa_aktarabilir(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect('login')
        # Personel (yalnızca puantaj) kusur ekranlarını hiç görmez; onu panele
        # atmak KusurEkraniMixin'in sözleşmesini bozardı — puantaja gider.
        if not kusur_ekranlari_gorur(self.request.user):
            return redirect('puantaj')
        messages.error(self.request, "Dışa aktarma yetkiniz bulunmuyor.")
        return redirect('dashboard')


class DenetciRequiredMixin(UserPassesTestMixin):
    """Yalnızca denetçi kurum rolleri (TOKİ/UBM) ve yöneticiler."""

    def test_func(self):
        return self.request.user.is_authenticated and denetci_kurum_mu(self.request.user)

    def handle_no_permission(self):
        messages.error(self.request, "Bu sayfa yalnızca kurum yetkilileri içindir.")
        return redirect('dashboard')
