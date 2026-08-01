# -*- coding: utf-8 -*-
"""G11 Bölüm 3 — usta YERİNE iş yapma (baypas), kusur tarafı.

Neden ayrı dosya: burası tek bir soruyu koruyor — *"kim, kimin yerine iş
yapabilir ve bu iz bırakır mı?"* Kendi iş alanı olduğu için baştan kendi
modülünde açıldı (CLAUDE.md — modül boyutu kuralı).

NEDEN GEREKLİ: baypas, sistemin temel iş bölümünü (şef kontrol eder, usta iş
yapar) bilerek deler. Delik kontrollü olmalı:
  · yetkisiz kimse geçemez,
  · kısım şefi YALNIZ kendine bağlı ustada geçebilir (onay kapısıyla aynı sınır),
  · ustası olmayan kayıtta hiç kimse geçemez,
  · geçen herkes iz bırakır — hem geçmiş satırı hem `yukleyen` alanı.

CİMER ikizi Bölüm 4'ün işidir; buradaki testler kusur tarafını kilitler.
"""
import io

from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kusur_takip.models import (
    CimerSikayet, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi,
    CimerSikayetOnarimGorseli, Kusur, KusurBaslangicKaniti, KusurGecmisi,
    KusurKontrolGorseli, KusurOnarimGorseli, Santiye, SantiyeRolu,
)
from kusur_takip.views.baypas import baypas_edebilir_mi

from .ortak import _konum


def _foto(ad='kanit.jpg'):
    """Gerçek 1x1 JPEG — formlar ImageField, Pillow ile doğruluyor
    (bkz. test_yukleyen.py'deki aynı gerekçe)."""
    tampon = io.BytesIO()
    Image.new('RGB', (1, 1), 'white').save(tampon, format='JPEG')
    return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')


class BaypasKurulumu:
    """Roller ve kullanıcılar — kusur ve CİMER testleri aynı kadroyu kullanır.

    Ortak: baypas kuralı tek yerde (`views/baypas.py`) yaşıyor; kurulum da iki
    kopya olsaydı biri gün gelir güncellenmeden kalır ve ikizlerden biri
    farklı bir şeyi sınıyor olurdu."""

    def setUp(self):
        self.santiye = Santiye.objects.create(name='Baypas Şantiyesi')

        self.usta_rolu = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True)
        # Şantiye şefi: tüm işleri görür → şantiyesindeki her işte baypas eder
        self.sef_rolu = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_all_defects=True,
            usta_yerine_tamamlayip_kapatabilir=True)
        # Kısım şefi: tümünü GÖRMEZ → yalnız kendi ustasında baypas eder
        self.kisim_sefi_rolu = SantiyeRolu.objects.create(
            name='Kısım Şefi', usta_yerine_tamamlayip_kapatabilir=True)
        # Yetkisi KAPALI rol — deliğin varsayılan olarak kapalı olduğunu sınar
        self.yetkisiz_rol = SantiyeRolu.objects.create(name='Depo Sorumlusu')

        self.sef = self._kullanici('sef_b', self.sef_rolu)
        self.kisim_sefi = self._kullanici('kisim_b', self.kisim_sefi_rolu)
        self.diger_kisim_sefi = self._kullanici('kisim_b2', self.kisim_sefi_rolu)
        self.yetkisiz = self._kullanici('depo_b', self.yetkisiz_rol)
        self.usta = self._kullanici('usta_b', self.usta_rolu,
                                    parent_manager=self.kisim_sefi)

    def _kullanici(self, ad, rol, parent_manager=None):
        u = User.objects.create_user(ad, password='parola123')
        p = u.userprofile
        p.role = rol
        p.santiye = self.santiye
        p.parent_manager = parent_manager
        p.save()
        p.santiyeler.add(self.santiye)
        return u


