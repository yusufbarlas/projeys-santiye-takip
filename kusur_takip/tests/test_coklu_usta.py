# -*- coding: utf-8 -*-
"""G9 — bir göreve ÇOKLU usta. Sahaya çift usta gidebilir; kayıt tektir,
"biri bitirince yeter". Temsilci FK (assigned_to/atanan_usta) + M2M (atanan_ustalar).

Kusur ve CİMER ikizdir; kritik senaryolar her iki tarafta da doğrulanır."""
import io
import shutil
import tempfile

from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, Client, override_settings
from django.urls import reverse

from kusur_takip.forms import GorevAtaForm
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet
from kusur_takip.views.kapsam import gorunur_kusurlar, gorunur_cimerler
from .ortak import _konum


def _foto(ad='foto.jpg'):
    img = Image.new('RGB', (200, 150), (100, 120, 80))
    tampon = io.BytesIO()
    img.save(tampon, format='JPEG')
    return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')


class CokluUstaTestTemeli(TestCase):
    """Ortak kurulum: aynı kısım şefine bağlı iki usta (usta1, usta2), farklı
    kısım şefine bağlı usta3, başka şantiyede usta_b, atama yetkili şef."""

    def setUp(self):
        call_command('kurulum', verbosity=0, stdout=io.StringIO())
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()

        self.a = Santiye.objects.create(name='G9 A Şantiyesi')
        self.b = Santiye.objects.create(name='G9 B Şantiyesi')
        self.admin = User.objects.create_superuser('admin_g9', 'a@a.com', 'Sifre12345!')

        self.kisim1 = self._kisi('kisim1_g9', 'Kısım Şefi', self.a)
        self.kisim2 = self._kisi('kisim2_g9', 'Kısım Şefi', self.a)
        self.sef = self._kisi('sef_g9', 'Şantiye Şefi', self.a)
        self.a.sefler.add(self.sef)

        self.usta1 = self._kisi('usta1_g9', 'Taşeron Usta', self.a, parent=self.kisim1)
        self.usta2 = self._kisi('usta2_g9', 'Taşeron Usta', self.a, parent=self.kisim1)
        self.usta3 = self._kisi('usta3_g9', 'Taşeron Usta', self.a, parent=self.kisim2)
        self.usta_b = self._kisi('ustab_g9', 'Taşeron Usta', self.b, parent=self.kisim1)

        self.konum = _konum(self.a)

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    def _kisi(self, username, rol_adi, santiye, parent=None):
        u = User.objects.create_user(username, password='Sifre12345!', first_name=username)
        prof = u.userprofile
        prof.role = SantiyeRolu.objects.get(name=rol_adi)
        prof.santiye = santiye
        prof.parent_manager = parent
        prof.save()
        prof.santiyeler.add(santiye)
        return u

    def _kusur(self, ustalar, status='OPEN', santiye=None):
        santiye = santiye or self.a
        k = Kusur.objects.create(
            santiye=santiye, title='Çift usta işi', description='x', **_konum(santiye),
            created_by=self.admin, status=status,
            assigned_to=ustalar[0] if ustalar else None,
        )
        k.atanan_ustalar.set(ustalar)
        return k


class GorunurlukVeErisim(CokluUstaTestTemeli):
    def test_atanan_her_iki_usta_da_gorur(self):
        k = self._kusur([self.usta1, self.usta2])
        self.assertIn(k, gorunur_kusurlar(self.usta1))
        self.assertIn(k, gorunur_kusurlar(self.usta2),
                      "temsilci olmayan ikinci usta da kaydı görmeli")

    def test_atanmamis_usta_gormez(self):
        k = self._kusur([self.usta1])
        self.assertNotIn(k, gorunur_kusurlar(self.usta2))

    def test_gorunurluk_distinct_cift_satir_uretmez(self):
        """M2M join satır çoğaltır; distinct olmazsa aynı kayıt birden çok gelir."""
        self._kusur([self.usta1, self.usta2])
        qs = gorunur_kusurlar(self.usta1)
        self.assertEqual(qs.filter(title='Çift usta işi').count(), 1)

    def test_ikinci_usta_detay_acabilir(self):
        k = self._kusur([self.usta1, self.usta2])
        self.client.login(username='usta2_g9', password='Sifre12345!')
        r = self.client.get(reverse('kusur_detay', args=[k.pk]))
        self.assertEqual(r.status_code, 200)


