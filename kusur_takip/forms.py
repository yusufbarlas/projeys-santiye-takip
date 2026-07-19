from django import forms
from django.db.models import Q
from django.contrib.auth.models import User
from .models import Kusur, CimerSikayet, Santiye, UserProfile, AyrilanPersonel, Ada, Blok, Daire, Mahal
from .gorsel import kucult, BOYUT_KAPAK, BOYUT_PROFIL


class KonumAlanlariMixin(forms.Form):
    """Ada / Blok / Daire / Mahal bağımlı (cascading) seçim alanları.

    Konum artık serbest metin DEĞİL; adminin tanımladığı master-data'dan seçilir.
    __init__'te `_konum_kur(santiye_qs)` çağrılır → queryset'ler şantiye kapsamına
    daraltılır (izolasyon). `clean` hiyerarşi tutarlılığını sunucuda doğrular —
    JS bypass edilse bile başka şantiyenin/adanın bloğu-dairesi kabul edilmez.
    """
    ada = forms.ModelChoiceField(
        queryset=Ada.objects.none(), label="Ada", empty_label="— Ada seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_ada', 'data-konum': 'ada'}))
    blok = forms.ModelChoiceField(
        queryset=Blok.objects.none(), label="Blok", empty_label="— Önce ada seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_blok', 'data-konum': 'blok'}))
    daire = forms.ModelChoiceField(
        queryset=Daire.objects.none(), label="Daire", empty_label="— Önce blok seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_daire', 'data-konum': 'daire'}))
    mahal = forms.ModelChoiceField(
        queryset=Mahal.objects.none(), label="Mahal", empty_label="— Mahal seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_mahal', 'data-konum': 'mahal'}))

    def _konum_kur(self, santiye_qs):
        ids = list(santiye_qs.values_list('id', flat=True)) if santiye_qs is not None else []
        # Queryset'ler TÜM kapsam kadar geniştir (POST doğrulaması için); daraltmayı JS/AJAX yapar.
        self.fields['ada'].queryset = Ada.objects.filter(santiye_id__in=ids).select_related('santiye')
        self.fields['blok'].queryset = Blok.objects.filter(ada__santiye_id__in=ids)
        self.fields['daire'].queryset = Daire.objects.filter(blok__ada__santiye_id__in=ids)
        self.fields['mahal'].queryset = Mahal.objects.filter(santiye_id__in=ids)
        # Açılır listede yalnızca adın kendisi görünsün (şantiye/hiyerarşi parantezi değil);
        # şantiye zaten ayrıca seçildiğinden __str__'in ekstra bağlamı burada gereksiz.
        for alan in ('ada', 'blok', 'daire', 'mahal'):
            self.fields[alan].label_from_instance = lambda obj: obj.ad

    def clean(self):
        cleaned = super().clean()
        ada = cleaned.get('ada')
        blok = cleaned.get('blok')
        daire = cleaned.get('daire')
        mahal = cleaned.get('mahal')
        if ada and blok and blok.ada_id != ada.id:
            self.add_error('blok', "Seçilen blok bu adaya ait değil.")
        if blok and daire and daire.blok_id != blok.id:
            self.add_error('daire', "Seçilen daire bu bloğa ait değil.")
        if ada and mahal and mahal.santiye_id != ada.santiye_id:
            self.add_error('mahal', "Seçilen mahal bu şantiyeye ait değil.")
        return cleaned


def santiyelere_gore_filtrele(qs, santiye_ids):
    """Kullanıcı queryset'ini verilen şantiyelere göre süzer.
    Bir kişi birden fazla şantiyede çalışabilir (çoklu atama) — birincil şantiyesi,
    ek atamaları ve şeflik yaptığı şantiyelerin tümü dikkate alınır."""
    ids = list(santiye_ids) or [0]
    return qs.filter(
        Q(userprofile__santiyeler__id__in=ids)
        | Q(userprofile__santiye_id__in=ids)
        | Q(sef_santiyeler__id__in=ids)
    ).distinct()


def kullanici_santiye_adlari(user):
    """Kişinin çalıştığı şantiyelerin adı, etiketlerde göstermek için."""
    prof = getattr(user, 'userprofile', None)
    if not prof:
        return '—'
    adlar = list(Santiye.objects.filter(id__in=prof.santiye_ids).values_list('name', flat=True))
    return ', '.join(adlar) if adlar else '—'

ADA_CHOICES = [
    ('', '--- Ada Seçiniz ---'),
    ('SEDİR ADASI', 'Sedir Adası'),
    ('SÖĞÜT ADASI', 'Söğüt Adası'),
    ('ARDIÇ ADASI', 'Ardıç Adası'),
    ('KAVAK ADASI', 'Kavak Adası'),
]

BLOK_CHOICES = [
    ('', '--- Blok Seçiniz ---'),
    ('1A', '1A Blok'),
    ('1B', '1B Blok'),
    ('2A', '2A Blok'),
    ('2B', '2B Blok'),
    ('3A', '3A Blok'),
    ('3B', '3B Blok'),
    ('4A', '4A Blok'),
    ('4B', '4B Blok'),
    ('5A', '5A Blok'),
    ('5B', '5B Blok'),
    ('6A', '6A Blok'),
    ('6B', '6B Blok'),
]

DAIRE_MAHAL_CHOICES = [
    ('', '--- Daire / Mahal Seçiniz ---'),
    ('Elektrik Odası', 'Elektrik Odası'),
    ('Kazan Dairesi', 'Kazan Dairesi'),
    ('Sığınak', 'Sığınak'),
    ('Kapıcı Dairesi', 'Kapıcı Dairesi'),
] + [(str(i), f"Daire {i}") for i in range(1, 19)]


class AtanacakKisiSelect(forms.Select):
    """Görev atama listesinde her kişi seçeneğine çalıştığı şantiye id'lerini
    `data-santiyeler` olarak ekler; şablon JS'i seçilen şantiyeye göre kişi
    listesini daraltır (sadece o şantiyede çalışanlar görünür)."""
    santiye_haritasi = {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        try:
            uid = int(str(value))
        except (TypeError, ValueError):
            uid = None
        if uid is not None:
            ids = self.santiye_haritasi.get(uid, [])
            option['attrs']['data-santiyeler'] = ','.join(str(i) for i in ids)
        return option


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'multiple': True, 'class': 'form-control', 'accept': 'image/*'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            result = [single_file_clean(d, initial) for d in data]
        else:
            result = single_file_clean(data, initial)
        return result


# --- Video yükleme (iki aşamalı kanıt akışı) ---
# Video SIKIŞTIRILMAZ; yalnızca boyut + tip doğrulaması yapılır. nginx tarafında
# client_max_body_size da yükseltilmelidir (bkz. deploy/nginx-santiye.conf).
VIDEO_AZAMI_BOYUT = 200 * 1024 * 1024  # 200 MB
VIDEO_IZINLI_UZANTILAR = ('.mp4', '.mov', '.m4v', '.webm')
VIDEO_IZINLI_TIPLER = ('video/mp4', 'video/quicktime', 'video/webm', 'video/x-m4v', '')


def _video_dogrula(dosya):
    """Tek bir yüklenen video dosyasını boyut ve tip açısından doğrular."""
    if dosya.size > VIDEO_AZAMI_BOYUT:
        mb = VIDEO_AZAMI_BOYUT // (1024 * 1024)
        raise forms.ValidationError(f"Video en fazla {mb} MB olabilir. Lütfen daha kısa/küçük bir video yükleyin.")
    ad = (dosya.name or '').lower()
    tip = getattr(dosya, 'content_type', '') or ''
    # Mobil tarayıcılar content_type'ı boş/yanlış gönderebildiğinden uzantı ile de kontrol edilir.
    if not ad.endswith(VIDEO_IZINLI_UZANTILAR) and tip not in VIDEO_IZINLI_TIPLER:
        raise forms.ValidationError("Geçersiz video biçimi. Yalnızca MP4, MOV, M4V veya WEBM kabul edilir.")
    return dosya


class MultipleVideoField(forms.FileField):
    """Çoklu video yükleme alanı (MultipleImageField'in video karşılığı)."""
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'multiple': True, 'class': 'form-control', 'accept': 'video/*'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [_video_dogrula(single_file_clean(d, initial)) for d in data]
        return _video_dogrula(single_file_clean(data, initial))


class KusurEkleForm(KonumAlanlariMixin, forms.ModelForm):
    santiye = forms.ModelChoiceField(
        queryset=Santiye.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_santiye'}),
        label="Şantiye"
    )
    initial_image = MultipleImageField(
        label="Kusur Fotoğrafları (Çoklu Seçilebilir)",
        required=True
    )

    class Meta:
        model = Kusur
        fields = ['title', 'description', 'ada', 'blok', 'daire', 'mahal', 'assigned_to', 'initial_image']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kusur başlığı giriniz'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Kusurun detaylı açıklamasını giriniz'}),
            'assigned_to': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, santiye_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._konum_kur(santiye_qs)
        # Yalnızca işi yapıp görebilen ustalar; personel (can_view_defects=False) atanamaz.
        usta_qs = User.objects.filter(
            is_active=True,
            userprofile__role__can_upload_completed_image=True,
            userprofile__role__can_view_defects=True,
        )
        if santiye_qs is not None:
            self.fields['santiye'].queryset = santiye_qs
            ids = list(santiye_qs.values_list('id', flat=True))
            usta_qs = santiyelere_gore_filtrele(usta_qs, ids)
            n = santiye_qs.count()
            if n == 1:
                self.fields['santiye'].initial = santiye_qs.first()
            elif n > 1:
                self.fields['santiye'].required = True
        # Kurum bildirimi formunda usta alanı yoktur (atamayı admin/şef yapar).
        if 'assigned_to' in self.fields:
            self.fields['assigned_to'].queryset = usta_qs
            self.fields['assigned_to'].label = "Taşeron Usta"

    def save(self, commit=True):
        instance = super().save(commit=False)
        files = self.cleaned_data.get('initial_image')
        if files and isinstance(files, list):
            instance.initial_image = files[0]
        if commit:
            instance.save()
        return instance


class KurumKusurBildirimForm(KusurEkleForm):
    """TOKİ/UBM yetkilisinin sorun bildirimi.
    Farkı: usta seçimi yok (ustayı admin/şef atar) ve fotoğraf zorunlu değil —
    yetkili her zaman sahada fotoğraf çekemeyebilir."""

    class Meta(KusurEkleForm.Meta):
        fields = ['title', 'description', 'ada', 'blok', 'daire', 'mahal', 'initial_image']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['initial_image'].required = False
        self.fields['initial_image'].label = "Fotoğraflar (varsa — çoklu seçilebilir)"


# MultipleFileInput ve MultipleImageField sınıf tanımları yukarıya taşındı.


class GorevAtaForm(KonumAlanlariMixin, forms.ModelForm):
    """Admin'in doğrudan bir usta/personele görev (sorunlu daire) ataması için form.
    Görev bir Kusur kaydı olarak açılır; şantiye, atanan kişinin şantiyesinden belirlenir."""
    initial_image = MultipleImageField(
        label="Fotoğraf (varsa — zorunlu değil)",
        required=False
    )
    santiye = forms.ModelChoiceField(
        queryset=Santiye.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_santiye'}),
        label="Şantiye (boş bırakılırsa kişinin birincil şantiyesi kullanılır)"
    )

    class Meta:
        model = Kusur
        fields = ['title', 'description', 'ada', 'blok', 'daire', 'mahal', 'assigned_to', 'initial_image']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Görev başlığı (Örn: Su kaçağı kontrolü)'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Ne yapılması gerektiğini yazınız (Örn: Daire sakini su kaçağı bildirdi, gidip kontrol et)'}),
            'assigned_to': AtanacakKisiSelect(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, request_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Atanabilir kişiler: sahada işi YAPAN ustalar (tamamlanma fotoğrafı yükleyebilen)
        # ve atanan işi görebilenler. Bu; şef/kısım şefi (denetler), denetçi (TOKİ/UBM) ve
        # personeli (yalnızca puantaj, can_view_defects=False) doğal olarak dışlar.
        kisiler = (User.objects
                   .filter(is_active=True, is_superuser=False, is_staff=False,
                           userprofile__role__can_upload_completed_image=True,
                           userprofile__role__can_view_defects=True)
                   .filter(Q(userprofile__santiye__isnull=False) | Q(userprofile__santiyeler__isnull=False))
                   .select_related('userprofile', 'userprofile__role', 'userprofile__santiye')
                   .distinct()
                   .order_by('first_name', 'username'))
        santiyeler = Santiye.objects.filter(is_active=True)
        # Admin değilse (şantiye şefi) yalnızca kendi şantiye(ler)indeki kişileri atayabilir
        if request_user is not None and not (request_user.is_superuser or request_user.is_staff):
            ids = set(request_user.sef_santiyeler.values_list('id', flat=True))
            prof = getattr(request_user, 'userprofile', None)
            if prof:
                ids.update(prof.santiye_ids)
            kisiler = santiyelere_gore_filtrele(kisiler, ids)
            santiyeler = santiyeler.filter(id__in=ids or [0])
        self.fields['santiye'].queryset = santiyeler
        self._konum_kur(santiyeler)
        self.fields['assigned_to'].queryset = kisiler
        self.fields['assigned_to'].label = "Atanacak Kişi (Usta)"
        self.fields['assigned_to'].label_from_instance = self._kisi_etiketi
        # Seçilen şantiyeye göre daraltma için her kişinin şantiye id'leri (JS okur)
        self.fields['assigned_to'].widget.santiye_haritasi = {
            u.id: sorted(u.userprofile.santiye_ids) if getattr(u, 'userprofile', None) else []
            for u in kisiler
        }

    @staticmethod
    def _kisi_etiketi(user):
        ad = user.get_full_name() or user.username
        prof = getattr(user, 'userprofile', None)
        rol = prof.role.name if (prof and prof.role) else 'Personel'
        return f"{ad} · {rol} · {kullanici_santiye_adlari(user)}"

    def clean(self):
        cleaned = super().clean()
        kisi = cleaned.get('assigned_to')
        santiye = cleaned.get('santiye')
        if kisi and santiye:
            prof = getattr(kisi, 'userprofile', None)
            if prof and santiye.id not in prof.santiye_ids:
                self.add_error('santiye', "Usta bu şantiyede değil — seçilen şantiyede çalışmıyor. "
                                           "Önce Şantiye Yönetimi'nden bu şantiyeye atayın.")
        return cleaned

    def _hedef_santiye(self, kisi):
        """Görevin açılacağı şantiye: seçilen, yoksa kişinin birincili, o da yoksa ilk şantiyesi."""
        if self.cleaned_data.get('santiye'):
            return self.cleaned_data['santiye']
        prof = getattr(kisi, 'userprofile', None)
        if not prof:
            return None
        if prof.santiye_id:
            return prof.santiye
        return prof.santiyeler.first()

    def save(self, commit=True):
        instance = super().save(commit=False)
        # Şantiye, atanan kişinin bağlı olduğu şantiyeden belirlenir (izolasyon doğru çalışsın)
        instance.santiye = self._hedef_santiye(instance.assigned_to)
        files = self.cleaned_data.get('initial_image')
        if files and isinstance(files, list):
            instance.initial_image = files[0]
        if commit:
            instance.save()
        return instance


class KusurBaslaForm(forms.Form):
    """1. aşama — İşe başlama: usta sahaya girdiğinde foto/video + zorunlu giriş notu."""
    baslangic_foto = MultipleImageField(
        label="Başlangıç Fotoğrafı (Çoklu Seçilebilir)",
        required=False
    )
    baslangic_video = MultipleVideoField(
        label="Başlangıç Videosu (İsteğe Bağlı)",
        required=False
    )
    giris_notu = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Sahadaki mevcut durumu, yapacağınız işi kısaca yazınız...'}),
        label="Giriş Notu",
        required=True
    )

    def clean(self):
        cleaned = super().clean()
        fotolar = cleaned.get('baslangic_foto') or []
        videolar = cleaned.get('baslangic_video') or []
        if not fotolar and not videolar:
            raise forms.ValidationError("İşe başlamak için en az bir fotoğraf veya video yüklemelisiniz.")
        return cleaned


class KusurTamamlaForm(forms.Form):
    completed_image = MultipleImageField(
        label="Tamamlanma Fotoğrafı (Çoklu Seçilebilir)",
        required=True
    )
    kapanis_notu = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Yapılan imalatı, kullanılan malzemeyi kısaca yazınız...'}),
        label="Kapanış Notu",
        required=True
    )


