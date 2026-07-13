from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from .models import (
    UserProfile, Kusur, KusurGecmisi, SantiyeRolu, Santiye,
    KusurOnarimGorseli, KusurKontrolGorseli,
    CimerSikayet, CimerSikayetGecmisi, Puantaj, Mola, Bildirim,
    AyrilanPersonel, AtamaSuresi,
)

admin.site.site_header = "Şantiye Takip Yönetimi"
admin.site.site_title = "Şantiye Takip"
admin.site.index_title = "Yönetim Paneli"

# UserProfile modelini yerleşik User modeline inline olarak bağlıyoruz
class UserProfileInline(admin.StackedInline):
    model = UserProfile
    fk_name = 'user'
    can_delete = False
    verbose_name_plural = 'Şantiye Rol Bilgisi'
    filter_horizontal = ('santiyeler',)

# Yeni User admin tanımı
class UserAdmin(BaseUserAdmin):
    inlines = (UserProfileInline,)
    list_display = ('username', 'email', 'first_name', 'last_name', 'get_role', 'is_active', 'is_staff')

    def get_role(self, obj):
        try:
            return obj.userprofile.role.name if obj.userprofile.role else "Tanımsız"
        except UserProfile.DoesNotExist:
            return "-"
    get_role.short_description = 'Şantiye Rolü'

# Eski User admin kaydını kaldırıp yeni tanımla tekrar kaydediyoruz
admin.site.unregister(User)
admin.site.register(User, UserAdmin)

class KusurOnarimGorseliInline(admin.TabularInline):
    model = KusurOnarimGorseli
    extra = 1

class KusurKontrolGorseliInline(admin.TabularInline):
    model = KusurKontrolGorseli
    extra = 1

@admin.register(Kusur)
class KusurAdmin(admin.ModelAdmin):
    list_display = ('title', 'santiye', 'ada', 'blok', 'daire_mahal', 'status', 'assigned_to', 'created_at')
    list_filter = ('santiye', 'status', 'assigned_to', 'ada')
    search_fields = ('title', 'description', 'ada', 'blok', 'daire_mahal')
    readonly_fields = ('created_at', 'updated_at')
    inlines = [KusurOnarimGorseliInline, KusurKontrolGorseliInline]


@admin.register(Santiye)
class SantiyeAdmin(admin.ModelAdmin):
    list_display = ('name', 'address', 'sefler_str', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'address')
    filter_horizontal = ('sefler',)


@admin.register(CimerSikayet)
class CimerSikayetAdmin(admin.ModelAdmin):
    list_display = ('baslik', 'santiye', 'ada', 'blok', 'durum', 'atanan_usta', 'resmi_sure_sonu', 'created_at')
    list_filter = ('santiye', 'durum', 'atanan_usta')
    search_fields = ('baslik', 'sikayet_no', 'hak_sahibi', 'detay')


class MolaInline(admin.TabularInline):
    model = Mola
    extra = 0


@admin.register(Puantaj)
class PuantajAdmin(admin.ModelAdmin):
    list_display = ('usta', 'santiye', 'giris', 'cikis', 'calisma_str', 'mola_str', 'durum', 'onaylayan')
    list_filter = ('durum', 'santiye', 'usta')
    search_fields = ('usta__username', 'usta__first_name', 'usta__last_name')
    readonly_fields = ('created_at',)
    inlines = [MolaInline]

@admin.register(KusurGecmisi)
class KusurGecmisiAdmin(admin.ModelAdmin):
    list_display = ('defect', 'old_status', 'new_status', 'changed_by', 'created_at')
    list_filter = ('old_status', 'new_status', 'changed_by')
    readonly_fields = ('created_at',)
@admin.register(SantiyeRolu)
class SantiyeRoluAdmin(admin.ModelAdmin):
    list_display = ('name', 'can_view_all_defects', 'can_create_defect', 'can_upload_completed_image', 'can_close_defect', 'can_manage_team')
    search_fields = ('name', 'description')


@admin.register(Bildirim)
class BildirimAdmin(admin.ModelAdmin):
    list_display = ('alici', 'tur', 'mesaj', 'okundu', 'created_at')
    list_filter = ('tur', 'okundu')
    search_fields = ('mesaj', 'alici__username')
    readonly_fields = ('created_at',)


@admin.register(AtamaSuresi)
class AtamaSuresiAdmin(admin.ModelAdmin):
    list_display = ('user', 'santiye', 'bitis_tarihi', 'doldu', 'bildirildi', 'olusturan')
    list_filter = ('santiye', 'bildirildi')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'santiye__name')

    @admin.display(boolean=True, description='Süresi Doldu')
    def doldu(self, obj):
        return obj.doldu


@admin.register(AyrilanPersonel)
class AyrilanPersonelAdmin(admin.ModelAdmin):
    list_display = ('ad_soyad', 'kullanici_adi', 'telefon', 'rol_adi', 'santiyeler_str', 'neden', 'ayrilma_tarihi', 'islemi_yapan')
    list_filter = ('neden', 'ayrilma_tarihi')
    search_fields = ('ad_soyad', 'kullanici_adi', 'telefon', 'email', 'santiyeler_str')
    readonly_fields = ('ise_giris',)
