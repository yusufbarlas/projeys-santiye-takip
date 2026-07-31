"""Uygulama açılış kancaları.

T4 (31 Tem 2026) — SQLite kalıntıları KALDIRILDI. Burada iki şey vardı:
`_sqlite_pragmalari_uygula` (WAL + busy_timeout) ve `_immediate_transaction_yamasi`
(BEGIN IMMEDIATE). İkisi de "motor SQLite değilse atla" korumalıydı, yani
**hiçbiri çalışmıyordu**: yerel, canlı ve firma veritabanlarının hepsi
PostgreSQL 17 (`FIRMA_DB_SABLON = dict(_PG_ORTAK)`).

Neden silindi, sadece ölü olduğu için değil: `ready()` içindeki "atlandı"
dalları, projeye yeni bakan birine SQLite'ın hâlâ desteklendiğini düşündürüyordu.

⚠️ Bir gün SQLite'a dönülürse bu korumalar da geri gelmelidir — o gün
`git log` bu commit'i gösterir. Bugün dönülmesi planlanmıyor.
"""
from django.apps import AppConfig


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
