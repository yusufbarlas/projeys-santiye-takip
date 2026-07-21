# -*- coding: utf-8 -*-
"""Platform yönetim paneline girecek hesabı 'default' veritabanında açar.

    python manage.py platform_yonetici gokhan          # şifreyi gizli sorar
    python manage.py platform_yonetici gokhan --sifirla  # var olanın şifresini değiştirir

Hesap açmak TEK BAŞINA yetmez: kullanıcı adı ayrıca git dışı
santiye_takip/local_settings.py içindeki PLATFORM_YONETICILERI listesinde
olmalıdır (bkz. firmalar/yetki.py). İki adım bilinçlidir — veritabanına erişen
biri kendine hesap açsa bile listeye giremediği için panele ulaşamaz.
"""
import getpass

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from firmalar.yetki import platform_yoneticileri


class Command(BaseCommand):
    help = "Platform yönetim paneli hesabını 'default' veritabanında açar/günceller."

    def add_arguments(self, parser):
        parser.add_argument("kullanici")
        parser.add_argument("--sifirla", action="store_true",
                            help="Kullanıcı varsa şifresini değiştir.")
        parser.add_argument("--sifre", default=None,
                            help="ÖNERİLMEZ (terminal geçmişine düşer). Verilmezse gizli sorulur.")

    def handle(self, *args, **secenekler):
        kullanici = secenekler["kullanici"].strip().lower()
        # Hesap 'default'ta yaşar: çıplak alan (panelin adresi) o veritabanını kullanır.
        var_olan = User.objects.using("default").filter(username=kullanici).first()
        if var_olan and not secenekler["sifirla"]:
            raise CommandError(
                f"'{kullanici}' zaten var. Şifresini değiştirmek için --sifirla ekleyin.")

        sifre = secenekler["sifre"]
        if not sifre:
            sifre = getpass.getpass(f"'{kullanici}' icin sifre: ")
            if sifre != getpass.getpass("Tekrar: "):
                raise CommandError("Sifreler eslesmedi.")
        if len(sifre) < 10:
            # Panel TÜM firmaların listesini gösterir; kısa şifre burada kabul edilmez.
            raise CommandError("Sifre en az 10 karakter olmali.")

        if var_olan:
            var_olan.set_password(sifre)
            var_olan.is_active = True
            var_olan.save(using="default")
            self.stdout.write(self.style.SUCCESS(f"'{kullanici}' sifresi guncellendi."))
        else:
            u = User(username=kullanici, is_staff=False, is_superuser=False)
            u.set_password(sifre)
            u.save(using="default")
            self.stdout.write(self.style.SUCCESS(f"'{kullanici}' olusturuldu."))

        if kullanici not in platform_yoneticileri():
            self.stdout.write(self.style.WARNING(
                "\nSON ADIM — hesap TEK BASINA yetmez. Sunucuda git disi\n"
                "santiye_takip/local_settings.py dosyasina ekleyin:\n\n"
                f"    PLATFORM_YONETICILERI = ['{kullanici}']\n\n"
                "Sonra: systemctl restart santiye"))
        else:
            self.stdout.write("PLATFORM_YONETICILERI listesinde zaten var.")
