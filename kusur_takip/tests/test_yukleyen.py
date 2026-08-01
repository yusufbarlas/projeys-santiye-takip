# -*- coding: utf-8 -*-
"""Kanıtın KİM tarafından yüklendiği + baypas yetkisinin varsayılanı (G11 Bölüm 1).

Neden ayrı dosya: burası tek bir soruyu koruyor — *"bu fotoğrafı kim koydu?"*
Kendi iş alanı olduğu için baştan kendi modülünde açıldı (CLAUDE.md — modül
boyutu kuralı).

NEDEN GEREKLİ: G11'den önce yükleyen **akıştan çıkarılabiliyordu** — onarım
görselini yalnız atanan usta koyabilirdi, kontrol görselini yalnız kısım şefi.
G11 şefe/kısım şefine usta yerine yükleme hakkı verdiği anda bu çıkarım sessizce
yanlışa döner: şefin fotoğrafı ile ustanınki veritabanında ayırt edilemez olur.
Fotoğraflar TOKİ'ye karşı **kanıttır**; bir yıl sonra kapanmış kayda bakan kişi
işi ustanın mı yaptığını, şefin mi baypas ettiğini bilebilmelidir.

Buradaki testler *alanın var olduğunu ve doğru davrandığını* kilitler (Bölüm 1),
*akışların onu gerçekten doldurduğunu* da kilitler (Bölüm 2).
"""
import io
import re
from pathlib import Path

from PIL import Image
from django.apps import apps
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import models
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kusur_takip.forms.santiye import SantiyeRoluForm
from kusur_takip.models import (
    CimerSikayet, CimerSikayetOnarimGorseli, Kusur, KusurBaslangicKaniti,
    KusurKontrolGorseli, KusurOnarimGorseli, Santiye, SantiyeRolu,
    YukleyenliMedya,
)

from .ortak import _konum


def _foto(ad='kanit.jpg'):
    """GERÇEK 1x1 JPEG. Formlar `MultipleImageField` kullanıyor; o da bir
    `forms.ImageField` olduğu için dosyayı Pillow ile açarak doğrular —
    uydurma baytlar sessizce form hatasına düşer ve test yanlış nedenle kırılır."""
    tampon = io.BytesIO()
    Image.new('RGB', (1, 1), 'white').save(tampon, format='JPEG')
    return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')


class YukleyenAlaniTest(TestCase):
    """Sekiz medya modelinin hepsinde `yukleyen` var ve doğru davranıyor."""

    def test_soyut_taban_tablo_uretmez(self):
        """Ortak alan soyut tabanda yaşamalı — sekiz kopya olsaydı biri gün gelir
        güncellenmeden kalırdı. Soyut olduğu için ayrı tablo/JOIN da doğmaz."""
        self.assertTrue(YukleyenliMedya._meta.abstract)

    def test_her_medya_modelinde_yukleyen_var(self):
        """Uygulamadaki TÜM medya modelleri taranır — sabit liste değil.

        Bilerek böyle: yarın dokuzuncu bir medya modeli eklenip `YukleyenliMedya`
        yerine `models.Model`'den türetilirse, o kayıtlarda kanıtın sahibi sessizce
        kaybolur. Sabit listeli bir test bunu göremezdi; bu test görür."""
        medya_modelleri = [
            m for m in apps.get_app_config('kusur_takip').get_models()
            if m.__name__.endswith(('Gorseli', 'Kaniti'))
        ]
        # Bugünkü sayı; yeni model eklenince bu satır bilinçli olarak güncellenir
        self.assertEqual(len(medya_modelleri), 8, [m.__name__ for m in medya_modelleri])

        for model in medya_modelleri:
            with self.subTest(model=model.__name__):
                alan = model._meta.get_field('yukleyen')
                # G11 öncesi kayıtlarda bu bilgi YOK ve uydurulamaz → boş kalabilmeli
                self.assertTrue(alan.null)
                # Personel ayrılınca kanıtın kendisi silinmemeli
                self.assertEqual(alan.remote_field.on_delete, models.SET_NULL)

    def test_yukleyen_bos_birakilabilir(self):
        """G11'den önceki kayıtlar: boş yükleyen 'bilinmiyor' demektir, 'sistem' değil."""
        santiye = Santiye.objects.create(name='Kanıt Şantiyesi')
        usta = User.objects.create_user('usta_k', password='Sifre12345!')
        kusur = Kusur.objects.create(
            title='Eski kayıt', description='x', santiye=santiye,
            **_konum(santiye), created_by=usta, assigned_to=usta)

        gorsel = KusurOnarimGorseli.objects.create(defect=kusur, image='kusurlar/tamamlanan/x.jpg')

        self.assertIsNone(gorsel.yukleyen)

    def test_yukleyen_silinse_bile_kanit_durur(self):
        """SET_NULL sözü: hesap yok olsa da fotoğraf kayıtta kalır.

        Senaryo gerçek: fotoğrafı şef yükledi, sonra şef firmadan ayrıldı.
        Kanıt TOKİ'ye karşı duruyor olmalı; yalnız 'kim yükledi' bilgisi
        bilinmezleşir. (Uygulamada personel zaten silinmez, arşivlenir —
        bkz. AyrilanPersonel — ama model sözü yine de tutulmalı.)"""
        santiye = Santiye.objects.create(name='Ayrılan Şef Şantiyesi')
        usta = User.objects.create_user('usta_a', password='Sifre12345!')
        sef = User.objects.create_user('sef_a', password='Sifre12345!')
        # Kusur'un sahibi BAŞKA biri: Kusur.assigned_to CASCADE olduğu için,
        # şef aynı zamanda atanan usta olsaydı kusur ve görsel birlikte silinir,
        # test SET_NULL'ı değil CASCADE'i ölçerdi.
        kusur = Kusur.objects.create(
            title='Şefin yüklediği kanıt', description='x', santiye=santiye,
            **_konum(santiye), created_by=usta, assigned_to=usta)
        gorsel = KusurOnarimGorseli.objects.create(
            defect=kusur, image='kusurlar/tamamlanan/y.jpg', yukleyen=sef)

        sef.delete()

        gorsel.refresh_from_db()
        self.assertIsNone(gorsel.yukleyen)
        self.assertTrue(KusurOnarimGorseli.objects.filter(pk=gorsel.pk).exists())


