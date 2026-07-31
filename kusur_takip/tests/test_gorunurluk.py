# -*- coding: utf-8 -*-
"""Kim neyi görür: şantiye izolasyonu, çoklu şantiye, rol yetkileri.

Projenin en kritik kuralı budur ve görünürlük/şantiye-izolasyonu testleri view
mantığını doğrudan RequestFactory ile çağırır."""
from datetime import timedelta
from django.contrib.auth.models import User
from django.test import TestCase, RequestFactory, Client
from django.urls import reverse
from django.utils import timezone
from kusur_takip.forms import SantiyeForm
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj
from kusur_takip.views import DashboardView, SantiyeListView, can_access_record, apply_santiye_scope
import io

from .ortak import _isler_basliklari, _konum, _sef_rol, _usta_rol


class SantiyeIzolasyonTest(TestCase):
    """Çok-şantiyeli veri izolasyonu ve erişim kontrolü."""

    def setUp(self):
        self.rf = RequestFactory()
        self.rol = _sef_rol()

        self.admin = User.objects.create_superuser('admin_t', 'a@a.com', 'Sifre12345!')

        self.sefA = User.objects.create_user('sefA', password='Sifre12345!')
        self.sefA.userprofile.role = self.rol
        self.sefA.userprofile.save()

        self.sefB = User.objects.create_user('sefB', password='Sifre12345!')
        self.sefB.userprofile.role = self.rol
        self.sefB.userprofile.save()

        self.santiyeA = Santiye.objects.create(name='Şantiye A')
        self.santiyeB = Santiye.objects.create(name='Şantiye B')
        # Şef izolasyonu M2M (sefler) üzerinden çalışır
        self.santiyeA.sefler.add(self.sefA)
        self.santiyeB.sefler.add(self.sefB)

        self.kusurA = Kusur.objects.create(
            title='KusurA', description='x', **_konum(),
            created_by=self.sefA, assigned_to=self.sefA, santiye=self.santiyeA, status='OPEN',
        )
        self.kusurB = Kusur.objects.create(
            title='KusurB', description='x', **_konum(),
            created_by=self.sefB, assigned_to=self.sefB, santiye=self.santiyeB, status='OPEN',
        )

    def _dashboard_context(self, user, params=None):
        req = self.rf.get('/', params or {})
        req.user = user
        v = DashboardView()
        v.request = req
        v.kwargs = {}
        v.object_list = v.get_queryset()
        return v.get_context_data()

    def test_sef_sadece_kendi_santiye_kusurlarini_gorur(self):
        basliklar = _isler_basliklari(self._dashboard_context(self.sefA))
        self.assertIn('KusurA', basliklar)
        self.assertNotIn('KusurB', basliklar)

    def test_admin_tum_santiyeleri_gorur(self):
        basliklar = _isler_basliklari(self._dashboard_context(self.admin))
        self.assertIn('KusurA', basliklar)
        self.assertIn('KusurB', basliklar)

    def test_admin_santiye_secimi_filtreler(self):
        basliklar = _isler_basliklari(self._dashboard_context(self.admin, {'santiye': self.santiyeA.pk}))
        self.assertIn('KusurA', basliklar)
        self.assertNotIn('KusurB', basliklar)

    def test_kayit_erisim_kontrolu(self):
        # Şef kendi kaydına erişir, başka şantiyeye erişemez; admin hepsine erişir
        self.assertTrue(can_access_record(self.sefA, self.kusurA))
        self.assertFalse(can_access_record(self.sefA, self.kusurB))
        self.assertTrue(can_access_record(self.admin, self.kusurB))

    def test_queryset_scope_dogrudan(self):
        qsA = apply_santiye_scope(Kusur.objects.all(), self.sefA)
        self.assertEqual(set(qsA.values_list('title', flat=True)), {'KusurA'})
        qsAdmin = apply_santiye_scope(Kusur.objects.all(), self.admin)
        self.assertEqual(qsAdmin.count(), 2)

    def test_santiye_yonetimi_sadece_admin(self):
        # AdminRequiredMixin.test_func: admin True, şef False
        for user, beklenen in [(self.admin, True), (self.sefA, False)]:
            req = self.rf.get('/santiyeler/')
            req.user = user
            v = SantiyeListView()
            v.request = req
            self.assertEqual(v.test_func(), beklenen)


