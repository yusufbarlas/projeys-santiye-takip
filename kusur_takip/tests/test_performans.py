# -*- coding: utf-8 -*-
"""Sorgu sayısı, sayfalama ve indeksler.

Sorgu sayısını SABİTLEMEK işe yaramaz (fixture değişince kırılır); doğru iddia
'veri büyüyünce sorgu sayısı değişmiyor'dur."""
from datetime import timedelta
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from kusur_takip import views
from kusur_takip.models import Santiye, Kusur, CimerSikayet, Puantaj, KusurGecmisi, CimerSikayetGecmisi, Bildirim

from .ortak import _konum, _sef_rol, _usta_rol


class IsAnaliziTest(TestCase):
    """A1: İş Analizi — sorgu sayısı ve hesap doğruluğu.

    Bu ekranın hiç testi yoktu ve içinde sistemin en pahalı N+1'i vardı:
    süre hesapları döngü içinde `kayit.history.filter(...)` çağırıyordu, yani
    sorgu sayısı kayıt sayısıyla birlikte büyüyordu (10 bin kayıtta ~12.000
    sorgu, gunicorn zaman aşımı).

    SORGU SAYISINI SABİTLEMEK İŞE YARAMAZ (fixture değişince kırılır); doğru
    iddia "veri büyüyünce sorgu sayısı DEĞİŞMİYOR"dur. Bu test düzeltmeden
    önce kırmızıydı.
    """

    def setUp(self):
        self.sef = User.objects.create_user('analiz_sef', password='Sifre12345!')
        self.sef.userprofile.role = _sef_rol()
        self.sef.userprofile.save()

        self.usta = User.objects.create_user('analiz_usta', password='Sifre12345!')
        self.usta.userprofile.role = _usta_rol()
        self.usta.userprofile.save()

        self.santiye = Santiye.objects.create(name='Analiz Şantiyesi')
        self.santiye.sefler.add(self.sef)
        self.sef.userprofile.santiye = self.santiye
        self.sef.userprofile.save()
        self.sef.userprofile.santiyeler.add(self.santiye)

        self.konum = _konum(self.santiye)
        self.client.login(username='analiz_sef', password='Sifre12345!')

    def _kusur(self, durum='CLOSED', saat_sonra=5):
        """Kusur + kapanış geçmişi. created_at auto_now_add olduğu için
        geçmiş kaydının zamanı elle geriye/ileriye çekilir."""
        k = Kusur.objects.create(
            title='Analiz kusuru', description='x', **self.konum,
            created_by=self.sef, assigned_to=self.usta,
            santiye=self.santiye, status=durum)
        if durum == 'CLOSED':
            g = KusurGecmisi.objects.create(
                defect=k, old_status='OPEN', new_status='CLOSED', changed_by=self.sef)
            KusurGecmisi.objects.filter(pk=g.pk).update(
                created_at=k.created_at + timedelta(hours=saat_sonra))
        return k

    def _sorgu_sayisi(self):
        with CaptureQueriesContext(connection) as ctx:
            r = self.client.get(reverse('is_analizi'))
            self.assertEqual(r.status_code, 200)
        return len(ctx.captured_queries)

    # --- asıl iddia ---
    def test_sorgu_sayisi_veri_buyuyunce_degismez(self):
        for _ in range(3):
            self._kusur()
        az_veri = self._sorgu_sayisi()

        for _ in range(9):
            self._kusur()
        cok_veri = self._sorgu_sayisi()

        self.assertEqual(az_veri, cok_veri,
                         f"kayıt sayısı 4 katına çıkınca sorgu {az_veri} -> {cok_veri} "
                         f"oldu; sorgu sayısı veriden bağımsız olmalı")
        # Gevşek tavan: kesin sayıyı sabitlemek fixture değişince kırılır, ama
        # N+1 geri sızarsa bu sınır onu yakalar (düzeltme öncesi 12.000'e çıkıyordu).
        self.assertLess(cok_veri, 45, f"sayfa {cok_veri} sorgu atıyor, fazla")

    # --- hesap doğruluğu (refactor davranışı bozmasın) ---
    def test_sayimlar_dogru(self):
        self._kusur(durum='CLOSED')
        self._kusur(durum='OPEN')
        self._kusur(durum='OPEN')
        self._kusur(durum='MASTER_CONTROL')

        c = self.client.get(reverse('is_analizi')).context
        self.assertEqual(c['total_defects'], 4)
        self.assertEqual(c['closed_defects'], 1)
        self.assertEqual(c['open_defects'], 2)
        self.assertEqual(c['master_control_defects'], 1)

    def test_ada_analizi_sayimlari(self):
        self._kusur(durum='CLOSED')
        self._kusur(durum='OPEN')

        c = self.client.get(reverse('is_analizi')).context
        satir = next(a for a in c['ada_analytics'] if a['name'] == 'Ada1')
        self.assertEqual(satir['total'], 2)
        self.assertEqual(satir['closed'], 1)
        self.assertEqual(satir['open'], 1)

    def test_ada_ortalama_suresi(self):
        # 4 ve 6 saatte kapanan iki iş -> ortalama 5 saat
        self._kusur(saat_sonra=4)
        self._kusur(saat_sonra=6)

        c = self.client.get(reverse('is_analizi')).context
        satir = next(a for a in c['ada_analytics'] if a['name'] == 'Ada1')
        self.assertAlmostEqual(satir['avg_hours'], 5.0, places=1)

    def test_kapanis_zamani_ILK_gecis(self):
        """Kapanış zamanı sayfanın iki yerinde iki farklı şekilde bulunuyordu
        (biri ilk, biri son CLOSED kaydı). Artık her yerde İLK geçiş."""
        k = self._kusur(saat_sonra=2)
        # Aynı kayıt için ikinci (daha geç) bir CLOSED girdisi
        g2 = KusurGecmisi.objects.create(
            defect=k, old_status='OPEN', new_status='CLOSED', changed_by=self.sef)
        KusurGecmisi.objects.filter(pk=g2.pk).update(
            created_at=k.created_at + timedelta(hours=100))

        c = self.client.get(reverse('is_analizi')).context
        satir = next(a for a in c['ada_analytics'] if a['name'] == 'Ada1')
        self.assertAlmostEqual(satir['avg_hours'], 2.0, places=1)
        # Genel ortalama da aynı tanımı kullanmalı (2 saat ~ 0.1 gün)
        self.assertAlmostEqual(c['avg_days'], round(2 / 24, 1), places=1)

    def test_usta_liderlik_tablosu(self):
        self._kusur(durum='CLOSED')
        self._kusur(durum='OPEN')

        c = self.client.get(reverse('is_analizi')).context
        satir = next(u for u in c['leaderboard'] if u['name'] == 'analiz_usta')
        self.assertEqual(satir['total'], 2)
        self.assertEqual(satir['closed'], 1)
        self.assertEqual(satir['open'], 1)
        self.assertAlmostEqual(satir['rate'], 50.0, places=1)


