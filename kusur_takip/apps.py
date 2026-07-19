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


class KusurTakipConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'kusur_takip'

    def ready(self):
        # Python 3.14 + Django 5.0 şablon Context kopyalama uyumluluk yaması
        from . import patches
        patches.apply()

        # SQLite eşzamanlılık sertleştirmesi — YALNIZCA SQLite kullanılırken gerekli.
        # MySQL/MariaDB satır seviyesinde kilitler; WAL/IMMEDIATE yamaları ona gereksizdir.
        # (Sinyal handler'ı zaten vendor'a bakıp SQLite değilse atlar; IMMEDIATE yaması ise
        #  SQLite backend sınıfını global değiştirdiği için motoru burada kontrol ediyoruz.)
        from django.conf import settings
        from django.db.backends.signals import connection_created
        connection_created.connect(_sqlite_pragmalari_uygula, dispatch_uid='sqlite_wal_pragma')
        if settings.DATABASES['default']['ENGINE'].endswith('sqlite3'):
            _immediate_transaction_yamasi()
