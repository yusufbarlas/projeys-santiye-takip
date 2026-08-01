# -*- coding: utf-8 -*-
"""Şantiye ve rol (yetki) formları — yönetim tarafı.

Yetkiler koda sabit yazılmaz, `SantiyeRolu` üzerinde boolean alanlardır ve bu
formdan düzenlenir; bu yüzden yetki kontrolü rol ADINA göre değil, alanına
göre yazılır.
"""
from django import forms
from django.contrib.auth.models import User

from ..gorsel import kucult, BOYUT_KAPAK
from ..models import Santiye, SantiyeRolu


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


class SantiyeRoluForm(forms.ModelForm):
    class Meta:
        model = SantiyeRolu
        fields = [
            'name', 'description', 'can_view_all_defects', 'can_create_defect',
            'can_upload_initial_image', 'can_upload_completed_image',
            'can_approve_defect_to_waiting', 'can_close_defect',
            'can_reject_defect', 'can_manage_team', 'can_delete_defect',
            'can_edit_defect', 'usta_yerine_tamamlayip_kapatabilir',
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
            'can_delete_defect': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'can_edit_defect': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'usta_yerine_tamamlayip_kapatabilir': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
