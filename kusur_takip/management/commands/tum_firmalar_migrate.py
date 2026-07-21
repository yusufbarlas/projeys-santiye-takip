# -*- coding: utf-8 -*-
"""Şema güncellemesini TÜM firma veritabanlarına uygular.

    python manage.py tum_firmalar_migrate            # default + master + tüm firmalar
    python manage.py tum_firmalar_migrate --liste    # hiçbir şey yapma, sırayı göster
    python manage.py tum_firmalar_migrate --firma intek   # yalnız bir firma

NEDEN VAR: her firmanın kendi veritabanı olduğu için yeni bir migration yazıldığında
`migrate` komutunun her firma veritabanında ayrı ayrı çalışması gerekir. Onlarca firmada
bu elle yapılamaz — bir tanesi atlanırsa o firma eski şemayla kalır ve uygulama o firmada
hata verir. Deploy'un ayrılmaz parçasıdır: kod güncellendikten sonra BU komut çalışır.

Bir firmada hata olursa komut durmaz; kalanlara devam eder ve sonunda başarısızları
listeler (bir firmanın bozuk şeması diğerlerinin güncellenmesini engellemesin diye).
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from kusur_takip.tenant import firma_db_ekle


class Command(BaseCommand):
    help = "Tüm firma veritabanlarına (ve default + projeys_master'a) migrate uygular."

    def add_arguments(self, parser):
        parser.add_argument("--liste", action="store_true",
                            help="Hiçbir şey yapma; hangi veritabanlarına uygulanacağını göster.")
        parser.add_argument("--firma", default=None,
                            help="Yalnız bu subdomain'e sahip firmaya uygula.")
        parser.add_argument("--pasifler-dahil", action="store_true",
                            help="Pasif (aktif=False) firmaları da güncelle.")

    def handle(self, *args, **options):
        from firmalar.models import Firma

        qs = Firma.objects.using("projeys_master").order_by("ad")
        if options["firma"]:
            qs = qs.filter(subdomain=options["firma"].strip().lower())
            if not qs.exists():
                raise CommandError(f"Firma bulunamadı: {options['firma']}")
        elif not options["pasifler_dahil"]:
            # Pasif firmanın şeması da güncel kalmalı; ama istenirse dışarıda bırakılır.
            pass
        firmalar = list(qs)

        # (alias, görünen ad, migrate parametresi)
        hedefler = []
        if not options["firma"]:
            hedefler.append(("default", "(default)", {}))
            hedefler.append(("projeys_master", "(projeys_master)", {}))
        for f in firmalar:
            hedefler.append((f"firma_{f.subdomain}", f"{f.ad} [{f.subdomain}]",
                             {"veritabani_adi": f.veritabani_adi}))

        if options["liste"]:
            self.stdout.write(f"{len(hedefler)} hedef:")
            for _, ad, _ in hedefler:
                self.stdout.write(f"  - {ad}")
            return

        basarili, hatali = [], []
        for alias, ad, ek in hedefler:
            if "veritabani_adi" in ek:
                firma_db_ekle(alias, ek["veritabani_adi"])
            self.stdout.write(f"  migrate -> {ad} …")
            try:
                call_command("migrate", database=alias, verbosity=0, interactive=False)
                basarili.append(ad)
            except Exception as e:                      # noqa: BLE001
                # Bir firmanın hatası diğerlerini engellemesin; sonunda topluca raporlanır.
                hatali.append((ad, str(e)))
                self.stdout.write(self.style.ERROR(f"    HATA: {e}"))

        self.stdout.write(self.style.SUCCESS(f"{len(basarili)} veritabani guncellendi."))
        if hatali:
            self.stdout.write(self.style.ERROR(f"{len(hatali)} veritabani BASARISIZ:"))
            for ad, e in hatali:
                self.stdout.write(self.style.ERROR(f"  - {ad}: {e}"))
            raise CommandError("Bazi veritabanlari guncellenemedi (yukariya bak).")
