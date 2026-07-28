"""Web push gönderimi — best-effort, arka planda.

Uygulama içi bildirim (`bildirim_gonder`) akışını ASLA bloklamaz veya bozmaz: push servisine
istek arka plan iş parçacığında gider, her türlü hata sessizce yutulur. Ölü abonelikler
(cihaz aboneliği iptal etmiş: 404/410) otomatik silinir.
"""
import json

from django.conf import settings

from .tenant import aktif_db, arkaplan_calistir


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
    # Düz threading.Thread DEĞİL: arka plan iş parçacığı aktif firma veritabanını
    # devralmaz ve aşağıdaki ölü abonelik temizliği YANLIŞ VERİTABANINDA çalışırdı
    # (bkz. tenant.arkaplan_calistir — gerçek bir hata olarak yaşandı).
    arkaplan_calistir(_gonder_arkaplan, abonelikler, payload)


def _gonder_arkaplan(abonelikler, payload):
    try:
        from pywebpush import webpush, WebPushException
    except Exception:
        return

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
            # `.using(aktif_db())` AÇIKÇA yazılıyor: yönlendirme zaten aktif
            # alias'a bakar, ama bu satır yanlış veritabanında çalıştığında
            # kimsenin fark etmeyeceği bir silme yapar — niyeti okunur kılmak
            # ucuz bir sigorta.
            (PushAbonelik.objects.using(aktif_db())
             .filter(pk__in=olu_pk).delete())
    except Exception:
        pass
    # Bağlantı kapatma ve alias temizliği `arkaplan_calistir` sarmalında yapılır.
