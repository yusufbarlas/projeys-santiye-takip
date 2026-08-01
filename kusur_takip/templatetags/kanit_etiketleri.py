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
def usta_yerine(medya):
    """Kanıtı atanan usta dışında biri mi yükledi?"""
    return kanit_usta_yerine_mi(medya)


@register.filter
def yukleyen_adi(medya, bos='bilinmiyor'):
    """Yükleyenin görünen adı. G11 öncesi kayıtlarda boştur — uydurulmaz."""
    kisi = getattr(medya, 'yukleyen', None)
    if kisi is None:
        return bos
    return kisi.get_full_name() or kisi.username
