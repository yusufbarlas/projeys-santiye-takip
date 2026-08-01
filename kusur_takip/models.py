from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


def _sure_str(dakika):
    """Dakikayı 'Xs Ydk' biçimine çevirir."""
    dakika = max(int(dakika), 0)
    s, dk = divmod(dakika, 60)
    if s and dk:
        return f"{s}s {dk}dk"
    if s:
        return f"{s}s"
    return f"{dk}dk"


class Santiye(models.Model):
    name = models.CharField(max_length=200, unique=True, verbose_name="Şantiye Adı")
    address = models.CharField(max_length=300, blank=True, null=True, verbose_name="Adres / Konum")
    kapak = models.ImageField(
        upload_to='santiyeler/kapak/', blank=True, null=True,
        verbose_name="Kapak Fotoğrafı",
        help_text="Şantiye listesinde ve detay sayfasında görünür.",
    )
    # Bir şantiyenin birden fazla şefi olabilir; bir şef birden fazla şantiyenin şefi olabilir.
    sefler = models.ManyToManyField(
        User,
        blank=True,
        related_name='sef_santiyeler',
        verbose_name="Şantiye Şefleri",
    )
    is_active = models.BooleanField(default=True, verbose_name="Aktif")
    # Konum (geofence): puantajı yalnızca şantiye alanında başlatabilmek için. Boşsa geofence
    # uygulanmaz (kişi her yerden başlayabilir) — admin koordinat girince kural devreye girer.
    enlem = models.FloatField(null=True, blank=True, verbose_name="Enlem (Konum)")
    boylam = models.FloatField(null=True, blank=True, verbose_name="Boylam (Konum)")
    yaricap_m = models.PositiveIntegerField(default=200, verbose_name="İzin Yarıçapı (metre)")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Oluşturulma Tarihi")

    def __str__(self):
        return self.name

    @property
    def konum_tanimli(self):
        """Geofence uygulanabilir mi? (Enlem+boylam girilmişse)"""
        return self.enlem is not None and self.boylam is not None

    def mesafe_metre(self, enlem, boylam):
        """Verilen konumun şantiye merkezine uzaklığı (metre). Haversine formülü."""
        from math import radians, sin, cos, asin, sqrt
        r = 6371000  # Dünya yarıçapı (m)
        d_enlem = radians(enlem - self.enlem)
        d_boylam = radians(boylam - self.boylam)
        a = (sin(d_enlem / 2) ** 2
             + cos(radians(self.enlem)) * cos(radians(enlem)) * sin(d_boylam / 2) ** 2)
        return 2 * r * asin(sqrt(a))

    def alanda_mi(self, enlem, boylam):
        """Verilen konum şantiye yarıçapı içinde mi?"""
        if not self.konum_tanimli:
            return True
        return self.mesafe_metre(enlem, boylam) <= self.yaricap_m

    @property
    def sefler_str(self):
        adlar = [s.get_full_name() or s.username for s in self.sefler.all()]
        return ", ".join(adlar) if adlar else "Atanmadı"

    class Meta:
        verbose_name = "Şantiye"
        verbose_name_plural = "Şantiyeler"
        ordering = ['name']


