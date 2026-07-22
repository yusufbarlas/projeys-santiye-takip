import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'santiye_takip.settings')
django.setup()

from django.contrib.auth.models import User
from kusur_takip.models import UserProfile, SantiyeRolu

# 1. Varsayılan Rolleri ve Yetkilerini Tanımla
roles_data = {
    'Şantiye Şefi': {
        'description': 'En üst amirdir; tüm kusurları ve ekipleri tam yetkiyle yönetir.',
        'can_view_all_defects': True,
        'can_create_defect': True,
        'can_upload_initial_image': True,
        'can_upload_completed_image': False,
        'can_approve_defect_to_waiting': False, # Şef doğrudan ustanın işini onaylayamaz, kısım şefinin incelemesi şarttır.
        'can_close_defect': True, # Kusuru kapatma (final onay) yetkisi sadece şefte vardır.
        'can_reject_defect': True, # Kusur kapatma aşamasındayken işi en başa (Açık'a) reddedebilir.
        'can_manage_team': True,
        'can_delete_defect': True,
    },
    'Kısım Şefi': {
        'description': 'Kendisine bağlı ustaları denetler; sadece kendi ustalarının kusurlarını görebilir ve yönetebilir.',
        'can_view_all_defects': False, # Sadece altındaki ustaları görebileceği için bu alan kapalıdır.
        'can_create_defect': True,
        'can_upload_initial_image': True,
        'can_upload_completed_image': False,
        'can_approve_defect_to_waiting': True, # Ustanın işini onaylayıp şantiye şefine sunabilir.
        'can_close_defect': False, # Kusuru kapatamaz, sadece üst amire gönderebilir.
        'can_reject_defect': True, # Ustanın işini reddedip tekrar Açık durumuna çekebilir.
        'can_manage_team': False,
        'can_delete_defect': False,
    },
    'Taşeron Usta': {
        'description': 'Kendisine atanan imalat eksikliklerini düzeltir ve tamamlanma resmi yükler.',
        'can_view_all_defects': False,
        'can_create_defect': False,
        'can_upload_initial_image': False,
        'can_upload_completed_image': True,
        'can_approve_defect_to_waiting': False,
        'can_close_defect': False,
        'can_reject_defect': False,
        'can_manage_team': False,
        'can_delete_defect': False,
    },
    'TOKİ Yetkilisi': {
        'description': 'Onay bekleyen kusurları inceleyip nihai kapatma onayı veya red verir.',
        'can_view_all_defects': True,
        'can_create_defect': False,
        'can_upload_initial_image': False,
        'can_upload_completed_image': False,
        'can_approve_defect_to_waiting': False,
        'can_close_defect': True,
        'can_reject_defect': True,
        'can_manage_team': False,
        'can_delete_defect': False,
    },
    'UBM Yetkilisi': {
        'description': 'Onay bekleyen kusurları inceleyip nihai kapatma onayı veya red verir.',
        'can_view_all_defects': True,
        'can_create_defect': False,
        'can_upload_initial_image': False,
        'can_upload_completed_image': False,
        'can_approve_defect_to_waiting': False,
        'can_close_defect': True,
        'can_reject_defect': True,
        'can_manage_team': False,
        'can_delete_defect': False,
    }
}

print("Dinamik şantiye rolleri oluşturuluyor...")
created_roles = {}
for name, perms in roles_data.items():
    rol, created = SantiyeRolu.objects.update_or_create(
        name=name,
        defaults={
            'description': perms['description'],
            'can_view_all_defects': perms['can_view_all_defects'],
            'can_create_defect': perms['can_create_defect'],
            'can_upload_initial_image': perms['can_upload_initial_image'],
            'can_upload_completed_image': perms['can_upload_completed_image'],
            'can_approve_defect_to_waiting': perms['can_approve_defect_to_waiting'],
            'can_close_defect': perms['can_close_defect'],
            'can_reject_defect': perms['can_reject_defect'],
            'can_manage_team': perms['can_manage_team'],
            'can_delete_defect': perms['can_delete_defect'],
        }
    )
    created_roles[name] = rol
    if created:
        print(f"-> '{name}' rolü oluşturuldu.")
    else:
        print(f"-> '{name}' rolü güncellendi.")

# 2. Mevcut Kullanıcıları Dinamik Rollere Eşle
user_mapping = {
    'admin': 'Şantiye Şefi',
    'sef': 'Şantiye Şefi',
    'kisim': 'Kısım Şefi',
    'usta': 'Taşeron Usta',
    'toki': 'TOKİ Yetkilisi',
    'ubm': 'UBM Yetkilisi',
}

print("\nMevcut kullanıcıların rolleri dinamik sisteme geçiriliyor...")
for username, role_name in user_mapping.items():
    try:
        user = User.objects.get(username=username)
        profile = user.userprofile
        profile.role = created_roles[role_name]
        profile.save()
        print(f"-> '{username}' kullanıcısı '{role_name}' rolüne başarıyla bağlandı.")
    except User.DoesNotExist:
        print(f"-> '{username}' kullanıcısı sistemde bulunamadı.")

# 3. Ustayı Kısım Şefine Zimmetle (Hiyerarşi Oluştur)
try:
    usta_user = User.objects.get(username='usta')
    kisim_user = User.objects.get(username='kisim')
    
    usta_profile = usta_user.userprofile
    usta_profile.parent_manager = kisim_user
    usta_profile.save()
    
    print("\n-> HİYERARŞİ: 'usta' kullanıcısı 'kisim' (Kısım Şefi) kullanıcısına bağlandı.")
except User.DoesNotExist:
    print("\n-> HİYERARŞİ: Kullanıcılar bulunamadığı için zimmetleme atlandı.")

print("\nRol ve yetki veritabanı geçişi tamamlandı!")
