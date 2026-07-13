import os
import sys

# Proje dizinini python yoluna ekle
sys.path.insert(0, os.path.dirname(__file__))

# Django ayarlar modülünü tanımla
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "santiye_takip.settings")

# WSGI uygulamasını passenger için dışa aktar
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