class SantiyeRolu(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="Rol Adı")
    description = models.TextField(blank=True, null=True, verbose_name="Açıklama")
    
    # Yetki Parametreleri (Boolean Alanlar)
    can_view_all_defects = models.BooleanField(default=False, verbose_name="Tüm Kusurları Görebilir")
    can_create_defect = models.BooleanField(default=False, verbose_name="Kusur Kaydı Oluşturabilir")
    can_upload_initial_image = models.BooleanField(default=False, verbose_name="İlk Kusur Fotoğrafı Yükleyebilir")
    can_upload_completed_image = models.BooleanField(default=False, verbose_name="Tamamlanma Fotoğrafı Yükleyebilir")
    can_approve_defect_to_waiting = models.BooleanField(default=False, verbose_name="İş Onaylayıp Şantiye Şefine Gönderebilir")
    can_close_defect = models.BooleanField(default=False, verbose_name="Kusuru Onaylayıp Kapatabilir")
    can_reject_defect = models.BooleanField(default=False, verbose_name="Kusuru Reddedebilir/Revizyon İsteyebilir")
    can_manage_team = models.BooleanField(default=False, verbose_name="Ekip ve Rol Yönetimi Yapabilir")
    # G6: kaydı KALICI olarak siler (yumuşak silme değil). Kullanıcı kararı gereği
    # yalnız şantiye şefi + yöneticide açıktır, ama karar koda sabit yazılmadı —
    # rol ekranından açılıp kapanabilsin diye yetki alanı.
    can_delete_defect = models.BooleanField(default=False, verbose_name="Kusur/CİMER Kaydını Silebilir")
    # G5: açılmış kaydı düzeltir (başlık, açıklama, konum, atanan usta). Silmeden
    # AYRI bir yetkidir: düzeltmek geri alınabilir bir iştir, silmek değil — bu
    # yüzden kısım şefine düzeltme verilip silme verilmeyebilsin.
    # ⚠️ Yetki tek başına yetmez: düzenleme YALNIZ usta işe başlamadan geçerlidir
    # (bkz. views/duzenle.py). Usta sahaya girdikten sonra kaydın tanımı değişirse
    # yüklediği kanıt başka bir işi belgeliyor duruma düşer.
    can_edit_defect = models.BooleanField(default=False, verbose_name="Kusur/CİMER Kaydını Düzenleyebilir")
    # Denetçi rolleri (TOKİ / UBM): şantiyeye atanmadan tüm şantiyeleri görürler.
    can_view_all_santiyeler = models.BooleanField(default=False, verbose_name="Tüm Şantiyeleri Görebilir (Denetçi)")
    # Personel gibi yalnızca puantaj girenlerde False olur: kusur/CİMER ekranlarını göremez,
    # tüm kusur listeleri boş döner ve ilgili ekranlar puantaja yönlendirir.
    can_view_defects = models.BooleanField(default=True, verbose_name="Kusur/CİMER Ekranlarını Görebilir")
    # Denetçi kurum yetkilisi (TOKİ/UBM): sorun bildirir, onay bekleyeni kapatır. Bu bayrak
    # "kurum ekranlarına erişim" içindir; şantiye kapsamı normaldir (yalnızca atandığı şantiyeyi
    # görür) — can_view_all_santiyeler ile karıştırma.
    denetci_kurum = models.BooleanField(default=False, verbose_name="Denetçi Kurum Yetkilisi (TOKİ/UBM)")
    # G11: şef / kısım şefi, usta onarımın son hâlini koymamış olsa bile KENDİ
    # foto-videosunu yükleyip kaydı DOĞRUDAN KAPATABİLİR (baypas).
    #
    # ⚠️ Adı bilerek uzun: "kapatabilir" sözcüğü içinde geçiyor çünkü bu yetki,
    # can_close_defect=False olan Kısım Şefi'ne de fiilen kapatma gücü verir.
    # Rol ekranında can_close_defect=False gören yönetici, bu alanı görmezse
    # kısım şefinin kapatamadığını sanır. Kısaltma, o yanılgıyı geri getirir.
    #
    # ⚠️ can_upload_completed_image'e BAĞLANMAZ. O bayrak "ben saha işçisiyim"
    # demektir; şefe açılırsa şef usta havuzlarına ve akışın her yerine sızar.
    # İş bölümü (şef kontrol eder, usta iş yapar) yalnız BURADA, bilinçli olarak
    # ve kullanıcı kararıyla deliniyor — başka hiçbir yerde değil.
    usta_yerine_tamamlayip_kapatabilir = models.BooleanField(
        default=False,
        verbose_name="Usta Yerine Foto/Video Yükleyip Kusuru Kapatabilir")

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Şantiye Rolü"
        verbose_name_plural = "Şantiye Rolleri"


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='userprofile')
    role = models.ForeignKey(SantiyeRolu, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Şantiye Rolü", related_name="profiles")
    parent_manager = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='subordinates', verbose_name="Bağlı Olduğu Kısım Şefi")
    telefon = models.CharField(max_length=30, blank=True, default='', verbose_name="Telefon")
    foto = models.ImageField(
        upload_to='personel/', blank=True, null=True,
        verbose_name="Profil Fotoğrafı",
        help_text="Yüklenmezse ad-soyad baş harfleri gösterilir.",
    )
    # Birincil şantiye: yeni kayıt/puantaj oluşturulurken varsayılan olarak kullanılır.
    santiye = models.ForeignKey('Santiye', on_delete=models.SET_NULL, null=True, blank=True, related_name='uyeler', verbose_name="Birincil Şantiye")
    # Bir kişi birden fazla şantiyede çalışabilir; ikinci hesap açmaya gerek yok.
    santiyeler = models.ManyToManyField('Santiye', blank=True, related_name='calisanlar', verbose_name="Çalıştığı Şantiyeler")

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.rol_adi})"

    @property
    def rol_adi(self):
        """Kullanıcıya gösterilecek rol etiketi. Yönetici (superuser/staff) rol atanmamış
        olsa bile 'Yönetici' görünür — çünkü koddan tam yetkilidir (bkz. has_perm)."""
        if self.user.is_superuser or self.user.is_staff:
            return 'Yönetici'
        return self.role.name if self.role else 'Tanımsız'

    @property
    def santiye_ids(self):
        """Kişinin bağlı olduğu tüm şantiye id'leri: şeflik + çoklu atama + birincil.

        `.all()` KULLANILIYOR, `.values_list()` DEĞİL — ve bu bir hız kararıdır.
        `values_list()` her çağrıda veritabanına GİDER; `prefetch_related` ile
        önceden yüklenmiş veriyi GÖRMEZ. Bu özellik kişi listelerinde kişi başına
        çağrıldığı için her kişi 2 sorgu maliyeti çıkarıyordu.

        Ölçüldü (28 Tem, canlı): /gorev/ata/ 1,758 sn, kardeşi /kusur/ekle/ 0,287 sn.
        ~30 kişi × 5 sorgu ≈ 150 sorgu. Çağıran taraf
        `prefetch_related('userprofile__santiyeler', 'sef_santiyeler')` derse
        buradaki `.all()` o veriyi kullanır ve ek sorgu ATILMAZ.

        Prefetch yoksa davranış aynıdır (sadece sorgu atılır) — yani çağıranlar
        için kırılma yok.
        """
        ids = {s.id for s in self.santiyeler.all()}
        ids.update(s.id for s in self.user.sef_santiyeler.all())
        if self.santiye_id:
            ids.add(self.santiye_id)
        return ids

    def diger_santiyeler(self, santiye):
        """Verilen şantiye dışında çalıştığı şantiyeler (detay ekranında rozet için)."""
        ids = self.santiye_ids - {santiye.id if hasattr(santiye, 'id') else santiye}
        return list(Santiye.objects.filter(id__in=ids))

    def has_perm(self, perm_name):
        # Yönetici (superuser/staff) tüm YETENEK yetkilerine sahiptir — rol atanmasa bile.
        # 'denetci_kurum' bir KISIT bayrağıdır (TOKİ/UBM denetçisi, yönetim ekranlarına
        # giremez); yöneticiye uygulanmaz, bu yüzden hariç tutulur.
        if perm_name != 'denetci_kurum' and (self.user.is_superuser or self.user.is_staff):
            return True
        if not self.role:
            return False
        return getattr(self.role, perm_name, False)

    @property
    def can_view_all_defects(self):
        return self.has_perm('can_view_all_defects')

    @property
    def can_create_defect(self):
        return self.has_perm('can_create_defect')

    @property
    def can_upload_initial_image(self):
        return self.has_perm('can_upload_initial_image')

    @property
    def can_upload_completed_image(self):
        return self.has_perm('can_upload_completed_image')

    @property
    def can_approve_defect_to_waiting(self):
        return self.has_perm('can_approve_defect_to_waiting')

    @property
    def can_close_defect(self):
        return self.has_perm('can_close_defect')

    @property
    def can_reject_defect(self):
        return self.has_perm('can_reject_defect')

    @property
    def can_manage_team(self):
        return self.has_perm('can_manage_team')

    @property
    def can_delete_defect(self):
        return self.has_perm('can_delete_defect')

    @property
    def can_edit_defect(self):
        return self.has_perm('can_edit_defect')

    @property
    def can_view_all_santiyeler(self):
        return self.has_perm('can_view_all_santiyeler')

    @property
    def can_view_defects(self):
        return self.has_perm('can_view_defects')

    @property
    def denetci_kurum(self):
        return self.has_perm('denetci_kurum')


