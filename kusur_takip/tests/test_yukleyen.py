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

Buradaki testler *alanın var olduğunu ve doğru davrandığını* kilitler.
Alanın akışlarda DOLDURULMASI Bölüm 2'nin işidir ve oraya kendi testleri gelir.
"""
from django.apps import apps
from django.contrib.auth.models import User
from django.db import models
from django.test import TestCase

from kusur_takip.forms.santiye import SantiyeRoluForm
from kusur_takip.models import (
    Kusur, KusurOnarimGorseli, Santiye, SantiyeRolu, YukleyenliMedya,
)

from .ortak import _konum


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
