# -*- coding: utf-8 -*-
"""CİMER şikayeti akışı — kusur.py'nin ikizi (bkz. oradaki not)."""
from django.shortcuts import get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, DetailView, CreateView
from django.contrib import messages
from django.urls import reverse_lazy
from django.http import HttpResponseForbidden
from ..models import CimerSikayet, CimerSikayetIlkGorseli, CimerSikayetOnarimGorseli, CimerSikayetKontrolGorseli, CimerSikayetBaslangicKaniti, CimerSikayetGecmisi
from ..forms import CimerSikayetEkleForm, CimerSikayetBaslaForm, CimerSikayetTamamlaForm, CimerSikayetRedForm, CimerSikayetKontrolForm, EkMedyaForm, CimerSikayetDuzenleForm

from .baypas import baypas_edebilir_mi, baypas_gecmis_notu, ek_medya_akisi
from .duzenle import duzenlenebilir_mi, kayit_duzenle_akisi
from .kapsam import KusurEkraniMixin, RoleRequiredMixin, can_access_record, creatable_santiyeler, gorunur_cimerler, user_santiye
from .ortak import CIMER_ARAMA_ALANLARI, TekModelSayfalamaMixin, _arama_temiz_baglantisi, _arama_terimi, _arama_uygula, _bildir_sonuc, _bildir_yeni_is, _revizyon_baglami, atanan_usta_mi, kayit_sil_akisi, silebilir_mi, usta_yonet_akisi, usta_yonetilebilir_mi


class CimerSikayetListView(LoginRequiredMixin, KusurEkraniMixin,
                           TekModelSayfalamaMixin, ListView):
    model = CimerSikayet
    template_name = 'cimer_listesi.html'
    context_object_name = 'sikayetler'

    def get_queryset(self):
        # Rol + şantiye kapsamı tek merkezden (bkz. gorunur_cimerler)
        qs = gorunur_cimerler(self.request.user)
        # Arama DB'de süzer (tek model olduğu için _arama_filtresi'ne gerek yok).
        qs = _arama_uygula(qs, _arama_terimi(self.request), CIMER_ARAMA_ALANLARI)
        # İLK GİREN EN ÜSTTE — panelle aynı kural (bkz. panel.py'deki açıklama).
        # Model varsayılanı ('-created_at') bilerek EZİLİYOR; varsayılanı
        # değiştirmek `.first()` kullanan yerlerin anlamını sessizce ters çevirirdi.
        return qs.order_by('created_at')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['arama'] = _arama_terimi(self.request)
        ctx['arama_temiz'] = _arama_temiz_baglantisi(self.request)
        return ctx


# CİMER Şikayet Bildirimi Ekleme Görünümü
class CimerSikayetEkleView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    model = CimerSikayet
    form_class = CimerSikayetEkleForm
    template_name = 'cimer_ekle.html'
    success_url = reverse_lazy('cimer_listesi')
    required_permission = 'can_create_defect'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['santiye_qs'] = creatable_santiyeler(self.request.user)
        return kwargs

    def form_valid(self, form):
        form.instance.bildiren_sef = self.request.user
        form.instance.durum = 'OPEN'
        # Kayıt seçilen şantiyeye (yoksa kullanıcının şantiyesine) bağlanır
        form.instance.santiye = form.cleaned_data.get('santiye') or user_santiye(self.request.user)
        response = super().form_valid(form)
        
        # Çoklu başlangıç resimlerini kaydet
        files = self.request.FILES.getlist('initial_image')
        for f in files:
            CimerSikayetIlkGorseli.objects.create(defect=self.object, image=f, yukleyen=self.request.user)
        
        # Log kaydı oluştur
        CimerSikayetGecmisi.objects.create(
            defect=self.object,
            old_status='OPEN',
            new_status='OPEN',
            changed_by=self.request.user,
            rejection_reason="CİMER şikayet kaydı sisteme girildi ve ustaya atandı."
        )

        # İlgililere anlık bildirim (yönetici + şef + atanan usta)
        _bildir_yeni_is(self.object, self.request.user)

        messages.success(self.request, "CİMER şikayet kaydı başarıyla oluşturuldu ve ustaya atandı.")
        return response


