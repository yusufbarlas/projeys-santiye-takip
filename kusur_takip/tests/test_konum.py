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


class KonumCizimDaraltmaTest(TestCase):
    """C17 (31 Tem 2026) — konum açılırları HTML'e BASILMAZ, JS doldurur.

    ÖLÇÜM (1.080 daire / 72 blok / 6 ada / 31 mahal ile):
        önce  ~1.269 <option>, ~48 KB HTML, tarayıcıda 174 ms
        sonra      4 <option>,   614 bayt

    Bu emeğin tamamı zaten boşa gidiyordu: `parts/konum_cascading.html`
    sayfa yüklenir yüklenmez her select'in innerHTML'ini silip AJAX'tan
    yeniden dolduruyor.
    """

    def setUp(self):
        self.admin = User.objects.create_superuser('admin_c17', 'a@a.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='C17 Şantiyesi', is_active=True)
        self.admin.userprofile.santiye = self.santiye
        self.admin.userprofile.save()
        self.ada = Ada.objects.create(santiye=self.santiye, ad='Ada1')
        self.blok = Blok.objects.create(ada=self.ada, ad='A1')
        self.daireler = [Daire.objects.create(blok=self.blok, ad=str(i)) for i in range(1, 41)]

    def _form(self, **kw):
        from kusur_takip.forms import GorevAtaForm
        return GorevAtaForm(request_user=self.admin, **kw)

    def test_bos_formda_daire_secenekleri_BASILMAZ(self):
        """40 daire varken HTML'e yalnızca boş etiket basılmalı."""
        html = str(self._form()['daire'])
        self.assertEqual(html.count('<option'), 1,
                         f"Sadece boş etiket beklenirdi; çizilen: {html.count('<option')} option. "
                         "Sunucu tarafı çizim geri gelmiş olabilir (C17).")

    def test_QUERYSET_GENIS_KALIR(self):
        """⚠️ C17'nin EN KRİTİK ayrımı — bu test kırmızıysa güvenlik değil,
        kullanılabilirlik de bozulur.

        Daraltılan yalnızca ÇİZİM (`widget.choices`). Doğrulama `queryset`
        üzerinden yapılır; queryset de daraltılırsa geçerli bir daire bile
        "Geçerli bir seçim yapınız" hatası alır ve form hiç gönderilemez.
        """
        self.assertEqual(self._form().fields['daire'].queryset.count(), 40,
                         "daire queryset'i daralmış — doğrulama kırılır.")

    def test_gecerli_daire_POST_edilebilir(self):
        """Çizilmeyen bir seçenek yine de kabul edilmeli (JS onu AJAX'la ekliyor)."""
        d = self.daireler[-1]
        form = self._form(data={
            'title': 'T', 'description': 'x', 'santiye': self.santiye.id,
            'ada': self.ada.id, 'blok': self.blok.id, 'daire': d.id,
        })
        form.is_valid()
        self.assertNotIn('daire', form.errors,
                         "HTML'e basılmayan geçerli daire reddedildi — queryset daralmış olabilir.")

    def test_HATALI_POSTTA_SECILI_DAIRE_KAYBOLMAZ(self):
        """⚠️ C17'nin tuzağı: form hatayla dönünce kullanıcının seçtiği daire
        HTML'de OLMALI.

        JS seçimi `sel.value` ile okuyup koruyor (konum_cascading.html:21) ve
        okuma, silmeden ÖNCE oluyor. Seçili option HTML'de yoksa `sel.value`
        boş döner ve kullanıcının girdiği daire SESSİZCE kaybolur — form
        yeniden doldurulmak zorunda kalır.
        """
        d = self.daireler[0]
        form = self._form(data={'daire': d.id, 'title': '', 'santiye': self.santiye.id})
        form.is_valid()   # title boş → form hatalı döner
        html = str(form['daire'])
        self.assertIn(f'value="{d.id}"', html,
                      "Hatalı POST sonrası seçili daire HTML'den düşmüş — kullanıcı seçimini kaybeder.")
        self.assertIn('selected', html, "Seçili daire 'selected' işaretli olmalı.")

    def test_kapsam_disi_daire_HALA_reddedilir(self):
        """Çizim daraltması izolasyonu ZAYIFLATMAMALI."""
        baska = Santiye.objects.create(name='Yabancı', is_active=True)
        b_ada = Ada.objects.create(santiye=baska, ad='YAda')
        b_blok = Blok.objects.create(ada=b_ada, ad='YB')
        b_daire = Daire.objects.create(blok=b_blok, ad='9')
        sef = User.objects.create_user('sef_c17', password='Sifre12345!')
        sef.userprofile.santiye = self.santiye
        sef.userprofile.save()
        from kusur_takip.forms import GorevAtaForm
        form = GorevAtaForm(request_user=sef, data={
            'title': 'T', 'description': 'x', 'santiye': self.santiye.id,
            'ada': self.ada.id, 'blok': self.blok.id, 'daire': b_daire.id,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('daire', form.errors,
                      "Başka şantiyenin dairesi kabul edildi — izolasyon delinmiş.")