class KusurRedForm(forms.Form):
    rejection_reason = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Lütfen reddedilme gerekçesini yazınız...'}),
        label="Red Gerekçesi",
        required=True
    )


class KusurKontrolForm(forms.Form):
    kontrol_gorseli = MultipleImageField(
        label="Kontrol Fotoğrafları (Çoklu Seçilebilir)",
        required=True
    )


from .models import UserProfile, SantiyeRolu, Santiye


class SantiyeForm(forms.ModelForm):
    sefler = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(userprofile__role__name='Şantiye Şefi'),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select', 'id': 'id_sefler', 'size': '6'}),
        label="Şantiye Şefleri (birden fazla seçebilirsiniz)"
    )

    class Meta:
        model = Santiye
        fields = ['name', 'address', 'kapak', 'sefler', 'is_active', 'enlem', 'boylam', 'yaricap_m']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Örn: Kayaşehir 522 Konut'}),
            'address': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'İl / İlçe / Adres (opsiyonel)'}),
            'kapak': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*', 'id': 'id_kapak'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            # Geofence: boş bırakılırsa konum kısıtı uygulanmaz
            'enlem': forms.NumberInput(attrs={'class': 'form-control', 'step': 'any',
                                              'placeholder': 'Örn: 41.086', 'id': 'id_enlem'}),
            'boylam': forms.NumberInput(attrs={'class': 'form-control', 'step': 'any',
                                               'placeholder': 'Örn: 28.780', 'id': 'id_boylam'}),
            'yaricap_m': forms.NumberInput(attrs={'class': 'form-control', 'min': '20', 'step': '10'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Konum tamamen opsiyonel; yarıçap boş bırakılırsa varsayılan (200 m) kullanılır
        self.fields['yaricap_m'].required = False

    def clean(self):
        temiz = super().clean()
        enlem, boylam = temiz.get('enlem'), temiz.get('boylam')
        # Konum kısmi girilemez: ya ikisi de dolu (geofence açık) ya ikisi de boş (kapalı)
        if (enlem is None) != (boylam is None):
            raise forms.ValidationError("Konum için enlem ve boylamın ikisini de girin ya da ikisini de boş bırakın.")
        if not temiz.get('yaricap_m'):
            temiz['yaricap_m'] = 200
        return temiz

    def save(self, commit=True):
        santiye = super().save(commit=False)
        # Yeni kapak yüklendiyse küçült (telefon fotoğrafı 5-8 MB olabiliyor)
        if self.cleaned_data.get('kapak') and hasattr(self.cleaned_data['kapak'], 'content_type'):
            santiye.kapak = kucult(self.cleaned_data['kapak'], BOYUT_KAPAK)
        if commit:
            santiye.save()
            self.save_m2m()
        return santiye
    # M2M (sefler) ModelForm tarafından otomatik kaydedilir.


class PersonelFormBase(forms.ModelForm):
    """Ekip Ekle/Düzenle formlarının ortak alanları: rol, kısım şefi, telefon ve
    çoklu şantiye ataması. Bir kişi birden fazla şantiyede çalışabilir."""
    role = forms.ModelChoiceField(
        queryset=SantiyeRolu.objects.all(),
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_role'}),
        label="Kullanıcı Rolü"
    )
    parent_manager = forms.ModelChoiceField(
        queryset=User.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_parent_manager'}),
        label="Bağlı Olduğu Kısım Şefi"
    )
    telefon = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Örn: 0532 123 45 67'}),
        label="Telefon"
    )
    foto = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*', 'id': 'id_foto'}),
        label="Profil Fotoğrafı",
        help_text="Yüklenmezse baş harfleri gösterilir."
    )
    santiyeler = forms.ModelMultipleChoiceField(
        queryset=Santiye.objects.filter(is_active=True),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': 'form-select', 'id': 'id_santiyeler', 'size': '5'}),
        label="Çalıştığı Şantiyeler (birden fazla seçebilirsiniz)"
    )

    def __init__(self, *args, request_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['parent_manager'].queryset = User.objects.filter(
            is_active=True, userprofile__role__name='Kısım Şefi'
        )
        self._request_user = request_user
        # Admin değilse şantiye seçimi gizlenir; kişi ekleyenin şantiyesine bağlanır
        if request_user is not None and not (request_user.is_superuser or request_user.is_staff):
            self.fields.pop('santiyeler', None)

    def _secilen_santiyeler(self):
        """Admin seçtiyse onlar; şef ekliyorsa kendi şantiye(ler)i."""
        if 'santiyeler' in self.fields:
            return list(self.cleaned_data.get('santiyeler') or [])
        prof = getattr(self._request_user, 'userprofile', None)
        if prof:
            return list(Santiye.objects.filter(id__in=prof.santiye_ids))
        return []

    def _profili_kaydet(self, user):
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.role = self.cleaned_data['role']
        profile.parent_manager = self.cleaned_data['parent_manager']
        profile.telefon = self.cleaned_data.get('telefon', '') or ''

        # Yeni profil fotoğrafı yüklendiyse küçült (kare vesikalık boyutuna)
        foto = self.cleaned_data.get('foto')
        if foto and hasattr(foto, 'content_type'):
            profile.foto = kucult(foto, BOYUT_PROFIL)

        santiyeler = self._secilen_santiyeler()
        # Şef için şantiye seçimi gizliyse mevcut atamalara dokunma
        if 'santiyeler' in self.fields or santiyeler:
            # Birincil şantiye: hâlâ listedeyse korunur, değilse ilk seçilen olur
            if profile.santiye_id not in [s.id for s in santiyeler]:
                profile.santiye = santiyeler[0] if santiyeler else None
            profile.save()
            profile.santiyeler.set(santiyeler)
        else:
            profile.save()
        return profile


class EkipEkleForm(PersonelFormBase):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Parola belirleyiniz'}),
        label="Parola"
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kullanıcı adı'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Adı'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Soyadı'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'E-posta adresi'}),
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
            self._profili_kaydet(user)
        return user


class EkipDuzenleForm(PersonelFormBase):
    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kullanıcı adı'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Adı'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Soyadı'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'E-posta adresi'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        prof = getattr(self.instance, 'userprofile', None) if self.instance.pk else None
        if prof:
            self.initial['role'] = prof.role
            self.initial['parent_manager'] = prof.parent_manager
            self.initial['telefon'] = prof.telefon
            self.initial['foto'] = prof.foto
            if 'santiyeler' in self.fields:
                self.initial['santiyeler'] = list(Santiye.objects.filter(id__in=prof.santiye_ids))

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            self._profili_kaydet(user)
        return user


class PersonelAyrilForm(forms.Form):
    """İşten ayrılan personelin arşive geçirilmesi. Hesap devre dışı bırakılır,
    geçmiş iş kayıtları korunur."""
    neden = forms.ChoiceField(
        choices=AyrilanPersonel.NEDEN_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
        label="Ayrılma Nedeni"
    )
    aciklama = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3,
                                     'placeholder': 'Varsa ek açıklama (Örn: 2 ay ihbar süresi kullandı)'}),
        label="Açıklama"
    )
    onay = forms.BooleanField(
        required=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        label="Bu kişinin işten ayrıldığını ve hesabının kapatılacağını onaylıyorum."
    )


