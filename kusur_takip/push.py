"""Web push gönderimi — best-effort, arka planda.

Uygulama içi bildirim (`bildirim_gonder`) akışını ASLA bloklamaz veya bozmaz: push servisine
istek arka plan iş parçacığında gider, her türlü hata sessizce yutulur. Ölü abonelikler
(cihaz aboneliği iptal etmiş: 404/410) otomatik silinir.
"""
import json
import threading

from django.conf import settings


def push_gonder(user, mesaj, url='', baslik='Şantiye Takip'):
    """`user`'ın tüm cihaz aboneliklerine push gönderir (arka planda, isteği bloklamadan)."""
    if user is None:
        return
    if not getattr(settings, 'VAPID_PRIVATE_KEY', ''):
        return
    from .models import PushAbonelik
    # Abonelikleri istek iş parçacığında oku; ağ işini arka plana taşı.
    abonelikler = list(PushAbonelik.objects.filter(user=user))
    if not abonelikler:
        return
    payload = json.dumps({'baslik': baslik, 'mesaj': mesaj, 'url': url or '/'})
    threading.Thread(
        target=_gonder_arkaplan, args=(abonelikler, payload), daemon=True
    ).start()


def _gonder_arkaplan(abonelikler, payload):
    try:
        from pywebpush import webpush, WebPushException
    except Exception:
        return

    from django.db import connection

    olu_pk = []
    for ab in abonelikler:
        try:
            webpush(
                subscription_info=ab.abonelik_bilgisi(),
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                # pywebpush claims sözlüğüne 'exp' ekleyip değiştirir → her çağrıda taze kopya ver.
                vapid_claims={'sub': settings.VAPID_CLAIMS_EMAIL},
                # Urgency=high: özellikle iOS'ta bildirimi gecikmeden/kısılmadan teslim ettirir.
                # TTL 12 saat: cihaz o an kapalıysa açılınca yine teslim edilir.
                ttl=43200,
                headers={'Urgency': 'high'},
                timeout=10,
            )
        except WebPushException as e:
            kod = getattr(getattr(e, 'response', None), 'status_code', None)
            if kod in (404, 410):          # abonelik artık geçersiz → temizle
                olu_pk.append(ab.pk)
        except Exception:
            pass                            # ağ/timeout vb. — sessizce geç

    try:
        if olu_pk:
            from .models import PushAbonelik
            PushAbonelik.objects.filter(pk__in=olu_pk).delete()
    except Exception:
        pass
    finally:
        # Arka plan iş parçacığının açtığı DB bağlantısını serbest bırak.
        connection.close()
