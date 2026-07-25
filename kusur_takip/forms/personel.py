# -*- coding: utf-8 -*-
"""Ekip (personel) formları: kişi ekleme/düzenleme ve işten ayrılma arşivi.

Personel SİLİNMEZ, ayrılır — hesap kapanır, iş geçmişi korunur (bkz.
PersonelAyrilForm ve models.AyrilanPersonel).
"""
from django import forms
from django.contrib.auth.models import User

from ..gorsel import kucult, BOYUT_PROFIL
from ..models import AyrilanPersonel, Santiye, SantiyeRolu, UserProfile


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
        label="Başlangıç Parolası"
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
    # Parola sıfırlama OPSİYONELDİR: boş bırakılırsa mevcut şifre korunur, yalnız
    # bilgiler güncellenir. Doldurulursa ESKİ ŞİFRE SORULMADAN yenisi yazılır —
    # bunu yapan admin/şantiye şefidir (kişinin kendisi değil), usta şifresini
    # unuttuğunda sıfırlayabilmek için. Yetki view'da (can_manage_team) + kapsam
    # (yalnız kendi şantiyesindeki kişiler) ile sınırlanır.
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control', 'autocomplete': 'new-password',
            'placeholder': 'Boş bırakırsanız şifre değişmez'}),
        label="Yeni Parola (sıfırlama)",
        help_text="Kişi şifresini unuttuysa buraya yeni bir şifre yazın; eski şifre sorulmaz. "
                  "Boş bırakırsanız mevcut şifre korunur.",
    )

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

    def clean_password(self):
        yeni = self.cleaned_data.get('password') or ''
        if yeni and len(yeni) < 6:
            raise forms.ValidationError("Yeni parola en az 6 karakter olmalı.")
        return yeni

    def save(self, commit=True):
        user = super().save(commit=False)
        yeni_sifre = self.cleaned_data.get('password')
        if yeni_sifre:
            user.set_password(yeni_sifre)  # eski şifre sorulmaz — yönetici sıfırlaması
        if commit:
            user.save()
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
