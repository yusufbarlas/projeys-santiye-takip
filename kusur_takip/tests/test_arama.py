# -*- coding: utf-8 -*-
"""Sunucu tarafı arama (?ara=).

Arama eskiden TARAYICIDA çalışıyordu: JS satırların metnine bakıp eşleşmeyeni
gizliyordu. Sayfalama geldiğinde bu sessizce bozuldu — tarayıcıda yalnızca açık
sayfanın 50 satırı bulunur, dolayısıyla arama da yalnızca onları tarıyordu.
Kullanıcı 3.000 kayıtlık arşivde arayıp "kayıt yok" görebiliyordu ve hiçbir hata
verilmiyordu.

Buradaki asıl test `test_ikinci_sayfadaki_kayit_bulunur`: eski davranışta
kırmızıdır. Diğerleri aramanın yeni bir kaçak yolu açmadığını (görünürlük
kapsamı) ve ekranla çıktının aynı kümeyi gördüğünü korur.
"""
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
import io

from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet
from kusur_takip.views.ortak import SAYFA_BOYUTU

from .ortak import _konum, _sef_rol, _usta_rol


class AramaTestTemeli(TestCase):
    """Ortak kurulum: bir şantiye, bir şef, iki usta."""

    def setUp(self):
        self.santiye = Santiye.objects.create(name='Arama Şantiyesi')

        self.sef = User.objects.create_user('arama_sef', password='Sifre12345!')
        self.sef.userprofile.role = _sef_rol()
        self.sef.userprofile.santiye = self.santiye
        self.sef.userprofile.save()
        self.sef.userprofile.santiyeler.add(self.santiye)
        self.santiye.sefler.add(self.sef)

        self.ali = User.objects.create_user(
            'arama_ali', password='Sifre12345!', first_name='Ali', last_name='Yılmaz')
        self.ali.userprofile.role = _usta_rol()
        self.ali.userprofile.santiye = self.santiye
        self.ali.userprofile.save()
        self.ali.userprofile.santiyeler.add(self.santiye)

        self.konum = _konum(self.santiye)
        self.client = Client()
        self.client.login(username='arama_sef', password='Sifre12345!')

    def _kusur(self, baslik, aciklama='x', usta=None, durum='OPEN'):
        return Kusur.objects.create(
            santiye=self.santiye, title=baslik, description=aciklama, **self.konum,
            created_by=self.sef, assigned_to=usta or self.ali, status=durum)