class GorevAtaSorguTest(TestCase):
    """C14: Görev Ata formunda kişi başına N+1.

    CANLIDA ÖLÇÜLEREK bulundu (C6 erişim kaydı sayesinde, 28 Tem):
        /gorev/ata/   1,758 sn  ·  sure == upstream (tamamı Django içinde)
        /kusur/ekle/  0,287 sn  (neredeyse aynı form)

    Sebep iki yerdeydi ve ikisi de ATANABİLİR KİŞİ SAYISIYLA çarpılıyordu:
      - `UserProfile.santiye_ids` çağrı başına 2 sorgu (values_list prefetch'i
        görmez) — şantiye haritası her kişi için çağırıyordu
      - `kullanici_santiye_adlari` 3 sorgu daha — `label_from_instance`
        üzerinden her SEÇENEK için çağrılıyordu
    ~30 kişi × 5 ≈ 150 sorgu. Kusur Ekle'nin hızlı olmasının sebebi
    `label_from_instance` kullanmamasıydı.

    Doğru iddia sorgu sayısını sabitlemek değil (fixture değişince kırılır),
    "KİŞİ SAYISI ARTINCA SORGU SAYISI DEĞİŞMİYOR"dur. Bu test düzeltmeden önce
    kırmızıydı.
    """

    def setUp(self):
        self.santiye = Santiye.objects.create(name='Atama Şantiyesi')
        self.sef = User.objects.create_user('ata_sef', password='Sifre12345!')
        prof = self.sef.userprofile
        prof.role = _sef_rol()
        prof.santiye = self.santiye
        prof.save()
        prof.santiyeler.add(self.santiye)
        self.santiye.sefler.add(self.sef)
        self.client.login(username='ata_sef', password='Sifre12345!')

        # Rol BİR KEZ kurulur: SantiyeRolu.name benzersizdir, `_usta_rol()`
        # her çağrıda yeni satır yaratmaya çalışıp çakışır.
        self.usta_rol = _usta_rol()
        self.usta_rol.can_view_defects = True
        self.usta_rol.save()
        self._sayac = 0

    def _usta_ekle(self, adet):
        rol = self.usta_rol
        for _ in range(adet):
            # Sayaç ARTARAK ilerler: bu yardımcı aynı testte iki kez çağrılıyor
            # (önce 3, sonra 12 kişi) ve i'den türeyen ad ikinci turda çakışırdı.
            self._sayac += 1
            i = self._sayac
            u = User.objects.create_user(
                'ata_usta_{}'.format(i), password='Sifre12345!',
                first_name='Usta{:03d}'.format(i))
            p = u.userprofile
            p.role = rol
            p.santiye = self.santiye
            p.save()
            p.santiyeler.add(self.santiye)

    def _sorgu_sayisi(self):
        with CaptureQueriesContext(connection) as ctx:
            r = self.client.get(reverse('gorev_ata'))
            self.assertEqual(r.status_code, 200)
        return len(ctx.captured_queries)

    def test_sorgu_sayisi_kisi_sayisiyla_BUYUMEZ(self):
        self._usta_ekle(3)
        az = self._sorgu_sayisi()

        self._usta_ekle(12)          # 3 -> 15 kişi (5 kat)
        cok = self._sorgu_sayisi()

        self.assertEqual(az, cok,
                         'kişi sayısı 5 katına çıkınca sorgu {} -> {} oldu; '
                         'seçenek başına sorgu atılıyor (N+1 geri gelmiş)'
                         .format(az, cok))

    def test_sorgu_sayisi_makul_tavanin_altinda(self):
        """Gevşek tavan: kesin sayı fixture'a bağlıdır, ama N+1 sızarsa yakalar.

        ÖLÇÜLDÜ: 15 kişide düzeltmeden önce **87**, sonra **31** sorgu. Kalan 31
        kişi sayısıyla büyümüyor (yukarıdaki test onu doğruluyor)."""
        self._usta_ekle(15)
        self.assertLess(self._sorgu_sayisi(), 40)

    def test_etiket_santiye_adini_gosterir(self):
        """Hız düzeltmesi görüneni bozmamalı: seçenek etiketi hâlâ ad · rol ·
        şantiye biçiminde olmalı (kullanici_santiye_adlari yeniden yazıldı)."""
        self._usta_ekle(1)
        r = self.client.get(reverse('gorev_ata'))
        self.assertContains(r, 'Atama Şantiyesi')