# ---------------------------------------------------------------------------
# KONUM MASTER DATA — Ada / Blok / Daire / Mahal
# ---------------------------------------------------------------------------
# Kusur ve CİMER bildirimlerinde konum artık serbest metin DEĞİL; adminin önceden
# tanımladığı seçeneklerden gelir. Her kayıt bir şantiyeye bağlıdır (çok-şantiyeli
# izolasyon). Hiyerarşi: Santiye > Ada > Blok > Daire. Mahal (oda tipi: Mutfak,
# Banyo, Salon...) şantiye düzeyinde ORTAK bir listedir — her dairede aynı çıkar,
# bu yüzden Daire'ye değil Şantiye'ye bağlıdır (aksi halde her daireye tek tek oda
# girmek gerekirdi). Yalnızca admin (Django admin, superuser) düzenleyebilir.

class Ada(models.Model):
    santiye = models.ForeignKey('Santiye', on_delete=models.CASCADE, related_name='adalar', verbose_name="Şantiye")
    ad = models.CharField(max_length=100, verbose_name="Ada Adı")

    def __str__(self):
        return f"{self.ad} ({self.santiye.name})"

    class Meta:
        verbose_name = "Ada"
        verbose_name_plural = "Adalar"
        ordering = ['santiye', 'ad']
        constraints = [
            models.UniqueConstraint(fields=['santiye', 'ad'], name='benzersiz_ada_santiye'),
        ]


class Blok(models.Model):
    ada = models.ForeignKey('Ada', on_delete=models.CASCADE, related_name='bloklar', verbose_name="Ada")
    ad = models.CharField(max_length=100, verbose_name="Blok Adı")

    @property
    def santiye(self):
        return self.ada.santiye

    def __str__(self):
        return f"{self.ada.ad} - {self.ad} Blok"

    class Meta:
        verbose_name = "Blok"
        verbose_name_plural = "Bloklar"
        ordering = ['ada', 'ad']
        constraints = [
            models.UniqueConstraint(fields=['ada', 'ad'], name='benzersiz_blok_ada'),
        ]


class Daire(models.Model):
    blok = models.ForeignKey('Blok', on_delete=models.CASCADE, related_name='daireler', verbose_name="Blok")
    ad = models.CharField(max_length=100, verbose_name="Daire No / Adı")

    @property
    def santiye(self):
        return self.blok.ada.santiye

    def __str__(self):
        return f"{self.blok} - {self.ad}"

    class Meta:
        verbose_name = "Daire"
        verbose_name_plural = "Daireler"
        ordering = ['blok', 'ad']
        constraints = [
            models.UniqueConstraint(fields=['blok', 'ad'], name='benzersiz_daire_blok'),
        ]


class Mahal(models.Model):
    """Oda tipi (Mutfak, Banyo, Salon...) — şantiye düzeyinde ORTAK liste."""
    santiye = models.ForeignKey('Santiye', on_delete=models.CASCADE, related_name='mahaller', verbose_name="Şantiye")
    ad = models.CharField(max_length=100, verbose_name="Mahal Adı")

    def __str__(self):
        return f"{self.ad} ({self.santiye.name})"

    class Meta:
        verbose_name = "Mahal"
        verbose_name_plural = "Mahaller"
        ordering = ['santiye', 'ad']
        constraints = [
            models.UniqueConstraint(fields=['santiye', 'ad'], name='benzersiz_mahal_santiye'),
        ]


class Kusur(models.Model):
    # PENDING_ASSIGN: TOKİ/UBM yetkilisinin bildirdiği, henüz ustası atanmamış kayıt.
    # TALEP_RED: bildirimi admin/şef geçersiz bulup reddetti (uç durum).
    STATUS_CHOICES = [
        ('PENDING_ASSIGN', 'Atama Bekliyor'),
        ('OPEN', 'Açık'),
        ('IN_PROGRESS', 'Usta Sahada'),
        ('MASTER_CONTROL', 'Kısım Şefi Kontrolünde'),
        ('AWAITING_APPROVAL', 'Şantiye Şefi Onayında'),
        ('CLOSED', 'Kapatıldı'),
        ('TALEP_RED', 'Talep Reddedildi'),
    ]

    santiye = models.ForeignKey('Santiye', on_delete=models.SET_NULL, null=True, blank=True, related_name='kusurlar', verbose_name="Şantiye")
    title = models.CharField(max_length=200, verbose_name="Başlık")
    description = models.TextField(verbose_name="Açıklama")
    ada = models.ForeignKey('Ada', on_delete=models.PROTECT, related_name='kusurlar', verbose_name="Ada")
    blok = models.ForeignKey('Blok', on_delete=models.PROTECT, related_name='kusurlar', verbose_name="Blok")
    daire = models.ForeignKey('Daire', on_delete=models.PROTECT, related_name='kusurlar', verbose_name="Daire")
    mahal = models.ForeignKey('Mahal', on_delete=models.PROTECT, related_name='kusurlar', verbose_name="Mahal")

    @property
    def location(self):
        return f"{self.ada.ad} - {self.blok.ad} Blok - Daire {self.daire.ad} - {self.mahal.ad}"

    @property
    def kapak_url(self):
        """Liste/panelde gösterilecek kapak fotoğrafı (ilk görsel, yoksa initial_image). Yoksa ''.

        C8: 320 px'lik LİSTE TÜREVİ döner. Önceden burada orijinalin kendisi
        dönüyordu ve panel, 40x40 piksellik bir kutuya 8 MB'lık dosyayı indiriyordu
        (tarayıcı CSS ile küçültüyordu — dosyanın tamamı yine de iniyordu).
        Türev yoksa `turev_url` sessizce orijinale döner: kırık resim oluşmaz."""
        from .gorsel import turev_url
        ilk = self.ilk_gorseller.first()
        if ilk:
            return turev_url(ilk.image, 'liste')
        if self.initial_image:
            return turev_url(self.initial_image, 'liste')
        return ''

    status = models.CharField(
        max_length=30, 
        choices=STATUS_CHOICES, 
        default='OPEN', 
        verbose_name="Durum"
    )
    
    created_by = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='created_kusurlar', 
        verbose_name="Şantiye Şefi"
    )
    
    # Atama bekleyen (kurum bildirimi) kayıtta usta henüz yoktur.
    # G9: Bir göreve BİRDEN FAZLA usta atanabilir (sahada çift usta gidiyor).
    # `assigned_to` "temsilci usta"dır (ilk atanan) ve HER ZAMAN `atanan_ustalar`
    # içindedir; kısım şefi onay/red mantığı (parent_manager) bu FK üzerinden
    # değişmeden çalışır — tüm atanan ustalar aynı kısım şefine bağlıdır.
    assigned_to = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='assigned_kusurlar',
        verbose_name="Taşeron Usta (temsilci)"
    )

    # G9: göreve atanan tüm ustalar. "Biri bitirince yeter" — atananlardan biri
    # işe başlayıp bitirir, kayıt kısım şefine gider (tek kayıt, ortak akış).
    atanan_ustalar = models.ManyToManyField(
        User,
        blank=True,
        related_name='atanan_kusurlar',
        verbose_name="Atanan Ustalar"
    )

    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_kusurlar',
        verbose_name="Onaylayan Yetkili"
    )

    # Kaydı TOKİ/UBM yetkilisi bildirdiyse dolar. Sonuç bildirimleri bu kişiye gider.
    talep_eden = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='talep_ettigi_kusurlar',
        verbose_name="Bildiren Kurum Yetkilisi"
    )
    talep_red_nedeni = models.TextField(blank=True, default='', verbose_name="Talep Red Nedeni")

    initial_image = models.ImageField(
        upload_to='kusurlar/baslangic/',
        blank=True,
        null=True,
        verbose_name="Kusur Fotoğrafı"
    )
    
    completed_image = models.ImageField(
        upload_to='kusurlar/tamamlanan/',
        blank=True,
        null=True,
        verbose_name="Tamamlanma Fotoğrafı"
    )

    # İki aşamalı kanıt akışı: 1) usta işe başlarken zorunlu giriş notu, 2) işi bitirirken zorunlu kapanış notu.
    giris_notu = models.TextField(blank=True, default='', verbose_name="İşe Başlama (Giriş) Notu")
    kapanis_notu = models.TextField(blank=True, default='', verbose_name="İş Bitirme (Kapanış) Notu")

    # Kaçıncı düzeltme turundayız. Her redde bir artar; yüklenen onarım/kontrol
    # medyası o anki tur numarasıyla damgalanır. Eskiden red, ustanın fotoğraflarını
    # SİLİYORDU — artık hiçbir şey silinmez, turlar yan yana durur.
    revizyon_no = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Oluşturulma Tarihi")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Son Güncelleme Tarihi")

    def __str__(self):
        return f"{self.title} - {self.location} ({self.get_status_display()})"

    class Meta:
        verbose_name = "Kusur"
        verbose_name_plural = "Kusurlar"
        ordering = ['-created_at']
        # İndeksler sorgu desenlerinden çıkarıldı, gelişigüzel eklenmedi — her
        # indeks okumayı hızlandırırken yazmayı yavaşlatır ve yer kaplar.
        # FK'ler (santiye, ada, assigned_to) Django tarafından zaten indekslidir;
        # buradakiler onların KAPSAMADIĞI birleşimler:
        indexes = [
            # Panel/liste: şantiye sekmesi + durum filtresi birlikte kullanılır.
            models.Index(fields=['santiye', 'status'], name='kusur_santiye_durum_idx'),
            # Durum filtresi + tarih sıralaması (sayfalamanın taradığı yol).
            models.Index(fields=['status', 'created_at'], name='kusur_durum_tarih_idx'),
            # Filtresiz sayfalama: ORDER BY created_at DESC LIMIT/OFFSET.
            # Tek sütunlu B-tree iki yönde de taranabilir, ayrıca DESC gerekmez.
            models.Index(fields=['created_at'], name='kusur_tarih_idx'),
            # İş Arşivi bu alana göre sıralar ve tarih aralığı süzer.
            models.Index(fields=['updated_at'], name='kusur_guncelleme_idx'),
        ]


