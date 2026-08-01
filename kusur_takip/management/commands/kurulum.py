"""Tek komutla ilk kurulum: rolleri ve (kipe göre) kullanıcıları oluşturur.

Idempotent'tir — tekrar çalıştırmak zarar vermez, var olanı atlar.

İKİ KİP VARDIR:

    python manage.py kurulum              # GELİŞTİRME: 6 rol + 7 demo kullanıcı +
                                          # demo şantiye + Ada/Blok/Daire/Mahal ağacı
    python manage.py kurulum --uretim     # ÜRETİM: 6 rol + admin/toki/ubm

Üretim kipi ``yeni_firma`` tarafından kullanılır. Gerçek bir firmaya demo kullanıcı
kurulmaz: her firmanın şefi/ustası/personeli o firmanın veritabanında YALNIZ bir kez,
firmanın kendi admin'i tarafından açılır. Aksi hâlde her firmada aynı adla ve aynı
şifreyle hesaplar olurdu ve bir firmanın ustası diğer firmanın paneline girebilirdi.

'admin', 'toki', 'ubm' bilinçli olarak her firmada AYNI ad/şifreyle kullanılır
(admin platform sahibi, toki/ubm devlet denetçisi — 30 firma için 30 ayrı şifre
ezberlenmesin diye). Bunların şifresi değişince ``sifre_guncelle`` komutuyla tüm
firma veritabanlarında birden değiştirilir.
"""
from django.conf import settings
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User

from kusur_takip.models import SantiyeRolu, UserProfile, Santiye, Ada, Blok, Daire, Mahal


ROLLER = {
    'Şantiye Şefi': dict(
        description='En üst amir; tüm kusurları ve ekipleri tam yetkiyle yönetir.',
        can_view_all_defects=True, can_create_defect=True, can_upload_initial_image=True,
        can_upload_completed_image=False, can_approve_defect_to_waiting=False,
        can_close_defect=True, can_reject_defect=True, can_manage_team=True,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=False,
        can_delete_defect=True,
        # G5: sef acilmis kaydi duzeltebilir (usta ise baslamadan once).
        can_edit_defect=True,
        # G11: şef ustayı baypas edip kaydı doğrudan kapatabilir.
        usta_yerine_tamamlayip_kapatabilir=True,
    ),
    'Kısım Şefi': dict(
        description='Kendisine bağlı ustaları denetler; sadece kendi ustalarını yönetir.',
        can_view_all_defects=False, can_create_defect=True, can_upload_initial_image=True,
        can_upload_completed_image=False, can_approve_defect_to_waiting=True,
        can_close_defect=False, can_reject_defect=True, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=False,
        can_delete_defect=False,
        # G5: kısım şefi de düzeltebilir — silemez ama düzeltebilir (ayrı yetkiler).
        can_edit_defect=True,
        # G11: kısım şefi de baypas eder ve kayıt DOĞRUDAN KAPANIR — can_close_defect
        # False olmasına rağmen. Kullanıcının 31 Tem kararı: kısım şefi ustanın yanındaysa
        # iki adım (kapat + onayla) beklemenin sahada karşılığı yok. Bu yüzden alan adı
        # "kapatabilir" içeriyor; yalnız can_close_defect'e bakan yönetici yanılır.
        usta_yerine_tamamlayip_kapatabilir=True,
    ),
    'Taşeron Usta': dict(
        description='Atanan imalat eksikliklerini düzeltir ve tamamlanma resmi yükler.',
        can_view_all_defects=False, can_create_defect=False, can_upload_initial_image=False,
        can_upload_completed_image=True, can_approve_defect_to_waiting=False,
        can_close_defect=False, can_reject_defect=False, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=False,
        can_delete_defect=False,
        can_edit_defect=False,
        # Usta zaten kendi işini yükler; "usta YERİNE" yükleme onun için anlamsız.
        usta_yerine_tamamlayip_kapatabilir=False,
    ),
    'Personel': dict(
        description='Saha personeli; YALNIZCA puantaj girer. Kusur/CİMER ekranlarını görmez '
                    '(can_view_defects=False). Kontrol/onay yetkisi yoktur.',
        can_view_all_defects=False, can_create_defect=False, can_upload_initial_image=False,
        can_upload_completed_image=True, can_approve_defect_to_waiting=False,
        can_close_defect=False, can_reject_defect=False, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=False, denetci_kurum=False,
        can_delete_defect=False,
        can_edit_defect=False,
        usta_yerine_tamamlayip_kapatabilir=False,
    ),
    # Denetçi kurumlar: YALNIZCA atandıkları şantiyeleri görürler; sorun bildirirler
    # (bildirdikleri iş "Atama Bekliyor" düşer, ustayı admin/şef atar) ve
    # onay bekleyen kusurlarda nihai kapatma/red verirler.
    'TOKİ Yetkilisi': dict(
        description='Denetçi kurum yetkilisi: atandığı şantiyeleri görür, sorun bildirir, '
                    'onay bekleyen kusurlarda nihai kapatma/red verir.',
        can_view_all_defects=True, can_create_defect=True, can_upload_initial_image=True,
        can_upload_completed_image=False, can_approve_defect_to_waiting=False,
        can_close_defect=True, can_reject_defect=True, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=True,
        can_delete_defect=False,
        can_edit_defect=False,
        # Denetçi kurum sahada iş yapmaz; baypas ederse KENDİ denetlediği işin
        # kanıtını kendisi üretmiş olur. Kapalı.
        usta_yerine_tamamlayip_kapatabilir=False,
    ),
    'UBM Yetkilisi': dict(
        description='Denetçi kurum yetkilisi: atandığı şantiyeleri görür, sorun bildirir, '
                    'onay bekleyen kusurlarda nihai kapatma/red verir.',
        can_view_all_defects=True, can_create_defect=True, can_upload_initial_image=True,
        can_upload_completed_image=False, can_approve_defect_to_waiting=False,
        can_close_defect=True, can_reject_defect=True, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=True,
        can_delete_defect=False,
        can_edit_defect=False,
        # Denetçi kurum sahada iş yapmaz; baypas ederse KENDİ denetlediği işin
        # kanıtını kendisi üretmiş olur. Kapalı.
        usta_yerine_tamamlayip_kapatabilir=False,
    ),
}

