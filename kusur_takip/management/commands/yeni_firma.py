"""Yeni bir kiracı firma kurar.

    python manage.py yeni_firma intek "İntek Yapı"

Adımlar:
  1) subdomain doğrula (küçük harf, DNS-güvenli, yasak/benzersiz)
  2) `projeys_<subdomain>` veritabanını oluştur
  3) şemayı o veritabanına migrate et (router: firmalar hariç tüm uygulama tabloları)
  4) rolleri + ortak hesapları (admin/toki/ubm) kur (`kurulum --uretim`) — demo veri yok
  5) Firma kaydını master'a (`projeys_master`) yaz

Sonuç: <subdomain>.projeys.com kullanıma hazır (SSL sertifikası ayrı adımda alınır).
"""
import re

import psycopg
from psycopg import sql
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from kusur_takip.tenant import firma_db, firma_db_ekle

# RFC-uyumlu tek etiket: küçük harf/rakam, arada tire olabilir, tire ile başlayıp bitemez.
SUBDOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
# Platform/altyapı için ayrılmış adlar — firma subdomain'i olamaz.
YASAK_SUBDOMAINLER = {"www", "projeys", "yonetim", "panel", "admin", "api",
                      "static", "media", "mail", "ftp", "test"}


class Command(BaseCommand):
    help = "Yeni firma: veritabanı oluştur, şemayı kur, roller+hesaplar, master'a kaydet."

    def add_arguments(self, parser):
        parser.add_argument("subdomain", help="ör. intek → intek.projeys.com")
        parser.add_argument("ad", help="Firma tam adı, ör. \"İntek Yapı\"")

    def handle(self, *args, **options):
        from firmalar.models import Firma

        sub = options["subdomain"].strip().lower()
        ad = options["ad"].strip()

        if not SUBDOMAIN_RE.match(sub):
            raise CommandError(
                f"Geçersiz subdomain: {sub!r}. Yalnız küçük harf, rakam ve tire; "
                "tire ile başlayıp bitemez.")
        if sub in YASAK_SUBDOMAINLER:
            raise CommandError(f"'{sub}' ayrılmış bir addır, firma subdomain'i olamaz.")
        if not ad:
            raise CommandError("Firma adı boş olamaz.")
        if Firma.objects.using("projeys_master").filter(subdomain=sub).exists():
            raise CommandError(f"'{sub}' subdomain'i zaten kayıtlı.")

        db_adi = f"projeys_{sub}"
        alias = f"firma_{sub}"

        # 1) Veritabanını oluştur
        self._veritabani_olustur(db_adi)

        # 2) Bağlantıyı tanıt + şema
        firma_db_ekle(alias, db_adi)
        self.stdout.write(f"  şema kuruluyor ({db_adi}) …")
        call_command("migrate", database=alias, verbosity=0, interactive=False)

        # 3) Roller + ortak hesaplar (router thread-local ile firma DB'sine yönlenir).
        #    --uretim: DEMO VERİ KURULMAZ. Gerçek firmaya demo şantiye/usta/personel
        #    açılmaz; hepsi aynı ad ve şifreyle olurdu ve bir firmanın ustası diğerinin
        #    paneline girebilirdi. Firma bomboş açılır, admin kendi verisini girer.
        self.stdout.write("  roller + ortak hesaplar (admin/toki/ubm) kuruluyor …")
        with firma_db(alias):
            call_command("kurulum", "--uretim", verbosity=0)

        # 4) Master'a kaydet
        Firma.objects.using("projeys_master").create(
            ad=ad, subdomain=sub, veritabani_adi=db_adi, aktif=True)

        ana = getattr(settings, "ANA_DOMAIN", "projeys.com")
        # Not: '✓'/'→' gibi semboller Windows konsolunda (cp1254) yazılamaz; ASCII kullan.
        self.stdout.write(self.style.SUCCESS(
            f"[TAMAM] {ad} hazir. Adres: https://{sub}.{ana}  (veritabani: {db_adi})"))

    def _veritabani_olustur(self, db_adi):
        """'default' bağlantısının kimlik bilgileriyle 'postgres' bakım veritabanına
        bağlanıp CREATE DATABASE çalıştırır (CREATE DATABASE transaction içinde olamaz →
        autocommit)."""
        v = settings.DATABASES["default"]
        with psycopg.connect(
            host=v["HOST"], port=v["PORT"], user=v["USER"],
            password=v["PASSWORD"], dbname="postgres", autocommit=True,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_adi,))
                if cur.fetchone():
                    raise CommandError(f"Veritabanı zaten var: {db_adi}")
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_adi)))
        self.stdout.write(f"  veritabanı oluşturuldu: {db_adi}")