class YukleyenliMedya(models.Model):
    """G11 — kanıtı KİM yükledi. Sekiz medya modelinin ortak tabanı.

    Neden var: bugüne kadar yükleyeni yazmaya gerek yoktu, çünkü **akıştan
    çıkarılabiliyordu** — onarım görselini yalnız atanan usta koyabiliyordu,
    kontrol görselini yalnız kısım şefi. G11 bu çıkarımı **sessizce yalanlar**:
    şef/kısım şefi usta yerine foto-video yükleyebildiği anda, şefin koyduğu
    fotoğraf ile ustanın koyduğu fotoğraf veritabanında ayırt edilemez hale
    gelir. Fotoğraflar TOKİ'ye karşı **kanıttır**; bir yıl sonra kapanmış bir
    kayda bakan kişi işi ustanın mı yaptığını, şefin mi baypas ettiğini
    bilebilmelidir.

    Neden soyut taban: alan sekiz modelde birebir aynı. Sekiz kopya olsaydı
    biri gün gelir güncellenmeden kalırdı (aynı gerekçe: `izinleri_uygula`,
    `views/kapsam.py`). Soyut taban ayrı tablo/JOIN üretmez; sütun her somut
    tabloya olduğu gibi eklenir.

    `null=True` **zorunlu**: G11'den ÖNCEKİ kayıtlarda bu bilgi YOK ve
    uydurulamaz. Boş yükleyen "bilinmiyor" demektir, "sistem" değil.
    `SET_NULL`: personel ayrılınca kanıtın kendisi silinmemeli
    (bkz. AyrilanPersonel — personel silinmez, ayrılır).
    """
    yukleyen = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        # '+' ters bağıntıyı kapatır: sekiz alt sınıf User üzerinde sekiz ayrı
        # ters ad üretirdi ve hiçbiri kullanılmıyor.
        related_name='+',
        verbose_name="Yükleyen",
    )

    class Meta:
        abstract = True


class KusurOnarimGorseli(YukleyenliMedya):
    defect = models.ForeignKey(
        Kusur,
        on_delete=models.CASCADE,
        related_name='onarim_gorselleri',
        verbose_name="Kusur"
    )
    # Her satır TEK medya taşır: image DOLU ise foto, video DOLU ise video.
    # Başlangıç kanıtıyla (KusurBaslangicKaniti) aynı kalıp — usta işi bitirirken
    # foto, video ya da ikisini birden yükleyebilir.
    image = models.ImageField(upload_to='kusurlar/tamamlanan/', blank=True, null=True, verbose_name="Onarım Fotoğrafı")
    video = models.FileField(upload_to='kusurlar/tamamlanan_video/', blank=True, null=True, verbose_name="Onarım Videosu")
    # Hangi düzeltme turunda yüklendi (bkz. Kusur.revizyon_no).
    revizyon = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    @property
    def is_video(self):
        return bool(self.video)

    def __str__(self):
        return f"Onarım Görseli #{self.id} ({self.defect.title})"

    class Meta:
        verbose_name = "Kusur Onarım Görseli"
        verbose_name_plural = "Kusur Onarım Görselleri"
        ordering = ['created_at']


