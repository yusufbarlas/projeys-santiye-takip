# -*- coding: utf-8 -*-
"""Liste sıralaması: panel ve CİMER'de İLK GİREN EN ÜSTTE, arşivde tersi.

Neden ayrı bir konu: sıralama üç yerde ayrı ayrı tanımlıdır (panelin birleşik
sayfalayıcısı, CİMER listesinin queryset'i, arşivin kendi order_by'ı). Biri
değişip diğeri unutulursa ekranlar birbiriyle çelişir ve bu SESSİZ bir hatadır —
liste yine dolu görünür, yalnızca sıra yanlıştır.

Panel FIFO'dur çünkü iş akışı öyle: kayıtlar girildikleri sırayla takip edilir,
bir iş kısım şefine gidene kadar araya yeni iş girip sırayı bozmamalıdır.
Arşivde aranan ise "en son kapanan"dır; orası bilerek yeniden eskiye kalır.
"""
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from kusur_takip.models import Santiye, Kusur, CimerSikayet

from .ortak import _konum


class ListeSiralamasiTest(TestCase):

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_sr', 'a@a.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='Sıra Şantiyesi')
        self.admin.userprofile.santiye = self.santiye
        self.admin.userprofile.save()
        self.konum = _konum(self.santiye)

        # created_at auto_now_add olduğu için kayıtlar açıldıktan SONRA geriye
        # dönük olarak ayarlanır; yoksa üçü de aynı saniyeye düşer ve sıra
        # testi tesadüfen geçer/kalır.
        simdi = timezone.now()
        self.kusurlar = []
        for sira, ad in enumerate(['Birinci', 'Ikinci', 'Ucuncu']):
            k = Kusur.objects.create(
                santiye=self.santiye, title=ad, description='x', **self.konum,
                created_by=self.admin, assigned_to=self.admin, status='OPEN')
            Kusur.objects.filter(pk=k.pk).update(
                created_at=simdi - timedelta(hours=10 - sira))
            self.kusurlar.append(k)

        self.sikayetler = []
        for sira, ad in enumerate(['C-Birinci', 'C-Ikinci']):
            c = CimerSikayet.objects.create(
                santiye=self.santiye, baslik=ad, sikayet_no=f'S{sira}',
                hak_sahibi='A', telefon='5', detay='x', **self.konum,
                bildiren_sef=self.admin, atanan_usta=self.admin,
                resmi_sure_sonu=(simdi + timedelta(days=10)).date(), durum='OPEN')
            CimerSikayet.objects.filter(pk=c.pk).update(
                created_at=simdi - timedelta(hours=10 - sira))
            self.sikayetler.append(c)

    def _giris(self):
        self.client.login(username='admin_sr', password='Sifre12345!')

    def test_panelde_ilk_girilen_en_ustte(self):
        self._giris()
        r = self.client.get(reverse('dashboard'))
        basliklar = [n.title if not getattr(n, 'is_cimer', False) else n.baslik
                     for n in r.context['tum_isler']]
        self.assertEqual(basliklar[0], 'Birinci',
                         "panelde ilk girilen kayıt en üstte olmalı")
        kusur_sirasi = [b for b in basliklar if b in ('Birinci', 'Ikinci', 'Ucuncu')]
        self.assertEqual(kusur_sirasi, ['Birinci', 'Ikinci', 'Ucuncu'])

    def test_panelde_kusur_ve_cimer_birlikte_eskiden_yeniye(self):
        """Birleşik liste iki modeli TEK sırada harmanlar; her modelin kendi
        içinde sıralı olması yetmez."""
        self._giris()
        r = self.client.get(reverse('dashboard'))
        tarihler = [n.created_at for n in r.context['tum_isler']]
        self.assertEqual(tarihler, sorted(tarihler),
                         "birleşik liste eskiden yeniye sıralı olmalı")

    def test_cimer_listesinde_ilk_girilen_en_ustte(self):
        self._giris()
        r = self.client.get(reverse('cimer_listesi'))
        basliklar = [s.baslik for s in r.context['sikayetler']]
        self.assertEqual(basliklar, ['C-Birinci', 'C-Ikinci'])

    def test_arsiv_yeniden_eskiye_kalir(self):
        """Arşiv bilerek TERS yönde: orada 'en son kapanan' aranır."""
        for k in self.kusurlar:
            k.status = 'CLOSED'
            k.save()
        self._giris()
        r = self.client.get(reverse('is_arsivi'))
        kapanislar = [kalem['kapanis'] for kalem in r.context['kalemler']]
        self.assertEqual(len(kapanislar), 3, 'üç kapalı kayıt arşivde olmalı')
        self.assertEqual(kapanislar, sorted(kapanislar, reverse=True),
                         "arşiv yeniden eskiye sıralı kalmalı")