# CİMER Şikayet Detay Görünümü
class CimerSikayetDetailView(LoginRequiredMixin, KusurEkraniMixin, DetailView):
    model = CimerSikayet
    template_name = 'cimer_detay.html'
    context_object_name = 'sikayet'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        
        sikayet = self.get_object()
        user = request.user
        profile = user.userprofile

        # Şantiye izolasyonu
        if not can_access_record(user, sikayet):
            return HttpResponseForbidden("Bu şikayet kaydını görmeye yetkiniz yok.")

        is_authorized = (
            user.is_superuser or
            user.is_staff or
            profile.can_view_all_defects or
            (profile.role and profile.role.name == 'Şantiye Şefi') or
            (profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta and sikayet.atanan_usta.userprofile.parent_manager == user) or
            atanan_usta_mi(sikayet, user) or
            sikayet.bildiren_sef == user
        )
        if not is_authorized:
            return HttpResponseForbidden("Bu şikayet kaydını görmeye yetkiniz yok.")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['gecmis'] = self.object.history.all().order_by('created_at')
        context['basla_form'] = CimerSikayetBaslaForm()
        context['tamamla_form'] = CimerSikayetTamamlaForm()
        context['red_form'] = CimerSikayetRedForm()
        context['kontrol_form'] = CimerSikayetKontrolForm()
        # Güncel tur / önceki turlar ayrımı (red artık medya silmiyor)
        context.update(_revizyon_baglami(self.object))
        # G6: silme butonu — silen görünümle AYNI koşul
        context['silebilir'] = silebilir_mi(self.request.user, self.object)
        # G5: düzenleme butonu — düzenleyen görünümle AYNI koşul
        context['duzenlenebilir'] = duzenlenebilir_mi(self.request.user, self.object)
        # G9: İşe Başla / İşi Bitir butonları atanan TÜM ustalara görünmeli (ikiz).
        context['kullanici_atanan_usta'] = atanan_usta_mi(self.object, self.request.user)
        # G11 — ikizi kusur.py'deki ile aynı: buton koşulu görünümün kapısıyla
        # aynı fonksiyondan gelir, şablona ikinci bir kural yazılmaz.
        context['baypas_edebilir'] = baypas_edebilir_mi(self.request.user, self.object)
        # G11 Bölüm 6 — ek kanıt formu; aynı yetkiyle görünür.
        context['ek_medya_form'] = EkMedyaForm()
        # G9: "Ustaları Düzenle" butonu — yetkili + açık görevde
        context['usta_yonetebilir'] = usta_yonetilebilir_mi(self.request.user, self.object)
        return context


