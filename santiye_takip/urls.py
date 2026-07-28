from django.contrib import admin
from django.urls import path, include
from django.conf import settings

urlpatterns = [
    path('admin/', admin.site.urls),
    # Vitrin, geliştirmede /vitrin/ altından önizlenir. Canlıda çıplak alan (projeys.com)
    # bu haritayı DEĞİL, urls_vitrin'i kullanır — orada vitrin KÖKe bağlıdır ve
    # uygulama adresleri hiç kayıtlı değildir (bkz. SubdomainFirmaMiddleware).
    path('vitrin/', include('firmalar.urls')),
    path('', include('kusur_takip.urls')),
]

from django.contrib.staticfiles.views import serve as static_serve
from django.urls import re_path

from kusur_takip.views.medya import medya_sun

# Medya (yüklenen dosyalar) ve statik dosyalar DEBUG=False olsa dahi Django tarafından sunulur.
urlpatterns += [
    # C10: /media/ artık YETKİ KONTROLÜNDEN geçer. Önceden burada Django'nun
    # static.serve'i vardı ve yüklenen tüm foto/video giriş yapılmadan açılabiliyordu
    # (tek MEDIA_ROOT olduğu için firmalar arasında da). Karar kaydın görünürlüğüne
    # bağlanır — bkz. views/kapsam.py:medya_erisebilir.
    re_path(r'^media/(?P<yol>.*)$', medya_sun),
    # Statik dosyalar doğrudan staticfiles finder'larından sunulur: hem uygulamanın
    # kaynak static/ klasörü hem de admin panelinin kendi statikleri dahil.
    # insecure=True sayesinde canlı (DEBUG=False) modda da collectstatic'e GEREK KALMADAN çalışır.
    re_path(r'^static/(?P<path>.*)$', static_serve, {'insecure': True}),
]
