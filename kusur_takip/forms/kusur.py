# -*- coding: utf-8 -*-
"""Kusur (imalat eksiği) formları: kayıt açma, görev atama, iki aşamalı kanıt akışı.

İKİZİ cimer.py'dir — aynı akış, ayrı model. Birinde bir kural değişirse
diğerinde de karşılığı değişmelidir.
"""
from django import forms
from django.db.models import Q

from ..models import Kusur, Santiye
from .ortak import (CokluUstaSelect, KonumAlanlariMixin, MultipleImageField,
                    MultipleVideoField, coklu_usta_dogrula, en_az_bir_medya,
                    kullanici_santiye_adlari, santiyelere_gore_filtrele, usta_havuzu)


class KusurEkleForm(KonumAlanlariMixin, forms.ModelForm):
    santiye = forms.ModelChoiceField(
        queryset=Santiye.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_santiye'}),
        label="Şantiye"
    )
    # Foto ZORUNLU DEĞİLDİR: kaydı açan admin/şef/kısım şefi masadan bildirim
    # alabilir, elinde görsel olmayabilir. Kanıt zorunluluğu işi YAPAN ustadadır
    # (bkz. KusurBaslaForm / KusurTamamlaForm).
    initial_image = MultipleImageField(
        label="Kusur Fotoğrafları (varsa — çoklu seçilebilir)",
        required=False
    )

    class Meta:
        model = Kusur
        fields = ['title', 'description', 'ada', 'blok', 'daire', 'mahal', 'atanan_ustalar', 'initial_image']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kusur başlığı giriniz'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Kusurun detaylı açıklamasını giriniz'}),
            'atanan_ustalar': CokluUstaSelect(),
        }

    def __init__(self, *args, santiye_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._konum_kur(santiye_qs)
        usta_qs = usta_havuzu()
        if santiye_qs is not None:
            self.fields['santiye'].queryset = santiye_qs
            ids = list(santiye_qs.values_list('id', flat=True))
            usta_qs = santiyelere_gore_filtrele(usta_qs, ids)
            # Şantiye HER ZAMAN zorunludur. Eskiden tek şantiyeli kullanıcıda boş
            # bırakılabiliyordu ve kayıt sessizce kişinin birincil şantiyesine
            # düşüyordu — seçim yapıldığı sanılırken başka şantiyeye kayıt açılabilirdi.
            self.fields['santiye'].required = True
            if len(ids) == 1:
                self.fields['santiye'].initial = santiye_qs.first()
        # Kurum bildirimi formunda usta alanı yoktur (atamayı admin/şef yapar).
        # G9: çoklu usta. KusurEkle'de usta seçimi OPSİYONELDİR — şef kaydı açıp
        # ustayı sonra atayabilir (GorevAta'dan farkı; orada en az bir usta zorunlu).
        if 'atanan_ustalar' in self.fields:
            self.fields['atanan_ustalar'].queryset = usta_qs
            self.fields['atanan_ustalar'].required = False
            self.fields['atanan_ustalar'].label = "Taşeron Ustalar"
            self.fields['atanan_ustalar'].widget.santiye_haritasi = {
                u.id: sorted(u.userprofile.santiye_ids) if getattr(u, 'userprofile', None) else []
                for u in usta_qs
            }

    def clean(self):
        cleaned = super().clean()
        if 'atanan_ustalar' in self.fields:
            hata = coklu_usta_dogrula(cleaned.get('atanan_ustalar'), cleaned.get('santiye'))
            if hata:
                self.add_error('atanan_ustalar', hata)
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        # G9: temsilci usta = seçilenlerin ilki (varsa). Boş bırakılabilir (opsiyonel).
        ustalar = list(self.cleaned_data.get('atanan_ustalar') or [])
        instance.assigned_to = ustalar[0] if ustalar else None
        files = self.cleaned_data.get('initial_image')
        if files and isinstance(files, list):
            instance.initial_image = files[0]
        if commit:
            instance.save()
            self.save_m2m()  # atanan_ustalar M2M'ini yaz
        return instance


class KurumKusurBildirimForm(KusurEkleForm):
    """TOKİ/UBM yetkilisinin sorun bildirimi.
    Farkı: usta seçimi yok — ustayı admin/şef atar."""

    class Meta(KusurEkleForm.Meta):
        fields = ['title', 'description', 'ada', 'blok', 'daire', 'mahal', 'initial_image']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['initial_image'].label = "Fotoğraflar (varsa — çoklu seçilebilir)"


class GorevAtaForm(KonumAlanlariMixin, forms.ModelForm):
    """Admin'in doğrudan bir usta/personele görev (sorunlu daire) ataması için form.
    Görev bir Kusur kaydı olarak açılır; şantiye, atanan kişinin şantiyesinden belirlenir."""
    initial_image = MultipleImageField(
        label="Fotoğraf (varsa — zorunlu değil)",
        required=False
    )
    santiye = forms.ModelChoiceField(
        queryset=Santiye.objects.none(),
        required=True,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_santiye'}),
        label="Şantiye"
    )

    class Meta:
        model = Kusur
        fields = ['title', 'description', 'ada', 'blok', 'daire', 'mahal', 'atanan_ustalar', 'initial_image']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Görev başlığı (Örn: Su kaçağı kontrolü)'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Ne yapılması gerektiğini yazınız (Örn: Daire sakini su kaçağı bildirdi, gidip kontrol et)'}),
            'atanan_ustalar': CokluUstaSelect(),
        }

    def __init__(self, *args, request_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Atanabilir kişiler sahada işi YAPAN ustalardır; şef/denetçi/personel
        # havuzun dışındadır (bkz. ortak.usta_havuzu).
        # Şantiye prefetch'i `usta_havuzu()` içinde tanımlıdır (tek yerde) — bu
        # form seçenek başına hem `santiye_ids` hem `kullanici_santiye_adlari`
        # çağırdığı için ona muhtaçtır; prefetch olmadan bu sayfa 1,758 sn sürüyordu.
        kisiler = (usta_havuzu()
                   .filter(is_superuser=False, is_staff=False)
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
        # Tek şantiyesi olanda seçim hazır gelir; alan yine de zorunludur
        # (boş bırakılıp sessizce başka şantiyeye görev açılmasın).
        if santiyeler.count() == 1:
            self.fields['santiye'].initial = santiyeler.first()
        self._konum_kur(santiyeler)
        # G9: çoklu usta seçimi. En az bir usta zorunlu (clean'de doğrulanır).
        self.fields['atanan_ustalar'].queryset = kisiler
        self.fields['atanan_ustalar'].required = True
        self.fields['atanan_ustalar'].label = "Atanacak Ustalar"
        self.fields['atanan_ustalar'].label_from_instance = self._kisi_etiketi
        # Seçilen şantiyeye göre daraltma için her kişinin şantiye id'leri (JS okur)
        self.fields['atanan_ustalar'].widget.santiye_haritasi = {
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
        ustalar = cleaned.get('atanan_ustalar')
        santiye = cleaned.get('santiye')
        # G9: hepsi aynı şantiyede + aynı kısım şefine bağlı olmalı (tek yerde).
        hata = coklu_usta_dogrula(ustalar, santiye)
        if hata:
            self.add_error('atanan_ustalar', hata)
        return cleaned

    def _hedef_santiye(self, temsilci):
        """Görevin açılacağı şantiye. Alan zorunlu olduğu için normalde seçilendir;
        kalan dallar yalnızca savunma amaçlıdır."""
        if self.cleaned_data.get('santiye'):
            return self.cleaned_data['santiye']
        prof = getattr(temsilci, 'userprofile', None)
        if not prof:
            return None
        if prof.santiye_id:
            return prof.santiye
        return prof.santiyeler.first()

    def save(self, commit=True):
        instance = super().save(commit=False)
        # G9: temsilci usta = seçilenlerin ilki (her zaman M2M içinde; kısım şefi
        # onay/red mantığı bu FK üzerinden çalışır — hepsi aynı kısım şefine bağlı).
        ustalar = list(self.cleaned_data.get('atanan_ustalar') or [])
        instance.assigned_to = ustalar[0] if ustalar else None
        # Şantiye, atanan kişinin bağlı olduğu şantiyeden belirlenir (izolasyon doğru çalışsın)
        instance.santiye = self._hedef_santiye(instance.assigned_to)
        files = self.cleaned_data.get('initial_image')
        if files and isinstance(files, list):
            instance.initial_image = files[0]
        if commit:
            instance.save()
            self.save_m2m()  # atanan_ustalar M2M'ini yaz (ModelForm alanı)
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
        return en_az_bir_medya(
            super().clean(), 'baslangic_foto', 'baslangic_video',
            "İşe başlamak için en az bir fotoğraf veya video yüklemelisiniz.")


class KusurTamamlaForm(forms.Form):
    """2. aşama — İşi bitirme. Kanıt ZORUNLU ama biçimi serbest: foto, video ya
    da ikisi birden. Tek tek zorunlu değildir; `clean` en az birini arar
    (KusurBaslaForm ile aynı kural)."""
    completed_image = MultipleImageField(
        label="Tamamlanma Fotoğrafı (Çoklu Seçilebilir)",
        required=False
    )
    completed_video = MultipleVideoField(
        label="Tamamlanma Videosu (Çoklu Seçilebilir)",
        required=False
    )
    kapanis_notu = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Yapılan imalatı, kullanılan malzemeyi kısaca yazınız...'}),
        label="Kapanış Notu",
        required=True
    )

    def clean(self):
        return en_az_bir_medya(
            super().clean(), 'completed_image', 'completed_video',
            "İşi bitirmek için en az bir fotoğraf veya video yüklemelisiniz.")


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


class KusurDuzenleForm(KusurEkleForm):
    """G5 — açılmış kaydı düzeltme. `KusurEkleForm`'dan türer, iki farkla:

    ① **Şantiye DEĞİŞTİRİLEMEZ.** Kaydı başka şantiyeye taşımak izolasyon
       sınırını aşmaktır: kayıt, onu göremeyecek kişilerin eline geçer ya da
       tam tersi. Düzeltme ihtiyacı "yanlış daireye yazdım"dır, "yanlış
       şantiyeye yazdım" değil — o durumda kayıt silinip yeniden açılır.

       Koruma İKİ KATMANLI ve asıl katman göründüğü yerde değil:
         · `santiye` `Meta.fields` içinde DEĞİL (formda ayrıca tanımlı bir
           alan, konum/usta süzmek için) → `save()` onu instance'a hiç
           YAZMAZ. Gerçek koruma budur.
         · `disabled = True` ikinci katman: alan POST verisini yok sayar,
           ekranda da kilitli görünür. Biri gün gelip `santiye`'yi
           `Meta.fields`'a eklerse tek kalan koruma bu olur.
    ② **Fotoğraf alanı yok.** Kanıt eklemek artık G11 Bölüm 6'nın işi
       (`ek_medya_akisi`) ve orası yükleyeni de yazıyor. Buraya ikinci bir
       yükleme yolu koymak `yukleyen` zincirini delerdi.
    """

    class Meta(KusurEkleForm.Meta):
        fields = ['title', 'description', 'ada', 'blok', 'daire', 'mahal',
                  'atanan_ustalar']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # `initial_image` SINIF alanı olduğu için Meta'dan çıkarmak yetmez.
        self.fields.pop('initial_image', None)
        self.fields['santiye'].disabled = True
        if self.instance and self.instance.pk:
            self.fields['santiye'].initial = self.instance.santiye
