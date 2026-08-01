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


def _konumu_pesinen_getir(qs):
    """Konum FK'larını ana sorguya JOIN'ler (N+1 kapatma).

    ÖLÇÜLDÜ (1 Ağu, canlı): panel 225 sorgu / 283 ms sürüyordu ve bunun 192'si
    şu dörtlüydü — sayfadaki 48 kaydın HER BİRİ için ada, blok, daire ve mahal
    ayrı ayrı sorgulanıyordu. Sebep `Kusur.location` (ikizi `CimerSikayet`):
        f"{self.ada.ad} - {self.blok.ad} Blok - Daire {self.daire.ad} - ..."
    Dört FK, kayıt başına dört gidiş-geliş.

    ⭐ Buraya konuldu, panelin sorgusuna DEĞİL: bu yardımcıdan geçen her ekran
    (panel, iş arşivi, CİMER listesi, detaylar, dışa aktarımlar) tek hamlede
    düzelsin diye. Tek tek eklenseydi biri gün gelir unutulur ve o sayfa
    sessizce yavaş kalırdı — `usta_havuzu()`'ndaki prefetch ile aynı gerekçe.

    ⚠️ Yalnız FK/OneToOne: `select_related` çoğa-çok ilişkide çalışmaz ve
    çalışsaydı satır çoğaltırdı. Bu dördü de FK olduğu için satır sayısı
    DEĞİŞMEZ; maliyeti yalnız birkaç ek sütun ve o tablolar minik (id, üst FK,
    ad). `only()/defer()` bilerek KULLANILMADI: ertelenen bir alana şablon
    sonradan dokunursa Django onu nesne başına ayrı sorguyla çeker ve tam da
    kapattığımız N+1 sessizce geri gelir.

    `count()`/`aggregate()` çağrılarında Django select_related'ı zaten
    yok sayar, o yüzden sayım yapan ekranlara ek maliyet binmez.
    """
    return qs.select_related('ada', 'blok', 'daire', 'mahal')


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

    return _konumu_pesinen_getir(apply_santiye_scope(qs, user))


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

    return _konumu_pesinen_getir(apply_santiye_scope(qs, user))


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


# --- YÜKLENEN DOSYALARIN GÖRÜNÜRLÜĞÜ (C10) ---
#
# 23 Tem'de bulundu: /media/ altındaki TÜM fotoğraf ve videolar hiçbir yetki
# kontrolünden geçmeden sunuluyordu — adresi bilen giriş bile yapmadan açabiliyordu.
# Üstelik MEDIA_ROOT tüm kiracılar için TEK olduğundan bu, firmalar arasında da
# geçerliydi.
#
# KURAL: dosyanın görünürlüğü, BAĞLI OLDUĞU KAYDIN görünürlüğüdür. Buraya ayrı bir
# yetki mantığı YAZILMAZ; yoldan sahibi kayda gidilir ve karar yine
# gorunur_kusurlar/gorunur_cimerler'e sorulur. Ayrı yazılsaydı iki kural zamanla
# ayrışır ve panelde görünmeyen bir kaydın fotoğrafı açılabilir hale gelirdi —
# bu projede tam olarak bu sınıftan bir hata yaşandı (dışa aktarım uçları).
#
# KİRACI İZOLASYONU BEDAVA GELİR: aşağıdaki sorgular aktif firma veritabanında
# çalışır (bkz. tenant.py). Başka firmanın dosyası bu DB'de bulunamaz, dolayısıyla
# erişim kendiliğinden reddedilir.

def _medya_klasoru(yol):
    """'kusurlar/baslangic/foto.jpg' -> 'kusurlar/baslangic/'"""
    return yol.rsplit('/', 1)[0] + '/' if '/' in yol else ''