# (username, email, rol_adı, superuser?)
KULLANICILAR = [
    ('admin', 'admin@example.com', None, True),
    ('sef', 'sef@example.com', 'Şantiye Şefi', False),
    ('kisim', 'kisim@example.com', 'Kısım Şefi', False),
    ('usta', 'usta@example.com', 'Taşeron Usta', False),
    ('personel', 'personel@example.com', 'Personel', False),
    ('toki', 'toki@example.com', 'TOKİ Yetkilisi', False),
    ('ubm', 'ubm@example.com', 'UBM Yetkilisi', False),
]
VARSAYILAN_SIFRE = 'Santiye123!'

# Her firmada AYNI ad/şifreyle bulunan ortak hesaplar; üretim kipinde ÜÇÜ DE kurulur.
# NEDEN ÜÇÜ BİRDEN: 'toki'/'ubm' sonradan firmanın admin'ine elle açtırılırsa, denetim
# günü hesabın var olduğu ve şifresinin doğru yazıldığı garanti edilemez — ayrıca elle
# açılan hesabı ``sifre_guncelle`` bulamayınca o firmada şifre eski kalır. Firma açılır
# açılmaz denetime hazır olsun diye üçü de kurulumda oluşturulur.
# (username, email, rol_adı, superuser?) — ``sifre_guncelle`` izinli isimleri buradan alır.
ORTAK_HESAP_TANIMLARI = [
    ('admin', 'admin@example.com', None, True),
    ('toki', 'toki@example.com', 'TOKİ Yetkilisi', False),
    ('ubm', 'ubm@example.com', 'UBM Yetkilisi', False),
]
ORTAK_HESAPLAR = tuple(ad for ad, _, _, _ in ORTAK_HESAP_TANIMLARI)


def admin_sifresi():
    """Üretimde 'admin' şifresi git dışı ayardan gelir; yoksa demo şifresine düşer.

    Şifre KODA GÖMÜLMEZ: sunucuda santiye_takip/local_settings.py içindeki
    FIRMA_ADMIN_SIFRESI değerinden okunur. Böylece tüm firmalarda aynı olduğu
    garanti edilir (elle yazılmadığı için yazım hatası riski de yoktur)."""
    return getattr(settings, 'FIRMA_ADMIN_SIFRESI', '') or VARSAYILAN_SIFRE