class KusurKontrolGorseli(YukleyenliMedya):
    defect = models.ForeignKey(
        Kusur,
        on_delete=models.CASCADE,
        related_name='kontrol_gorselleri',
        verbose_name="Kusur"
    )
    image = models.ImageField(upload_to='kusurlar/kontrol/', verbose_name="Kontrol Fotoğrafı")
    # Hangi düzeltme turunda yüklendi (bkz. Kusur.revizyon_no).
    revizyon = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    def __str__(self):
        return f"Kontrol Görseli #{self.id} ({self.defect.title})"

    class Meta:
        verbose_name = "Kusur Kontrol Görseli"
        verbose_name_plural = "Kusur Kontrol Görselleri"
        ordering = ['created_at']


class KusurIlkGorseli(YukleyenliMedya):
    defect = models.ForeignKey(
        Kusur,
        on_delete=models.CASCADE,
        related_name='ilk_gorseller',
        verbose_name="Kusur"
    )
    image = models.ImageField(upload_to='kusurlar/baslangic/', verbose_name="Kusur Fotoğrafı")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    def __str__(self):
        return f"Kusur İlk Görseli #{self.id} ({self.defect.title})"

    class Meta:
        verbose_name = "Kusur İlk Görseli"
        verbose_name_plural = "Kusur İlk Görselleri"
        ordering = ['created_at']


class KusurBaslangicKaniti(YukleyenliMedya):
    """İşe başlama (1. aşama) kanıtı: usta sahaya girdiğinde çektiği foto VEYA video.
    Her satır tek bir medya taşır (image DOLU ise foto, video DOLU ise video).
    Video sıkıştırılmaz; boyut/tip doğrulaması formda yapılır (bkz. MahalVideoField)."""
    defect = models.ForeignKey(
        Kusur,
        on_delete=models.CASCADE,
        related_name='baslangic_kanitlari',
        verbose_name="Kusur"
    )
    image = models.ImageField(upload_to='kusurlar/baslangic_kanit/', blank=True, null=True, verbose_name="Başlangıç Fotoğrafı")
    video = models.FileField(upload_to='kusurlar/baslangic_video/', blank=True, null=True, verbose_name="Başlangıç Videosu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    @property
    def is_video(self):
        return bool(self.video)

    class Meta:
        verbose_name = "Kusur Başlangıç Kanıtı"
        verbose_name_plural = "Kusur Başlangıç Kanıtları"
        ordering = ['created_at']


class KusurGecmisi(models.Model):
    defect = models.ForeignKey(
        Kusur, 
        on_delete=models.CASCADE, 
        related_name='history', 
        verbose_name="Kusur"
    )
    
    old_status = models.CharField(
        max_length=30, 
        choices=Kusur.STATUS_CHOICES, 
        verbose_name="Eski Durum"
    )
    
    new_status = models.CharField(
        max_length=30, 
        choices=Kusur.STATUS_CHOICES, 
        verbose_name="Yeni Durum"
    )
    
    changed_by = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        verbose_name="Değiştiren Kişi"
    )
    
    rejection_reason = models.TextField(
        blank=True,
        null=True,
        verbose_name="Reddedilme Gerekçesi"
    )

    # Red anında ustanın kapanış notu buraya kopyalanır: not bir sonraki
    # tamamlamada üzerine yazılır, ama o turun notu burada kalıcıdır.
    kapanis_notu = models.TextField(blank=True, default='', verbose_name="O Turdaki Kapanış Notu")
    # İşlemin hangi turda yapıldığı — detay ekranı turları buna göre gruplar.
    revizyon = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="İşlem Tarihi")

    def __str__(self):
        return f"{self.defect.title}: {self.old_status} -> {self.new_status} ({self.changed_by.username})"

    class Meta:
        verbose_name = "Kusur Geçmişi"
        verbose_name_plural = "Kusur Geçmişleri"
        ordering = ['-created_at']
        indexes = [
            # İş Analizi'nin süre hesabı: WHERE defect IN (...) AND new_status = ?
            # GROUP BY defect_id. Tek başına defect FK indeksi bu sorguda
            # new_status için tabloya inmek zorunda bırakır.
            models.Index(fields=['defect', 'new_status'], name='kusurgec_kayit_durum_idx'),
        ]


# UserProfile oluşturulmasını otomatikleştiren sinyaller
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if hasattr(instance, 'userprofile'):
        instance.userprofile.save()
    else:
        UserProfile.objects.create(user=instance)