class BaypasYetkisiVarsayilaniTest(TestCase):
    """`usta_yerine_tamamlayip_kapatabilir` — kapalı doğar, ekrandan açılır."""

    def test_yeni_rol_baypas_edemez(self):
        """Varsayılan KAPALI. Bu yetki iş bölümünü (şef kontrol eder, usta iş yapar)
        bilerek deliyor; elle açılmayan hiçbir rol ona sahip olmamalı."""
        rol = SantiyeRolu.objects.create(name='Yeni Rol')

        self.assertFalse(rol.usta_yerine_tamamlayip_kapatabilir)

    def test_rol_ekranindan_acilabilir(self):
        """Yetkiler kodda sabit değil, rol nesnesinde ve ekrandan düzenlenebilir
        (CLAUDE.md). Forma eklenmezse alan veritabanında var ama erişilemez olurdu."""
        self.assertIn('usta_yerine_tamamlayip_kapatabilir', SantiyeRoluForm().fields)

        form = SantiyeRoluForm(data={
            'name': 'Kısım Şefi', 'description': 'Baypas edebilir',
            'usta_yerine_tamamlayip_kapatabilir': 'on',
        })

        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(form.save().usta_yerine_tamamlayip_kapatabilir)


class AkislardaYukleyenDoldurulurTest(TestCase):
    """G11 Bölüm 2 — mevcut akışlar `yukleyen`'i YAZIYOR mu.

    Bölüm 1 alanı açtı ama hiçbir akış doldurmuyordu: her yeni medya
    `yukleyen=None` ("bilinmiyor") kaydediliyordu. Bugün bu zararsız görünür,
    çünkü yükleyen hâlâ akıştan çıkarılabilir. Bölüm 3'te baypas açılınca
    çıkarım yalan olur — o yüzden alan baypastan ÖNCE doldurulmalı.

    Davranış değişmiyor: hiçbir yetki, durum geçişi veya ekran etkilenmez.
    Bu testlerin beklediği tek fark, kaydın sahibinin artık yazılı olması."""

    def setUp(self):
        self.usta_rolu = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True)
        self.kisim_sefi_rolu = SantiyeRolu.objects.create(name='Kısım Şefi')

        self.santiye = Santiye.objects.create(name='Kanıt Sahibi Şantiyesi')
        self.kisim_sefi = self._kullanici('kisim_sefi_y', self.kisim_sefi_rolu)
        self.usta = self._kullanici('usta_y', self.usta_rolu,
                                    parent_manager=self.kisim_sefi)

        self.kusur = Kusur.objects.create(
            title='Kanıtın sahibi', description='x', santiye=self.santiye,
            **_konum(self.santiye), created_by=self.kisim_sefi,
            assigned_to=self.usta, status='OPEN')

    def _kullanici(self, ad, rol, parent_manager=None):
        u = User.objects.create_user(ad, password='parola123')
        p = u.userprofile
        p.role = rol
        p.santiye = self.santiye
        p.parent_manager = parent_manager
        p.save()
        p.santiyeler.add(self.santiye)
        return u

    # --- kusur ------------------------------------------------------------

    def test_ise_baslama_kanitinin_sahibi_usta(self):
        self.client.force_login(self.usta)

        self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
            'action': 'basla', 'giris_notu': 'Başladım',
            'baslangic_foto': _foto(),
        })

        kanit = KusurBaslangicKaniti.objects.get(defect=self.kusur)
        self.assertEqual(kanit.yukleyen, self.usta)

    def test_onarim_gorselinin_sahibi_usta(self):
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        self.client.force_login(self.usta)

        self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
            'action': 'complete', 'kapanis_notu': 'Bitti',
            'completed_image': _foto(),
        })

        gorsel = KusurOnarimGorseli.objects.get(defect=self.kusur)
        self.assertEqual(gorsel.yukleyen, self.usta)

    def test_kontrol_gorselinin_sahibi_kisim_sefi(self):
        """Onarımı usta, kontrolü kısım şefi yükler — ikisi KARIŞMAMALI."""
        self.kusur.status = 'MASTER_CONTROL'
        self.kusur.save()
        self.client.force_login(self.kisim_sefi)

        self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
            'action': 'approve', 'kontrol_gorseli': _foto(),
        })

        gorsel = KusurKontrolGorseli.objects.get(defect=self.kusur)
        self.assertEqual(gorsel.yukleyen, self.kisim_sefi)

    # --- CİMER ikizi (CLAUDE.md: birinde değişen diğerinde de değişir) -----

    def test_cimer_onarim_gorselinin_sahibi_usta(self):
        sikayet = CimerSikayet.objects.create(
            baslik='Şikayet kanıtı', detay='x', santiye=self.santiye,
            **_konum(self.santiye), bildiren_sef=self.kisim_sefi,
            atanan_usta=self.usta, durum='IN_PROGRESS',
            resmi_sure_sonu=timezone.now().date())
        self.client.force_login(self.usta)

        self.client.post(reverse('cimer_durum_guncelle', args=[sikayet.pk]), {
            'action': 'complete', 'kapanis_notu': 'Bitti',
            'completed_image': _foto(),
        })

        gorsel = CimerSikayetOnarimGorseli.objects.get(defect=sikayet)
        self.assertEqual(gorsel.yukleyen, self.usta)


