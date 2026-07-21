from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    # Vitrin, geliştirmede /vitrin/ altından önizlenir. Canlıda çıplak alan (projeys.com)
    # bu haritayı DEĞİL, urls_vitrin'i kullanır — orada vitrin KÖKe bağlıdır ve
    # uygulama adresleri hiç kayıtlı değildir (bkz. SubdomainFirmaMiddleware).
    path('vitrin/', include('firmalar.urls')),
    path('', include('kusur_takip.urls')),
]

from django.views.static import serve as media_serve
from django.contrib.staticfiles.views import serve as static_serve
from django.urls import re_path

# Medya (yüklenen dosyalar) ve statik dosyalar DEBUG=False olsa dahi Django tarafından sunulur.
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', media_serve, {'document_root': settings.MEDIA_ROOT}),
    # Statik dosyalar doğrudan staticfiles finder'larından sunulur: hem uygulamanın
    # kaynak static/ klasörü hem de admin panelinin kendi statikleri dahil.
    # insecure=True sayesinde canlı (DEBUG=False) modda da collectstatic'e GEREK KALMADAN çalışır.
    re_path(r'^static/(?P<path>.*)$', static_serve, {'insecure': True}),
]