class CokluSefTest(TestCase):
    """Bir şantiyeye birden fazla şef; bir şef birden fazla şantiye."""

    def test_coklu_sef_ve_coklu_santiye(self):
        rol = _sef_rol()
        sef1 = User.objects.create_user('sef1', password='Sifre12345!')
        sef1.userprofile.role = rol; sef1.userprofile.save()
        sef2 = User.objects.create_user('sef2', password='Sifre12345!')
        sef2.userprofile.role = rol; sef2.userprofile.save()

        # Şantiye X: iki şef birden
        form = SantiyeForm(data={'name': 'Şantiye X', 'address': 'İstanbul',
                                 'sefler': [sef1.pk, sef2.pk], 'is_active': True})
        self.assertTrue(form.is_valid(), form.errors)
        sx = form.save()
        self.assertEqual(set(sx.sefler.values_list('id', flat=True)), {sef1.id, sef2.id})

        # sef1 aynı zamanda başka bir şantiyenin de şefi olabilir
        sy = Santiye.objects.create(name='Şantiye Y')
        sy.sefler.add(sef1)
        self.assertEqual(set(sef1.sef_santiyeler.values_list('id', flat=True)), {sx.id, sy.id})



class CokluSantiyeTest(TestCase):
    """Bir kişi birden fazla şantiyede çalışabilir — ikinci hesap açmaya gerek yok."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_c', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_c', password='Sifre12345!')

        self.usta_rol = SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)
        self.sef_rol = _sef_rol()
        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')

        self.ali = User.objects.create_user('ali_c', password='Sifre12345!', first_name='Ali', last_name='Usta')
        prof = self.ali.userprofile
        prof.role = self.usta_rol
        prof.telefon = '0532 111 22 33'
        prof.santiye = self.a
        prof.save()
        prof.santiyeler.add(self.a)

    def test_tek_tusla_ikinci_santiyeye_atama_yeni_hesap_acmaz(self):
        onceki_sayi = User.objects.count()
        self.client.post(reverse('santiye_personel_ata', args=[self.b.pk]), {'user_id': self.ali.pk})

        self.ali.refresh_from_db()
        self.assertEqual(self.ali.userprofile.santiye_ids, {self.a.id, self.b.id})
        self.assertEqual(User.objects.count(), onceki_sayi, "ikinci bir hesap açılmamalı")

    def test_iki_santiyedeki_usta_ikisinin_de_islerini_gorur(self):
        self.ali.userprofile.santiyeler.add(self.b)
        Kusur.objects.create(santiye=self.a, title='A işi', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)
        Kusur.objects.create(santiye=self.b, title='B işi', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)

        gorunen = apply_santiye_scope(Kusur.objects.all(), self.ali)
        self.assertEqual({k.title for k in gorunen}, {'A işi', 'B işi'})

    def test_santiye_detayinda_personel_telefonuyla_gorunur(self):
        r = self.client.get(reverse('santiye_detay', args=[self.a.pk]))
        icerik = r.content.decode()
        self.assertContains(r, 'Ali Usta')
        self.assertIn('0532 111 22 33', icerik)
        self.assertIn('Taşeron Usta', icerik)

    def test_santiyeden_cikarma_hesabi_silmez(self):
        self.ali.userprofile.santiyeler.add(self.b)
        self.client.post(reverse('santiye_personel_cikar', args=[self.b.pk]), {'user_id': self.ali.pk})

        self.ali.refresh_from_db()
        self.assertEqual(self.ali.userprofile.santiye_ids, {self.a.id})
        self.assertTrue(User.objects.filter(username='ali_c').exists())

    def test_sef_rolundeki_kisi_atanınca_sefler_listesine_eklenir(self):
        veli = User.objects.create_user('veli_c', password='Sifre12345!')
        veli.userprofile.role = self.sef_rol
        veli.userprofile.save()

        self.client.post(reverse('santiye_personel_ata', args=[self.b.pk]), {'user_id': veli.pk})
        self.assertTrue(self.b.sefler.filter(id=veli.id).exists())

    def test_admin_olmayan_atama_yapamaz(self):
        c = Client()
        c.login(username='ali_c', password='Sifre12345!')
        r = c.post(reverse('santiye_personel_ata', args=[self.b.pk]), {'user_id': self.ali.pk})

        self.assertEqual(r.status_code, 403)
        self.ali.refresh_from_db()
        self.assertNotIn(self.b.id, self.ali.userprofile.santiye_ids)



class SantiyeSekmeleriTest(TestCase):
    """Çoklu şantiyede çalışan kişi panelde sekmelerle geçiş yapar; izolasyon korunur."""

    def setUp(self):
        self.admin = User.objects.create_superuser('admin_s', 'a@a.com', 'Sifre12345!')
        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')
        self.gizli = Santiye.objects.create(name='Gizli Şantiye')

        self.ali = User.objects.create_user('ali_s', password='Sifre12345!')
        prof = self.ali.userprofile
        prof.role = _usta_rol()
        prof.santiye = self.a
        prof.save()
        prof.santiyeler.add(self.a, self.b)

        for st, baslik in [(self.a, 'A isi'), (self.b, 'B isi'), (self.gizli, 'GIZLI is')]:
            Kusur.objects.create(santiye=st, title=baslik, description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)

        self.client = Client()
        self.client.login(username='ali_s', password='Sifre12345!')

    def test_coklu_santiyedeki_kisiye_sekmeler_gosterilir(self):
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'santiye-sekmeler')
        self.assertContains(r, 'A Şantiyesi')
        self.assertContains(r, 'B Şantiyesi')
        self.assertNotContains(r, 'Gizli Şantiye')

    def test_sekme_secilince_yalnizca_o_santiyenin_isleri_gelir(self):
        r = self.client.get(f"{reverse('dashboard')}?santiye={self.a.pk}")

        self.assertContains(r, 'A isi')
        self.assertNotContains(r, 'B isi')

    def test_urlden_calismadigi_santiye_zorlanamaz(self):
        r = self.client.get(f"{reverse('dashboard')}?santiye={self.gizli.pk}")

        # Filtre yok sayılır; kendi şantiyeleri görünür, gizli şantiyenin işi sızmaz
        self.assertNotContains(r, 'GIZLI is')

    def test_tek_santiyedeki_kisiye_sekme_gosterilmez(self):
        veli = User.objects.create_user('veli_s', password='Sifre12345!')
        veli.userprofile.role = SantiyeRolu.objects.create(name='Usta2', can_upload_completed_image=True)
        veli.userprofile.santiye = self.a
        veli.userprofile.save()
        veli.userprofile.santiyeler.add(self.a)

        c = Client()
        c.login(username='veli_s', password='Sifre12345!')
        r = c.get(reverse('dashboard'))

        self.assertNotContains(r, 'santiye-sekmeler')



class GorunurlukTest(TestCase):
    """Usta/personel yalnızca KENDİ işlerini görür — ekranda da, dosya çıktısında da.

    Regresyon: kusur CSV'si ve yazdırma raporu eskiden yalnızca şantiye izolasyonu
    uyguluyordu; usta panelde göremediği işleri dosya olarak indirebiliyordu.
    """

    def setUp(self):
        self.admin = User.objects.create_superuser('admin_v', 'a@a.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='A Şantiyesi')
        rol = _usta_rol()

        self.ali = User.objects.create_user('ali_v', password='Sifre12345!')
        self.ali.userprofile.role = rol
        self.ali.userprofile.santiye = self.santiye
        self.ali.userprofile.save()
        self.ali.userprofile.santiyeler.add(self.santiye)

        self.veli = User.objects.create_user('veli_v', password='Sifre12345!')
        self.veli.userprofile.role = SantiyeRolu.objects.create(name='Usta9', can_upload_completed_image=True)
        self.veli.userprofile.santiye = self.santiye
        self.veli.userprofile.save()
        self.veli.userprofile.santiyeler.add(self.santiye)

        # Aynı şantiyede: biri Ali'nin, biri Veli'nin işi
        Kusur.objects.create(santiye=self.santiye, title='ALI isi', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)
        Kusur.objects.create(santiye=self.santiye, title='VELI isi', description='x', **_konum(), created_by=self.admin, assigned_to=self.veli)
        CimerSikayet.objects.create(santiye=self.santiye, baslik='VELI CIMER', detay='x', **_konum(), atanan_usta=self.veli, bildiren_sef=self.admin,
                                    resmi_sure_sonu=timezone.now().date())

        self.client = Client()
        self.client.login(username='ali_v', password='Sifre12345!')

    def test_panelde_baskasinin_isi_gorunmez(self):
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'ALI isi')
        self.assertNotContains(r, 'VELI isi')

    def test_cimer_listesinde_baskasinin_sikayeti_gorunmez(self):
        r = self.client.get(reverse('cimer_listesi'))

        self.assertNotContains(r, 'VELI CIMER')

    def _kisim_sefi_istemcisi(self):
        """Dışa aktarabilen ama kapsamı SINIRLI bir kullanıcı: Ali'nin kısım şefi.

        G7'den beri usta hiç dışa aktaramıyor (bkz. test_usta_ekrani), bu yüzden
        "çıktı rol kapsamına uyuyor mu" sorusu artık dışa aktarabilen en dar
        kapsamlı rol üzerinden sorulur. Korunan hata sınıfı aynı: dosya çıktısı,
        kullanıcının ekranda göremediği kaydı içermemeli.
        """
        sef = User.objects.create_user('kisim_v', password='Sifre12345!')
        sp = sef.userprofile
        sp.role = SantiyeRolu.objects.create(name='Kısım Şefi', can_view_defects=True)
        sp.santiye = self.santiye
        sp.save()
        sp.santiyeler.add(self.santiye)

        self.ali.userprofile.parent_manager = sef
        self.ali.userprofile.save()

        c = Client()
        c.login(username='kisim_v', password='Sifre12345!')
        return c

    def test_kusur_csv_baskasinin_isini_sizdirmaz(self):
        c = self._kisim_sefi_istemcisi()
        r = c.get(reverse('kusur_export_csv'))

        icerik = b''.join(r).decode('utf-8')
        self.assertIn('ALI isi', icerik, 'kendi ustasının işi çıktıda olmalı')
        self.assertNotIn('VELI isi', icerik, 'bağlı olmadığı ustanın işini indiremez')

    def test_yazdirma_raporu_baskasinin_isini_sizdirmaz(self):
        c = self._kisim_sefi_istemcisi()
        r = c.get(reverse('kusur_rapor'))

        self.assertContains(r, 'ALI isi')
        self.assertNotContains(r, 'VELI isi')

    def test_usta_hic_disa_aktaramaz(self):
        """G7: usta kendi işini bile indiremez — dışa aktarım saha çalışanına kapalı."""
        self.assertEqual(self.client.get(reverse('kusur_export_csv')).status_code, 403)
        self.assertEqual(self.client.get(reverse('kusur_rapor')).status_code, 302)

    def test_puantaj_csv_baskasinin_kaydini_sizdirmaz(self):
        giris = timezone.now() - timedelta(hours=8)
        Puantaj.objects.create(usta=self.veli, santiye=self.santiye, giris=giris,
                               cikis=timezone.now(), durum='APPROVED')

        r = self.client.get(reverse('puantaj_export_csv'))

        self.assertNotIn('veli_v', b''.join(r).decode('utf-8'))

    def test_sef_kendi_santiyesinin_tamamini_gorur(self):
        sef = User.objects.create_user('sef_v', password='Sifre12345!')
        sef.userprofile.role = _sef_rol()
        sef.userprofile.save()
        self.santiye.sefler.add(sef)

        c = Client()
        c.login(username='sef_v', password='Sifre12345!')
        r = c.get(reverse('dashboard'))

        # Şef ikisini de görür (usta gibi kendi işiyle sınırlı değil)
        self.assertContains(r, 'ALI isi')
        self.assertContains(r, 'VELI isi')

    def test_kisim_sefi_yalnizca_kendi_ustalarini_gorur(self):
        kisim = User.objects.create_user('kisim_v', password='Sifre12345!')
        kisim.userprofile.role = SantiyeRolu.objects.create(name='Kısım Şefi', can_create_defect=True)
        kisim.userprofile.santiye = self.santiye
        kisim.userprofile.save()
        kisim.userprofile.santiyeler.add(self.santiye)

        # Ali bu kısım şefine bağlı, Veli değil
        self.ali.userprofile.parent_manager = kisim
        self.ali.userprofile.save()

        c = Client()
        c.login(username='kisim_v', password='Sifre12345!')
        r = c.get(reverse('dashboard'))

        self.assertContains(r, 'ALI isi')
        self.assertNotContains(r, 'VELI isi')



class RolYetkileriTest(TestCase):
    """Şef kontrol eder, usta/personel iş yapar — rol ayrımı korunmalı."""

    def test_kurulum_rolleri_dogru_yetkilerle_olusturur(self):
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        sef = SantiyeRolu.objects.get(name='Şantiye Şefi')
        kisim = SantiyeRolu.objects.get(name='Kısım Şefi')
        usta = SantiyeRolu.objects.get(name='Taşeron Usta')
        personel = SantiyeRolu.objects.get(name='Personel')

        # Şef: kontrol/onay eder, ekip yönetir — sahada iş YAPMAZ
        self.assertTrue(sef.can_close_defect)
        self.assertTrue(sef.can_manage_team)
        self.assertFalse(sef.can_upload_completed_image)

        # Kısım Şefi: ara kontrol yapıp şefe gönderir, kapatamaz
        self.assertTrue(kisim.can_approve_defect_to_waiting)
        self.assertFalse(kisim.can_close_defect)

        # G11 baypas: şef ve kısım şefi usta yerine yükleyip kapatabilir.
        # Kısım Şefi'nde can_close_defect=False olmasına RAĞMEN açık — iki yetki
        # ayrı sorulardır ve baypas kaydı doğrudan kapatır (31 Tem kullanıcı kararı).
        self.assertTrue(sef.usta_yerine_tamamlayip_kapatabilir)
        self.assertTrue(kisim.usta_yerine_tamamlayip_kapatabilir)

        # Usta ve Personel: işi yapar, tamamlanma fotoğrafı yükler — onaylayamaz
        for rol in (usta, personel):
            self.assertTrue(rol.can_upload_completed_image)
            self.assertFalse(rol.can_close_defect)
            self.assertFalse(rol.can_manage_team)
            # Kendi işini zaten yüklüyor; "usta YERİNE" yükleme onda anlamsız
            self.assertFalse(rol.usta_yerine_tamamlayip_kapatabilir)

        # Görünürlük ayrımı: usta kusuru görür, personel görmez (yalnızca puantaj)
        self.assertTrue(usta.can_view_defects)
        self.assertFalse(personel.can_view_defects)

        # Denetçi kurumlar (TOKİ/UBM): artık YALNIZCA atandığı şantiyeyi görür
        for ad in ('TOKİ Yetkilisi', 'UBM Yetkilisi'):
            rol = SantiyeRolu.objects.get(name=ad)
            self.assertTrue(rol.denetci_kurum)
            self.assertFalse(rol.can_view_all_santiyeler)
            # Denetçi baypas ederse denetlediği işin kanıtını kendisi üretir
            self.assertFalse(rol.usta_yerine_tamamlayip_kapatabilir)

    def test_personel_rolu_puantaj_girebilir(self):
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        kisi = User.objects.create_user('personel_x', password='Sifre12345!')
        kisi.userprofile.role = SantiyeRolu.objects.get(name='Personel')
        kisi.userprofile.save()

        c = Client()
        c.login(username='personel_x', password='Sifre12345!')
        r = c.get(reverse('puantaj'))

        self.assertEqual(r.status_code, 200)

    def test_personel_kusur_ekranlarini_goremez_puantaja_yonlenir(self):
        """Personel yalnızca puantaj görür: kusur/CİMER/arşiv/panel ekranları puantaja yönlendirir."""
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        kisi = User.objects.create_user('personel_y', password='Sifre12345!')
        kisi.userprofile.role = SantiyeRolu.objects.get(name='Personel')
        kisi.userprofile.save()

        c = Client()
        c.login(username='personel_y', password='Sifre12345!')

        for ad in ('dashboard', 'cimer_listesi', 'is_arsivi', 'kusur_rapor'):
            r = c.get(reverse(ad))
            self.assertEqual(r.status_code, 302, f"{ad} personele açılmamalı")
            self.assertIn(reverse('puantaj'), r.url, f"{ad} puantaja yönlenmeli")



class AdminYetkiTest(TestCase):
    """Yönetici (superuser) rol atanmasa bile tüm yeteneklere sahiptir; 'denetci_kurum'
    kısıt bayrağı ise uygulanmaz. Yönetici hesabına yalnızca yönetici karışabilir."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_ay', 'a@a.com', 'Sifre12345!')
        self.sef_rol = SantiyeRolu.objects.create(name='Şantiye Şefi', can_manage_team=True)
        self.sef = User.objects.create_user('sef_ay', password='Sifre12345!')
        self.sef.userprofile.role = self.sef_rol
        self.sef.userprofile.save()
        self.usta_rol = SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)
        self.uye = User.objects.create_user('uye_ay', password='Sifre12345!')
        self.uye.userprofile.role = self.usta_rol
        self.uye.userprofile.save()

    def test_rolsuz_admin_tum_yeteneklere_sahip(self):
        p = self.admin.userprofile
        self.assertIsNone(p.role, "admin rolsüz olmalı (senaryonun amacı)")
        for yetki in ['can_view_all_defects', 'can_create_defect', 'can_upload_completed_image',
                      'can_close_defect', 'can_manage_team', 'can_view_all_santiyeler', 'can_view_defects']:
            self.assertTrue(getattr(p, yetki), f"admin {yetki} True olmalı")

    def test_admin_denetci_kurum_degildir(self):
        # denetci_kurum bir kısıt bayrağı; admin'e uygulanmamalı
        self.assertFalse(self.admin.userprofile.denetci_kurum)

    def test_admin_rol_adi_yonetici_gorunur(self):
        self.assertEqual(self.admin.userprofile.rol_adi, 'Yönetici')

    def test_sef_yoneticiyi_duzenleyemez(self):
        self.client.login(username='sef_ay', password='Sifre12345!')
        r = self.client.get(reverse('ekip_duzenle', args=[self.admin.pk]))
        self.assertEqual(r.status_code, 302, "şef yönetici düzenleme sayfasına giremez")

    def test_sef_normal_uyeyi_duzenleyebilir(self):
        self.client.login(username='sef_ay', password='Sifre12345!')
        r = self.client.get(reverse('ekip_duzenle', args=[self.uye.pk]))
        self.assertEqual(r.status_code, 200, "şef normal üyeyi düzenleyebilmeli")

    def test_admin_yoneticiyi_duzenleyebilir(self):
        self.client.login(username='admin_ay', password='Sifre12345!')
        r = self.client.get(reverse('ekip_duzenle', args=[self.admin.pk]))
        self.assertEqual(r.status_code, 200, "yönetici, yönetici hesabını düzenleyebilir")