class YukleyenAkislardaUNUTULMAZTest(TestCase):
    """Kaynak TARANIR: medya yaratan hiçbir üretim satırı `yukleyen`'siz kalamaz.

    Neden davranış testi yetmiyor: yarın on altıncı bir yükleme yolu açılır
    (yeni bir ekran, yeni bir akış) ve `yukleyen` yazılmayı unutulursa,
    yukarıdaki testlerin hiçbiri kırmızıya dönmez — onlar yalnız BİLDİKLERİ
    akışlara bakar. O kayıtlarda kanıtın sahibi sessizce kaybolur.
    Bölüm 1'deki 'medya modellerini sabit listeyle değil tarayarak sına'
    kararının aynısı, bu kez view katmanında."""

    def test_medya_yaratan_her_satir_yukleyen_yazar(self):
        views_dizini = Path(__file__).resolve().parent.parent / 'views'
        desen = re.compile(
            r'\w*(?:Gorseli|Kaniti)\.objects\.create\((?P<argumanlar>[^)]*)\)')

        eksikler = []
        for yol in sorted(views_dizini.glob('*.py')):
            kaynak = yol.read_text(encoding='utf-8')
            for satir_no, satir in enumerate(kaynak.splitlines(), start=1):
                for eslesme in desen.finditer(satir):
                    if 'yukleyen=' not in eslesme.group('argumanlar'):
                        eksikler.append(f'{yol.name}:{satir_no}  {satir.strip()}')

        self.assertEqual(eksikler, [], '\n'.join(
            ['Bu satırlar kanıtın sahibini YAZMIYOR (yukleyen= ekle):'] + eksikler))