class CimerSikayet(models.Model):
    # PENDING_ASSIGN / TALEP_RED: Kusur ile aynı kurum bildirimi akışı (bkz. Kusur.STATUS_CHOICES).
    CIMER_STATUS_CHOICES = [
        ('PENDING_ASSIGN', 'Atama Bekliyor'),
        ('OPEN', 'Açık'),
        ('IN_PROGRESS', 'Usta İşleminde'),
        ('CONTROL', 'Şef Kontrolünde'),
        ('CLOSED', 'Çözüldü/Kapatıldı'),
        ('TALEP_RED', 'Talep Reddedildi'),
    ]

    santiye = models.ForeignKey('Santiye', on_delete=models.SET_NULL, null=True, blank=True, related_name='cimer_sikayetleri', verbose_name="Şantiye")
    baslik = models.CharField(max_length=200, verbose_name="CİMER Başvuru No / Konu")
    sikayet_no = models.CharField(max_length=100, blank=True, null=True, verbose_name="CİMER Şikayet No")
    hak_sahibi = models.CharField(max_length=200, blank=True, null=True, verbose_name="Hak Sahibi (Adı Soyadı)")
    telefon = models.CharField(max_length=50, blank=True, null=True, verbose_name="Telefon")
    detay = models.TextField(verbose_name="Şikayet Metni")
    ada = models.ForeignKey('Ada', on_delete=models.PROTECT, related_name='cimer_sikayetleri', verbose_name="Ada")
    blok = models.ForeignKey('Blok', on_delete=models.PROTECT, related_name='cimer_sikayetleri', verbose_name="Blok")
    daire = models.ForeignKey('Daire', on_delete=models.PROTECT, related_name='cimer_sikayetleri', verbose_name="Daire")
    mahal = models.ForeignKey('Mahal', on_delete=models.PROTECT, related_name='cimer_sikayetleri', verbose_name="Mahal")
    
    # Atama bekleyen (kurum bildirimi) kayıtta usta henüz yoktur.
    # G9 (Kusur ikizi): `atanan_usta` "temsilci usta"dır (ilk atanan) ve HER ZAMAN
    # `atanan_ustalar` içindedir; bkz. Kusur.assigned_to açıklaması.
    atanan_usta = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='assigned_cimer_sikayetleri',
        verbose_name="Taşeron Usta (temsilci)"
    )

    # G9: göreve atanan tüm ustalar (Kusur.atanan_ustalar ikizi).
    atanan_ustalar = models.ManyToManyField(
        User,
        blank=True,
        related_name='atanan_cimerler',
        verbose_name="Atanan Ustalar"
    )
    bildiren_sef = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='created_cimer_sikayetleri',
        verbose_name="Bildiren Şef"
    )
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_cimer_sikayetleri',
        verbose_name="Onaylayan Yetkili"
    )
    # Kaydı TOKİ/UBM yetkilisi bildirdiyse dolar. Sonuç bildirimleri bu kişiye gider.
    talep_eden = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='talep_ettigi_cimerler',
        verbose_name="Bildiren Kurum Yetkilisi"
    )
    talep_red_nedeni = models.TextField(blank=True, default='', verbose_name="Talep Red Nedeni")
    durum = models.CharField(
        max_length=30,
        choices=CIMER_STATUS_CHOICES,
        default='OPEN',
        verbose_name="Durum"
    )
    resmi_sure_sonu = models.DateField(verbose_name="Resmi Cevaplama/Aksiyon Süresi")
    # İki aşamalı kanıt akışı (Kusur ile ikiz): işe başlarken giriş notu, bitirirken kapanış notu.
    giris_notu = models.TextField(blank=True, default='', verbose_name="İşe Başlama (Giriş) Notu")
    kapanis_notu = models.TextField(blank=True, default='', verbose_name="İş Bitirme (Kapanış) Notu")
    # İkizi Kusur.revizyon_no ile aynı: her redde artar, medya o turla damgalanır.
    revizyon_no = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Kayıt Tarihi")

    @property
    def location(self):
        return f"{self.ada.ad} - {self.blok.ad} Blok - Daire {self.daire.ad} - {self.mahal.ad}"

    @property
    def kapak_url(self):
        """Liste/panelde gösterilecek kapak fotoğrafı (ilk görsel). Yoksa ''.
        İkizi Kusur.kapak_url ile aynı: 320 px liste türevi (bkz. oradaki açıklama)."""
        from .gorsel import turev_url
        ilk = self.ilk_gorseller.first()
        return turev_url(ilk.image, 'liste') if ilk else ''

    def __str__(self):
        return f"{self.baslik} ({self.get_durum_display()})"

    class Meta:
        verbose_name = "CİMER Şikayeti"
        verbose_name_plural = "CİMER Şikayetleri"
        ordering = ['-created_at']
        # Kusur ile ikiz akış, ikiz sorgu desenleri (bkz. Kusur.Meta.indexes).
        indexes = [
            models.Index(fields=['santiye', 'durum'], name='cimer_santiye_durum_idx'),
            models.Index(fields=['durum', 'created_at'], name='cimer_durum_tarih_idx'),
            models.Index(fields=['created_at'], name='cimer_tarih_idx'),
        ]


class CimerSikayetIlkGorseli(YukleyenliMedya):
    defect = models.ForeignKey(
        CimerSikayet,
        on_delete=models.CASCADE,
        related_name='ilk_gorseller',
        verbose_name="CİMER Şikayeti"
    )
    image = models.ImageField(upload_to='cimer/baslangic/', verbose_name="CİMER Şikayet Fotoğrafı")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    class Meta:
        verbose_name = "CİMER Şikayeti İlk Görseli"
        verbose_name_plural = "CİMER Şikayeti İlk Görselleri"
        ordering = ['created_at']


class CimerSikayetBaslangicKaniti(YukleyenliMedya):
    """İşe başlama (1. aşama) kanıtı — Kusur ikizi. Foto VEYA video (her satır tek medya)."""
    defect = models.ForeignKey(
        CimerSikayet,
        on_delete=models.CASCADE,
        related_name='baslangic_kanitlari',
        verbose_name="CİMER Şikayeti"
    )
    image = models.ImageField(upload_to='cimer/baslangic_kanit/', blank=True, null=True, verbose_name="Başlangıç Fotoğrafı")
    video = models.FileField(upload_to='cimer/baslangic_video/', blank=True, null=True, verbose_name="Başlangıç Videosu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    @property
    def is_video(self):
        return bool(self.video)

    class Meta:
        verbose_name = "CİMER Şikayeti Başlangıç Kanıtı"
        verbose_name_plural = "CİMER Şikayeti Başlangıç Kanıtları"
        ordering = ['created_at']


class CimerSikayetOnarimGorseli(YukleyenliMedya):
    defect = models.ForeignKey(
        CimerSikayet,
        on_delete=models.CASCADE,
        related_name='onarim_gorselleri',
        verbose_name="CİMER Şikayeti"
    )
    # İkizi KusurOnarimGorseli ile aynı: image VEYA video dolu olur.
    image = models.ImageField(upload_to='cimer/tamamlanan/', blank=True, null=True, verbose_name="Onarım Fotoğrafı")
    video = models.FileField(upload_to='cimer/tamamlanan_video/', blank=True, null=True, verbose_name="Onarım Videosu")
    # Hangi düzeltme turunda yüklendi (bkz. CimerSikayet.revizyon_no).
    revizyon = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    @property
    def is_video(self):
        return bool(self.video)

    class Meta:
        verbose_name = "CİMER Şikayeti Onarım Görseli"
        verbose_name_plural = "CİMER Şikayeti Onarım Görselleri"
        ordering = ['created_at']


class CimerSikayetKontrolGorseli(YukleyenliMedya):
    defect = models.ForeignKey(
        CimerSikayet,
        on_delete=models.CASCADE,
        related_name='kontrol_gorselleri',
        verbose_name="CİMER Şikayeti"
    )
    image = models.ImageField(upload_to='cimer/kontrol/', verbose_name="Kontrol Fotoğrafı")
    # Hangi düzeltme turunda yüklendi (bkz. CimerSikayet.revizyon_no).
    revizyon = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme Tarihi")

    class Meta:
        verbose_name = "CİMER Şikayeti Kontrol Görseli"
        verbose_name_plural = "CİMER Şikayeti Kontrol Görselleri"
        ordering = ['created_at']


class CimerSikayetGecmisi(models.Model):
    defect = models.ForeignKey(
        CimerSikayet,
        on_delete=models.CASCADE,
        related_name='history',
        verbose_name="CİMER Şikayeti"
    )
    old_status = models.CharField(max_length=30, choices=CimerSikayet.CIMER_STATUS_CHOICES, verbose_name="Eski Durum")
    new_status = models.CharField(max_length=30, choices=CimerSikayet.CIMER_STATUS_CHOICES, verbose_name="Yeni Durum")
    changed_by = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="Değiştiren Kullanıcı")
    rejection_reason = models.TextField(blank=True, null=True, verbose_name="Açıklama / İşlem Gerekçesi")
    # İkizi KusurGecmisi.kapanis_notu ile aynı: redde ustanın o turdaki notu saklanır.
    kapanis_notu = models.TextField(blank=True, default='', verbose_name="O Turdaki Kapanış Notu")
    revizyon = models.PositiveSmallIntegerField(default=0, verbose_name="Revizyon Turu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="İşlem Tarihi")

    def __str__(self):
        return f"{self.defect.baslik}: {self.old_status} -> {self.new_status} ({self.changed_by.username})"

    class Meta:
        verbose_name = "CİMER Şikayet Geçmişi"
        verbose_name_plural = "CİMER Şikayet Geçmişleri"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['defect', 'new_status'], name='cimergec_kayit_durum_idx'),
        ]


