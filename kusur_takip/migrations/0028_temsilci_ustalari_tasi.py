# -*- coding: utf-8 -*-
"""G9 veri taşıma: mevcut tekli atamaları çoklu-usta M2M'ine kopyalar.

0027 M2M alanlarını (`atanan_ustalar`) EKLER ama boş bırakır. Bu göç, halihazırda
bir ustaya atanmış her kusur/CİMER kaydında o temsilci ustayı M2M'e de yazar; böylece
"atananlardan biri mi" testine geçen görünürlük ve durum akışı eski kayıtlarda da doğru
çalışır. Atanmamış (kurum bildirimi, PENDING_ASSIGN) kayıtlarda usta yoktur, atlanır.

Geri alınabilir: tersine çalıştırıldığında M2M temizlenir (FK `assigned_to`/`atanan_usta`
dokunulmaz, tek gerçek kaynak olarak kalır).
"""
from django.db import migrations


def temsilciyi_m2m_e_kopyala(apps, schema_editor):
    Kusur = apps.get_model('kusur_takip', 'Kusur')
    CimerSikayet = apps.get_model('kusur_takip', 'CimerSikayet')

    for kayit in Kusur.objects.filter(assigned_to__isnull=False).iterator():
        kayit.atanan_ustalar.add(kayit.assigned_to_id)
    for kayit in CimerSikayet.objects.filter(atanan_usta__isnull=False).iterator():
        kayit.atanan_ustalar.add(kayit.atanan_usta_id)


def m2m_i_temizle(apps, schema_editor):
    Kusur = apps.get_model('kusur_takip', 'Kusur')
    CimerSikayet = apps.get_model('kusur_takip', 'CimerSikayet')
    for kayit in Kusur.objects.iterator():
        kayit.atanan_ustalar.clear()
    for kayit in CimerSikayet.objects.iterator():
        kayit.atanan_ustalar.clear()


class Migration(migrations.Migration):

    dependencies = [
        ('kusur_takip', '0027_coklu_usta'),
    ]

    operations = [
        migrations.RunPython(temsilciyi_m2m_e_kopyala, m2m_i_temizle),
    ]