class SantiyeRoluForm(forms.ModelForm):
    class Meta:
        model = SantiyeRolu
        fields = [
            'name', 'description', 'can_view_all_defects', 'can_create_defect',
            'can_upload_initial_image', 'can_upload_completed_image',
            'can_approve_defect_to_waiting', 'can_close_defect',
            'can_reject_defect', 'can_manage_team'
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Rol adı giriniz (Örn: Şantiye Şefi)'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Rol açıklaması ve sorumlulukları...'}),
            'can_view_all_defects': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_create_defect': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_upload_initial_image': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_upload_completed_image': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_approve_defect_to_waiting': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_close_defect': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_reject_defect': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_manage_team': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class CimerSikayetEkleForm(KonumAlanlariMixin, forms.ModelForm):
    santiye = forms.ModelChoiceField(
        queryset=Santiye.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_santiye'}),
        label="Şantiye"
    )
    resmi_sure_sonu = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        label="Resmi Cevaplama/Aksiyon Süresi"
    )
    initial_image = MultipleImageField(
        label="CİMER Şikayet Görselleri (Çoklu Seçilebilir)",
        required=True
    )

    class Meta:
        model = CimerSikayet
        fields = ['baslik', 'sikayet_no', 'hak_sahibi', 'telefon', 'detay', 'ada', 'blok', 'daire', 'mahal', 'atanan_usta', 'resmi_sure_sonu']
        widgets = {
            'baslik': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CİMER Başvuru No / Şikayet Konusu'}),
            'sikayet_no': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CİMER Başvuru ID (Örn: 24001234)'}),
            'hak_sahibi': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Hak Sahibi Adı Soyadı'}),
            'telefon': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'İletişim Telefon Numarası'}),
            'detay': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'CİMER şikayet metnini giriniz'}),
            'atanan_usta': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, santiye_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Yalnızca işi yapıp görebilen ustalar; personel (can_view_defects=False) atanamaz.
        usta_qs = User.objects.filter(
            is_active=True,
            userprofile__role__can_upload_completed_image=True,
            userprofile__role__can_view_defects=True,
        )
        if santiye_qs is not None:
            self.fields['santiye'].queryset = santiye_qs
            ids = list(santiye_qs.values_list('id', flat=True))
            usta_qs = santiyelere_gore_filtrele(usta_qs, ids)
            n = santiye_qs.count()
            if n == 1:
                self.fields['santiye'].initial = santiye_qs.first()
            elif n > 1:
                self.fields['santiye'].required = True
        self._konum_kur(santiye_qs)
        # Kurum bildirimi formunda usta alanı yoktur (atamayı admin/şef yapar).
        if 'atanan_usta' in self.fields:
            self.fields['atanan_usta'].queryset = usta_qs
            self.fields['atanan_usta'].label = "Atanacak Taşeron Usta"