class BaypasTest(BaypasKurulumu, TestCase):

    def setUp(self):
        super().setUp()
        self.kusur = self._kusur()

    def _kusur(self, durum='OPEN', usta='VARSAYILAN'):
        return Kusur.objects.create(
            title='Baypas edilecek iş', description='x', santiye=self.santiye,
            **_konum(self.santiye), created_by=self.sef,
            assigned_to=(self.usta if usta == 'VARSAYILAN' else usta),
            status=durum)

    def _basla(self, kullanici, kusur=None):
        self.client.force_login(kullanici)
        return self.client.post(
            reverse('kusur_durum_guncelle', args=[(kusur or self.kusur).pk]),
            {'action': 'basla', 'giris_notu': 'Usta yerine', 'baslangic_foto': _foto()})

    def _tamamla(self, kullanici, kusur):
        self.client.force_login(kullanici)
        return self.client.post(
            reverse('kusur_durum_guncelle', args=[kusur.pk]),
            {'action': 'complete', 'kapanis_notu': 'Usta yerine', 'completed_image': _foto()})

    # --- geçebilenler ------------------------------------------------------

    def test_santiye_sefi_usta_yerine_ise_baslar(self):
        self._basla(self.sef)

        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS')

    def test_kisim_sefi_KENDI_ustasinda_baypas_eder(self):
        self._basla(self.kisim_sefi)

        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS')

    def test_santiye_sefi_usta_yerine_isi_tamamlar(self):
        kusur = self._kusur(durum='IN_PROGRESS')

        self._tamamla(self.sef, kusur)

        kusur.refresh_from_db()
        self.assertEqual(kusur.status, 'MASTER_CONTROL')

    def test_usta_kendi_isini_yapmaya_DEVAM_eder(self):
        """Baypas eklenirken normal akış bozulmamalı — asıl yol budur."""
        self._basla(self.usta)

        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS')

    # --- geçemeyenler ------------------------------------------------------

    def test_yetkisiz_rol_baypas_EDEMEZ(self):
        """Delik varsayılan olarak kapalı: yetki elle açılmadıkça kimse geçemez."""
        cevap = self._basla(self.yetkisiz)

        self.assertEqual(cevap.status_code, 403)
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN')

    def test_kisim_sefi_BASKASININ_ustasinda_baypas_EDEMEZ(self):
        """Sınır, kısım şefinin onay kapısıyla aynı: yalnız kendine bağlı usta.
        Daha geniş yazılsaydı baypas, onaydan fazla yetki verirdi."""
        cevap = self._basla(self.diger_kisim_sefi)

        self.assertEqual(cevap.status_code, 403)
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN')

    def test_USTASIZ_kayitta_baypas_EDEMEZ_ve_COKMEZ(self):
        """⚠️ Yerine geçilecek kimse yok (Atama Bekliyor akışı).

        Aynı zamanda ÇÖKME koruması: kapsam kontrolü `temsilci.userprofile.
        parent_manager` okuyor. Koruma olmasaydı `None.userprofile` →
        AttributeError → kullanıcı temiz ret yerine 500 sayfası görürdü.
        Bu testin asıl ölçtüğü şey 403'ün 500 OLMAMASIDIR."""
        ustasiz = self._kusur(usta=None)

        cevap = self._basla(self.kisim_sefi, kusur=ustasiz)

        self.assertEqual(cevap.status_code, 403)
        ustasiz.refresh_from_db()
        self.assertEqual(ustasiz.status, 'OPEN')

    def test_ustasiz_kayitta_yardimci_False_doner(self):
        """Yardımcı doğrudan da sınanır: görünüm katmanından bağımsız olarak
        `None` temsilcide çökmemeli."""
        ustasiz = self._kusur(usta=None)

        self.assertFalse(baypas_edebilir_mi(self.sef, ustasiz))

    # --- İZ BIRAKMA — baypasın karşılığı -----------------------------------

    def test_baypas_gecmise_KIM_KIMIN_YERINE_yazar(self):
        """İz bırakmayan baypas, baypasın kendisinden tehlikelidir: kayıt
        normal akışla ilerlemiş GİBİ görünür."""
        self._basla(self.sef)

        satir = KusurGecmisi.objects.filter(defect=self.kusur).latest('created_at')
        self.assertEqual(satir.changed_by, self.sef)
        self.assertIn('BAYPAS', satir.rejection_reason)
        self.assertIn(self.usta.username, satir.rejection_reason)

    def test_baypasta_kanitin_yukleyeni_SEFTIR(self):
        """Bölüm 2'nin karşılığı burada ödenir: şefin koyduğu fotoğraf ile
        ustanınki veritabanında ayırt edilebilir olmalı."""
        self._basla(self.sef)

        kanit = KusurBaslangicKaniti.objects.get(defect=self.kusur)
        self.assertEqual(kanit.yukleyen, self.sef)

    def test_normal_akista_gecmis_BAYPAS_DEMEZ(self):
        """Usta kendi işini yaptığında kayıt baypas gibi damgalanmamalı."""
        self._basla(self.usta)

        satir = KusurGecmisi.objects.filter(defect=self.kusur).latest('created_at')
        self.assertNotIn('BAYPAS', satir.rejection_reason or '')

    def test_tamamlamada_da_iz_kalir(self):
        kusur = self._kusur(durum='IN_PROGRESS')

        self._tamamla(self.sef, kusur)

        satir = KusurGecmisi.objects.filter(defect=kusur).latest('created_at')
        self.assertIn('BAYPAS', satir.rejection_reason)
        self.assertEqual(
            KusurOnarimGorseli.objects.get(defect=kusur).yukleyen, self.sef)


