# -*- coding: utf-8 -*-
"""CİMER (resmi şikayet) formları ve kurum bildirimi (TOKİ/UBM) talep formları.

İKİZİ kusur.py'dir — aynı akış, ayrı model. Talep atama/red formları da burada
durur çünkü ikisi de kurum bildirimi akışının parçasıdır.
"""
from django import forms
from django.contrib.auth.models import User

from ..models import CimerSikayet, Santiye
from .ortak import (CokluUstaSelect, KonumAlanlariMixin, MultipleImageField,
                    MultipleVideoField, coklu_usta_dogrula, en_az_bir_medya,
                    santiyelere_gore_filtrele, usta_havuzu)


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
    # Görsel zorunlu değil — ikizi KusurEkleForm ile aynı gerekçe.
    initial_image = MultipleImageField(
        label="CİMER Şikayet Görselleri (varsa — çoklu seçilebilir)",
        required=False
    )

    class Meta:
        model = CimerSikayet
        fields = ['baslik', 'sikayet_no', 'hak_sahibi', 'telefon', 'detay', 'ada', 'blok', 'daire', 'mahal', 'atanan_ustalar', 'resmi_sure_sonu']
        widgets = {
            'baslik': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CİMER Başvuru No / Şikayet Konusu'}),
            'sikayet_no': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CİMER Başvuru ID (Örn: 24001234)'}),
            'hak_sahibi': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Hak Sahibi Adı Soyadı'}),
            'telefon': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'İletişim Telefon Numarası'}),
            'detay': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'CİMER şikayet metnini giriniz'}),
            'atanan_ustalar': CokluUstaSelect(),
        }

    def __init__(self, *args, santiye_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        usta_qs = usta_havuzu()
        if santiye_qs is not None:
            self.fields['santiye'].queryset = santiye_qs
            ids = list(santiye_qs.values_list('id', flat=True))
            usta_qs = santiyelere_gore_filtrele(usta_qs, ids)
            # Şantiye HER ZAMAN zorunlu (bkz. KusurEkleForm'daki aynı açıklama).
            self.fields['santiye'].required = True
            if len(ids) == 1:
                self.fields['santiye'].initial = santiye_qs.first()
        self._konum_kur(santiye_qs)
        # Kurum bildirimi formunda usta alanı yoktur (atamayı admin/şef yapar).
        # G9 (KusurEkle ikizi): çoklu usta, OPSİYONEL — usta sonra da atanabilir.
        if 'atanan_ustalar' in self.fields:
            self.fields['atanan_ustalar'].queryset = usta_qs
            self.fields['atanan_ustalar'].required = False
            self.fields['atanan_ustalar'].label = "Atanacak Taşeron Ustalar"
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
        # G9: temsilci usta = seçilenlerin ilki (varsa); M2M ile senkron (bkz. KusurEkleForm).
        ustalar = list(self.cleaned_data.get('atanan_ustalar') or [])
        instance.atanan_usta = ustalar[0] if ustalar else None
        if commit:
            instance.save()
            self.save_m2m()  # atanan_ustalar M2M'ini yaz
        return instance


class KurumCimerBildirimForm(CimerSikayetEkleForm):
    """TOKİ/UBM yetkilisinin CİMER şikayeti bildirimi (bkz. KurumKusurBildirimForm)."""

    class Meta(CimerSikayetEkleForm.Meta):
        fields = ['baslik', 'sikayet_no', 'hak_sahibi', 'telefon', 'detay',
                  'ada', 'blok', 'daire', 'mahal', 'resmi_sure_sonu']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['initial_image'].label = "Görseller (varsa — çoklu seçilebilir)"


class TalepAtamaForm(forms.Form):
    """Atama bekleyen kurum bildirimine usta atama. Usta listesi kaydın şantiyesiyle
    sınırlıdır — başka şantiyenin ustası atanamaz (form seviyesinde doğrulanır).

    G9: birden fazla usta atanabilir (sahaya çift usta gidebilir). Kayıt tek
    şantiyeye bağlı olduğundan şantiye-daraltma JS'ine gerek yoktur; yine de aynı
    kısım şefi kuralı uygulanır (coklu_usta_dogrula)."""
    ustalar = forms.ModelMultipleChoiceField(
        queryset=User.objects.none(),
        widget=CokluUstaSelect(),
        label="Atanacak Ustalar",
    )

    def __init__(self, *args, santiye=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._santiye = santiye
        self.fields['ustalar'].queryset = santiyelere_gore_filtrele(
            usta_havuzu(), [santiye.id] if santiye else [])
        self.fields['ustalar'].label_from_instance = lambda u: u.get_full_name() or u.username

    def clean(self):
        cleaned = super().clean()
        hata = coklu_usta_dogrula(cleaned.get('ustalar'), self._santiye)
        if hata:
            self.add_error('ustalar', hata)
        return cleaned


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
        return en_az_bir_medya(
            super().clean(), 'baslangic_foto', 'baslangic_video',
            "İşe başlamak için en az bir fotoğraf veya video yüklemelisiniz.")


class CimerSikayetTamamlaForm(forms.Form):
    """İkizi KusurTamamlaForm — foto, video ya da ikisi birden."""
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


class CimerSikayetDuzenleForm(CimerSikayetEkleForm):
    """G5 — ikizi KusurDuzenleForm. Gerekçelerin tamamı orada yazılı."""

    class Meta(CimerSikayetEkleForm.Meta):
        # Şikayet no / hak sahibi / telefon / resmi süre BİLEREK düzenlenebilir:
        # yanlış girilmesi en muhtemel alanlar bunlar ve resmi yazışmada kullanılıyor.
        fields = ['baslik', 'sikayet_no', 'hak_sahibi', 'telefon', 'detay',
                  'ada', 'blok', 'daire', 'mahal', 'atanan_ustalar',
                  'resmi_sure_sonu']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop('initial_image', None)
        self.fields['santiye'].disabled = True
        if self.instance and self.instance.pk:
            self.fields['santiye'].initial = self.instance.santiye
