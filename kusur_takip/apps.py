from django.apps import AppConfig


def _sqlite_pragmalari_uygula(sender, connection, **kwargs):
    """Her yeni SQLite bağlantısında eşzamanlılık ayarları.

    WAL modu (Write-Ahead Logging) eşzamanlı okuyucular ile tek yazara izin verir ve
    "database is locked" hatalarını pratikte ortadan kaldırır. Bu proje çok worker'lı
    gunicorn ile çalışıyor ve web push her sayfa yüklemesinde abonelik yazabiliyor;
    varsayılan 'delete' journal modunda bu yazmalar çakışıp 500'e yol açıyordu.
    """
    if connection.vendor != 'sqlite':
        return
    with connection.cursor() as cur:
        cur.execute('PRAGMA journal_mode=WAL;')     # eşzamanlı okuma + tek yazar
        cur.execute('PRAGMA synchronous=NORMAL;')   # WAL ile güvenli ve hızlı
        cur.execute('PRAGMA busy_timeout=20000;')   # kilit varsa anında hata verme, 20 sn bekle


def _immediate_transaction_yamasi():
    """SQLite atomic transaction'larını BEGIN IMMEDIATE ile başlat.

    WAL + busy_timeout tek başına yetmez: `update_or_create` gibi OKU-sonra-YAZ atomic
    işlemler, eşzamanlı yazınca SQLite'ın deadlock önlemesi yüzünden busy_timeout'u BEKLEMEDEN
    'database is locked' verir. IMMEDIATE ile yazma kilidi transaction başında alınır → eşzamanlı
    yazarlar busy_timeout kadar bekler, hata yerine sıraya girer. (Django 5.1'deki
    OPTIONS['transaction_mode']='IMMEDIATE' ayarının Django 5.0 için elle karşılığı.)
    """
    from django.db.backends.sqlite3 import base as sqlite_base

    def _begin_immediate(self):
        self.cursor().execute('BEGIN IMMEDIATE')

    sqlite_base.DatabaseWrapper._start_transaction_under_autocommit = _begin_immediate


def _turev_uret_sinyali(sender, instance, **kwargs):
    """Kaydedilen görsellerden liste/gösterim türevlerini üretir (arka planda).

    ORİJİNALE DOKUNULMAZ — bkz. gorsel.py başındaki kullanıcı kararı."""
    from django.db.models import ImageField
    from .gorsel import turev_uret_arkaplan

    for alan in sender._meta.get_fields():
        if not isinstance(alan, ImageField):
            continue
        dosya = getattr(instance, alan.name, None)
        if dosya:
            turev_uret_arkaplan(dosya.name)


def _turev_sinyallerini_bagla():
    """Görsel alanı olan HER modele post_save bağlar.

    Model listesi ELLE TUTULMAZ, introspection ile bulunur: yeni bir görsel alanı
    (ya da yeni bir medya modeli) eklendiğinde türev üretimi kendiliğinden devreye
    girer. Elle liste tutulsaydı, birinin listeye eklemeyi unuttuğu alan sessizce
    türevsiz kalır ve o ekran yavaş kalmaya devam ederdi — bu projede tam olarak
    bu sınıftan (elle tutulan liste unutulması) hatalar yaşandı."""
    from django.apps import apps as django_apps
    from django.db.models import ImageField
    from django.db.models.signals import post_save

    for model in django_apps.get_app_config('kusur_takip').get_models():
        if any(isinstance(a, ImageField) for a in model._meta.get_fields()):
            post_save.connect(
                _turev_uret_sinyali, sender=model,
                dispatch_uid='turev_uret_' + model.__name__)


class KusurTakipConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'kusur_takip'

    def ready(self):
        # C8: görsel türevleri (liste/gösterim küçük kopyaları).
        _turev_sinyallerini_bagla()

        # SQLite eşzamanlılık sertleştirmesi — YALNIZCA SQLite kullanılırken gerekli.
        # MySQL/MariaDB satır seviyesinde kilitler; WAL/IMMEDIATE yamaları ona gereksizdir.
        # (Sinyal handler'ı zaten vendor'a bakıp SQLite değilse atlar; IMMEDIATE yaması ise
        #  SQLite backend sınıfını global değiştirdiği için motoru burada kontrol ediyoruz.)
        from django.conf import settings
        from django.db.backends.signals import connection_created
        connection_created.connect(_sqlite_pragmalari_uygula, dispatch_uid='sqlite_wal_pragma')
        if settings.DATABASES['default']['ENGINE'].endswith('sqlite3'):
            _immediate_transaction_yamasi()