class KurumCimerBildirimForm(CimerSikayetEkleForm):
    """TOKİ/UBM yetkilisinin CİMER şikayeti bildirimi (bkz. KurumKusurBildirimForm)."""

    class Meta(CimerSikayetEkleForm.Meta):
        fields = ['baslik', 'sikayet_no', 'hak_sahibi', 'telefon', 'detay',
                  'ada', 'blok', 'daire', 'mahal', 'resmi_sure_sonu']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['initial_image'].required = False
        self.fields['initial_image'].label = "Görseller (varsa — çoklu seçilebilir)"


class TalepAtamaForm(forms.Form):
    """Atama bekleyen kurum bildirimine usta atama. Usta listesi kaydın şantiyesiyle
    sınırlıdır — başka şantiyenin ustası atanamaz (form seviyesinde doğrulanır)."""
    usta = forms.ModelChoiceField(
        queryset=User.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label="Atanacak Usta",
    )

    def __init__(self, *args, santiye=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Yalnızca işi yapıp görebilen ustalar; personel (can_view_defects=False) atanamaz.
        qs = User.objects.filter(
            is_active=True,
            userprofile__role__can_upload_completed_image=True,
            userprofile__role__can_view_defects=True,
        )
        qs = santiyelere_gore_filtrele(qs, [santiye.id] if santiye else [])
        self.fields['usta'].queryset = qs


class TalepRedForm(forms.Form):
    """Kurum bildirimini reddetme. Neden zorunlu — bildiren yetkiliye aynen iletilir."""
    neden = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3,
                                     'placeholder': 'Bildirimin neden reddedildiğini yazınız'}),
        label="Red Nedeni",
    )


