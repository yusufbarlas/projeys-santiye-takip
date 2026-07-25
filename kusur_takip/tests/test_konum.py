# -*- coding: utf-8 -*-
"""Konum (Ada/Blok/Daire) DOĞAL sıralaması.

Daireler string sıralanınca '1, 10, 11, 2, 3' diye karışıyordu; `daireler_json`
artık sayısal (insan) sıraya çeker. Hata sessizdi — liste doluydu, yalnız sıra
yanlıştı — bu yüzden testle korunur."""
import json
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse

from kusur_takip.models import Santiye, Ada, Blok, Daire
from kusur_takip.views.konum import dogal_anahtar


class DogalAnahtarTest(TestCase):
    """Sıralama anahtarının kendisi (saf fonksiyon, DB'siz)."""

    def test_sayilar_sayisal_siralanir(self):
        ham = ['10', '2', '1', '11', '3', '20']
        self.assertEqual(sorted(ham, key=dogal_anahtar),
                         ['1', '2', '3', '10', '11', '20'])

    def test_karisik_adlar_coksmez(self):
        # int ile str doğrudan karşılaştırılırsa TypeError olurdu; olmamalı.
        ham = ['A2', '10', 'Zemin', '2', 'A10']
        sirali = sorted(ham, key=dogal_anahtar)
        # sayılar metinlerden önce; sayı ve metin blokları kendi içinde doğal
        self.assertEqual(sirali, ['2', '10', 'A2', 'A10', 'Zemin'])


class DaireSiralamaEndpointTest(TestCase):
    """`daireler_json` ucu doğal sırada dönmeli (Konum Yönetimi listesi ve tüm
    form açılırları bu uçtan beslenir)."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_ks', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_ks', password='Sifre12345!')
        self.santiye = Santiye.objects.create(name='KS Şantiyesi')
        self.admin.userprofile.santiye = self.santiye
        self.admin.userprofile.save()
        ada = Ada.objects.create(santiye=self.santiye, ad='Ada1')
        self.blok = Blok.objects.create(ada=ada, ad='A1')
        for no in ['3', '1', '11', '2', '10']:  # bilerek karışık ekleme sırası
            Daire.objects.create(blok=self.blok, ad=no)

    def test_daireler_dogal_siralanir(self):
        r = self.client.get(reverse('konum_daireler') + f'?blok={self.blok.id}')
        self.assertEqual(r.status_code, 200)
        adlar = [d['ad'] for d in json.loads(r.content)['sonuclar']]
        self.assertEqual(adlar, ['1', '2', '3', '10', '11'],
                         "daireler sayısal (doğal) sıralanmalı, string değil")