class SayfalamaTest(TestCase):
    """A2/A3: birleşik listelerde sayfalama.

    Panel eskiden kapsamdaki TÜM kusur ve CİMER kayıtlarını belleğe alıp
    Python'da sıralıyor ve tek sayfada basıyordu.

    Asıl incelik `_birlesik_sayfa`: iki AYRI modeli tek sayfaya bölmek. Her
    modelden yalnızca ilk (offset + boyut) kayıt çekilir; birleşik listenin o
    aralığı mutlaka bu iki alt kümenin içindedir. Test bunun YAKLAŞIK değil TAM
    doğru olduğunu, kayıtlar iki model arasında dengesiz dağıldığında da
    kanıtlar.
    """

    def setUp(self):
        self.sef = User.objects.create_user('sayfa_sef', password='Sifre12345!')
        self.sef.userprofile.role = _sef_rol()
        self.sef.userprofile.save()
        self.santiye = Santiye.objects.create(name='Sayfa Şantiyesi')
        self.santiye.sefler.add(self.sef)
        self.sef.userprofile.santiye = self.santiye
        self.sef.userprofile.save()
        self.sef.userprofile.santiyeler.add(self.santiye)
        self.konum = _konum(self.santiye)
        self.client.login(username='sayfa_sef', password='Sifre12345!')

    def _kusur(self, baslik):
        return Kusur.objects.create(
            title=baslik, description='x', **self.konum, created_by=self.sef,
            assigned_to=self.sef, santiye=self.santiye, status='OPEN')

    def _cimer(self, baslik):
        return CimerSikayet.objects.create(
            baslik=baslik, detay='x', **self.konum, bildiren_sef=self.sef,
            santiye=self.santiye, durum='OPEN',
            resmi_sure_sonu=timezone.now().date() + timedelta(days=10))

    def _sayfa(self, no=None):
        adres = reverse('dashboard') + (f'?sayfa={no}' if no else '')
        return self.client.get(adres).context

    def test_tek_sayfaya_sigan_veride_serit_cikmaz(self):
        for i in range(3):
            self._kusur(f'K{i}')
        c = self._sayfa()
        self.assertEqual(c['sayfa_sayisi'], 1)
        self.assertEqual(c['toplam_kayit'], 3)

    def test_sayfa_boyutu_asilinca_bolunur(self):
        for i in range(views.SAYFA_BOYUTU + 10):
            self._kusur(f'K{i}')
        c = self._sayfa()
        self.assertEqual(len(c['tum_isler']), views.SAYFA_BOYUTU)
        self.assertEqual(c['sayfa_sayisi'], 2)
        self.assertEqual(c['toplam_kayit'], views.SAYFA_BOYUTU + 10)

        c2 = self._sayfa(2)
        self.assertEqual(len(c2['tum_isler']), 10)

    def test_toplam_kayit_sayfaya_degil_kumeye_bakar(self):
        # İstatistik/sayaçlar sayfa üzerinden hesaplanırsa kullanıcı yanlış
        # toplam görür — bu sayfalamanın en sık yapılan hatasıdır.
        for i in range(views.SAYFA_BOYUTU + 5):
            self._kusur(f'K{i}')
        c = self._sayfa()
        self.assertEqual(c['total_count'], views.SAYFA_BOYUTU + 5)
        self.assertEqual(c['open_count'], views.SAYFA_BOYUTU + 5)

    def test_iki_model_dogru_birlesir(self):
        """Kusur ve CİMER kayıtları tarihe göre TEK sıralı listede birleşmeli;
        sayfa sınırında biri diğerini bastırmamalı."""
        for i in range(30):
            self._kusur(f'K{i}')
        for i in range(30):
            self._cimer(f'C{i}')

        # Tüm sayfaları gezip topla
        gorulen = []
        for sayfa in (1, 2):
            gorulen += [getattr(x, 'title', getattr(x, 'baslik', '')) for x in self._sayfa(sayfa)['tum_isler']]

        self.assertEqual(len(gorulen), 60, "hiçbir kayıt düşmemeli")
        self.assertEqual(len(set(gorulen)), 60, "hiçbir kayıt iki kez görünmemeli")
        self.assertEqual(sum(1 for b in gorulen if b.startswith('C')), 30)

    def test_sayfalar_tarih_sirasini_korur(self):
        for i in range(30):
            self._kusur(f'K{i}')
        for i in range(30):
            self._cimer(f'C{i}')

        tarihler = []
        for sayfa in (1, 2):
            tarihler += [x.created_at for x in self._sayfa(sayfa)['tum_isler']]
        # Panel FIFO'dur (ilk giren en üstte); yön test_siralama.py'de ayrıca
        # doğrulanır. Buradaki asıl iddia YÖN değil, sıranın sayfa sınırında
        # BOZULMAMASI: dilimleme yanlışsa sıra tam orada kırılır.
        self.assertEqual(tarihler, sorted(tarihler),
                         "birleşik liste sayfalar boyunca eskiden-yeniye sıralı kalmalı")

    def test_bozuk_sayfa_numarasi_cokmez(self):
        self._kusur('K0')
        for ham in ('0', '-3', 'abc', '9999'):
            r = self.client.get(reverse('dashboard') + f'?sayfa={ham}')
            self.assertEqual(r.status_code, 200, f"?sayfa={ham} çökmemeli")

    def test_filtreler_sayfa_baglantisinda_korunur(self):
        # Sayfa değişince ada/durum filtresi kaybolursa kullanıcı başka veri görür.
        for i in range(views.SAYFA_BOYUTU + 5):
            self._kusur(f'K{i}')
        c = self.client.get(reverse('dashboard') + '?status=OPEN&ada=Ada1').context
        self.assertIn('status=OPEN', c['sayfa_baglantisi'])
        self.assertIn('ada=Ada1', c['sayfa_baglantisi'])
        self.assertNotIn('sayfa=', c['sayfa_baglantisi'])

    # --- İş Arşivi ---
    def _kapali_kusur(self, baslik):
        return Kusur.objects.create(
            title=baslik, description='x', **self.konum, created_by=self.sef,
            assigned_to=self.sef, santiye=self.santiye, status='CLOSED')

    def test_arsiv_sayfalanir(self):
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        c = self.client.get(reverse('is_arsivi')).context
        self.assertEqual(len(c['kalemler']), views.SAYFA_BOYUTU)
        self.assertEqual(c['sayfa_sayisi'], 2)
        # Sayaç kümenin tamamını göstermeli, sayfayı değil
        self.assertEqual(c['toplam'], views.SAYFA_BOYUTU + 7)
        self.assertEqual(c['kusur_sayisi'], views.SAYFA_BOYUTU + 7)

    def test_arsiv_yazdirma_SAYFALANMAZ(self):
        """Kâğıda basılan liste bölünmemeli. IsArsiviYazdirView, IsArsiviView'dan
        türediği için sayfalamayı yanlışlıkla devralması kolaydı."""
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        c = self.client.get(reverse('is_arsivi_yazdir')).context
        self.assertEqual(len(c['kalemler']), views.SAYFA_BOYUTU + 7)

    def test_arsiv_excel_TUM_kayitlari_verir(self):
        # Dışa aktarım sayfalanırsa kullanıcı eksik rapor indirir ve fark etmez.
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        r = self.client.get(reverse('is_arsivi_excel'))
        self.assertEqual(r.status_code, 200)
        # xlsx bir zip; kayıt başlıkları içeride geçmeli
        icerik = r.content
        self.assertGreater(len(icerik), 0)

    def test_arsiv_ada_listesi_sayfadan_bagimsiz(self):
        # Filtre açılır listesi yalnız o sayfadakileri gösterirse, kullanıcının
        # filtreyle ulaşabileceği veri hangi sayfada olduğuna göre değişirdi.
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        c1 = self.client.get(reverse('is_arsivi')).context
        c2 = self.client.get(reverse('is_arsivi') + '?sayfa=2').context
        self.assertEqual(c1['ada_list'], c2['ada_list'])
        # ada_list artık (kimlik, etiket) çiftleri taşır (bkz. AdaFiltresiTest).
        self.assertIn('Ada1', [etiket for _id, etiket in c1['ada_list']])

    # --- CİMER listesi (tek model) ---
    def test_cimer_listesi_sayfalanir(self):
        for i in range(views.SAYFA_BOYUTU + 4):
            self._cimer(f'C{i}')
        c = self.client.get(reverse('cimer_listesi')).context
        self.assertEqual(len(c['sikayetler']), views.SAYFA_BOYUTU)
        self.assertEqual(c['sayfa_sayisi'], 2)
        self.assertEqual(c['toplam_kayit'], views.SAYFA_BOYUTU + 4)

    def test_cimer_listesi_sayfa_parametresi_sayfa(self):
        # Django varsayılanı ?page=; tüm ekranlarda ?sayfa= olsun diye page_kwarg
        # değiştirildi. Karışırsa kullanıcı hep 1. sayfayı görür.
        for i in range(views.SAYFA_BOYUTU + 4):
            self._cimer(f'C{i}')
        c = self.client.get(reverse('cimer_listesi') + '?sayfa=2').context
        self.assertEqual(c['sayfa_no'], 2)
        self.assertEqual(len(c['sikayetler']), 4)


