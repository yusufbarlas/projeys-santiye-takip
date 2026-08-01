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

from kusur_takip.models import (
    Kusur, KusurBaslangicKaniti, KusurGecmisi, KusurOnarimGorseli, Santiye,
    SantiyeRolu,
)
from kusur_takip.views.baypas import baypas_edebilir_mi

from .ortak import _konum


def _foto(ad='kanit.jpg'):
    """Gerçek 1x1 JPEG — formlar ImageField, Pillow ile doğruluyor
    (bkz. test_yukleyen.py'deki aynı gerekçe)."""
    tampon = io.BytesIO()
    Image.new('RGB', (1, 1), 'white').save(tampon, format='JPEG')
    return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')


class BaypasTest(TestCase):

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

        self.kusur = self._kusur()

    def _kullanici(self, ad, rol, parent_manager=None):
        u = User.objects.create_user(ad, password='parola123')
        p = u.userprofile
        p.role = rol
        p.santiye = self.santiye
        p.parent_manager = parent_manager
        p.save()
        p.santiyeler.add(self.santiye)
        return u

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