# ===================== PUANTAJ (MESAİ / MOLA TAKİBİ) =====================

class Puantaj(models.Model):
    DURUM_CHOICES = [
        ('ACTIVE', 'Devam Ediyor'),
        ('PENDING', 'Onay Bekliyor'),
        ('APPROVED', 'Onaylandı'),
        ('REJECTED', 'Reddedildi'),
    ]

    usta = models.ForeignKey(User, on_delete=models.CASCADE, related_name='puantajlar', verbose_name="Usta")
    santiye = models.ForeignKey('Santiye', on_delete=models.SET_NULL, null=True, blank=True, related_name='puantajlar', verbose_name="Şantiye")
    giris = models.DateTimeField(verbose_name="İşe Başlama")
    cikis = models.DateTimeField(null=True, blank=True, verbose_name="Paydos")
    durum = models.CharField(max_length=20, choices=DURUM_CHOICES, default='ACTIVE', verbose_name="Durum")
    onaylayan = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='onayladigi_puantajlar', verbose_name="Onaylayan")
    aciklama = models.CharField(max_length=300, blank=True, null=True, verbose_name="Açıklama / Gerekçe")
    # İşe başlarken doğrulanan konum (geofence). Boş = konum kaydı olmadan başlanmış eski kayıt.
    giris_enlem = models.FloatField(null=True, blank=True, verbose_name="Giriş Enlemi")
    giris_boylam = models.FloatField(null=True, blank=True, verbose_name="Giriş Boylamı")
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def acik_mola(self):
        return self.molalar.filter(bitis__isnull=True).first()

    @property
    def toplam_mola_dakika(self):
        toplam = 0
        for m in self.molalar.all():
            bitis = m.bitis or timezone.now()
            toplam += (bitis - m.baslangic).total_seconds()
        return int(toplam / 60)

    @property
    def toplam_calisma_dakika(self):
        bitis = self.cikis or timezone.now()
        brut = (bitis - self.giris).total_seconds() / 60
        return max(int(brut) - self.toplam_mola_dakika, 0)

    @property
    def calisma_str(self):
        return _sure_str(self.toplam_calisma_dakika)

    @property
    def mola_str(self):
        return _sure_str(self.toplam_mola_dakika)

    def __str__(self):
        return f"{self.usta.username} - {self.giris:%d.%m.%Y} ({self.get_durum_display()})"

    class Meta:
        verbose_name = "Puantaj Kaydı"
        verbose_name_plural = "Puantaj Kayıtları"
        ordering = ['-giris']
        # Puantaj her gün her personel için satır üretir; kusurdan hızlı büyür.
        indexes = [
            models.Index(fields=['usta', 'giris'], name='puantaj_usta_giris_idx'),
            models.Index(fields=['santiye', 'giris'], name='puantaj_santiye_giris_idx'),
            # Onay ekranı yalnızca PENDING kayıtları çeker.
            models.Index(fields=['durum', 'giris'], name='puantaj_durum_giris_idx'),
        ]


class Mola(models.Model):
    puantaj = models.ForeignKey(Puantaj, on_delete=models.CASCADE, related_name='molalar', verbose_name="Puantaj")
    baslangic = models.DateTimeField(verbose_name="Mola Başlangıcı")
    bitis = models.DateTimeField(null=True, blank=True, verbose_name="Mola Bitişi")

    @property
    def dakika(self):
        bitis = self.bitis or timezone.now()
        return int((bitis - self.baslangic).total_seconds() / 60)

    class Meta:
        verbose_name = "Mola"
        verbose_name_plural = "Molalar"
        ordering = ['baslangic']


# ===================== BİLDİRİM (UYGULAMA İÇİ 🔔) =====================

class Bildirim(models.Model):
    TUR_CHOICES = [
        ('KUSUR', 'Kusur / Sorun'),
        ('GOREV', 'Görev'),
        ('CIMER', 'CİMER Şikayeti'),
        ('PUANTAJ', 'Puantaj'),
        ('GENEL', 'Genel'),
    ]

    # İkon eşlemesi (FontAwesome) ve renk — arayüzde bildirim türüne göre gösterim
    ICON_MAP = {
        'KUSUR': 'fa-triangle-exclamation',
        'GOREV': 'fa-list-check',
        'CIMER': 'fa-circle-exclamation',
        'PUANTAJ': 'fa-user-clock',
        'GENEL': 'fa-bell',
    }

    alici = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bildirimler', verbose_name="Alıcı")
    mesaj = models.CharField(max_length=300, verbose_name="Mesaj")
    url = models.CharField(max_length=300, blank=True, default='', verbose_name="Bağlantı")
    tur = models.CharField(max_length=20, choices=TUR_CHOICES, default='GENEL', verbose_name="Tür")
    okundu = models.BooleanField(default=False, verbose_name="Okundu")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Tarih")

    @property
    def icon(self):
        return self.ICON_MAP.get(self.tur, 'fa-bell')

    def __str__(self):
        return f"{self.alici.username}: {self.mesaj[:40]}"

    class Meta:
        verbose_name = "Bildirim"
        verbose_name_plural = "Bildirimler"
        ordering = ['-created_at']
        indexes = [
            # Her sayfa yüklenişinde zil sayacı bu yolu kullanır:
            # WHERE alici = ? [AND okundu = false] ORDER BY created_at DESC.
            models.Index(fields=['alici', 'created_at'], name='bildirim_alici_tarih_idx'),
        ]


