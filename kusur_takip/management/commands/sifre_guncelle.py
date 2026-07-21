# -*- coding: utf-8 -*-
"""Ortak hesapların (admin/toki/ubm) şifresini TÜM firma veritabanlarında değiştirir.

    python manage.py sifre_guncelle admin           # şifreyi gizli olarak sorar
    python manage.py sifre_guncelle toki --liste    # sadece hangi firmalara yazacağını gösterir

NEDEN VAR: 'admin', 'toki' ve 'ubm' bilinçli olarak her firmada AYNI ad/şifreyle
kullanılır (admin platform sahibi, toki/ubm devlet denetçisi). Şifre değişince
onlarca veritabanında birden değişmek zorundadır; biri unutulursa o firmada eski
şifre çalışmaya devam eder — açık tam orada oluşur.

NEDEN YALNIZ ÜÇ İSİM: şef/usta/personel firmaya özeldir. İki ayrı firmada aynı adlı
(ör. 'mehmet') iki AYRI insan olabilir; isim üzerinden toplu değişiklik ikisinin
şifresini birden değiştirirdi. Bu yüzden komut izinli liste dışındaki adları reddeder;
firma personelinin şifresi o firmanın admin'i tarafından panelden değiştirilir.

DİKKAT: 'admin' şifresini değiştirdikten sonra sunucudaki (git dışı)
local_settings.py içindeki FIRMA_ADMIN_SIFRESI değeri de güncellenmelidir; yoksa
BUNDAN SONRA açılan firmalar eski şifreyle kurulur. Komut sonunda hatırlatır.
"""
import getpass

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from kusur_takip.management.commands.kurulum import ORTAK_HESAPLAR
from kusur_takip.tenant import VARSAYILAN_DB, firma_db, firma_db_ekle


class Command(BaseCommand):
    help = ("Ortak hesabın (admin/toki/ubm) şifresini tüm firma veritabanlarında "
            "değiştirir. Firmaya özel kullanıcılarda ÇALIŞMAZ.")

    def add_arguments(self, parser):
        parser.add_argument("kullanici", help=f"Yalnız: {', '.join(ORTAK_HESAPLAR)}")
        parser.add_argument("--liste", action="store_true",
                            help="Hiçbir şey değiştirme; hangi firmalara yazılacağını göster.")
        parser.add_argument("--sifre", default=None,
                            help="ÖNERİLMEZ (terminal geçmişine düşer). Verilmezse gizli sorulur.")

    def handle(self, *args, **options):
        from firmalar.models import Firma

        kullanici = options["kullanici"].strip().lower()
        if kullanici not in ORTAK_HESAPLAR:
            raise CommandError(
                f"'{kullanici}' firmaya özel bir kullanıcıdır; şifresi yalnızca o firmanın "
                f"admin'i tarafından panelden değiştirilir. Bu komut yalnız ortak hesaplar "
                f"için çalışır: {', '.join(ORTAK_HESAPLAR)}.")

        firmalar = list(Firma.objects.using("projeys_master").order_by("ad"))
        # Hedefler: her firma veritabanı + 'default' (yönetim/geçiş bağlamı).
        hedefler = [(VARSAYILAN_DB, "(default)")]
        for f in firmalar:
            firma_db_ekle(f"firma_{f.subdomain}", f.veritabani_adi)
            hedefler.append((f"firma_{f.subdomain}", f"{f.ad} [{f.subdomain}]"))

        if options["liste"]:
            self.stdout.write(f"'{kullanici}' su hedeflerde guncellenecekti:")
            for _, ad in hedefler:
                self.stdout.write(f"  - {ad}")
            return

        sifre = options["sifre"]
        if not sifre:
            sifre = getpass.getpass(f"'{kullanici}' icin yeni sifre: ")
            if sifre != getpass.getpass("Tekrar: "):
                raise CommandError("Sifreler eslesmedi.")
        if len(sifre) < 8:
            raise CommandError("Sifre en az 8 karakter olmali.")

        degisen, bulunamayan = [], []
        for alias, ad in hedefler:
            with firma_db(alias):
                u = User.objects.filter(username=kullanici).first()
                if u is None:
                    bulunamayan.append(ad)
                    continue
                u.set_password(sifre)
                u.save()
                degisen.append(ad)

        for ad in degisen:
            self.stdout.write(f"  [OK] {ad}")
        for ad in bulunamayan:
            self.stdout.write(self.style.WARNING(f"  [YOK] {ad} - '{kullanici}' bu veritabaninda yok"))

        self.stdout.write(self.style.SUCCESS(
            f"{len(degisen)} veritabaninda '{kullanici}' sifresi guncellendi."))
        if kullanici == "admin":
            self.stdout.write(self.style.WARNING(
                "HATIRLATMA: sunucudaki local_settings.py icindeki FIRMA_ADMIN_SIFRESI "
                "degerini de guncelle; yoksa bundan sonra acilan firmalar eski sifreyle kurulur."))