class PanelAramaTest(AramaTestTemeli):

    def test_ikinci_sayfadaki_kayit_bulunur(self):
        """ASIL REGRESYON: aranan kayıt ilk sayfada olmasa da bulunmalı.

        Eski (tarayıcı içi) arama yalnızca açık sayfayı tarardı; bu test o
        davranışta kırmızıdır. Sayfa boyutundan fazla kayıt üretilir ve aranan
        kayıt bilerek EN YENİ olarak bırakılır — panel eskiden yeniye
        sıralandığı için (ilk giren en üstte) son sayfaya düşer.
        """
        for i in range(SAYFA_BOYUTU + 10):
            self._kusur(f'Sıradan kusur {i}')
        hedef = self._kusur('Zeminde çatlak var')

        # Önce kanıtla: hedef gerçekten ilk sayfada DEĞİL.
        ilk_sayfa = self.client.get(reverse('dashboard'))
        self.assertNotContains(ilk_sayfa, 'Zeminde çatlak var')

        # Arama onu yine de bulmalı.
        r = self.client.get(reverse('dashboard'), {'ara': 'çatlak'})
        self.assertContains(r, 'Zeminde çatlak var')
        self.assertEqual(r.context['toplam_kayit'], 1)
        self.assertEqual([k.pk for k in r.context['tum_isler']], [hedef.pk])

    def test_bos_arama_hicbir_seyi_suzmez(self):
        self._kusur('Birinci iş')
        self._kusur('İkinci iş')

        for deger in ('', '   '):
            r = self.client.get(reverse('dashboard'), {'ara': deger})
            self.assertEqual(r.context['toplam_kayit'], 2)

    def test_aciklama_konum_ve_usta_adinda_arar(self):
        self._kusur('Alfa', aciklama='fayans kırılmış')
        self._kusur('Beta', aciklama='y')

        # Açıklama
        r = self.client.get(reverse('dashboard'), {'ara': 'fayans'})
        self.assertEqual(r.context['toplam_kayit'], 1)

        # Usta adı — kayıtların ikisi de Ali'ye atalı
        r = self.client.get(reverse('dashboard'), {'ara': 'Yılmaz'})
        self.assertEqual(r.context['toplam_kayit'], 2)

        # Konum: `location` bir property'dir, arama ada/blok/daire/mahal
        # adlarına ayrı ayrı bakar. Bu kırılırsa FieldError alınır.
        r = self.client.get(reverse('dashboard'), {'ara': self.konum['mahal'].ad})
        self.assertEqual(r.context['toplam_kayit'], 2)

    def test_cimer_kayitlari_da_aranir(self):
        """Panel ikiz listedir: arama kusuru bulup CİMER'i atlamamalı."""
        self._kusur('Kusur tarafı')
        CimerSikayet.objects.create(
            santiye=self.santiye, baslik='Ortak kelime CİMER', detay='x', **self.konum,
            atanan_usta=self.ali, bildiren_sef=self.sef,
            resmi_sure_sonu=timezone.now().date())

        r = self.client.get(reverse('dashboard'), {'ara': 'Ortak kelime'})
        self.assertEqual(r.context['toplam_kayit'], 1)
        self.assertContains(r, 'Ortak kelime CİMER')

    def test_sonuc_yokken_arama_kutusu_ekranda_kalir(self):
        """Kutu kaybolursa kullanıcı terimi temizleyemez — çıkışsız ekran."""
        self._kusur('Var olan iş')

        r = self.client.get(reverse('dashboard'), {'ara': 'boyleBirSeyYok'})
        self.assertEqual(r.context['toplam_kayit'], 0)
        self.assertContains(r, 'name="ara"')
        self.assertContains(r, 'Aramayı Temizle')

    def test_sayfa_numarasi_aramaya_tasinmaz(self):
        """Arama formu 'sayfa' taşımaz: 7. sayfadayken arayan kullanıcı,
        3 sonuçlu bir aramanın boş 7. sayfasına düşmemeli."""
        for i in range(SAYFA_BOYUTU + 5):
            self._kusur(f'Doldurma {i}')
        self._kusur('Tekil hedef')

        r = self.client.get(reverse('dashboard'), {'ara': 'Tekil', 'sayfa': '2'})
        self.assertContains(r, 'Tekil hedef')

    def test_arama_santiye_filtresini_bozmaz(self):
        """Arama ile şantiye filtresi birlikte çalışmalı (ikisi de uygulanır)."""
        diger = Santiye.objects.create(name='Diğer Şantiye')
        self.sef.userprofile.santiyeler.add(diger)
        diger.sefler.add(self.sef)
        konum2 = _konum(diger)
        Kusur.objects.create(santiye=diger, title='Ortak sözcük burada', description='x',
                             **konum2, created_by=self.sef, assigned_to=self.ali)
        self._kusur('Ortak sözcük şurada')

        r = self.client.get(reverse('dashboard'),
                            {'ara': 'Ortak sözcük', 'santiye': self.santiye.pk})
        self.assertEqual(r.context['toplam_kayit'], 1)
        self.assertContains(r, 'Ortak sözcük şurada')
        self.assertNotContains(r, 'Ortak sözcük burada')