class PushAbonelik(models.Model):
    """Bir kullanıcının bir cihaz/tarayıcısının web push aboneliği (uygulama kapalıyken bildirim).

    `endpoint` cihaza/tarayıcıya özgüdür — kullanıcıya değil. Aynı tarayıcıda başka bir
    kullanıcı giriş yaparsa abonelik o kullanıcıya DEVREDİLİR (bkz. `push_abone_ol`), böylece
    bildirim her zaman o an girişli kişiye gider; admin başka hesaba geçip test yapınca kendi
    hesabına dönünce yanlış bildirim almaz.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='push_abonelikleri', verbose_name="Kullanıcı")
    endpoint = models.URLField(max_length=500, unique=True, verbose_name="Endpoint")
    p256dh = models.CharField(max_length=200, verbose_name="p256dh anahtarı")
    auth = models.CharField(max_length=100, verbose_name="auth anahtarı")
    tarayici = models.CharField(max_length=200, blank=True, default='', verbose_name="Tarayıcı")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Abone Tarihi")

    def abonelik_bilgisi(self):
        """pywebpush'un beklediği subscription_info sözlüğü."""
        return {"endpoint": self.endpoint, "keys": {"p256dh": self.p256dh, "auth": self.auth}}

    def __str__(self):
        return f"{self.user.username} — {self.endpoint[:40]}"

    class Meta:
        verbose_name = "Push Aboneliği"
        verbose_name_plural = "Push Abonelikleri"


def _push_dene(alici, mesaj, url):
    """Web push göndermeyi dener; altyapı yoksa/hata olursa SESSİZCE geçer.
    Uygulama içi bildirim akışını asla bloklamaz veya bozmaz (best-effort)."""
    try:
        from .push import push_gonder
        push_gonder(alici, mesaj, url)
    except Exception:
        pass


def bildirim_gonder(alici, mesaj, url='', tur='GENEL'):
    """Tek bir kullanıcıya bildirim oluşturur. alici None ise sessizce atlar."""
    if alici is None:
        return None
    b = Bildirim.objects.create(alici=alici, mesaj=mesaj, url=url or '', tur=tur)
    _push_dene(alici, mesaj, url)
    return b


def bildirim_gonder_coklu(aliciler, mesaj, url='', tur='GENEL'):
    """Birden çok kullanıcıya (yinelenenleri eleyerek) aynı bildirimi gönderir."""
    gorulen = set()
    for alici in aliciler:
        if alici is None or alici.id in gorulen:
            continue
        gorulen.add(alici.id)
        Bildirim.objects.create(alici=alici, mesaj=mesaj, url=url or '', tur=tur)
        _push_dene(alici, mesaj, url)


# ===================== ŞANTİYE ATAMA SÜRESİ =====================

class AtamaSuresi(models.Model):
    """Bir kişinin bir şantiyedeki görevinin bitiş tarihi (isteğe bağlı).

    Süre dolduğunda kişi OTOMATİK çıkarılmaz — yönetici onayına düşer.
    Kaydın olmaması 'süresiz atama' demektir.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='atama_sureleri', verbose_name="Personel")
    santiye = models.ForeignKey('Santiye', on_delete=models.CASCADE, related_name='atama_sureleri', verbose_name="Şantiye")
    bitis_tarihi = models.DateField(verbose_name="Görev Bitiş Tarihi")
    # Süre dolduğunda yöneticiye yalnızca bir kez bildirim gitsin
    bildirildi = models.BooleanField(default=False, verbose_name="Yöneticiye Bildirildi")
    olusturan = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='verdigi_atama_sureleri', verbose_name="Atamayı Yapan")
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def doldu(self):
        return self.bitis_tarihi < timezone.localdate()

    @property
    def kalan_gun(self):
        return (self.bitis_tarihi - timezone.localdate()).days

    def __str__(self):
        return f"{self.user.username} → {self.santiye.name} (bitiş: {self.bitis_tarihi:%d.%m.%Y})"

    class Meta:
        verbose_name = "Şantiye Atama Süresi"
        verbose_name_plural = "Şantiye Atama Süreleri"
        unique_together = ('user', 'santiye')
        ordering = ['bitis_tarihi']


# ===================== AYRILAN PERSONEL (İŞTEN ÇIKIŞ ARŞİVİ) =====================

class AyrilanPersonel(models.Model):
    """İşten ayrılan kişinin kaydı. Hesap devre dışı bırakılır (giriş yapamaz),
    geçmiş kusur/puantaj kayıtları korunur, kişi burada arşivlenir."""

    NEDEN_CHOICES = [
        ('ISTIFA', 'İstifa Etti'),
        ('CIKARILDI', 'İşten Çıkarıldı'),
        ('SOZLESME', 'Sözleşmesi Bitti'),
        ('DIGER', 'Diğer'),
    ]

    # Hesap silinirse bile arşiv kaydı ayakta kalsın diye bilgiler metin olarak kopyalanır.
    user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='ayrilma_kaydi', verbose_name="Hesap")
    ad_soyad = models.CharField(max_length=200, verbose_name="Ad Soyad")
    kullanici_adi = models.CharField(max_length=150, verbose_name="Kullanıcı Adı")
    telefon = models.CharField(max_length=30, blank=True, default='', verbose_name="Telefon")
    email = models.EmailField(blank=True, default='', verbose_name="E-posta")
    rol_adi = models.CharField(max_length=100, blank=True, default='', verbose_name="Rolü")
    santiyeler_str = models.CharField(max_length=400, blank=True, default='', verbose_name="Çalıştığı Şantiyeler")

    neden = models.CharField(max_length=20, choices=NEDEN_CHOICES, default='ISTIFA', verbose_name="Ayrılma Nedeni")
    aciklama = models.TextField(blank=True, default='', verbose_name="Açıklama")
    ise_giris = models.DateTimeField(null=True, blank=True, verbose_name="İşe Giriş Tarihi")
    ayrilma_tarihi = models.DateTimeField(default=timezone.now, verbose_name="Ayrılma Tarihi")
    islemi_yapan = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='ayirdigi_personeller', verbose_name="İşlemi Yapan")

    @property
    def geri_alinabilir(self):
        """Hesap hâlâ duruyorsa işe iade edilebilir."""
        return self.user_id is not None

    def __str__(self):
        return f"{self.ad_soyad} ({self.get_neden_display()} - {self.ayrilma_tarihi:%d.%m.%Y})"

    class Meta:
        verbose_name = "Ayrılan Personel"
        verbose_name_plural = "Ayrılan Personeller"
        ordering = ['-ayrilma_tarihi']