class BaypasEkranTest(BaypasKurulumu, TestCase):
    """G11 Bölüm 5 — ekranda görünen kısım.

    Bölüm 3-4 sonunda baypas ÇALIŞIYORDU ama ekranda butonu yoktu; özellik
    fiilen yalnız elle POST ile erişilebilirdi. Buradaki testler iki şeyi
    kilitler:

    ① **Buton koşulu ile görünümün kapısı AYNI KAYNAKTAN gelir.** Şablona
       ikinci bir kural yazılsaydı ikisi gün gelir ayrışırdı: ya görünen buton
       403 verirdi ya da gizli buton arkasında açık kapı kalırdı.
    ② **Rozet.** Baypas, "bu fotoğrafı atanan usta koymuştur" çıkarımını
       yalanlar; ekranda görünür olması şart.
    """

    def setUp(self):
        super().setUp()
        # Kaydı GÖREBİLEN ama baypas yetkisi OLMAYAN kullanıcı. `yetkisiz`
        # (Depo Sorumlusu) buraya uymaz: o kaydı hiç göremediği için detay
        # sayfasından 302 ile döner — sınanacak bir ekran oluşmaz.
        self.izleyici_rolu = SantiyeRolu.objects.create(
            name='Kontrol Mühendisi', can_view_all_defects=True)
        self.izleyici = self._kullanici('izleyici_b', self.izleyici_rolu)

        self.kusur = Kusur.objects.create(
            title='Ekran testi', description='x', santiye=self.santiye,
            **_konum(self.santiye), created_by=self.sef,
            assigned_to=self.usta, status='OPEN')

    def _detay(self, kullanici):
        self.client.force_login(kullanici)
        return self.client.get(reverse('kusur_detay', args=[self.kusur.pk]))

    # --- buton görünürlüğü -------------------------------------------------

    def test_yetkiliye_baypas_uyarisi_GORUNUR(self):
        """Şef ustası olmadığı işte formu görür ve ne yaptığı kendisine yazılır."""
        cevap = self._detay(self.sef)

        self.assertContains(cevap, 'uyari-baypas')
        self.assertContains(cevap, 'ustasının yerine yapıyorsunuz')

    def test_YETKISIZ_izleyiciye_GORUNMEZ(self):
        """Kaydı görmek baypas hakkı vermez — ikisi ayrı sorudur."""
        cevap = self._detay(self.izleyici)

        self.assertEqual(cevap.status_code, 200)  # gerçekten sayfayı görüyor
        self.assertNotContains(cevap, 'uyari-baypas')

    def test_ustaya_baypas_uyarisi_GORUNMEZ(self):
        """Usta kendi işini yapıyor — baypas etmiyor, uyarı da görmemeli."""
        cevap = self._detay(self.usta)

        self.assertNotContains(cevap, 'uyari-baypas')

    def test_USTASIZ_kayitta_GORUNMEZ(self):
        """Görünümün kapısıyla aynı koşul: yerine geçilecek kimse yoksa buton da yok.
        Ayrışsaydı kullanıcı butonu görür, basar ve 403 yerdi."""
        self.kusur.assigned_to = None
        self.kusur.save()

        cevap = self._detay(self.sef)

        self.assertNotContains(cevap, 'uyari-baypas')

    # --- rozet -------------------------------------------------------------

    def test_usta_yerine_yuklenen_kanitta_ROZET_cikar(self):
        KusurOnarimGorseli.objects.create(
            defect=self.kusur, image='kusurlar/tamamlanan/x.jpg',
            revizyon=self.kusur.revizyon_no, yukleyen=self.sef)

        cevap = self._detay(self.sef)

        self.assertContains(cevap, 'rozet-baypas')

    def test_ustanin_kendi_yukledigi_kanitta_ROZET_YOK(self):
        KusurOnarimGorseli.objects.create(
            defect=self.kusur, image='kusurlar/tamamlanan/y.jpg',
            revizyon=self.kusur.revizyon_no, yukleyen=self.usta)

        cevap = self._detay(self.sef)

        self.assertNotContains(cevap, 'rozet-baypas')

    def test_G11_ONCESI_kayitta_ROZET_YOK(self):
        """`yukleyen` boş = "bilinmiyor". Bunu "şef yükledi" diye göstermek
        uydurma olurdu; rozet çıkmamalı."""
        KusurOnarimGorseli.objects.create(
            defect=self.kusur, image='kusurlar/tamamlanan/z.jpg',
            revizyon=self.kusur.revizyon_no, yukleyen=None)

        cevap = self._detay(self.sef)

        self.assertNotContains(cevap, 'rozet-baypas')

    def test_CIMER_ekraninda_da_ayni(self):
        """İkiz: şablon değişikliği birinde yapılıp diğerinde unutulmamalı."""
        sikayet = CimerSikayet.objects.create(
            baslik='Ekran ikizi', detay='x', santiye=self.santiye,
            **_konum(self.santiye), bildiren_sef=self.sef,
            atanan_usta=self.usta, durum='OPEN',
            resmi_sure_sonu=timezone.now().date())
        self.client.force_login(self.sef)

        cevap = self.client.get(reverse('cimer_detay', args=[sikayet.pk]))

        self.assertContains(cevap, 'uyari-baypas')


