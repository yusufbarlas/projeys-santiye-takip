from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from .models import (
    UserProfile, Kusur, KusurGecmisi, SantiyeRolu, Santiye,
    KusurOnarimGorseli, KusurKontrolGorseli, KusurBaslangicKaniti,
    CimerSikayet, CimerSikayetBaslangicKaniti,
    Puantaj, Mola, Bildirim,
    AyrilanPersonel, AtamaSuresi,
    Ada, Blok, Daire, Mahal,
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
            return obj.userprofile.rol_adi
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

class KusurBaslangicKanitiInline(admin.TabularInline):
    model = KusurBaslangicKaniti
    extra = 0

@admin.register(Kusur)
class KusurAdmin(admin.ModelAdmin):
    list_display = ('title', 'santiye', 'ada', 'blok', 'daire', 'mahal', 'status', 'assigned_to', 'created_at')
    list_filter = ('santiye', 'status', 'assigned_to', 'ada')
    search_fields = ('title', 'description', 'ada__ad', 'blok__ad', 'daire__ad', 'mahal__ad')
    autocomplete_fields = ('santiye', 'ada', 'blok', 'daire', 'mahal', 'assigned_to')
    filter_horizontal = ('atanan_ustalar',)  # G9: çoklu usta
    readonly_fields = ('created_at', 'updated_at')
    inlines = [KusurBaslangicKanitiInline, KusurOnarimGorseliInline, KusurKontrolGorseliInline]


@admin.register(Santiye)
class SantiyeAdmin(admin.ModelAdmin):
    list_display = ('name', 'address', 'sefler_str', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'address')
    filter_horizontal = ('sefler',)


class CimerSikayetBaslangicKanitiInline(admin.TabularInline):
    model = CimerSikayetBaslangicKaniti
    extra = 0

@admin.register(CimerSikayet)
class CimerSikayetAdmin(admin.ModelAdmin):
    list_display = ('baslik', 'santiye', 'ada', 'blok', 'daire', 'durum', 'atanan_usta', 'resmi_sure_sonu', 'created_at')
    list_filter = ('santiye', 'durum', 'atanan_usta')
    search_fields = ('baslik', 'sikayet_no', 'hak_sahibi', 'detay')
    autocomplete_fields = ('santiye', 'ada', 'blok', 'daire', 'mahal', 'atanan_usta')
    filter_horizontal = ('atanan_ustalar',)  # G9: çoklu usta
    inlines = [CimerSikayetBaslangicKanitiInline]


# --- KONUM MASTER DATA (yalnızca admin/superuser) ---
class BlokInline(admin.TabularInline):
    model = Blok
    extra = 1


class DaireInline(admin.TabularInline):
    model = Daire
    extra = 1


@admin.register(Ada)
class AdaAdmin(admin.ModelAdmin):
    list_display = ('ad', 'santiye')
    list_filter = ('santiye',)
    search_fields = ('ad', 'santiye__name')
    autocomplete_fields = ('santiye',)
    inlines = [BlokInline]


@admin.register(Blok)
class BlokAdmin(admin.ModelAdmin):
    list_display = ('ad', 'ada', 'get_santiye')
    list_filter = ('ada__santiye',)
    search_fields = ('ad', 'ada__ad', 'ada__santiye__name')
    autocomplete_fields = ('ada',)
    inlines = [DaireInline]

    @admin.display(description='Şantiye')
    def get_santiye(self, obj):
        return obj.ada.santiye


@admin.register(Daire)
class DaireAdmin(admin.ModelAdmin):
    list_display = ('ad', 'blok', 'get_ada')
    list_filter = ('blok__ada__santiye',)
    search_fields = ('ad', 'blok__ad', 'blok__ada__ad')
    autocomplete_fields = ('blok',)

    @admin.display(description='Ada')
    def get_ada(self, obj):
        return obj.blok.ada


@admin.register(Mahal)
class MahalAdmin(admin.ModelAdmin):
    list_display = ('ad', 'santiye')
    list_filter = ('santiye',)
    search_fields = ('ad', 'santiye__name')
    autocomplete_fields = ('santiye',)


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
    list_display = ('name', 'can_view_all_defects', 'can_create_defect', 'can_upload_completed_image', 'can_close_defect', 'can_manage_team', 'can_delete_defect')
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
