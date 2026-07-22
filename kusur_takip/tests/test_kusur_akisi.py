# -*- coding: utf-8 -*-
"""Kusur ve CİMER iş akışı: bildirim, atama, iki aşamalı kanıt, görseller."""
from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from kusur_takip.forms import SantiyeForm, GorevAtaForm, TalepAtamaForm, KusurEkleForm, CimerSikayetEkleForm
from kusur_takip.gorsel import kucult
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim
import io
import shutil
import tempfile

from .ortak import _konum, _sef_rol, _usta_rol


class SerbestMetinTest(TestCase):
    """ada / blok / daire artık serbest metin — her değeri kabul eder."""

    def test_serbest_ada_blok_daire(self):
        rol = _sef_rol()
        sef = User.objects.create_user('sef_y', password='Sifre12345!')
        sef.userprofile.role = rol
        sef.userprofile.save()
        k = Kusur.objects.create(
            title='K', description='x', **_konum(), created_by=sef, assigned_to=sef, status='OPEN',
        )
        self.assertEqual(k.ada.ad, 'Ada1')
        self.assertEqual(k.daire.ad, 'D1')
        self.assertEqual(k.location, 'Ada1 - Blok1 Blok - Daire D1 - Salon')



class GorselTest(TestCase):
    """Fotoğraf yükleme: otomatik küçültme ve arayüzde görünme."""

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_g', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_g', password='Sifre12345!')
        self.rol = _usta_rol()

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(genislik=3000, yukseklik=2000, ad='telefon.jpg'):
        """Telefondan çekilmiş gibi büyük bir fotoğraf."""
        img = Image.new('RGB', (genislik, yukseklik), (200, 150, 60))
        tampon = io.BytesIO()
        img.save(tampon, format='JPEG', quality=95)
        return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')

    def test_santiye_kapagi_otomatik_kuculur(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.post(reverse('santiye_ekle'), {
                'name': 'Kayaşehir', 'address': 'İstanbul', 'is_active': 'on', 'kapak': self._foto(),
            })

            st = Santiye.objects.get(name='Kayaşehir')
            self.assertTrue(st.kapak)
            with Image.open(st.kapak.path) as img:
                genislik, yukseklik = img.size
            # 1600x900 kutusuna sığdırılır (oran korunarak)
            self.assertLessEqual(genislik, 1600)
            self.assertLessEqual(yukseklik, 900)

    def test_profil_fotografi_kuculur_ve_menude_gorunur(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.post(reverse('ekip_ekle'), {
                'username': 'ali_g', 'first_name': 'Ali', 'last_name': 'Usta', 'email': 'a@x.com',
                'password': 'Sifre12345!', 'role': self.rol.pk, 'foto': self._foto(1200, 1200, 'p.jpg'),
            })

            prof = User.objects.get(username='ali_g').userprofile
            self.assertTrue(prof.foto)
            with Image.open(prof.foto.path) as img:
                self.assertLessEqual(max(img.size), 400)

            c = Client()
            c.login(username='ali_g', password='Sifre12345!')
            self.assertContains(c.get(reverse('dashboard')), prof.foto.url)

    def test_fotografsiz_kiside_bas_harfler_gosterilir(self):
        kisi = User.objects.create_user('veli_g', password='Sifre12345!')
        kisi.userprofile.role = self.rol
        kisi.userprofile.save()
        santiye = Santiye.objects.create(name='A Şantiyesi')
        kisi.userprofile.santiyeler.add(santiye)

        r = self.client.get(reverse('santiye_detay', args=[santiye.pk]))

        self.assertContains(r, 'kisi-avatar')
        self.assertContains(r, 'VE')  # veli_g -> VE

    def test_bozuk_gorsel_yuklemeyi_cokertmez(self):
        # Küçültme başarısızsa orijinal dosya kullanılır — kullanıcı yüklemesi kaybolmasın
        bozuk = SimpleUploadedFile('bozuk.jpg', b'bu bir resim degil', content_type='image/jpeg')

        sonuc = kucult(bozuk)

        self.assertIsNotNone(sonuc)

    def test_bos_ekranda_svg_gorsel_var(self):
        r = self.client.get(reverse('santiye_listesi'))

        self.assertContains(r, 'bos-gorsel')
        self.assertContains(r, '<svg')



class KurumBildirimTest(TestCase):
    """TOKİ/UBM yetkilisi: tüm şantiyeleri görür, sorun bildirir, sonucu takip eder.

    Akış: yetkili bildirir (Atama Bekliyor) -> admin/şef usta atar (Açık) ->
    usta yapar -> kapatılır -> yetkiliye OLUMLU bildirim.
    Yan dal: admin/şef talebi reddeder -> yetkiliye OLUMSUZ bildirim.
    """

    def setUp(self):
        self.client = Client()

        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')

        self.admin = User.objects.create_superuser('admin_kb', 'a@a.com', 'Sifre12345!')

        # Şantiye şefi: yalnızca A şantiyesinde
        self.sef = User.objects.create_user('sef_kb', password='Sifre12345!', first_name='Sefa')
        self.sef.userprofile.role = _sef_rol()
        self.sef.userprofile.save()
        self.a.sefler.add(self.sef)

        # Usta: A şantiyesinde
        self.usta = User.objects.create_user('usta_kb', password='Sifre12345!', first_name='Usta', last_name='Ali')
        prof = self.usta.userprofile
        prof.role = _usta_rol()
        prof.santiye = self.a
        prof.save()
        prof.santiyeler.add(self.a)

        # TOKİ yetkilisi: YALNIZCA atandığı şantiyeyi (A) görür; denetçi kurum bayrağı açık.
        self.toki_rol = SantiyeRolu.objects.create(
            name='TOKİ Yetkilisi', can_view_all_defects=True, can_create_defect=True,
            can_close_defect=True, can_reject_defect=True, denetci_kurum=True,
        )
        self.toki = User.objects.create_user('toki_kb', password='Sifre12345!', first_name='Toki')
        self.toki.userprofile.role = self.toki_rol
        self.toki.userprofile.save()
        self.toki.userprofile.santiyeler.add(self.a)

        # İki ayrı şantiyede birer iş
        self.is_a = Kusur.objects.create(
            santiye=self.a, title='A ISI', description='x', **_konum(),
            created_by=self.admin, assigned_to=self.usta,
        )
        self.is_b = Kusur.objects.create(
            santiye=self.b, title='B ISI', description='x', **_konum(),
            created_by=self.admin, assigned_to=self.usta,
        )

    # --- Kapsam ---

    def test_toki_yalnizca_atandigi_santiyeyi_gorur(self):
        """Yeni kural: denetçi (TOKİ/UBM) YALNIZCA atandığı şantiyeyi görür.
        toki A'ya atandı -> A ISI görünür, B ISI görünmez."""
        self.client.login(username='toki_kb', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'A ISI')
        self.assertNotContains(r, 'B ISI')

    def test_toki_atanmadigi_santiyede_is_goremez_ve_bildiremez(self):
        """toki B'ye atanmadı: B'yi panelde görmez ve B'ye sorun bildiremez (form B'yi sunmaz)."""
        self.client.login(username='toki_kb', password='Sifre12345!')
        # Panelde B şantiyesi sekmesi zorlanamaz
        r = self.client.get(f"{reverse('dashboard')}?santiye={self.b.id}")
        self.assertNotContains(r, 'B ISI')
        # B şantiyesine bildirim reddedilmeli (form santiye seçeneğinde B yok)
        self.client.post(reverse('kurum_kusur_bildir'), {
            'title': 'B YE BILDIRIM', 'description': 'x',
            'santiye': self.b.id, 'ada': '1', 'blok': 'A', 'daire_mahal': '1',
        })
        self.assertFalse(Kusur.objects.filter(title='B YE BILDIRIM').exists())

    def test_toki_yonetim_ekranlarina_giremez(self):
        """Denetçi yalnızca görür ve bildirir — yönetim ekranları kapalı."""
        self.client.login(username='toki_kb', password='Sifre12345!')

        for ad in ('santiye_listesi', 'ekip_listesi', 'rol_listesi', 'bekleyen_talepler'):
            r = self.client.get(reverse(ad))
            self.assertEqual(r.status_code, 302, f"{ad} açılmamalıydı")

    def test_sef_tum_santiyeler_ibaresini_gormez(self):
        """'Tüm Şantiyeler' yalnızca yöneticiye/denetçiye ait; şef 'Şantiyelerim' görür."""
        self.b.sefler.add(self.sef)  # iki şantiye => sekme şeridi çıkar
        self.client.login(username='sef_kb', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'Şantiyelerim')
        self.assertNotContains(r, 'Tüm Şantiyeler')

    # --- Bildirim açma ---

    def test_kurum_bildirimi_atama_bekliyor_olarak_acilir(self):
        self.client.login(username='toki_kb', password='Sifre12345!')
        kn = _konum(self.a)
        r = self.client.post(reverse('kurum_kusur_bildir'), {
            'title': 'TOKI BILDIRIMI', 'description': 'Merdiven korkuluğu eksik',
            'santiye': self.a.id, 'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
        })

        self.assertEqual(r.status_code, 302)
        kayit = Kusur.objects.get(title='TOKI BILDIRIMI')
        self.assertEqual(kayit.status, 'PENDING_ASSIGN')
        self.assertIsNone(kayit.assigned_to, "usta atamasını admin/şef yapar")
        self.assertEqual(kayit.talep_eden, self.toki)

    def test_bildirimde_admin_ve_sef_haberdar_edilir_usta_edilmez(self):
        self.client.login(username='toki_kb', password='Sifre12345!')
        kn = _konum(self.a)
        self.client.post(reverse('kurum_kusur_bildir'), {
            'title': 'HABER TESTI', 'description': 'x',
            'santiye': self.a.id, 'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
        })

        self.assertEqual(self.admin.bildirimler.filter(mesaj__icontains='atama bekliyor').count(), 1)
        self.assertEqual(self.sef.bildirimler.filter(mesaj__icontains='atama bekliyor').count(), 1)
        self.assertEqual(self.usta.bildirimler.count(), 0, "usta henüz atanmadı, bildirim almamalı")

    def test_atama_bekleyen_is_ustanin_panelinde_gorunmez(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='ATANMAMIS IS', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='usta_kb', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))
        self.assertNotContains(r, 'ATANMAMIS IS')

        # Atandıktan sonra görünür
        kayit.assigned_to = self.usta
        kayit.status = 'OPEN'
        kayit.save()
        r = self.client.get(reverse('dashboard'))
        self.assertContains(r, 'ATANMAMIS IS')

    # --- Atama ---

    def test_sef_atama_yapinca_usta_ve_talep_eden_bildirim_alir(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='ATAMA ISI', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='sef_kb', password='Sifre12345!')
        r = self.client.post(
            reverse('talep_ata', kwargs={'tur': 'kusur', 'pk': kayit.pk}),
            {f'k{kayit.pk}-usta': self.usta.id},
        )

        self.assertEqual(r.status_code, 302)
        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'OPEN')
        self.assertEqual(kayit.assigned_to, self.usta)
        self.assertEqual(self.usta.bildirimler.filter(mesaj__icontains='yeni bir iş atandı').count(), 1)
        self.assertEqual(self.toki.bildirimler.filter(mesaj__icontains='ustaya atandı').count(), 1)

    def test_baska_santiyenin_ustasi_atanamaz(self):
        """B şantiyesindeki bir bildirime, yalnızca A'da çalışan usta atanamaz."""
        kayit = Kusur.objects.create(
            santiye=self.b, title='B TALEBI', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='admin_kb', password='Sifre12345!')
        self.client.post(
            reverse('talep_ata', kwargs={'tur': 'kusur', 'pk': kayit.pk}),
            {f'k{kayit.pk}-usta': self.usta.id},
        )

        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'PENDING_ASSIGN', "kayıt atanmamış kalmalı")
        self.assertIsNone(kayit.assigned_to)

    # --- Sonuç bildirimleri ---

    def test_is_kapaninca_talep_edene_olumlu_bildirim_gider(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='KAPANACAK IS', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=self.usta, status='MASTER_CONTROL',
        )

        self.client.login(username='sef_kb', password='Sifre12345!')
        self.client.post(
            reverse('kusur_durum_guncelle', kwargs={'pk': kayit.pk}),
            {'action': 'direct_close'},
        )

        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'CLOSED')

        sonuc = self.toki.bildirimler.filter(mesaj__icontains='tamamlandı ve onaylandı')
        self.assertEqual(sonuc.count(), 1, "tam olarak bir olumlu sonuç bildirimi olmalı")

    def test_talep_reddedilince_talep_edene_olumsuz_bildirim_gider(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='REDDEDILECEK', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='sef_kb', password='Sifre12345!')
        self.client.post(
            reverse('talep_reddet', kwargs={'tur': 'kusur', 'pk': kayit.pk}),
            {'neden': 'Bu mahal sözleşme kapsamı dışında'},
        )

        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'TALEP_RED')
        self.assertEqual(kayit.talep_red_nedeni, 'Bu mahal sözleşme kapsamı dışında')

        sonuc = self.toki.bildirimler.filter(mesaj__icontains='reddedildi')
        self.assertEqual(sonuc.count(), 1)
        self.assertIn('sözleşme kapsamı dışında', sonuc.first().mesaj)

    def test_cimer_bildirimi_ve_takip_ekrani(self):
        self.client.login(username='toki_kb', password='Sifre12345!')
        kn = _konum(self.a)
        self.client.post(reverse('kurum_cimer_bildir'), {
            'baslik': 'CIMER TALEBI', 'detay': 'Su basıyor',
            'santiye': self.a.id, 'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
            'resmi_sure_sonu': timezone.localdate().isoformat(),
        })

        kayit = CimerSikayet.objects.get(baslik='CIMER TALEBI')
        self.assertEqual(kayit.durum, 'PENDING_ASSIGN')
        self.assertIsNone(kayit.atanan_usta)
        self.assertEqual(kayit.talep_eden, self.toki)

        # "Bildirdiklerim" ekranında görünmeli
        r = self.client.get(reverse('taleplerim'))
        self.assertContains(r, 'CIMER TALEBI')
        self.assertContains(r, 'Atama Bekliyor')



