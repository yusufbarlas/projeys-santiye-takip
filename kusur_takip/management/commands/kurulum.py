"""Tek komutla ilk kurulum: rolleri ve demo kullanıcıları (yoksa) oluşturur.

Idempotent'tir — tekrar çalıştırmak zarar vermez, var olanı atlar.
    python manage.py kurulum
"""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User

from kusur_takip.models import SantiyeRolu, UserProfile


ROLLER = {
    'Şantiye Şefi': dict(
        description='En üst amir; tüm kusurları ve ekipleri tam yetkiyle yönetir.',
        can_view_all_defects=True, can_create_defect=True, can_upload_initial_image=True,
        can_upload_completed_image=False, can_approve_defect_to_waiting=False,
        can_close_defect=True, can_reject_defect=True, can_manage_team=True,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=False,
    ),
    'Kısım Şefi': dict(
        description='Kendisine bağlı ustaları denetler; sadece kendi ustalarını yönetir.',
        can_view_all_defects=False, can_create_defect=True, can_upload_initial_image=True,
        can_upload_completed_image=False, can_approve_defect_to_waiting=True,
        can_close_defect=False, can_reject_defect=True, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=False,
    ),
    'Taşeron Usta': dict(
        description='Atanan imalat eksikliklerini düzeltir ve tamamlanma resmi yükler.',
        can_view_all_defects=False, can_create_defect=False, can_upload_initial_image=False,
        can_upload_completed_image=True, can_approve_defect_to_waiting=False,
        can_close_defect=False, can_reject_defect=False, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=False,
    ),
    'Personel': dict(
        description='Saha personeli; YALNIZCA puantaj girer. Kusur/CİMER ekranlarını görmez '
                    '(can_view_defects=False). Kontrol/onay yetkisi yoktur.',
        can_view_all_defects=False, can_create_defect=False, can_upload_initial_image=False,
        can_upload_completed_image=True, can_approve_defect_to_waiting=False,
        can_close_defect=False, can_reject_defect=False, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=False, denetci_kurum=False,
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
    ),
    'UBM Yetkilisi': dict(
        description='Denetçi kurum yetkilisi: atandığı şantiyeleri görür, sorun bildirir, '
                    'onay bekleyen kusurlarda nihai kapatma/red verir.',
        can_view_all_defects=True, can_create_defect=True, can_upload_initial_image=True,
        can_upload_completed_image=False, can_approve_defect_to_waiting=False,
        can_close_defect=True, can_reject_defect=True, can_manage_team=False,
        can_view_all_santiyeler=False, can_view_defects=True, denetci_kurum=True,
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


class Command(BaseCommand):
    help = 'Rolleri ve demo kullanıcılarını (yoksa) oluşturur. Idempotent.'

    def handle(self, *args, **options):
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
        self.stdout.write(self.style.SUCCESS("Kurulum tamam."))
