from django.db import migrations


def ileri(apps, schema_editor):
    """Mevcut tekil `santiye` bağlarını ve şeflikleri çoklu `santiyeler` alanına kopyalar.
    Böylece eski kayıtlar yeni çoklu-şantiye mantığında aynen görünmeye devam eder."""
    UserProfile = apps.get_model('kusur_takip', 'UserProfile')
    Santiye = apps.get_model('kusur_takip', 'Santiye')

    for prof in UserProfile.objects.all():
        ids = set()
        if prof.santiye_id:
            ids.add(prof.santiye_id)
        # Şeflik yaptığı şantiyeler de çalıştığı şantiyelerdir.
        ids.update(
            Santiye.objects.filter(sefler__id=prof.user_id).values_list('id', flat=True)
        )
        if ids:
            prof.santiyeler.add(*ids)


def geri(apps, schema_editor):
    """Geri alma: çoklu alanı boşaltır (tekil `santiye` zaten korunuyor)."""
    UserProfile = apps.get_model('kusur_takip', 'UserProfile')
    for prof in UserProfile.objects.all():
        prof.santiyeler.clear()


class Migration(migrations.Migration):

    dependencies = [
        ('kusur_takip', '0012_userprofile_santiyeler_userprofile_telefon_and_more'),
    ]

    operations = [
        migrations.RunPython(ileri, geri),
    ]
