"""Rol görünürlük geçişi (Adım 1).

Mevcut veritabanındaki rolleri yeni davranışa taşır:
- Denetçi kurum rolleri (eskiden can_view_all_santiyeler=True olanlar, TOKİ/UBM):
  artık YALNIZCA atandığı şantiyeyi görür -> can_view_all_santiyeler=False,
  denetci_kurum=True (kurum bildir/takip ekranlarına erişim bu bayrakla sürer).
- Personel: yalnızca puantaj görür -> can_view_defects=False.

Geri alınırsa (reverse) eski hâle döner.
"""
from django.db import migrations


def ileri(apps, schema_editor):
    SantiyeRolu = apps.get_model('kusur_takip', 'SantiyeRolu')

    # Denetçi kurumlar: tümünü görme -> yalnızca atandığı şantiye
    for rol in SantiyeRolu.objects.filter(can_view_all_santiyeler=True):
        rol.denetci_kurum = True
        rol.can_view_all_santiyeler = False
        rol.save(update_fields=['denetci_kurum', 'can_view_all_santiyeler'])

    # Personel: yalnızca puantaj
    SantiyeRolu.objects.filter(name='Personel').update(can_view_defects=False)


def geri(apps, schema_editor):
    SantiyeRolu = apps.get_model('kusur_takip', 'SantiyeRolu')

    for rol in SantiyeRolu.objects.filter(denetci_kurum=True):
        rol.can_view_all_santiyeler = True
        rol.denetci_kurum = False
        rol.save(update_fields=['denetci_kurum', 'can_view_all_santiyeler'])

    SantiyeRolu.objects.filter(name='Personel').update(can_view_defects=True)


class Migration(migrations.Migration):

    dependencies = [
        ('kusur_takip', '0017_santiyerolu_can_view_defects_and_more'),
    ]

    operations = [
        migrations.RunPython(ileri, geri),
    ]