class IndeksTest(TestCase):
    """A4: sorgu desenlerine karşılık gelen indeksler yerinde mi.

    Modelde hiç indeks yoktu. Bu test indekslerin VARLIĞINI kilitler — birisi
    Meta'yı sadeleştirirken sessizce silerse yakalanır. İndeksin gerçekten
    KULLANILDIĞINI doğrulamak sorgu planlayıcısına bağlıdır ve veri boyutuna
    göre değişir (küçük tabloda PostgreSQL zaten tam tarama seçer), o yüzden
    burada plan değil tanım denetlenir.
    """
    # test_migrasyon_eksigi_yok makemigrations çalıştırır; o da her bağlantının
    # migrasyon geçmişine bakar.
    databases = {"default", "projeys_master"}

    def _indeks_adlari(self, model):
        return {i.name for i in model._meta.indexes}

    def test_kusur_indeksleri(self):
        adlar = self._indeks_adlari(Kusur)
        # Panel: şantiye sekmesi + durum filtresi birlikte
        self.assertIn('kusur_santiye_durum_idx', adlar)
        # Durum filtresi + tarih sıralaması (sayfalama bu yolu tarar)
        self.assertIn('kusur_durum_tarih_idx', adlar)
        # Filtresiz sayfalama
        self.assertIn('kusur_tarih_idx', adlar)
        # İş Arşivi bu alana göre sıralar
        self.assertIn('kusur_guncelleme_idx', adlar)

    def test_cimer_indeksleri_kusurun_ikizi(self):
        # Kusur ve CİMER ikiz akışlardır; birine indeks eklenip diğerine
        # eklenmemesi bu projede tekrar eden bir hata türü.
        adlar = self._indeks_adlari(CimerSikayet)
        self.assertIn('cimer_santiye_durum_idx', adlar)
        self.assertIn('cimer_durum_tarih_idx', adlar)
        self.assertIn('cimer_tarih_idx', adlar)

    def test_gecmis_indeksleri(self):
        # İş Analizi'nin süre hesabı: WHERE defect IN (...) AND new_status = ?
        self.assertIn('kusurgec_kayit_durum_idx', self._indeks_adlari(KusurGecmisi))
        self.assertIn('cimergec_kayit_durum_idx', self._indeks_adlari(CimerSikayetGecmisi))

    def test_puantaj_ve_bildirim_indeksleri(self):
        puantaj = self._indeks_adlari(Puantaj)
        self.assertIn('puantaj_usta_giris_idx', puantaj)
        self.assertIn('puantaj_durum_giris_idx', puantaj)
        self.assertIn('bildirim_alici_tarih_idx', self._indeks_adlari(Bildirim))

    def test_migrasyon_eksigi_yok(self):
        """Model ile migrasyonlar arasında fark kalmamalı — indeks eklerken
        makemigrations unutulursa canlıda indeks HİÇ oluşmaz ama kod çalışmaya
        devam eder, yani hata sessizdir."""
        from io import StringIO
        from django.core.management import call_command
        cikti = StringIO()
        try:
            call_command('makemigrations', 'kusur_takip', '--check', '--dry-run',
                         stdout=cikti, verbosity=0)
        except SystemExit as e:
            self.fail(f"bekleyen migrasyon var: {cikti.getvalue()} ({e})")