# CİMER Durum Güncelleme Görünümü
@login_required
def cimer_durum_guncelle(request, pk):
    sikayet = get_object_or_404(CimerSikayet, pk=pk)
    user = request.user
    profile = user.userprofile

    if request.method != 'POST':
        return redirect('cimer_detay', pk=pk)

    # ŞANTİYE İZOLASYONU — ikizi kusur.py'deki ile aynı. Gerekçenin tamamı orada
    # yazılı: bu kapı yoktu, kullanıcı ekranda GÖREMEDİĞİ kaydı POST ile
    # değiştirebiliyordu (31 Tem'de ölçülerek doğrulandı).
    if not can_access_record(user, sikayet):
        return HttpResponseForbidden("Bu kayda erişim yetkiniz yok.")

    action = request.POST.get('action')
    old_status = sikayet.durum
    new_status = old_status
    rejection_reason = None
    # İkizi kusur_durum_guncelle ile aynı: red anında o turun notu geçmişe kopyalanır.
    kapanis_notu_turu = ''
    revizyon_turu = sikayet.revizyon_no

    # 1a. USTANIN İŞE BAŞLAMASI (OPEN -> IN_PROGRESS): giriş notu + foto/video zorunlu
    if action == 'basla':
        if old_status != 'OPEN':
            return HttpResponseForbidden("Bu şikayet şu anda başlama aşamasında değil.")
        # G11 — baypas: ikizi kusur.py'deki ile aynı, kural tek yerde (baypas.py).
        baypas = baypas_edebilir_mi(user, sikayet)
        if not baypas:
            if not profile.role or not profile.role.can_upload_completed_image:
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
            if not atanan_usta_mi(sikayet, user):
                return HttpResponseForbidden("Bu şikayet size atanmamış.")

        form = CimerSikayetBaslaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'IN_PROGRESS'
            sikayet.durum = new_status
            sikayet.giris_notu = form.cleaned_data['giris_notu']
            sikayet.save()

            for f in request.FILES.getlist('baslangic_foto'):
                CimerSikayetBaslangicKaniti.objects.create(defect=sikayet, image=f, yukleyen=user)
            for v in request.FILES.getlist('baslangic_video'):
                CimerSikayetBaslangicKaniti.objects.create(defect=sikayet, video=v, yukleyen=user)

            if baypas:
                rejection_reason = baypas_gecmis_notu(user, sikayet, 'işe başladı')
                messages.success(request, "İşe başlama, ustanın yerine kaydedildi. İşlem geçmişe yazıldı.")
            else:
                messages.success(request, "İşe başlama kaydedildi. İşi bitirince tamamlama fotoğrafı ve kapanış notu ekleyin.")
        else:
            hata = form.non_field_errors() or form.errors.get('giris_notu')
            messages.error(request, hata[0] if hata else "İşe başlamak için giriş notu ve en az bir fotoğraf/video zorunludur.")
            return redirect('cimer_detay', pk=pk)

    # 1b. USTANIN İŞİ TAMAMLAMASI (IN_PROGRESS -> CONTROL): bitmiş foto + kapanış notu zorunlu
    elif action == 'complete':
        if old_status != 'IN_PROGRESS':
            return HttpResponseForbidden("İşi bitirebilmek için önce 'İşe Başla' adımını tamamlamalısınız.")
        # G11 — baypas yolu (bkz. 'basla' dalı ve baypas.py).
        baypas = baypas_edebilir_mi(user, sikayet)
        if not baypas:
            if not profile.role or not profile.role.can_upload_completed_image:
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
            if not atanan_usta_mi(sikayet, user):
                return HttpResponseForbidden("Bu şikayet size atanmamış.")

        form = CimerSikayetTamamlaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'CONTROL'
            sikayet.durum = new_status
            sikayet.kapanis_notu = form.cleaned_data['kapanis_notu']
            sikayet.save()

            # Kanıt foto ve/veya video olabilir; form en az birini garanti eder.
            # revizyon damgası: hangi düzeltme turuna ait olduğu kalıcı olarak yazılır.
            for f in request.FILES.getlist('completed_image'):
                CimerSikayetOnarimGorseli.objects.create(defect=sikayet, image=f, revizyon=sikayet.revizyon_no, yukleyen=user)
            for v in request.FILES.getlist('completed_video'):
                CimerSikayetOnarimGorseli.objects.create(defect=sikayet, video=v, revizyon=sikayet.revizyon_no, yukleyen=user)

            if baypas:
                rejection_reason = baypas_gecmis_notu(user, sikayet, 'işi tamamladı')
                messages.success(request, "İş, ustanın yerine tamamlandı olarak işaretlendi ve kontrole gönderildi. İşlem geçmişe yazıldı.")
            else:
                messages.success(request, "İş tamamlandı olarak işaretlendi ve kontrol için şefe gönderildi.")
        else:
            hata = form.non_field_errors() or form.errors.get('kapanis_notu')
            messages.error(request, hata[0] if hata else "Kapanış notu ve en az bir fotoğraf/video zorunludur.")
            return redirect('cimer_detay', pk=pk)

    # 2. ŞEF ONAY/KONTROLÜ
    elif action == 'approve':
        if old_status == 'CONTROL':
            is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
            is_part_manager = profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta.userprofile.parent_manager == user
            is_admin = user.is_superuser or user.is_staff
            
            if not (is_site_manager or is_part_manager or is_admin):
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")

            form = CimerSikayetKontrolForm(request.POST, request.FILES)
            if form.is_valid():
                files = request.FILES.getlist('kontrol_gorseli')
                for f in files:
                    CimerSikayetKontrolGorseli.objects.create(defect=sikayet, image=f, revizyon=sikayet.revizyon_no, yukleyen=user)

                new_status = 'CLOSED'
                sikayet.durum = new_status
                sikayet.approved_by = user
                sikayet.save()
                messages.success(request, "CİMER şikayeti başarıyla onaylandı ve kapatıldı.")
            else:
                messages.error(request, "Kontrol fotoğrafı yüklenmesi zorunludur.")
                return redirect('cimer_detay', pk=pk)
        else:
            messages.error(request, "Bu aşamada onay işlemi yapılamaz.")

    # 3. REDDETME / REVİZYON İŞLEMLERİ
    elif action == 'reject':
        form = CimerSikayetRedForm(request.POST)
        if form.is_valid():
            if old_status == 'CONTROL':
                is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
                is_part_manager = profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta.userprofile.parent_manager == user
                is_admin = user.is_superuser or user.is_staff

                if not (is_site_manager or is_part_manager or is_admin):
                    return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")

                # HİÇBİR ŞEY SİLİNMEZ (ikizi kusur_durum_guncelle ile aynı gerekçe):
                # ustanın kanıtları ve kapanış notu o turun kaydı olarak kalır.
                new_status = 'IN_PROGRESS'
                rejection_reason = form.cleaned_data['rejection_reason']
                kapanis_notu_turu = sikayet.kapanis_notu
                sikayet.durum = new_status
                sikayet.revizyon_no += 1
                sikayet.save()
                messages.success(request, "CİMER şikayeti reddedildi ve düzeltilmesi için ustaya geri gönderildi.")
            else:
                messages.error(request, "Bu aşamada red işlemi yapılamaz.")
        else:
            messages.error(request, "Red gerekçesi yazılması zorunludur.")
            return redirect('cimer_detay', pk=pk)

    # 4. ŞANTİYE ŞEFİ VEYA ADMİN DOĞRUDAN KAPATMA (Bypass)
    elif action == 'direct_close':
        if old_status not in ['OPEN', 'IN_PROGRESS']:
            return HttpResponseForbidden("Sadece Açık veya Usta İşlemindeki CİMER şikayetleri doğrudan kapatılabilir.")

        is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
        is_admin = user.is_superuser or user.is_staff

        if not (is_site_manager or is_admin):
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok. Sadece Şantiye Şefi veya Yönetici doğrudan kapatabilir.")

        new_status = 'CLOSED'
        sikayet.durum = new_status
        sikayet.approved_by = user
        sikayet.save()
        rejection_reason = "Şikayet Şantiye Şefi tarafından doğrudan onaylandı ve kapatıldı (Bypass)."
        messages.success(request, "CİMER şikayeti doğrudan onaylandı ve kapatıldı.")

    else:
        return HttpResponseForbidden("Geçersiz işlem.")

    # Log kaydı oluştur
    if new_status != old_status:
        CimerSikayetGecmisi.objects.create(
            defect=sikayet,
            old_status=old_status,
            new_status=new_status,
            changed_by=user,
            rejection_reason=rejection_reason,
            kapanis_notu=kapanis_notu_turu,
            revizyon=revizyon_turu
        )
        # İş kapandıysa, bildirimi yapan kurum yetkilisine olumlu sonuç bildirimi
        if new_status == 'CLOSED':
            _bildir_sonuc(sikayet, olumlu=True)

    return redirect('cimer_detay', pk=pk)


