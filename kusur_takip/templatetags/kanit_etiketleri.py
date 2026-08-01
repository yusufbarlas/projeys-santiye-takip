# -*- coding: utf-8 -*-
"""Kanıtın sahibi — şablon etiketleri (G11 Bölüm 5).

Kullanım:
    {% if gorsel|usta_yerine %}<span class="badge-baypas">usta yerine</span>{% endif %}
    Yükleyen: {{ gorsel|yukleyen_adi }}

Neden ayrı modül: `gorsel_etiketleri` görselin TÜREVİYLE (boyut/performans)
ilgilenir; burası KİMİN yüklediğiyle. Ayrı iş alanı, ayrı modül
(CLAUDE.md — modül boyutu kuralı).

Karar mantığı burada DEĞİL `views/baypas.py`'de yaşıyor: aynı soruyu görünüm
katmanı da soruyor, iki kopya olsaydı biri gün gelir güncellenmeden kalırdı.
"""
from django import template

from ..views.baypas import kanit_usta_yerine_mi

register = template.Library()


@register.filter
def usta_yerine(medya, kayit=None):
    """Kanıtı atanan usta dışında biri mi yükledi?

    Kayıt açıkça verilir (`gorsel|usta_yerine:kusur`): ustaların id kümesi o
    nesne üzerinde önbelleklenir, böylece sayfadaki her medya için ayrı sorgu
    atılmaz (1 Ağu'da ölçülen N+1)."""
    return kanit_usta_yerine_mi(medya, kayit)


@register.filter
def yukleyen_adi(medya, bos='bilinmiyor'):
    """Yükleyenin görünen adı. G11 öncesi kayıtlarda boştur — uydurulmaz."""
    kisi = getattr(medya, 'yukleyen', None)
    if kisi is None:
        return bos
    return kisi.get_full_name() or kisi.username