class GorevAtamaTest(TestCase):
    """Adım 2: Görev yalnızca o şantiyede çalışan ustaya atanır.
    - Personel (yalnızca puantaj) atama havuzunda YER ALMAZ.
    - Başka şantiyenin ustası seçilirse 'usta bu şantiyede değil' hatası döner."""

    def setUp(self):
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')
        self.admin = User.objects.create_superuser('admin_ga', 'a@a.com', 'Sifre12345!')

        self.usta_a = self._kisi('usta_a', 'Taşeron Usta', self.a)
        self.usta_b = self._kisi('usta_b', 'Taşeron Usta', self.b)
        self.personel_a = self._kisi('personel_a', 'Personel', self.a)
        self.sef_a = self._kisi('sef_a', 'Şantiye Şefi', self.a)
        self.toki_a = self._kisi('toki_a', 'TOKİ Yetkilisi', self.a)

    def _kisi(self, username, rol_adi, santiye):
        u = User.objects.create_user(username, password='Sifre12345!', first_name=username)
        prof = u.userprofile
        prof.role = SantiyeRolu.objects.get(name=rol_adi)
        prof.santiye = santiye
        prof.save()
        prof.santiyeler.add(santiye)
        return u

    # --- Havuz ---

    def test_havuz_yalnizca_ustalari_icerir(self):
        """Görev sahada işi yapan ustaya verilir; personel/şef/denetçi havuzda olmaz."""
        form = GorevAtaForm(request_user=self.admin)
        havuz = list(form.fields['assigned_to'].queryset)
        self.assertIn(self.usta_a, havuz)
        self.assertIn(self.usta_b, havuz)
        self.assertNotIn(self.personel_a, havuz, "personel görev havuzunda olmamalı")
        self.assertNotIn(self.sef_a, havuz, "şef saha işi yapmaz, havuzda olmamalı")
        self.assertNotIn(self.toki_a, havuz, "denetçi (TOKİ) havuzda olmamalı")

    def test_personel_kurum_atama_havuzunda_yer_almaz(self):
        form = TalepAtamaForm(santiye=self.a)
        havuz = list(form.fields['usta'].queryset)
        self.assertIn(self.usta_a, havuz)
        self.assertNotIn(self.personel_a, havuz, "personel kurum atama havuzunda olmamalı")
        self.assertNotIn(self.usta_b, havuz, "başka şantiyenin ustası bu havuzda olmamalı")

    def test_personel_kusur_ve_cimer_atama_havuzlarinda_yer_almaz(self):
        """Şef'in doğrudan kusur/CİMER açarken atadığı usta havuzunda da personel yok."""
        santiye_qs = Santiye.objects.filter(id=self.a.id)
        kusur_form = KusurEkleForm(santiye_qs=santiye_qs)
        cimer_form = CimerSikayetEkleForm(santiye_qs=santiye_qs)
        self.assertIn(self.usta_a, kusur_form.fields['assigned_to'].queryset)
        self.assertNotIn(self.personel_a, kusur_form.fields['assigned_to'].queryset)
        self.assertIn(self.usta_a, cimer_form.fields['atanan_usta'].queryset)
        self.assertNotIn(self.personel_a, cimer_form.fields['atanan_usta'].queryset)

    # --- Şantiye uyumu ---

    def _form_veri(self, kisi, santiye):
        kn = _konum(santiye)
        return {
            'title': 'GOREV', 'description': 'x',
            'ada': kn['ada'].id, 'blok': kn['blok'].id, 'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
            'assigned_to': kisi.id, 'santiye': santiye.id,
        }

    def test_capraz_santiye_atama_reddedilir(self):
        form = GorevAtaForm(data=self._form_veri(self.usta_a, self.b), request_user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn('santiye', form.errors)
        self.assertIn('bu şantiyede değil', ' '.join(form.errors['santiye']).lower())

    def test_ayni_santiye_atama_gecerli(self):
        form = GorevAtaForm(data=self._form_veri(self.usta_a, self.a), request_user=self.admin)
        self.assertTrue(form.is_valid(), form.errors.as_text())

    def test_secenege_santiye_id_gomulur(self):
        """JS'in daraltma yapabilmesi için her seçeneğe data-santiyeler eklenir."""
        form = GorevAtaForm(request_user=self.admin)
        html = str(form['assigned_to'])
        self.assertIn('data-santiyeler', html)
        self.assertIn(str(self.a.id), html)

    # --- Şantiye ZORUNLU (sessiz varsayılan hatası) ---

    def test_santiyesiz_gorev_atama_reddedilir(self):
        """Şantiye boş bırakılınca kayıt sessizce kişinin birincil şantiyesine
        düşüyordu; kullanıcı seçim yaptığını sanıp başka şantiyeye görev açabiliyordu."""
        veri = self._form_veri(self.usta_a, self.a)
        veri.pop('santiye')
        form = GorevAtaForm(data=veri, request_user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn('santiye', form.errors)

    def test_santiyesiz_kusur_ve_cimer_reddedilir(self):
        santiye_qs = Santiye.objects.filter(id=self.a.id)
        kn = _konum(self.a)
        ortak = {'ada': kn['ada'].id, 'blok': kn['blok'].id,
                 'daire': kn['daire'].id, 'mahal': kn['mahal'].id}

        kusur_form = KusurEkleForm(data={
            'title': 'K', 'description': 'x', 'assigned_to': self.usta_a.id, **ortak,
        }, santiye_qs=santiye_qs)
        self.assertFalse(kusur_form.is_valid())
        self.assertIn('santiye', kusur_form.errors)

        cimer_form = CimerSikayetEkleForm(data={
            'baslik': 'C', 'sikayet_no': '1', 'hak_sahibi': 'A', 'telefon': '5',
            'detay': 'x', 'atanan_usta': self.usta_a.id,
            'resmi_sure_sonu': '2026-12-31', **ortak,
        }, santiye_qs=santiye_qs)
        self.assertFalse(cimer_form.is_valid())
        self.assertIn('santiye', cimer_form.errors)

    def test_tek_santiyede_secim_hazir_gelir(self):
        """Zorunluluk ekstra tıklama getirmesin: tek şantiyesi olanda alan dolu başlar."""
        form = KusurEkleForm(santiye_qs=Santiye.objects.filter(id=self.a.id))
        self.assertEqual(form.fields['santiye'].initial, self.a)
        self.assertTrue(form.fields['santiye'].required)

    # --- Kayıt açarken fotoğraf ZORUNLU DEĞİL ---

    def test_fotografsiz_kusur_acilabilir(self):
        """Kaydı açan şef/admin masadan bildirim alabilir; kanıt yükümlülüğü ustadadır."""
        kn = _konum(self.a)
        form = KusurEkleForm(data={
            'title': 'K', 'description': 'x', 'santiye': self.a.id,
            'assigned_to': self.usta_a.id,
            'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
        }, santiye_qs=Santiye.objects.filter(id=self.a.id))
        self.assertTrue(form.is_valid(), form.errors.as_text())



class IkiAsamaliKanitAkisiTest(TestCase):
    """Özellik A — iki aşamalı kanıt akışı: usta önce 'İşe Başla' (foto/video + giriş
    notu → IN_PROGRESS), sonra 'İşi Bitir' (bitmiş foto + kapanış notu → kontrol).
    Kusur ve CİMER ikizdir; her iki tarafı da doğrular."""

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_ka', 'a@a.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='Kanıt Şantiyesi')
        self.usta_rol = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True, can_view_defects=True,
        )
        self.usta = User.objects.create_user('usta_ka', password='Sifre12345!')
        prof = self.usta.userprofile
        prof.role = self.usta_rol
        prof.santiye = self.santiye
        prof.save()
        prof.santiyeler.add(self.santiye)

        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Boya', description='x', **_konum(self.santiye),
            created_by=self.admin, assigned_to=self.usta, status='OPEN',
        )

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(ad='foto.jpg'):
        img = Image.new('RGB', (320, 240), (120, 90, 60))
        tampon = io.BytesIO()
        img.save(tampon, format='JPEG')
        return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')

    @staticmethod
    def _video(ad='klip.mp4', boyut=2048):
        return SimpleUploadedFile(ad, b'0' * boyut, content_type='video/mp4')

    def _giris(self):
        self.client.login(username='usta_ka', password='Sifre12345!')

    # --- KUSUR: 1. AŞAMA (İŞE BAŞLAMA) ---

    def test_usta_ise_baslayinca_in_progress_ve_kanit_kaydedilir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'basla', 'giris_notu': 'Sahaya girildi, boya kabarmış',
                'baslangic_foto': self._foto(), 'baslangic_video': self._video(),
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS')
        self.assertEqual(self.kusur.giris_notu, 'Sahaya girildi, boya kabarmış')
        self.assertEqual(self.kusur.baslangic_kanitlari.count(), 2)
        videolu = [k for k in self.kusur.baslangic_kanitlari.all() if k.is_video]
        self.assertEqual(len(videolu), 1, 'tam olarak bir video kanıtı olmalı')

    def test_giris_notusuz_baslama_reddedilir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'basla', 'giris_notu': '', 'baslangic_foto': self._foto(),
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN', 'giriş notu zorunlu; durum değişmemeli')
        self.assertEqual(self.kusur.baslangic_kanitlari.count(), 0)

    def test_medyasiz_baslama_reddedilir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'basla', 'giris_notu': 'Not var ama foto/video yok',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN', 'en az bir foto/video zorunlu')

    # --- KUSUR: 2. AŞAMA (İŞİ BİTİRME) ---

    def test_open_iken_dogrudan_bitirme_engellenir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            r = self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_image': self._foto(), 'kapanis_notu': 'bitti',
            })
        self.assertEqual(r.status_code, 403, 'önce işe başlanmadan bitirilemez')
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN')

    def test_in_progress_iken_bitirme_master_control_olur(self):
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_image': self._foto(),
                'kapanis_notu': 'Boya yenilendi, iki kat atıldı',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'MASTER_CONTROL')
        self.assertEqual(self.kusur.kapanis_notu, 'Boya yenilendi, iki kat atıldı')
        self.assertEqual(self.kusur.onarim_gorselleri.count(), 1)

    def test_kapanis_notsuz_bitirme_reddedilir(self):
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_image': self._foto(), 'kapanis_notu': '',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS', 'kapanış notu zorunlu')

    def test_bitirme_yalnizca_videoyla_yapilabilir(self):
        """Kanıtın biçimi serbesttir: usta elinde foto yoksa yalnız video yükleyip
        işi bitirebilir. Eskiden fotoğraf zorunluydu ve video hiç kabul edilmiyordu."""
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_video': self._video(),
                'kapanis_notu': 'Videoya çekildi',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'MASTER_CONTROL')
        self.assertEqual(self.kusur.onarim_gorselleri.count(), 1)
        self.assertTrue(self.kusur.onarim_gorselleri.first().is_video)

    def test_bitirmede_foto_ve_video_birlikte_yuklenebilir(self):
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_image': self._foto(),
                'completed_video': self._video(), 'kapanis_notu': 'ikisi de var',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'MASTER_CONTROL')
        self.assertEqual(self.kusur.onarim_gorselleri.count(), 2)
        videolu = [g for g in self.kusur.onarim_gorselleri.all() if g.is_video]
        self.assertEqual(len(videolu), 1, 'tam olarak bir video kanıtı olmalı')

    def test_medyasiz_bitirme_reddedilir(self):
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'kapanis_notu': 'Not var ama kanıt yok',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS', 'en az bir foto/video zorunlu')
        self.assertEqual(self.kusur.onarim_gorselleri.count(), 0)

    # --- VIDEO DOĞRULAMA ---

    def test_gecersiz_video_bicimi_reddedilir(self):
        from kusur_takip.forms import KusurBaslaForm
        form = KusurBaslaForm(
            data={'giris_notu': 'x'},
            files={'baslangic_video': SimpleUploadedFile('kotu.txt', b'123', content_type='text/plain')},
        )
        self.assertFalse(form.is_valid())

    def test_cok_buyuk_video_boyutu_reddedilir(self):
        from django.core.exceptions import ValidationError
        # Paket içi özel yardımcı; dışa açılmadığı için kendi modülünden alınır.
        from kusur_takip.forms.ortak import _video_dogrula, VIDEO_AZAMI_BOYUT

        class SahteDosya:
            name = 'buyuk.mp4'
            size = VIDEO_AZAMI_BOYUT + 1
            content_type = 'video/mp4'

        with self.assertRaises(ValidationError):
            _video_dogrula(SahteDosya())

    # --- CİMER İKİZİ ---

    def test_cimer_usta_ise_baslayinca_in_progress_olur(self):
        sikayet = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='CİMER-1', detay='x', **_konum(self.santiye),
            bildiren_sef=self.admin, atanan_usta=self.usta, durum='OPEN',
            resmi_sure_sonu=timezone.now().date(),
        )
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('cimer_durum_guncelle', args=[sikayet.pk]), {
                'action': 'basla', 'giris_notu': 'CİMER sahaya girildi',
                'baslangic_foto': self._foto(),
            })
        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'IN_PROGRESS')
        self.assertEqual(sikayet.giris_notu, 'CİMER sahaya girildi')
        self.assertEqual(sikayet.baslangic_kanitlari.count(), 1)

    def test_cimer_open_iken_dogrudan_bitirme_engellenir(self):
        sikayet = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='CİMER-2', detay='x', **_konum(self.santiye),
            bildiren_sef=self.admin, atanan_usta=self.usta, durum='OPEN',
            resmi_sure_sonu=timezone.now().date(),
        )
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            r = self.client.post(reverse('cimer_durum_guncelle', args=[sikayet.pk]), {
                'action': 'complete', 'completed_image': self._foto(), 'kapanis_notu': 'bitti',
            })
        self.assertEqual(r.status_code, 403)
        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'OPEN')
