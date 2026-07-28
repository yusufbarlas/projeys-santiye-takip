# -*- coding: utf-8 -*-
"""Mevcut görseller için türev üretir (C8).

Yeni yüklemelerde türevler post_save sinyaliyle kendiliğinden üretilir; bu komut
SİNYALDEN ÖNCE yüklenmiş dosyalar içindir.

>>> ORİJİNAL DOSYALARA DOKUNULMAZ. <<<
Komut yalnızca `turev/` altına YENİ dosya yazar. Hiçbir orijinali okumaktan başka
bir şey yapmaz — silmez, üzerine yazmaz, taşımaz. Kullanıcının kararı gereği
yüklenen dosya sonsuza dek olduğu gibi kalır.

Kullanım:
    python manage.py turevleri_uret --kuru      # ne yapacağını yazar, dosya yazmaz
    python manage.py turevleri_uret
    python manage.py turevleri_uret --firma intek
"""
from django.core.management.base import BaseCommand
from django.db.models import ImageField

from ...gorsel import TUREV_BOYUTLARI, turev_uret, turev_yolu


class Command(BaseCommand):
    help = "Mevcut görseller için liste/gösterim türevlerini üretir (orijinale dokunmaz)."

    def add_arguments(self, ayrıştırıcı):
        ayrıştırıcı.add_argument('--kuru', action='store_true',
                                 help='Hiçbir dosya yazma, yalnızca ne yapılacağını göster.')
        ayrıştırıcı.add_argument('--firma', default=None,
                                 help="Firma subdomain'i (çok kiracılı kurulumda).")

    def handle(self, *args, **secenekler):
        kuru = secenekler['kuru']
        firma = secenekler['firma']

        if firma:
            from ...tenant import firma_db
            with firma_db('firma_' + firma):
                self._calistir(kuru)
        else:
            self._calistir(kuru)

    def _calistir(self, kuru):
        from django.apps import apps as django_apps
        from django.core.files.storage import default_storage

        toplam = uretilen = atlanan = eksik = 0

        for model in django_apps.get_app_config('kusur_takip').get_models():
            alanlar = [a.name for a in model._meta.get_fields() if isinstance(a, ImageField)]
            if not alanlar:
                continue

            for nesne in model.objects.all().iterator():
                for alan in alanlar:
                    dosya = getattr(nesne, alan, None)
                    if not dosya:
                        continue
                    toplam += 1

                    # Dosya kayıtta yazılı ama diskte yoksa (elle silinmiş, taşınmış)
                    # sessizce geçme — sayıp raporla.
                    try:
                        if not default_storage.exists(dosya.name):
                            eksik += 1
                            self.stdout.write(self.style.WARNING(
                                '  EKSİK (diskte yok): {}'.format(dosya.name)))
                            continue
                    except Exception:
                        eksik += 1
                        continue

                    gerekenler = [ad for ad in TUREV_BOYUTLARI
                                  if not default_storage.exists(turev_yolu(dosya.name, ad))]
                    if not gerekenler:
                        atlanan += 1
                        continue

                    if kuru:
                        self.stdout.write('  ÜRETİLECEK {} -> {}'.format(
                            dosya.name, ', '.join(gerekenler)))
                    else:
                        turev_uret(dosya.name)
                    uretilen += 1

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            '{}görsel: {} · türev üretildi: {} · zaten vardı: {} · diskte yok: {}'.format(
                'KURU ÇALIŞMA — hiçbir dosya yazılmadı. ' if kuru else '',
                toplam, uretilen, atlanan, eksik)))
        self.stdout.write('Orijinal dosyalara dokunulmadı.')
