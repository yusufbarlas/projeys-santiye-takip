# -*- coding: utf-8 -*-
"""C10 — /media/ yetkili sunum.

Bu testler yaşanmış bir açığı korur: /media/ altındaki tüm fotoğraf ve videolar
hiçbir yetki kontrolünden geçmeden sunuluyordu (adresi bilen giriş bile yapmadan
açabiliyordu) ve MEDIA_ROOT tüm kiracılar için tek olduğundan bu firmalar arasında
da geçerliydi.

Korunan kural: DOSYANIN GÖRÜNÜRLÜĞÜ, BAĞLI OLDUĞU KAYDIN GÖRÜNÜRLÜĞÜDÜR.
Yani panelde göremediğin bir kaydın fotoğrafını da açamazsın — bu, dışa aktarım
uçlarında bir kez yaşanmış hata sınıfının aynısıdır.
"""
import io
import shutil
import tempfile
from urllib.parse import quote

from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, override_settings
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, KusurIlkGorseli

from .ortak import _konum

GECICI_MEDYA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=GECICI_MEDYA, MEDYA_X_ACCEL=True)
class MedyaErisimTest(TestCase):
    """X-Accel açık (canlıdaki davranış) — Django dosyayı okumaz, nginx'e devreder."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(GECICI_MEDYA, ignore_errors=True)
        super().tearDownClass()

    @staticmethod
    def _foto(ad='kanit.jpg'):
        img = Image.new('RGB', (40, 40), (7, 7, 7))
        t = io.BytesIO()
        img.save(t, format='JPEG')
        return SimpleUploadedFile(ad, t.getvalue(), content_type='image/jpeg')

    def setUp(self):
        self.client = Client()
        self.santiye = Santiye.objects.create(name='Medya Şantiyesi')
        self.diger = Santiye.objects.create(name='Öteki Şantiye')

        usta_rol = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_view_defects=True, can_upload_completed_image=True)
        sef_rol = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_defects=True, can_view_all_defects=True)

        def _kur(ad, rol, santiye):
            u = User.objects.create_user(ad, password='Sifre12345!')
            p = u.userprofile
            p.role = rol
            p.santiye = santiye
            p.save()
            p.santiyeler.add(santiye)
            return u

        self.usta = _kur('medya_usta', usta_rol, self.santiye)
        self.baska_usta = _kur('medya_usta2', usta_rol, self.santiye)
        self.sef = _kur('medya_sef', sef_rol, self.santiye)
        self.oteki_sef = _kur('medya_sef2', sef_rol, self.diger)

        # Ustaya ATANMIŞ kusur + fotoğrafı
        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Medyalı kusur', description='x',
            **_konum(self.santiye), created_by=self.sef,
            assigned_to=self.usta, status='OPEN',
            initial_image=self._foto())
        self.yol = self.kusur.initial_image.name

    def _ac(self, kullanici, yol=None):
        if kullanici:
            self.client.login(username=kullanici, password='Sifre12345!')
        return self.client.get('/media/' + (yol if yol is not None else self.yol))

    # --- ERİŞİM KURALI ---

    def test_anonim_acamaz(self):
        """Açığın kendisi: giriş yapmadan dosya açılabiliyordu."""
        r = self._ac(None)
        self.assertNotEqual(r.status_code, 200, 'giriş yapmadan medya açılmamalı')

    def test_atanan_usta_acar(self):
        r = self._ac('medya_usta')
        self.assertEqual(r.status_code, 200)

    def test_baska_usta_acamaz(self):
        """Usta yalnızca kendine atanan işleri görür — fotoğrafı da öyle."""
        r = self._ac('medya_usta2')
        self.assertEqual(r.status_code, 404)

    def test_kendi_santiyesinin_sefi_acar(self):
        r = self._ac('medya_sef')
        self.assertEqual(r.status_code, 200)

    def test_baska_santiyenin_sefi_acamaz(self):
        """Şantiye izolasyonu dosyada da geçerli olmalı."""
        r = self._ac('medya_sef2')
        self.assertEqual(r.status_code, 404)

    def test_alt_modeldeki_gorsel_de_korunur(self):
        """Kusur.initial_image dışında, KusurIlkGorseli gibi alt tablolar da."""
        g = KusurIlkGorseli.objects.create(defect=self.kusur, image=self._foto('ek.jpg'))
        self.assertEqual(self._ac('medya_usta', g.image.name).status_code, 200)
        self.client.logout()
        self.assertEqual(self._ac('medya_usta2', g.image.name).status_code, 404)

    def test_haritada_olmayan_yol_kapali(self):
        """Varsayılan KAPALI: tanınmayan klasör açılmaz.

        Yeni bir medya alanı eklenip kapsam.py'deki haritaya yazılmazsa dosya
        erişilemez olur — sessizce herkese açılmasındansa doğru olan budur."""
        r = self._ac('medya_sef', 'rastgele/klasor/dosya.jpg')
        self.assertEqual(r.status_code, 404)

    def test_silinen_kaydin_dosyasi_acilmaz(self):
        """Kayıt gidince dosya sahipsiz kalır; sahipsiz dosya açılmamalı."""
        yol = self.yol
        self.kusur.delete()
        r = self._ac('medya_sef', yol)
        self.assertEqual(r.status_code, 404)

    # --- GÖNDERİM KATMANI ---

    def test_x_accel_basligi_dogru(self):
        """Django dosyayı OKUMAZ; nginx'in internal bloğuna devreder."""
        r = self._ac('medya_usta')
        self.assertEqual(r['X-Accel-Redirect'], '/korumali-medya/' + self.yol)
        self.assertEqual(r.content, b'', 'gövde boş olmalı — baytları nginx gönderir')

    def test_turkce_karakterli_dosya_kacislanir(self):
        """nginx X-Accel-Redirect'te KAÇIŞLANMIŞ URI bekler; kaçışlanmazsa
        Türkçe karakterli dosyalar sessizce 404 döner (depoda böyle dosyalar var)."""
        k = Kusur.objects.create(
            santiye=self.santiye, title='Türkçe adlı', description='x',
            **_konum(self.santiye), created_by=self.sef,
            assigned_to=self.usta, status='OPEN',
            initial_image=self._foto('KAYABAŞI.jpg'))
        r = self._ac('medya_usta', k.initial_image.name)
        self.assertEqual(r.status_code, 200)
        basluk = r['X-Accel-Redirect']
        self.assertNotIn('Ş', basluk, 'ham Türkçe karakter kalmamalı')
        self.assertEqual(basluk, '/korumali-medya/' + quote(k.initial_image.name, safe='/'))


