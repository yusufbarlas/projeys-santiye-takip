# -*- coding: utf-8 -*-
"""Şablonlarda görsel türevi (C8).

Kullanım:
    <img src="{{ gorsel.image|turev }}">            {# 320 px liste türevi #}
    <img src="{{ gorsel.image|turev:'goster' }}">   {# 1600 px gösterim türevi #}

KURAL — GALERİDE KÜÇÜK RESİM TÜREV, TIKLANINCA AÇILAN ORİJİNAL:
    <a href="{{ g.image.url }}" data-fancybox><img src="{{ g.image|turev }}"></a>
     ^^^^ orijinal (tam kalite, yakınlaştırma)      ^^^^ türev (~20 KB)

Böylece bir detay sayfası 10 fotoğraf için 80 MB yerine ~200 KB indirir; kullanıcı
bir fotoğrafa tıkladığında ise ORİJİNALİ tam kalitesiyle görür. Kullanıcının açık
kararı: yakınlaştırınca imalatın net görünmesi şart.

Türev yoksa filtre sessizce orijinali döndürür — kırık resim oluşamaz.
"""
from django import template

from ..gorsel import turev_url

register = template.Library()


@register.filter
def turev(dosya, ad='liste'):
    return turev_url(dosya, ad)