class BiriBitirinceYeter(CokluUstaTestTemeli):
    def test_biri_baslar_digeri_bitirir(self):
        k = self._kusur([self.usta1, self.usta2])
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            # usta1 işe başlar
            self.client.login(username='usta1_g9', password='Sifre12345!')
            self.client.post(reverse('kusur_durum_guncelle', args=[k.pk]), {
                'action': 'basla', 'giris_notu': 'Başladık', 'baslangic_foto': _foto(),
            })
            k.refresh_from_db()
            self.assertEqual(k.status, 'IN_PROGRESS')

            # usta2 (temsilci DEĞİL) işi bitirir — "biri yeter"
            self.client.login(username='usta2_g9', password='Sifre12345!')
            self.client.post(reverse('kusur_durum_guncelle', args=[k.pk]), {
                'action': 'complete', 'kapanis_notu': 'Bitti', 'completed_image': _foto(),
            })
        k.refresh_from_db()
        self.assertEqual(k.status, 'MASTER_CONTROL',
                         "atananlardan herhangi biri işi bitirebilmeli")

    def test_atanmamis_usta_ise_baslayamaz(self):
        k = self._kusur([self.usta1])
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.login(username='usta2_g9', password='Sifre12345!')
            r = self.client.post(reverse('kusur_durum_guncelle', args=[k.pk]), {
                'action': 'basla', 'giris_notu': 'İzinsiz', 'baslangic_foto': _foto(),
            })
        self.assertEqual(r.status_code, 403)
        k.refresh_from_db()
        self.assertEqual(k.status, 'OPEN')