@override_settings(MEDIA_ROOT=GECICI_MEDYA, MEDYA_X_ACCEL=False)
class MedyaGelistirmeSunumuTest(TestCase):
    """X-Accel kapalı (yerel geliştirme): nginx yokken dosyayı Django sunar.

    Bu ayrım olmasaydı yerelde her fotoğraf boş yanıt olarak görünürdü —
    tarayıcı X-Accel-Redirect başlığını anlamaz."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(GECICI_MEDYA, ignore_errors=True)
        super().tearDownClass()

    def test_dosya_icerigi_doner(self):
        santiye = Santiye.objects.create(name='Yerel Şantiye')
        rol = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_defects=True, can_view_all_defects=True)
        u = User.objects.create_user('yerel_sef', password='Sifre12345!')
        p = u.userprofile
        p.role = rol
        p.santiye = santiye
        p.save()
        p.santiyeler.add(santiye)

        img = Image.new('RGB', (30, 30), (1, 2, 3))
        t = io.BytesIO()
        img.save(t, format='JPEG')
        k = Kusur.objects.create(
            santiye=santiye, title='Yerel', description='x', **_konum(santiye),
            created_by=u, status='OPEN',
            initial_image=SimpleUploadedFile('yerel.jpg', t.getvalue(),
                                             content_type='image/jpeg'))

        self.client.login(username='yerel_sef', password='Sifre12345!')
        r = self.client.get('/media/' + k.initial_image.name)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('X-Accel-Redirect', r)
        icerik = b''.join(r.streaming_content) if r.streaming else r.content
        self.assertGreater(len(icerik), 0, 'geliştirmede dosyanın kendisi dönmeli')