class EkKanitTest(BaypasKurulumu, TestCase):
    """G11 Bölüm 6 — durumu DEĞİŞTİRMEDEN kanıt ekleme.

    Baypas "ustanın adımını onun yerine atmak"tır; bu ise "eksik kalmış bir
    fotoğrafı sonradan koymak". İş kapanmış olsa bile dosya tamamlanabilmeli.

    Kilitlenen üç söz:
    ① Durum DEĞİŞMEZ — ek kanıt bir onay/ilerleme değildir.
    ② İZ BIRAKIR — geçmişe eski=yeni durumla bir satır düşer; olmasaydı kayda
      sessizce fotoğraf eklenebilirdi.
    ③ Yetki baypasla AYNI kapıdan geçer — kısım şefi yalnız kendi ustasında.
    """

    def setUp(self):
        super().setUp()
        self.kusur = Kusur.objects.create(
            title='Ek kanıt', description='x', santiye=self.santiye,
            **_konum(self.santiye), created_by=self.sef,
            assigned_to=self.usta, status='CLOSED')

    def _ekle(self, kullanici, tur='onarim', video=False):
        self.client.force_login(kullanici)
        veri = {'tur': tur, 'foto': _foto()}
        if video:
            veri['video'] = SimpleUploadedFile(
                'kanit.mp4', b'sahte-video', content_type='video/mp4')
        return self.client.post(
            reverse('kusur_ek_medya', args=[self.kusur.pk]), veri)

    def test_sef_KAPANMIS_kayda_kanit_ekleyebilir(self):
        """Kapanmış kayda bile eklenebilmeli — dosya sonradan tamamlanabilsin."""
        self._ekle(self.sef)

        self.assertEqual(KusurOnarimGorseli.objects.filter(
            defect=self.kusur, yukleyen=self.sef).count(), 1)

    def test_DURUM_DEGISMEZ(self):
        self._ekle(self.sef)

        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'CLOSED')

    def test_gecmise_IZ_birakir(self):
        self._ekle(self.sef)

        satir = KusurGecmisi.objects.filter(defect=self.kusur).latest('created_at')
        self.assertIn('EK KANIT', satir.rejection_reason)
        self.assertEqual(satir.changed_by, self.sef)
        # Eski = yeni: zaman çizelgesinde sahte bir geçiş görünmemeli
        self.assertEqual(satir.old_status, satir.new_status)

    def test_secilen_BOLUME_yazilir(self):
        self._ekle(self.sef, tur='baslangic')

        self.assertEqual(KusurBaslangicKaniti.objects.filter(defect=self.kusur).count(), 1)
        self.assertEqual(KusurOnarimGorseli.objects.filter(defect=self.kusur).count(), 0)

    def test_kisim_sefi_BASKASININ_ustasinda_EKLEYEMEZ(self):
        """Yetki baypasla aynı kapıdan geçer; sınır da aynı olmalı."""
        cevap = self._ekle(self.diger_kisim_sefi)

        self.assertEqual(cevap.status_code, 403)
        self.assertEqual(KusurOnarimGorseli.objects.filter(defect=self.kusur).count(), 0)

    def test_yetkisiz_EKLEYEMEZ(self):
        cevap = self._ekle(self.yetkisiz)

        self.assertEqual(cevap.status_code, 403)

    def test_KONTROL_bolumune_video_REDDEDILIR(self):
        """Kontrol görseli modelinde video alanı YOK. Sessizce yutulsaydı
        kullanıcı videoyu yükledim sanır ve kanıt kaybolurdu."""
        self._ekle(self.sef, tur='kontrol', video=True)

        self.assertEqual(KusurKontrolGorseli.objects.filter(defect=self.kusur).count(), 0)

    def test_ek_kanit_cizelgede_KAYIT_OLUSTURULDU_DEMEZ(self):
        """Düzenlemeyle aynı kusur (1 Ağu): durumu değiştirmeyen satırlar
        çizelgede kaydın açılışı gibi etiketleniyordu. Ek kanıt da tam bu
        koşula düşüyor. Ayrıntı: test_duzenle.py'deki ikizi."""
        acik = Kusur.objects.create(
            title='Açık kayda ek kanıt', description='x', santiye=self.santiye,
            **_konum(self.santiye), created_by=self.sef,
            assigned_to=self.usta, status='OPEN')
        # Açılış satırı — uygulama her kaydı açarken yazar; çizelgenin
        # "ilk satır = açılış" kuralı buna dayanır (bkz. test_duzenle.py).
        KusurGecmisi.objects.create(
            defect=acik, old_status='OPEN', new_status='OPEN',
            changed_by=self.sef, rejection_reason="Kusur kaydı oluşturuldu.")
        self.client.force_login(self.sef)
        self.client.post(reverse('kusur_ek_medya', args=[acik.pk]),
                         {'tur': 'onarim', 'foto': _foto()})

        icerik = self.client.get(
            reverse('kusur_detay', args=[acik.pk])).content.decode()

        self.assertIn('Durum değişmedi', icerik)
        self.assertEqual(icerik.count('Kayıt Oluşturuldu'), 1)

    def test_CIMER_ikizinde_de_calisir(self):
        sikayet = CimerSikayet.objects.create(
            baslik='Ek kanıt ikizi', detay='x', santiye=self.santiye,
            **_konum(self.santiye), bildiren_sef=self.sef,
            atanan_usta=self.usta, durum='CLOSED',
            resmi_sure_sonu=timezone.now().date())
        self.client.force_login(self.sef)

        self.client.post(reverse('cimer_ek_medya', args=[sikayet.pk]),
                         {'tur': 'onarim', 'foto': _foto()})

        self.assertEqual(CimerSikayetOnarimGorseli.objects.filter(
            defect=sikayet, yukleyen=self.sef).count(), 1)
        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'CLOSED')