class AtamaFormuDogrulama(CokluUstaTestTemeli):
    def _form_veri(self, ustalar, santiye):
        kn = _konum(santiye)
        return {
            'title': 'GOREV', 'description': 'x', 'santiye': santiye.id,
            'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
            'atanan_ustalar': [u.id for u in ustalar],
        }

    def test_ayni_kisim_sefine_bagli_ikili_gecerli(self):
        form = GorevAtaForm(data=self._form_veri([self.usta1, self.usta2], self.a),
                            request_user=self.admin)
        self.assertTrue(form.is_valid(), form.errors.as_text())

    def test_farkli_kisim_sefine_bagli_reddedilir(self):
        form = GorevAtaForm(data=self._form_veri([self.usta1, self.usta3], self.a),
                            request_user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn('atanan_ustalar', form.errors)
        self.assertIn('kısım şef', ' '.join(form.errors['atanan_ustalar']).lower())

    def test_farkli_santiye_ustasi_reddedilir(self):
        form = GorevAtaForm(data=self._form_veri([self.usta1, self.usta_b], self.a),
                            request_user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn('atanan_ustalar', form.errors)

    def test_gorev_ata_view_iki_ustayi_kaydeder(self):
        self.client.login(username='admin_g9', password='Sifre12345!')
        r = self.client.post(reverse('gorev_ata'), self._form_veri([self.usta1, self.usta2], self.a))
        self.assertEqual(r.status_code, 302)
        k = Kusur.objects.get(title='GOREV')
        self.assertEqual(set(k.atanan_ustalar.all()), {self.usta1, self.usta2})
        self.assertIn(k.assigned_to, (self.usta1, self.usta2), "temsilci atananlardan biri olmalı")
        # Her iki ustaya da 'git bak' bildirimi
        self.assertEqual(self.usta1.bildirimler.filter(mesaj__icontains='yeni bir iş atandı').count(), 1)
        self.assertEqual(self.usta2.bildirimler.filter(mesaj__icontains='yeni bir iş atandı').count(), 1)


class DosyaCiktisi(CokluUstaTestTemeli):
    def test_csv_coklu_usta_adini_yazar(self):
        self._kusur([self.usta1, self.usta2])
        self.client.login(username='admin_g9', password='Sifre12345!')
        r = self.client.get(reverse('kusur_export_csv'))
        icerik = r.content.decode('utf-8')
        self.assertIn('usta1_g9', icerik)
        self.assertIn('usta2_g9', icerik)


class SonradanUstaYonet(CokluUstaTestTemeli):
    def test_sef_ikinci_usta_ekler_bildirim_gider(self):
        k = self._kusur([self.usta1])
        self.client.login(username='sef_g9', password='Sifre12345!')
        r = self.client.post(reverse('kusur_usta_yonet', args=[k.pk]),
                             {'ustalar': [self.usta1.id, self.usta2.id]})
        self.assertEqual(r.status_code, 302)
        k.refresh_from_db()
        self.assertEqual(set(k.atanan_ustalar.all()), {self.usta1, self.usta2})
        self.assertIn(k, gorunur_kusurlar(self.usta2))
        self.assertEqual(self.usta2.bildirimler.filter(mesaj__icontains='yeni bir iş atandı').count(), 1)
        self.assertEqual(self.usta1.bildirimler.filter(mesaj__icontains='yeni bir iş atandı').count(), 0,
                         "zaten atanmış ustaya tekrar bildirim gitmemeli")

    def test_temsilci_cikarilinca_senkronlanir(self):
        k = self._kusur([self.usta1, self.usta2])  # temsilci usta1
        self.client.login(username='sef_g9', password='Sifre12345!')
        self.client.post(reverse('kusur_usta_yonet', args=[k.pk]), {'ustalar': [self.usta2.id]})
        k.refresh_from_db()
        self.assertEqual(set(k.atanan_ustalar.all()), {self.usta2})
        self.assertEqual(k.assigned_to, self.usta2, "temsilci kalan ustaya senkronlanmalı")

    def test_yetkisiz_usta_yonetemez(self):
        k = self._kusur([self.usta1])
        self.client.login(username='usta1_g9', password='Sifre12345!')  # can_manage_team yok
        r = self.client.post(reverse('kusur_usta_yonet', args=[k.pk]),
                             {'ustalar': [self.usta1.id, self.usta2.id]})
        self.assertEqual(r.status_code, 302)  # yetkisiz -> yönlendirme
        k.refresh_from_db()
        self.assertEqual(set(k.atanan_ustalar.all()), {self.usta1}, "değişmemeli")

    def test_kontrol_asamasinda_degistirilemez(self):
        k = self._kusur([self.usta1], status='MASTER_CONTROL')
        self.client.login(username='sef_g9', password='Sifre12345!')
        r = self.client.post(reverse('kusur_usta_yonet', args=[k.pk]),
                             {'ustalar': [self.usta1.id, self.usta2.id]})
        self.assertEqual(r.status_code, 302)
        k.refresh_from_db()
        self.assertEqual(set(k.atanan_ustalar.all()), {self.usta1},
                         "kısım şefine gittikten sonra usta değiştirilemez")

    def test_farkli_kisim_sefi_sonradan_da_reddedilir(self):
        k = self._kusur([self.usta1])
        self.client.login(username='sef_g9', password='Sifre12345!')
        self.client.post(reverse('kusur_usta_yonet', args=[k.pk]),
                         {'ustalar': [self.usta1.id, self.usta3.id]})
        k.refresh_from_db()
        self.assertEqual(set(k.atanan_ustalar.all()), {self.usta1},
                         "farklı kısım şefine bağlı usta sonradan da eklenemez")


class CimerIkizi(CokluUstaTestTemeli):
    def _cimer(self, ustalar, durum='OPEN'):
        c = CimerSikayet.objects.create(
            santiye=self.a, baslik='CİMER çift usta', detay='x', **_konum(self.a),
            bildiren_sef=self.sef, durum=durum, resmi_sure_sonu='2026-12-31',
            atanan_usta=ustalar[0] if ustalar else None,
        )
        c.atanan_ustalar.set(ustalar)
        return c

    def test_ikinci_usta_gorur_ve_bitirir(self):
        c = self._cimer([self.usta1, self.usta2])
        self.assertIn(c, gorunur_cimerler(self.usta2))
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.login(username='usta1_g9', password='Sifre12345!')
            self.client.post(reverse('cimer_durum_guncelle', args=[c.pk]), {
                'action': 'basla', 'giris_notu': 'Başla', 'baslangic_foto': _foto(),
            })
            self.client.login(username='usta2_g9', password='Sifre12345!')
            self.client.post(reverse('cimer_durum_guncelle', args=[c.pk]), {
                'action': 'complete', 'kapanis_notu': 'Bitti', 'completed_image': _foto(),
            })
        c.refresh_from_db()
        # CİMER'de kontrol aşamasının adı 'CONTROL' (kusur ikizinde 'MASTER_CONTROL').
        self.assertEqual(c.durum, 'CONTROL')


class TekUstaRegresyon(CokluUstaTestTemeli):
    def test_tek_usta_akisi_bozulmadan_calisir(self):
        k = self._kusur([self.usta1])
        self.assertIn(k, gorunur_kusurlar(self.usta1))
        self.assertEqual(k.assigned_to, self.usta1)
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.login(username='usta1_g9', password='Sifre12345!')
            self.client.post(reverse('kusur_durum_guncelle', args=[k.pk]), {
                'action': 'basla', 'giris_notu': 'Tek usta', 'baslangic_foto': _foto(),
            })
        k.refresh_from_db()
        self.assertEqual(k.status, 'IN_PROGRESS')
