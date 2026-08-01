from django.urls import path
from . import views

urlpatterns = [
    # Dashboard / Ana Sayfa
    path('', views.DashboardView.as_view(), name='dashboard'),

    # PWA: manifest, service worker (kök kapsam) ve çevrimdışı sayfası — hepsi herkese açık.
    # O7 (31 Tem): görünümler views/pwa.py'ye taşındı; önbellek süreleri ve gerekçesi orada.
    path('manifest.json', views.manifest_gorunumu, name='manifest'),
    path('sw.js', views.service_worker_gorunumu, name='service_worker'),
    path('offline/', views.cevrimdisi_gorunumu, name='offline'),
    
    # Kimlik Doğrulama (Auth)
    # Deneme sınırlı giriş (bkz. views.SinirliLoginView) — düz LoginView değil.
    path('login/', views.SinirliLoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    
    # Konum cascading (bağımlı dropdown) — Ada→Blok→Daire + Mahal (şantiye kapsamlı JSON)
    path('konum/adalar/', views.adalar_json, name='konum_adalar'),
    path('konum/bloklar/', views.bloklar_json, name='konum_bloklar'),
    path('konum/daireler/', views.daireler_json, name='konum_daireler'),
    path('konum/mahaller/', views.mahaller_json, name='konum_mahaller'),

    # Konum yönetimi (yalnızca yönetici): Ada/Blok/Daire/Mahal ekle-sil
    path('konum-yonetimi/', views.KonumYonetimiView.as_view(), name='konum_yonetimi'),
    path('konum/ada/ekle/', views.ada_ekle, name='ada_ekle'),
    path('konum/ada/<int:pk>/sil/', views.ada_sil, name='ada_sil'),
    path('konum/blok/ekle/', views.blok_ekle, name='blok_ekle'),
    path('konum/blok/<int:pk>/sil/', views.blok_sil, name='blok_sil'),
    path('konum/daire/ekle/', views.daire_ekle, name='daire_ekle'),
    path('konum/daire/<int:pk>/sil/', views.daire_sil, name='daire_sil'),
    path('konum/mahal/ekle/', views.mahal_ekle, name='mahal_ekle'),
    path('konum/mahal/<int:pk>/sil/', views.mahal_sil, name='mahal_sil'),

    # Kusur Yönetim İşlemleri
    path('kusur/ekle/', views.KusurEkleView.as_view(), name='kusur_ekle'),
    path('gorev/ata/', views.GorevAtaView.as_view(), name='gorev_ata'),
    path('kusur/<int:pk>/', views.KusurDetailView.as_view(), name='kusur_detay'),
    path('kusur/<int:pk>/sil/', views.kusur_sil, name='kusur_sil'),
    path('kusur/<int:pk>/guncelle/', views.kusur_durum_guncelle, name='kusur_durum_guncelle'),
    # G11 Bolum 6 — durumu DEGISTIRMEDEN kanit ekleme (ikizi: cimer_ek_medya)
    path('kusur/<int:pk>/ek-kanit/', views.kusur_ek_medya, name='kusur_ek_medya'),
    # G5 — acilmis kaydi duzeltme (yalniz usta ise baslamadan)
    path('kusur/<int:pk>/duzenle/', views.kusur_duzenle, name='kusur_duzenle'),
    path('kusur/<int:pk>/usta-yonet/', views.kusur_usta_yonet, name='kusur_usta_yonet'),

    # Kurum Bildirimi (TOKİ / UBM) — bildir, takip et; atamayı admin/şef yapar
    path('bildirim/kusur/', views.KurumKusurBildirView.as_view(), name='kurum_kusur_bildir'),
    path('bildirim/cimer/', views.KurumCimerBildirView.as_view(), name='kurum_cimer_bildir'),
    path('taleplerim/', views.TaleplerimView.as_view(), name='taleplerim'),
    path('talepler/bekleyen/', views.BekleyenTaleplerView.as_view(), name='bekleyen_talepler'),
    path('talepler/<str:tur>/<int:pk>/ata/', views.talep_ata, name='talep_ata'),
    path('talepler/<str:tur>/<int:pk>/reddet/', views.talep_reddet, name='talep_reddet'),

    # Ekip Yönetim İşlemleri
    path('ekip/', views.EkipListeleView.as_view(), name='ekip_listesi'),
    path('ekip/ekle/', views.EkipEkleView.as_view(), name='ekip_ekle'),
    path('ekip/<int:pk>/duzenle/', views.EkipDuzenleView.as_view(), name='ekip_duzenle'),
    path('ekip/<int:pk>/sil/', views.ekip_sil, name='ekip_sil'),

    # Rol Yönetim İşlemleri
    path('roller/', views.RolListeleView.as_view(), name='rol_listesi'),
    path('roller/ekle/', views.RolEkleView.as_view(), name='rol_ekle'),
    path('roller/<int:pk>/duzenle/', views.RolDuzenleView.as_view(), name='rol_duzenle'),

    # Şantiye Yönetim İşlemleri (Sadece Yönetici)
    path('santiyeler/', views.SantiyeListView.as_view(), name='santiye_listesi'),
    path('santiyeler/ekle/', views.SantiyeEkleView.as_view(), name='santiye_ekle'),
    path('santiyeler/<int:pk>/', views.SantiyeDetayView.as_view(), name='santiye_detay'),
    path('santiyeler/<int:pk>/duzenle/', views.SantiyeDuzenleView.as_view(), name='santiye_duzenle'),
    path('santiyeler/<int:pk>/personel-ata/', views.santiye_personel_ata, name='santiye_personel_ata'),
    path('santiyeler/<int:pk>/personel-cikar/', views.santiye_personel_cikar, name='santiye_personel_cikar'),
    path('santiyeler/<int:pk>/sil/', views.santiye_sil, name='santiye_sil'),
    path('santiyeler/<int:pk>/arsiv-excel/', views.santiye_arsiv_excel, name='santiye_arsiv_excel'),
    path('santiyeler/<int:pk>/arsiv-pdf/', views.santiye_arsiv_pdf, name='santiye_arsiv_pdf'),

    # Atama Süreleri: süre dolunca yönetici onayı (Sadece Yönetici)
    path('atama-sureleri/', views.AtamaSureleriView.as_view(), name='atama_sureleri'),
    path('atama-suresi/<int:pk>/islem/', views.atama_suresi_islem, name='atama_suresi_islem'),

    # Puantaj (Mesai / Mola) İşlemleri
    path('puantaj/', views.PuantajView.as_view(), name='puantaj'),
    path('puantaj/baslat/', views.puantaj_baslat, name='puantaj_baslat'),
    path('puantaj/mola/', views.puantaj_mola, name='puantaj_mola'),
    path('puantaj/devam/', views.puantaj_devam, name='puantaj_devam'),
    path('puantaj/paydos/', views.puantaj_paydos, name='puantaj_paydos'),
    path('puantaj/onay/', views.PuantajOnayListView.as_view(), name='puantaj_onay'),
    path('puantaj/<int:pk>/onayla/', views.puantaj_onayla, name='puantaj_onayla'),
    path('puantaj/<int:pk>/reddet/', views.puantaj_reddet, name='puantaj_reddet'),

    # Dışa Aktarma (Excel/CSV + Yazdırılabilir Rapor)
    path('disa-aktar/kusur.csv', views.kusur_export_csv, name='kusur_export_csv'),
    path('disa-aktar/puantaj.csv', views.puantaj_export_csv, name='puantaj_export_csv'),
    path('rapor/kusur/', views.KusurRaporView.as_view(), name='kusur_rapor'),
    path('rapor/puantaj/', views.PuantajRaporView.as_view(), name='puantaj_rapor'),

    # İş Analizi Rotası
    path('analiz/', views.IsAnaliziView.as_view(), name='is_analizi'),

    # Genel İş Arşivi (tamamlanmış işler)
    path('arsiv/', views.IsArsiviView.as_view(), name='is_arsivi'),
    path('arsiv/yazdir/', views.IsArsiviYazdirView.as_view(), name='is_arsivi_yazdir'),
    path('arsiv/excel/', views.is_arsivi_excel, name='is_arsivi_excel'),
    path('arsiv/pdf/', views.is_arsivi_pdf, name='is_arsivi_pdf'),

    # Personel Durumu: Kim Hangi Şantiyede (Sadece Yönetici)
    path('personel/', views.PersonelDurumView.as_view(), name='personel_durum'),

    # İşten Ayrılan Personel (Sadece Yönetici)
    path('personel/ayrilanlar/', views.AyrilanlarListView.as_view(), name='ayrilanlar'),
    path('personel/<int:pk>/ayril/', views.PersonelAyrilView.as_view(), name='personel_ayril'),
    path('personel/ayrilan/<int:pk>/iade/', views.personel_iade, name='personel_iade'),
    path('personel/ayrilan/<int:pk>/excel/', views.ayrilan_excel, name='ayrilan_excel'),
    path('personel/ayrilan/<int:pk>/pdf/', views.ayrilan_pdf, name='ayrilan_pdf'),
    path('personel/ayrilanlar/excel/', views.ayrilanlar_excel, name='ayrilanlar_excel'),

    # Bildirimler (Uygulama içi 🔔)
    path('bildirimler/', views.BildirimListView.as_view(), name='bildirim_listesi'),
    path('bildirimler/oku/', views.bildirim_tumunu_oku, name='bildirim_tumunu_oku'),
    path('bildirimler/sayi/', views.bildirim_sayisi_json, name='bildirim_sayisi'),
    path('bildirim/<int:pk>/ac/', views.bildirim_ac, name='bildirim_ac'),

    # Web Push abonelik (uygulama kapalıyken bildirim)
    path('push/abone/', views.push_abone_ol, name='push_abone_ol'),
    path('push/iptal/', views.push_abonelik_iptal, name='push_abonelik_iptal'),

    # CİMER Şikayet Yönetim İşlemleri
    path('cimer/', views.CimerSikayetListView.as_view(), name='cimer_listesi'),
    path('cimer/ekle/', views.CimerSikayetEkleView.as_view(), name='cimer_ekle'),
    path('cimer/<int:pk>/', views.CimerSikayetDetailView.as_view(), name='cimer_detay'),
    path('cimer/<int:pk>/sil/', views.cimer_sil, name='cimer_sil'),
    path('cimer/<int:pk>/guncelle/', views.cimer_durum_guncelle, name='cimer_durum_guncelle'),
    path('cimer/<int:pk>/ek-kanit/', views.cimer_ek_medya, name='cimer_ek_medya'),
    path('cimer/<int:pk>/duzenle/', views.cimer_duzenle, name='cimer_duzenle'),
    path('cimer/<int:pk>/usta-yonet/', views.cimer_usta_yonet, name='cimer_usta_yonet'),
    path('cimer/<int:pk>/tutanak/', views.CimerSikayetTutanakView.as_view(), name='cimer_tutanak'),
]