def _kusur_medya_haritasi():
    """Klasör -> [(model, dosya alanı, kayıt id alanı)]. `upload_to` ile BİREBİR aynı
    olmalı; yeni bir medya alanı eklenirse buraya da eklenmelidir (test korur).

    Ayrımı sondaki '/' yapar: 'kusurlar/baslangic/' ile 'kusurlar/baslangic_kanit/'
    farklı anahtarlardır."""
    from ..models import (KusurIlkGorseli, KusurOnarimGorseli, KusurKontrolGorseli,
                          KusurBaslangicKaniti, CimerSikayetIlkGorseli,
                          CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli,
                          CimerSikayetBaslangicKaniti)
    return {
        # --- Kusur ---
        'kusurlar/baslangic/':        ('kusur', [(Kusur, 'initial_image', 'id'),
                                                 (KusurIlkGorseli, 'image', 'defect_id')]),
        'kusurlar/tamamlanan/':       ('kusur', [(Kusur, 'completed_image', 'id'),
                                                 (KusurOnarimGorseli, 'image', 'defect_id')]),
        'kusurlar/tamamlanan_video/': ('kusur', [(KusurOnarimGorseli, 'video', 'defect_id')]),
        'kusurlar/kontrol/':          ('kusur', [(KusurKontrolGorseli, 'image', 'defect_id')]),
        'kusurlar/baslangic_kanit/':  ('kusur', [(KusurBaslangicKaniti, 'image', 'defect_id')]),
        'kusurlar/baslangic_video/':  ('kusur', [(KusurBaslangicKaniti, 'video', 'defect_id')]),
        # --- CİMER (ikiz) ---
        'cimer/baslangic/':           ('cimer', [(CimerSikayetIlkGorseli, 'image', 'defect_id')]),
        'cimer/tamamlanan/':          ('cimer', [(CimerSikayetOnarimGorseli, 'image', 'defect_id')]),
        'cimer/tamamlanan_video/':    ('cimer', [(CimerSikayetOnarimGorseli, 'video', 'defect_id')]),
        'cimer/kontrol/':             ('cimer', [(CimerSikayetKontrolGorseli, 'image', 'defect_id')]),
        'cimer/baslangic_kanit/':     ('cimer', [(CimerSikayetBaslangicKaniti, 'image', 'defect_id')]),
        'cimer/baslangic_video/':     ('cimer', [(CimerSikayetBaslangicKaniti, 'video', 'defect_id')]),
    }


def medya_erisebilir(user, yol):
    """`yol` (MEDIA_ROOT'a göreli) bu kullanıcıya açık mı?

    Bilinmeyen/eşleşmeyen yol için False döner — yani varsayılan KAPALIDIR.
    Yeni bir medya alanı eklenip haritaya yazılmazsa dosya açılmaz; sessizce
    herkese açılmaktansa görünmemesi doğru olan davranıştır."""
    if not user.is_authenticated:
        return False

    # C8 TÜREVLERİ: 'turev/liste/kusurlar/baslangic/a.jpg' -> orijinali neyse
    # ONUN kuralına tabidir. Türevin ayrı bir görünürlüğü YOKTUR; küçük kopya,
    # büyüğünün göremediği kimseye gösterilmemelidir.
    #
    # Uzantı geri getirilemez (türev daima .jpg, orijinal .png olabilir), bu yüzden
    # eşleştirme uzantısız gövde + '.' ile yapılır. Sondaki NOKTA şart: 'foto.' ile
    # arayınca 'foto2.jpg' eşleşmez — noktasız bir startswith sessizce yanlış kaydın
    # yetkisini uygulardı.
    from ..gorsel import orijinal_yolu
    turev_orijinali = orijinal_yolu(yol)
    if turev_orijinali is not None:
        yol = turev_orijinali
        onek_ara = True
    else:
        onek_ara = False

    klasor = _medya_klasoru(yol)

    def _suz(model, dosya_alani):
        if onek_ara:
            koksuz = yol.rsplit('.', 1)[0] if '.' in yol else yol
            return model.objects.filter(**{dosya_alani + '__startswith': koksuz + '.'})
        return model.objects.filter(**{dosya_alani: yol})

    # 1) Kusur / CİMER medyası: kararı kaydın görünürlüğü verir.
    kayit = _kusur_medya_haritasi().get(klasor)
    if kayit:
        tur, kaynaklar = kayit
        for model, dosya_alani, id_alani in kaynaklar:
            kayit_id = _suz(model, dosya_alani).values_list(id_alani, flat=True).first()
            if kayit_id:
                gorunur = gorunur_kusurlar(user) if tur == 'kusur' else gorunur_cimerler(user)
                return gorunur.filter(pk=kayit_id).exists()
        return False

    # 2) Şantiye kapağı: o şantiyeyi görebilen görebilir.
    if klasor == 'santiyeler/kapak/':
        santiye_id = _suz(Santiye, 'kapak').values_list('id', flat=True).first()
        if not santiye_id:
            return False
        ids = visible_santiye_ids(user)
        return ids is None or santiye_id in ids

    # 3) Personel fotoğrafı: aynı firmanın giriş yapmış kullanıcısı görebilir.
    #    (Ekip listelerinde zaten birbirlerine gösteriliyor. Sorgu aktif firma
    #    veritabanında çalıştığı için başka firmanın dosyası bulunamaz.)
    if klasor == 'personel/':
        from ..models import UserProfile
        return _suz(UserProfile, 'foto').exists()

    return False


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
