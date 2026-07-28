# -*- coding: utf-8 -*-
"""Yüklenen dosyaların (foto/video) yetkili sunumu — C10.

ÖNCEDEN: `santiye_takip/urls.py` /media/ altındaki her şeyi Django'nun
`static.serve`'i ile HİÇBİR yetki kontrolü olmadan sunuyordu. İki ayrı sorun:

1. GÜVENLİK — adresi bilen, giriş bile yapmadan açabiliyordu. MEDIA_ROOT tüm
   kiracılar için tek olduğundan bu firmalar arasında da geçerliydi.
2. HIZ — dosyanın her baytı Django/gunicorn üzerinden akıyordu. Ölçüldü
   (28 Tem): 8 MB'lık bir fotoğraf 3,4 saniye sürüyor ve o süre boyunca bir
   worker tamamen dolu kalıyordu.

İkisi tek hamlede kapanır: Django YALNIZCA yetkiye bakar (~5 ms, dosyayı hiç
açmaz), baytları nginx gönderir.

--- İKİ KATMAN BİLEREK AYRI ---
`medya_erisebilir()` (kapsam.py)  -> KİM görebilir. İşin %85'i burada.
`_dosyayi_gonder()`  (bu dosya)   -> NASIL gönderilir. Birkaç satır.

Ayrı tutulmalarının sebebi: depolama yeri değişirse (nesne depolama/S3) yalnız
GÖNDERİM katmanı değişir — yetki mantığı olduğu gibi kalır. Bugün yerel diskteyiz
ve nginx `X-Accel-Redirect` kullanılıyor; ileride büyük diskli bir depolama
sunucusuna geçilse bile o da bir dosya sistemi olacağı için bu çözüm aynen çalışır.
"""
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.views.static import serve as django_serve

from .kapsam import medya_erisebilir


def _dosyayi_gonder(request, yol):
    """GÖNDERİM KATMANI — yetki kontrolünden sonra çağrılır, kendisi yetkiye bakmaz.

    Canlıda: nginx'in `internal` /korumali-medya/ bloğuna devreder (X-Accel-Redirect).
    Geliştirmede: nginx yok, dosyayı Django sunar. Bu ayrım olmasaydı yerelde her
    fotoğraf boş yanıt olarak görünürdü (tarayıcı X-Accel başlığını anlamaz).
    """
    if not getattr(settings, 'MEDYA_X_ACCEL', not settings.DEBUG):
        return django_serve(request, yol, document_root=settings.MEDIA_ROOT)

    yanit = HttpResponse()
    # nginx bu başlıkta KAÇIŞLANMIŞ bir URI bekler. Kaçışlanmazsa Türkçe karakter
    # veya boşluk içeren dosyalar sessizce 404 döner — depoda böyle dosyalar var
    # (ör. "KAYABAŞI.jpg"). `safe='/'` yol ayıracını korur.
    yanit['X-Accel-Redirect'] = '/korumali-medya/' + quote(yol, safe='/')
    # Tipi ve uzunluğu nginx belirlesin; Django'nun varsayılan text/html'i kalırsa
    # tarayıcı fotoğrafı metin sanır.
    del yanit['Content-Type']
    return yanit


@login_required
def medya_sun(request, yol):
    """/media/<yol> — yalnızca yetkisi olana.

    Yetkisiz istekte 403 DEĞİL 404 döner: 403, dosyanın var olduğunu doğrular ve
    başka firmanın kayıt sayısı/dosya adları hakkında bilgi sızdırır. 404 ile
    "yok" ve "senin değil" ayırt edilemez.
    """
    if not medya_erisebilir(request.user, yol):
        raise Http404("Dosya bulunamadı.")
    return _dosyayi_gonder(request, yol)
