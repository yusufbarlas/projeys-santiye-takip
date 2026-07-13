from django.apps import AppConfig


class KusurTakipConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'kusur_takip'

    def ready(self):
        # Python 3.14 + Django 5.0 şablon Context kopyalama uyumluluk yaması
        from . import patches
        patches.apply()