class CimerSikayetBaslaForm(forms.Form):
    """1. aşama — İşe başlama (Kusur ikizi): foto/video + zorunlu giriş notu."""
    baslangic_foto = MultipleImageField(
        label="Başlangıç Fotoğrafı (Çoklu Seçilebilir)",
        required=False
    )
    baslangic_video = MultipleVideoField(
        label="Başlangıç Videosu (İsteğe Bağlı)",
        required=False
    )
    giris_notu = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Sahadaki mevcut durumu, yapacağınız işi kısaca yazınız...'}),
        label="Giriş Notu",
        required=True
    )

    def clean(self):
        cleaned = super().clean()
        fotolar = cleaned.get('baslangic_foto') or []
        videolar = cleaned.get('baslangic_video') or []
        if not fotolar and not videolar:
            raise forms.ValidationError("İşe başlamak için en az bir fotoğraf veya video yüklemelisiniz.")
        return cleaned


class CimerSikayetTamamlaForm(forms.Form):
    completed_image = MultipleImageField(
        label="Tamamlanma Fotoğrafı (Çoklu Seçilebilir)",
        required=True
    )
    kapanis_notu = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Yapılan imalatı, kullanılan malzemeyi kısaca yazınız...'}),
        label="Kapanış Notu",
        required=True
    )


class CimerSikayetRedForm(forms.Form):
    rejection_reason = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Lütfen reddedilme gerekçesini yazınız...'}),
        label="Red Gerekçesi",
        required=True
    )


class CimerSikayetKontrolForm(forms.Form):
    kontrol_gorseli = MultipleImageField(
        label="Kontrol Fotoğrafları (Çoklu Seçilebilir)",
        required=True
    )