class AramaKapsamTest(AramaTestTemeli):
    """Arama YENİ BİR KAÇAK YOL AÇMAMALI.

    Görünürlük kuralları tek merkezdedir (views/kapsam.py). Arama o kapsamın
    ÜZERİNE uygulanır; kapsamın yerine değil. Bu ayrım kaybolursa bir usta,
    göremediği bir kaydı arayarak bulabilir."""

    def test_usta_baskasinin_isini_arayarak_bulamaz(self):
        veli = User.objects.create_user('arama_veli', password='Sifre12345!')
        veli.userprofile.role = SantiyeRolu.objects.create(
            name='Usta9', can_upload_completed_image=True)
        veli.userprofile.santiye = self.santiye
        veli.userprofile.save()
        veli.userprofile.santiyeler.add(self.santiye)

        self._kusur('Alinin gizli isi', usta=self.ali)

        self.client.logout()
        self.client.login(username='arama_veli', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'), {'ara': 'gizli'})
        self.assertEqual(r.context['toplam_kayit'], 0)
        self.assertNotContains(r, 'Alinin gizli isi')

    def test_baska_santiyenin_kaydi_aramayla_sizmaz(self):
        yabanci = Santiye.objects.create(name='Yabancı Şantiye')
        konum2 = _konum(yabanci)
        yabanci_usta = User.objects.create_user('arama_yabanci', password='Sifre12345!')
        # Rol adı benzersizdir; setUp'taki 'Taşeron Usta' rolü yeniden kullanılır.
        yabanci_usta.userprofile.role = self.ali.userprofile.role
        yabanci_usta.userprofile.santiye = yabanci
        yabanci_usta.userprofile.save()
        Kusur.objects.create(santiye=yabanci, title='Yabanci santiye isi', description='x',
                             **konum2, created_by=self.sef, assigned_to=yabanci_usta)

        r = self.client.get(reverse('dashboard'), {'ara': 'Yabanci'})
        self.assertEqual(r.context['toplam_kayit'], 0)


class ArsivAramaTest(AramaTestTemeli):
    """Arşivde arama ekranı VE çıktıları aynı kümeye indirmeli."""

    def setUp(self):
        super().setUp()
        self._kusur('Kapali catlak isi', durum='CLOSED')
        self._kusur('Kapali boya isi', durum='CLOSED')

    def test_ekranda_suzuyor(self):
        r = self.client.get(reverse('is_arsivi'), {'ara': 'catlak'})
        self.assertContains(r, 'Kapali catlak isi')
        self.assertNotContains(r, 'Kapali boya isi')

    def test_excel_ciktisi_ekranla_ayni_kumeyi_verir(self):
        """Kullanıcı arayıp Excel'e basınca aradığından fazlasını indirmemeli."""
        r = self.client.get(reverse('is_arsivi_excel'), {'ara': 'catlak'})
        self.assertEqual(r.status_code, 200)

        wb = load_workbook(io.BytesIO(r.content))
        satirlar = list(wb.active.iter_rows(min_row=2, values_only=True))
        basliklar = [s[1] for s in satirlar]
        self.assertIn('Kapali catlak isi', basliklar)
        self.assertNotIn('Kapali boya isi', basliklar)

    def test_pdf_ciktisi_da_suzuluyor(self):
        r = self.client.get(reverse('is_arsivi_pdf'), {'ara': 'catlak'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))


class CimerListesiAramaTest(AramaTestTemeli):

    def _cimer(self, baslik):
        return CimerSikayet.objects.create(
            santiye=self.santiye, baslik=baslik, detay='x', **self.konum,
            atanan_usta=self.ali, bildiren_sef=self.sef,
            resmi_sure_sonu=timezone.now().date())

    def test_listede_suzuyor(self):
        self._cimer('Su basmasi sikayeti')
        self._cimer('Gurultu sikayeti')

        r = self.client.get(reverse('cimer_listesi'), {'ara': 'Su basmasi'})
        self.assertContains(r, 'Su basmasi sikayeti')
        self.assertNotContains(r, 'Gurultu sikayeti')

    def test_ikinci_sayfadaki_sikayet_bulunur(self):
        hedef = self._cimer('Tekil sikayet kaydi')
        for i in range(SAYFA_BOYUTU + 5):
            self._cimer(f'Siradan sikayet {i}')

        r = self.client.get(reverse('cimer_listesi'), {'ara': 'Tekil sikayet'})
        self.assertContains(r, 'Tekil sikayet kaydi')
        self.assertEqual([o.pk for o in r.context['sikayetler']], [hedef.pk])
