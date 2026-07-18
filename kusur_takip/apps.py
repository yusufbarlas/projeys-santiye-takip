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


class KusurTakipConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'kusur_takip'

    def ready(self):
        # Python 3.14 + Django 5.0 şablon Context kopyalama uyumluluk yaması
        from . import patches
        patches.apply()

        # SQLite eşzamanlılık sertleştirmesi (WAL) — çok worker + web push yazmaları için
        from django.db.backends.signals import connection_created
        connection_created.connect(_sqlite_pragmalari_uygula, dispatch_uid='sqlite_wal_pragma')