# CİMER Şikayet Tutanak Çıktı Görünümü
class CimerSikayetTutanakView(LoginRequiredMixin, DetailView):
    model = CimerSikayet
    template_name = 'cimer_tutanak.html'
    context_object_name = 'sikayet'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        
        sikayet = self.get_object()
        user = request.user
        profile = user.userprofile
        
        # Sadece Çözüldü/Kapatıldı durumundaki şikayetler için tutanak alınabilir!
        if sikayet.durum != 'CLOSED':
            return HttpResponseForbidden("Tutanak çıktısı alabilmek için şikayetin Çözüldü/Kapatıldı durumunda olması gerekir.")

        # Şantiye izolasyonu
        if not can_access_record(user, sikayet):
            return HttpResponseForbidden("Bu şikayetin tutanağını görmeye yetkiniz yok.")

        # Yetki kontrolü
        is_authorized = (
            user.is_superuser or
            user.is_staff or
            profile.can_view_all_defects or
            (profile.role and profile.role.name == 'Şantiye Şefi') or
            (profile.role and profile.role.name == 'Kısım Şefi' and sikayet.atanan_usta and sikayet.atanan_usta.userprofile.parent_manager == user) or
            atanan_usta_mi(sikayet, user) or
            sikayet.bildiren_sef == user
        )
        if not is_authorized:
            return HttpResponseForbidden("Bu şikayetin tutanağını görmeye yetkiniz yok.")
        return super().dispatch(request, *args, **kwargs)


@login_required
def cimer_sil(request, pk):
    """G6 — CİMER şikayetini kalıcı olarak siler (ikizi: kusur_sil).
    Yetki, izolasyon ve dosya temizliği ortak akışta (bkz. ortak.kayit_sil_akisi)."""
    return kayit_sil_akisi(request, get_object_or_404(CimerSikayet, pk=pk), 'cimer_listesi')


@login_required
def cimer_usta_yonet(request, pk):
    """G9 — açık bir CİMER görevine sonradan usta ekle/çıkar (ikizi: kusur_usta_yonet).
    Yetki, izolasyon, durum ve temsilci senkronu ortak akışta (bkz. usta_yonet_akisi)."""
    return usta_yonet_akisi(request, get_object_or_404(CimerSikayet, pk=pk), 'cimer_listesi')


@login_required
def cimer_ek_medya(request, pk):
    """G11 Bölüm 6 — ikizi kusur_ek_medya. Kural tek yerde (baypas.ek_medya_akisi)."""
    return ek_medya_akisi(request, get_object_or_404(CimerSikayet, pk=pk), 'cimer_detay')


@login_required
def cimer_duzenle(request, pk):
    """G5 — açılmış kaydı düzeltir. Yetki, durum kilidi ve geçmiş satırı
    ortak akışta (bkz. duzenle.kayit_duzenle_akisi)."""
    return kayit_duzenle_akisi(
        request, get_object_or_404(CimerSikayet, pk=pk), CimerSikayetDuzenleForm, 'cimer_detay')