class Command(BaseCommand):
    help = ('Rolleri ve kullanıcıları (yoksa) oluşturur. Idempotent. '
            '--uretim: roller + ortak hesaplar (admin/toki/ubm), gerçek firma için.')

    def add_arguments(self, parser):
        parser.add_argument(
            '--uretim', action='store_true',
            help="Gerçek firma kurulumu: demo kullanıcı/şantiye/konum verisi OLUŞTURULMAZ, "
                 "yalnız roller ve ortak hesaplar (admin/toki/ubm) kurulur.")

    def handle(self, *args, **options):
        if options.get('uretim'):
            return self._uretim_kurulumu()
        # 1. Roller
        roller = {}
        for ad, yetkiler in ROLLER.items():
            rol, _ = SantiyeRolu.objects.update_or_create(name=ad, defaults=yetkiler)
            roller[ad] = rol
        self.stdout.write(self.style.SUCCESS(f"{len(roller)} rol hazır."))

        # 2. Kullanıcılar
        olusan = 0
        for username, email, rol_adi, is_super in KULLANICILAR:
            if User.objects.filter(username=username).exists():
                continue
            if is_super:
                u = User.objects.create_superuser(username=username, email=email, password=VARSAYILAN_SIFRE)
            else:
                u = User.objects.create_user(username=username, email=email, password=VARSAYILAN_SIFRE)
            profile, _ = UserProfile.objects.get_or_create(user=u)
            if rol_adi:
                profile.role = roller.get(rol_adi)
                profile.save()
            olusan += 1

        # 3. Hiyerarşi (usta -> kisim), varsa
        try:
            usta = User.objects.get(username='usta')
            kisim = User.objects.get(username='kisim')
            if usta.userprofile.parent_manager_id != kisim.id:
                usta.userprofile.parent_manager = kisim
                usta.userprofile.save()
        except User.DoesNotExist:
            pass

        if olusan:
            self.stdout.write(self.style.SUCCESS(f"{olusan} demo kullanıcı oluşturuldu (şifre: {VARSAYILAN_SIFRE})."))
        else:
            self.stdout.write("Kullanıcılar zaten mevcut, atlandı.")

        # 4. Demo şantiye + konum master-data (Ada→Blok→Daire + Mahal) — cascading denemesi için.
        #    Idempotent; hepsi get_or_create. Konum artık serbest metin değil, buradan seçilir.
        demo, _ = Santiye.objects.get_or_create(name='Demo Şantiye', defaults={'address': 'Demo / Test'})
        sef_u = User.objects.filter(username='sef').first()
        if sef_u:
            demo.sefler.add(sef_u)
        # Saha kullanıcılarını demo şantiyeye bağla (birincil boşsa ata + M2M'e ekle)
        for uname in ('usta', 'kisim', 'personel', 'toki', 'ubm'):
            u = User.objects.filter(username=uname).first()
            if u:
                prof = u.userprofile
                if prof.santiye_id is None:
                    prof.santiye = demo
                    prof.save()
                prof.santiyeler.add(demo)
        # Mahaller: şantiye düzeyinde ortak oda listesi
        for m in ['Salon', 'Mutfak', 'Banyo', 'Yatak Odası', 'Antre', 'Balkon', 'WC']:
            Mahal.objects.get_or_create(santiye=demo, ad=m)
        # Ada → Blok → Daire hiyerarşisi
        for ada_ad in ['Söğüt', 'Sedir', 'Kavak', 'Ardıç']:
            ada = Ada.objects.get_or_create(santiye=demo, ad=ada_ad)[0]
            for blok_ad in ['A1', 'A2', 'B1']:
                blok = Blok.objects.get_or_create(ada=ada, ad=blok_ad)[0]
                for no in ['1', '2', '3', '4', '5']:
                    Daire.objects.get_or_create(blok=blok, ad=no)
        self.stdout.write(self.style.SUCCESS("Demo şantiye + konum master-data (Ada/Blok/Daire/Mahal) hazır."))

        self.stdout.write(self.style.SUCCESS("Kurulum tamam."))

    # ------------------------------------------------------------------
    def _uretim_kurulumu(self):
        """Gerçek firma: 6 rol + ortak hesaplar (admin/toki/ubm). Başka hiçbir şey yok.

        Firma bomboş açılır — şantiyeyi, konumları (Ada/Blok/Daire/Mahal) ve tüm
        personeli (şef/usta/personel) firmanın kendi admin'i panelden girer."""
        roller = {}
        for ad, yetkiler in ROLLER.items():
            roller[ad], _ = SantiyeRolu.objects.update_or_create(name=ad, defaults=yetkiler)
        self.stdout.write(self.style.SUCCESS(f"{len(roller)} rol hazır."))

        sifre = admin_sifresi()
        for username, email, rol_adi, is_super in ORTAK_HESAP_TANIMLARI:
            if User.objects.filter(username=username).exists():
                self.stdout.write(f"{username} zaten var, atlandı.")
                continue
            if is_super:
                u = User.objects.create_superuser(username=username, email=email, password=sifre)
            else:
                u = User.objects.create_user(username=username, email=email, password=sifre)
            profil, _ = UserProfile.objects.get_or_create(user=u)
            if rol_adi:
                profil.role = roller.get(rol_adi)
                profil.save()
            self.stdout.write(self.style.SUCCESS(f"{username} hesabi olusturuldu."))

        self.stdout.write(self.style.SUCCESS(
            "Uretim kurulumu tamam (demo veri YOK). Santiye, konumlar ve personel "
            "panelden admin tarafindan girilir."))
