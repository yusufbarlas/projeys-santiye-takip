# -*- coding: utf-8 -*-
"""G5 — açılmış kaydı düzeltme (kusur + CİMER ikizi).

Neden ayrı dosya: tek bir soruyu koruyor — *"bu kayıt ŞU AN düzeltilebilir
mi ve düzeltme iz bırakıyor mu?"* Kendi iş alanı, kendi modülü (CLAUDE.md).

EN KRİTİK: düzenleme yalnız usta işe başlamadan geçerlidir. Sınır yetki
değil **kanıt bütünlüğü** meselesidir — usta "İşe Başla" fotoğrafını
yükledikten sonra kaydın tanımı değişirse o fotoğraf BAŞKA bir işi
belgeliyor duruma düşer. Bu yüzden admin bile geçemez.
"""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kusur_takip.models import (
    Ada, Blok, CimerSikayet, Daire, Kusur, KusurGecmisi, Mahal, Santiye,
    SantiyeRolu,
)
from kusur_takip.views.duzenle import duzenlenebilir_mi

from .ortak import _konum


class KayitDuzenlemeTest(TestCase):

    def setUp(self):
        self.santiye = Santiye.objects.create(name='Düzenleme Şantiyesi')
        self.sef_rolu = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_all_defects=True, can_edit_defect=True)
        self.izleyici_rolu = SantiyeRolu.objects.create(
            name='Kontrol Mühendisi', can_view_all_defects=True)
        self.usta_rolu = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True)

        self.sef = self._kullanici('sef_d', self.sef_rolu)
        self.izleyici = self._kullanici('izleyici_d', self.izleyici_rolu)
        self.usta = self._kullanici('usta_d', self.usta_rolu)

        self.konum = _konum(self.santiye)
        self.kusur = self._kusur()

    def _kullanici(self, ad, rol):
        u = User.objects.create_user(ad, password='parola123')
        p = u.userprofile
        p.role = rol
        p.santiye = self.santiye
        p.save()
        p.santiyeler.add(self.santiye)
        return u

    def _kusur(self, durum='OPEN'):
        k = Kusur.objects.create(
            title='Yanlış başlık', description='Eski açıklama',
            santiye=self.santiye, **self.konum, created_by=self.sef,
            assigned_to=self.usta, status=durum)
        k.atanan_ustalar.add(self.usta)
        # AÇILIŞ SATIRI — uygulama her kaydı açarken bunu yazar (KusurEkleView,
        # GorevAtaView, kurum bildirimi). Testte de yazılmalı: çizelge "ilk
        # satır = açılış" kuralına dayanıyor ve satır olmadan kurulan bir kayıt
        # üretimde OLUŞMUYOR. Yazılmazsa test gerçekte var olmayan bir durumu
        # sınar (bir kez yaşandı).
        KusurGecmisi.objects.create(
            defect=k, old_status=durum, new_status=durum, changed_by=self.sef,
            rejection_reason="Kusur kaydı şantiye şefi tarafından oluşturuldu.")
        return k

    def _gonder(self, kullanici, kusur=None, baslik='Düzeltilmiş başlık'):
        kusur = kusur or self.kusur
        self.client.force_login(kullanici)
        return self.client.post(reverse('kusur_duzenle', args=[kusur.pk]), {
            'title': baslik,
            'description': kusur.description,
            'santiye': self.santiye.pk,
            'ada': self.konum['ada'].pk, 'blok': self.konum['blok'].pk,
            'daire': self.konum['daire'].pk, 'mahal': self.konum['mahal'].pk,
            'atanan_ustalar': [self.usta.pk],
        })

    # --- düzeltilebilenler -------------------------------------------------

    def test_sef_ACIK_kaydi_duzeltir(self):
        self._gonder(self.sef)

        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.title, 'Düzeltilmiş başlık')

    def test_ATAMA_BEKLEYEN_kayit_da_duzeltilebilir(self):
        """Kurum bildirimi henüz ustaya atanmamıştır; düzeltmenin en doğal anı."""
        kusur = self._kusur(durum='PENDING_ASSIGN')

        self.assertTrue(duzenlenebilir_mi(self.sef, kusur))

    # --- DURUM KİLİDİ — asıl korunan kural ---------------------------------

    def test_USTA_ISE_BASLAYINCA_KILITLENIR(self):
        """⚠️ G5'in kalbi. Kanıt bütünlüğü: yüklenmiş fotoğrafın hangi işi
        belgelediği belirsizleşmesin."""
        kusur = self._kusur(durum='IN_PROGRESS')

        self._gonder(self.sef, kusur=kusur)

        kusur.refresh_from_db()
        self.assertEqual(kusur.title, 'Yanlış başlık')

    def test_KAPANMIS_kayit_duzeltilemez(self):
        kusur = self._kusur(durum='CLOSED')

        self.assertFalse(duzenlenebilir_mi(self.sef, kusur))

    def test_ADMIN_bile_durum_kilidini_gecemez(self):
        """Yetki 'düzeltebilir mi', durum 'düzeltilebilir mi' sorusudur.
        İkincisi yetkiyle aşılamaz — yoksa kural kural olmaktan çıkar."""
        admin = User.objects.create_superuser('admin_d', password='parola123')
        kusur = self._kusur(durum='MASTER_CONTROL')

        self.assertFalse(duzenlenebilir_mi(admin, kusur))

    # --- yetki -------------------------------------------------------------

    def test_YETKISIZ_duzeltemez(self):
        """Kaydı görmek düzeltme hakkı vermez."""
        self._gonder(self.izleyici)

        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.title, 'Yanlış başlık')

    def test_yeni_rol_duzeltemez(self):
        """Varsayılan KAPALI — yetki ekrandan açılır (CLAUDE.md)."""
        self.assertFalse(SantiyeRolu.objects.create(name='Yeni').can_edit_defect)

    # --- İZ BIRAKMA --------------------------------------------------------

    def test_duzenleme_gecmise_NE_DEGISTIGINI_yazar(self):
        self._gonder(self.sef)

        satir = KusurGecmisi.objects.filter(defect=self.kusur).latest('created_at')
        self.assertIn('DÜZENLEME', satir.rejection_reason)
        self.assertIn('Başlık', satir.rejection_reason)
        self.assertEqual(satir.changed_by, self.sef)
        # Durum değişmedi: zaman çizelgesinde sahte geçiş görünmemeli
        self.assertEqual(satir.old_status, satir.new_status)

    def test_hicbir_sey_degismezse_gecmise_YAZILMAZ(self):
        """Yoksa zaman çizelgesi anlamsız 'düzenledi' satırlarıyla dolar."""
        onceki = KusurGecmisi.objects.filter(defect=self.kusur).count()

        self._gonder(self.sef, baslik=self.kusur.title)

        self.assertEqual(
            KusurGecmisi.objects.filter(defect=self.kusur).count(), onceki)

    # --- ŞANTİYE TAŞINAMAZ -------------------------------------------------

    def test_santiye_alani_KILITLI(self):
        """İkinci katmanın kendisi.

        ⚠️ Bu test bilerek YAPISALDIR. Aşağıdaki davranış testi tek başına
        yetmez: bugün şantiye zaten değişmiyor çünkü `santiye` `Meta.fields`
        içinde değil, yani `save()` onu hiç yazmıyor. Yani `disabled` kaldırılsa
        bile davranış testi YEŞİL kalır (denendi, kaldı). Biri gün gelip
        `santiye`'yi `Meta.fields`'a eklerse tek kalan koruma `disabled` olur —
        onu da kilitleyen test budur."""
        from kusur_takip.forms import KusurDuzenleForm

        form = KusurDuzenleForm(instance=self.kusur)

        self.assertTrue(form.fields['santiye'].disabled)

    def test_SANTIYE_degistirilemez(self):
        """Davranış: başka şantiye POST edilse de kayıt taşınmamalı."""
        baska = Santiye.objects.create(name='Başka Şantiye')
        self.client.force_login(self.sef)

        self.client.post(reverse('kusur_duzenle', args=[self.kusur.pk]), {
            'title': 'Taşıma denemesi', 'description': 'x',
            'santiye': baska.pk,
            'ada': self.konum['ada'].pk, 'blok': self.konum['blok'].pk,
            'daire': self.konum['daire'].pk, 'mahal': self.konum['mahal'].pk,
            'atanan_ustalar': [self.usta.pk],
        })

        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.santiye, self.santiye)

    # --- ÇİZELGEDE NASIL GÖRÜNÜYOR ----------------------------------------

    def test_duzenleme_cizelgede_KAYIT_OLUSTURULDU_DEMEZ(self):
        """1 Ağu'da bulunan kusur.

        Çizelge, eski = yeni olan satırları "Kayıt Oluşturuldu: Açık" diye
        etiketliyordu. G5 düzenleme ve G11 ek kanıt durumu bilerek
        DEĞİŞTİRMEDİĞİ için tam bu koşula düşüyor ve düzenleme, kaydın açılışı
        gibi görünüyordu.

        Veritabanına bakan testler bunu göremezdi — satır doğru yazılıyordu,
        yanlış olan ÇİZİMİ. Bu yüzden test şablonun çıktısına bakar."""
        self._gonder(self.sef)

        self.client.force_login(self.sef)
        cevap = self.client.get(reverse('kusur_detay', args=[self.kusur.pk]))

        icerik = cevap.content.decode()
        self.assertIn('Durum değişmedi', icerik)
        # Açılış satırı hâlâ doğru etiketli olmalı — ve YALNIZ BİR KEZ.
        self.assertEqual(icerik.count('Kayıt Oluşturuldu'), 1)

    # --- CİMER ikizi -------------------------------------------------------

    def test_CIMER_ikizinde_de_calisir(self):
        sikayet = CimerSikayet.objects.create(
            baslik='Yanlış şikayet başlığı', detay='x', santiye=self.santiye,
            **self.konum, bildiren_sef=self.sef, atanan_usta=self.usta,
            durum='OPEN', resmi_sure_sonu=timezone.now().date())
        sikayet.atanan_ustalar.add(self.usta)
        self.client.force_login(self.sef)

        self.client.post(reverse('cimer_duzenle', args=[sikayet.pk]), {
            'baslik': 'Düzeltilmiş şikayet', 'detay': 'x',
            'santiye': self.santiye.pk,
            'ada': self.konum['ada'].pk, 'blok': self.konum['blok'].pk,
            'daire': self.konum['daire'].pk, 'mahal': self.konum['mahal'].pk,
            'atanan_ustalar': [self.usta.pk],
            'resmi_sure_sonu': sikayet.resmi_sure_sonu.strftime('%Y-%m-%d'),
        })

        sikayet.refresh_from_db()
        self.assertEqual(sikayet.baslik, 'Düzeltilmiş şikayet')

    def test_CIMER_ikizinde_de_durum_kilidi_var(self):
        sikayet = CimerSikayet.objects.create(
            baslik='Kilitli', detay='x', santiye=self.santiye, **self.konum,
            bildiren_sef=self.sef, atanan_usta=self.usta, durum='IN_PROGRESS',
            resmi_sure_sonu=timezone.now().date())

        self.assertFalse(duzenlenebilir_mi(self.sef, sikayet))