class CimerBaypasTest(BaypasKurulumu, TestCase):
    """G11 Bölüm 4 — ikizin karşılığı.

    CLAUDE.md: `Kusur` ve `CimerSikayet` birbirinin ikizidir; birinde bir
    davranış değişirse diğerinde de karşılığı değişmeli. Kural `baypas.py`'de
    TEK yerde yaşıyor, burada sınanan şey CİMER görünümünün o kurala gerçekten
    BAĞLANDIĞI — bağlanmasaydı kusur tarafı yeşil kalır, şikayet tarafında
    baypas hiç çalışmazdı ve kimse fark etmezdi."""

    def _sikayet(self, durum='OPEN', usta='VARSAYILAN'):
        return CimerSikayet.objects.create(
            baslik='Baypas edilecek şikayet', detay='x', santiye=self.santiye,
            **_konum(self.santiye), bildiren_sef=self.sef,
            atanan_usta=(self.usta if usta == 'VARSAYILAN' else usta),
            durum=durum, resmi_sure_sonu=timezone.now().date())

    def _basla(self, kullanici, sikayet):
        self.client.force_login(kullanici)
        return self.client.post(
            reverse('cimer_durum_guncelle', args=[sikayet.pk]),
            {'action': 'basla', 'giris_notu': 'Usta yerine', 'baslangic_foto': _foto()})

    def test_santiye_sefi_usta_yerine_ise_baslar(self):
        sikayet = self._sikayet()

        self._basla(self.sef, sikayet)

        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'IN_PROGRESS')

    def test_kisim_sefi_KENDI_ustasinda_baypas_eder(self):
        sikayet = self._sikayet()

        self._basla(self.kisim_sefi, sikayet)

        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'IN_PROGRESS')

    def test_kisim_sefi_BASKASININ_ustasinda_baypas_EDEMEZ(self):
        sikayet = self._sikayet()

        cevap = self._basla(self.diger_kisim_sefi, sikayet)

        self.assertEqual(cevap.status_code, 403)
        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'OPEN')

    def test_yetkisiz_rol_baypas_EDEMEZ(self):
        sikayet = self._sikayet()

        cevap = self._basla(self.yetkisiz, sikayet)

        self.assertEqual(cevap.status_code, 403)

    def test_USTASIZ_kayitta_baypas_EDEMEZ_ve_COKMEZ(self):
        """İkizde de 403 dönmeli, 500 DEĞİL (bkz. kusur tarafındaki gerekçe)."""
        sikayet = self._sikayet(usta=None)

        cevap = self._basla(self.kisim_sefi, sikayet)

        self.assertEqual(cevap.status_code, 403)

    def test_baypas_gecmise_KIM_KIMIN_YERINE_yazar(self):
        sikayet = self._sikayet()

        self._basla(self.sef, sikayet)

        satir = CimerSikayetGecmisi.objects.filter(defect=sikayet).latest('created_at')
        self.assertIn('BAYPAS', satir.rejection_reason)
        self.assertIn(self.usta.username, satir.rejection_reason)

    def test_baypasta_kanitin_yukleyeni_SEFTIR(self):
        sikayet = self._sikayet()

        self._basla(self.sef, sikayet)

        kanit = CimerSikayetBaslangicKaniti.objects.get(defect=sikayet)
        self.assertEqual(kanit.yukleyen, self.sef)

    def test_usta_kendi_isini_yapmaya_DEVAM_eder(self):
        sikayet = self._sikayet()

        self._basla(self.usta, sikayet)

        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'IN_PROGRESS')
