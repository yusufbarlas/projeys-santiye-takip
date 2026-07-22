# -*- coding: utf-8 -*-
"""Ada filtresi: aynı adlı adalar farklı şantiyelerde birleşmemeli."""
from django.contrib.auth.models import User
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim

from .ortak import _konum


class AdaFiltresiTest(TestCase):
    """C1: aynı adlı adalar farklı şantiyelerde BİRLEŞMEMELİ.

    `Ada` benzersizlik kısıtı (santiye, ad) — yani iki şantiyede aynı adlı ada
    olabilir ve gerçekte olur ("1. Ada" her şantiyede vardır). Ekranlar ada
    filtresini ADA ADI üzerinden kuruyordu: `filter(ada__ad='1. Ada')`. Şantiye
    sekmesi 'tümü' iken (çok şantiyeli şef ve TÜM TOKİ/UBM kullanıcıları için
    varsayılan) bu iki farklı adayı tek adaymış gibi birleştirip sayıları
    şişiriyordu.

    Tek şantiye varken görünmeyen, ikinci şantiye açılınca sessizce yanlış sayı
    üreten türden bir hata — kimse fark etmez, rapor yanlış çıkar.
    """

    def setUp(self):
        self.admin = User.objects.create_superuser('ada_admin', 'a@a.com', 'Sifre12345!')
        self.santiyeA = Santiye.objects.create(name='Şantiye A')
        self.santiyeB = Santiye.objects.create(name='Şantiye B')

        # İKİ ŞANTİYEDE AYNI ADLI ADA — kısıt buna izin verir.
        self.adaA = Ada.objects.create(santiye=self.santiyeA, ad='1. Ada')
        self.adaB = Ada.objects.create(santiye=self.santiyeB, ad='1. Ada')

        self.konumA = self._konum(self.adaA, self.santiyeA)
        self.konumB = self._konum(self.adaB, self.santiyeB)

        # A'da 1, B'de 2 kusur
        Kusur.objects.create(title='A-1', description='x', **self.konumA,
                             created_by=self.admin, santiye=self.santiyeA, status='OPEN')
        for i in range(2):
            Kusur.objects.create(title=f'B-{i}', description='x', **self.konumB,
                                 created_by=self.admin, santiye=self.santiyeB, status='OPEN')

        self.client.login(username='ada_admin', password='Sifre12345!')

    def _konum(self, ada, santiye):
        b = Blok.objects.create(ada=ada, ad='Blok1')
        d = Daire.objects.create(blok=b, ad='D1')
        m = Mahal.objects.get_or_create(santiye=santiye, ad='Salon')[0]
        return {'ada': ada, 'blok': b, 'daire': d, 'mahal': m}

    def test_ada_filtresi_santiyeleri_birlestirmez(self):
        """'Tüm şantiyeler' görünümünde A'nın adasını süzünce SADECE A'nın
        kaydı gelmeli. Ada adına göre süzülseydi 3 kayıt dönerdi."""
        c = self.client.get(reverse('dashboard') + f'?ada={self.adaA.id}').context
        self.assertEqual(c['total_count'], 1,
                         "aynı adlı ada başka şantiyeden kayıt getirmemeli")
        self.assertEqual([i.title for i in c['tum_isler']], ['A-1'])

    def test_ada_listesi_ayni_adi_iki_kez_tasir(self):
        """İki ayrı ada, adları aynı olsa bile listede AYRI seçenek olmalı —
        yoksa kullanıcı birini seçemez."""
        c = self.client.get(reverse('dashboard')).context
        kimlikler = [str(a[0]) for a in c['ada_list']]
        self.assertIn(str(self.adaA.id), kimlikler)
        self.assertIn(str(self.adaB.id), kimlikler)
        self.assertEqual(len(c['ada_list']), 2)

    def test_baslikta_ada_ADI_gorunur_numara_degil(self):
        """Filtre değeri artık id; ekranda id'nin kendisi GÖRÜNMEMELİ.
        Bu hata bu projede bir kez yaşandı (ada FK'ye dönerken numara basıldı)."""
        r = self.client.get(reverse('dashboard') + f'?ada={self.adaA.id}')
        self.assertEqual(r.context['active_ada_adi'], '1. Ada')
        self.assertContains(r, '1. Ada')

    def test_is_analizi_de_birlestirmez(self):
        c = self.client.get(reverse('is_analizi') + f'?ada={self.adaA.id}').context
        self.assertEqual(c['total_defects'], 1)

    def test_arsiv_ada_filtresi_de_birlestirmez(self):
        Kusur.objects.filter(title='A-1').update(status='CLOSED')
        Kusur.objects.filter(title__startswith='B-').update(status='CLOSED')
        c = self.client.get(reverse('is_arsivi') + f'?ada={self.adaA.id}').context
        self.assertEqual(c['toplam'], 1)
