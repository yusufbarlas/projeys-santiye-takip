import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'santiye_takip.settings')
django.setup()

from django.contrib.auth.models import User

# (username, email, password, role)
users_data = [
    ('admin', 'admin@example.com', 'Santiye123!', 'superuser'),
    ('sef', 'sef@example.com', 'Santiye123!', 'SITE_MANAGER'),
    ('kisim', 'kisim@example.com', 'Santiye123!', 'SECTION_MANAGER'),
    ('usta', 'usta@example.com', 'Santiye123!', 'SUBCONTRACTOR'),
    ('toki', 'toki@example.com', 'Santiye123!', 'TOKI_AUTHORITY'),
    ('ubm', 'ubm@example.com', 'Santiye123!', 'UBM_AUTHORITY'),
]

for username, email, password, role in users_data:
    if not User.objects.filter(username=username).exists():
        if role == 'superuser':
            user = User.objects.create_superuser(username=username, email=email, password=password)
            user.first_name = "Sistem"
            user.last_name = "Yöneticisi"
            user.save()
            print(f"Süper kullanıcı '{username}' oluşturuldu.")
        else:
            user = User.objects.create_user(username=username, email=email, password=password)
            user.first_name = username.capitalize()
            user.last_name = "Yetkilisi" if role not in ['SUBCONTRACTOR', 'SECTION_MANAGER'] else ("Şefi" if role == 'SECTION_MANAGER' else "Ustası")
            user.save()
            print(f"Kullanıcı '{username}' oluşturuldu.")
    else:
        print(f"Kullanıcı '{username}' zaten mevcut.")
