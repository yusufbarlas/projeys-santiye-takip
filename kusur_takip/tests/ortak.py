# -*- coding: utf-8 -*-
"""Test yardımcıları — kurulum kalıpları.

Dosya adı `test_` ile BAŞLAMAZ, çünkü burada test yok; unittest bunu
toplamamalı."""
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim


def _konum(santiye=None):
    """Test için Ada/Blok/Daire/Mahal FK kwargs döndürür. Var olan bir şantiyeyi
    yeniden kullanır (yeni şantiye YARATMAZ ki sayım testleri bozulmasın)."""
    santiye = santiye or Santiye.objects.first() or Santiye.objects.create(name='KonumTest')
    a = Ada.objects.get_or_create(santiye=santiye, ad='Ada1')[0]
    b = Blok.objects.get_or_create(ada=a, ad='Blok1')[0]
    d = Daire.objects.get_or_create(blok=b, ad='D1')[0]
    m = Mahal.objects.get_or_create(santiye=santiye, ad='Salon')[0]
    return {'ada': a, 'blok': b, 'daire': d, 'mahal': m}


def _usta_rol():
    return SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)


def _sef_rol():
    return SantiyeRolu.objects.create(
        name='Şantiye Şefi', can_view_all_defects=True, can_create_defect=True,
        can_close_defect=True, can_reject_defect=True, can_manage_team=True,
    )


def _isler_basliklari(context):
    return [getattr(x, 'title', getattr(x, 'baslik', '')) for x in context['tum_isler']]
