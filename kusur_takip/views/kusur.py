# -*- coding: utf-8 -*-
"""Kusur (imalat eksiği) akışı: ekleme, atama, detay, durum geçişleri.

İKİZİ cimer.py'dir: aynı durum akışı, ayrı model. Birinde bir davranış
değiştirirsen diğerinde de karşılığını değiştir."""
from django.shortcuts import get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import DetailView, CreateView
from django.contrib import messages
from django.urls import reverse_lazy
from django.http import HttpResponseForbidden
from ..models import Kusur, KusurGecmisi, KusurOnarimGorseli, KusurKontrolGorseli, KusurIlkGorseli, KusurBaslangicKaniti
from ..forms import KusurEkleForm, KusurBaslaForm, KusurTamamlaForm, KusurRedForm, KusurKontrolForm, GorevAtaForm, EkMedyaForm, KusurDuzenleForm

from .baypas import baypas_edebilir_mi, baypas_gecmis_notu, ek_medya_akisi
from .duzenle import duzenlenebilir_mi, kayit_duzenle_akisi
from .kapsam import KusurEkraniMixin, RoleRequiredMixin, can_access_record, creatable_santiyeler, user_santiye
from .ortak import TekrarUyarisiMixin, _bildir_sonuc, _bildir_yeni_is, _revizyon_baglami, atanan_usta_mi, kayit_sil_akisi, silebilir_mi, tekrar_uyarisi_gerek, usta_yonet_akisi, usta_yonetilebilir_mi


class KusurEkleView(LoginRequiredMixin, RoleRequiredMixin, TekrarUyarisiMixin, CreateView):
    model = Kusur
    form_class = KusurEkleForm
    template_name = 'kusur_ekle.html'
    success_url = reverse_lazy('dashboard')
    required_permission = 'can_create_defect'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['santiye_qs'] = creatable_santiyeler(self.request.user)
        return kwargs

    def form_valid(self, form):
        # G8: aynı konuma daha önce kayıt açılmışsa UYAR, engelleme.
        # Kullanıcı "Yine de kaydet" derse ikinci gönderimde buradan geçer.
        if tekrar_uyarisi_gerek(self, form):
            return self.form_invalid(form)

        form.instance.created_by = self.request.user
        form.instance.status = 'OPEN'
        # Kayıt seçilen şantiyeye (yoksa kullanıcının şantiyesine) bağlanır
        form.instance.santiye = form.cleaned_data.get('santiye') or user_santiye(self.request.user)
        response = super().form_valid(form)

        # Çoklu başlangıç resimlerini kaydet
        files = self.request.FILES.getlist('initial_image')
        for f in files:
            KusurIlkGorseli.objects.create(defect=self.object, image=f, yukleyen=self.request.user)
        
        # İlk log kaydını ekle
        KusurGecmisi.objects.create(
            defect=self.object,
            old_status='OPEN',
            new_status='OPEN',
            changed_by=self.request.user,
            rejection_reason="Kusur kaydı şantiye şefi tarafından oluşturuldu."
        )

        # İlgililere anlık bildirim (yönetici + şef + atanan usta)
        _bildir_yeni_is(self.object, self.request.user)

        messages.success(self.request, "Kusur kaydı başarıyla oluşturuldu ve ustaya atandı.")
        return response


class GorevAtaView(LoginRequiredMixin, RoleRequiredMixin, TekrarUyarisiMixin, CreateView):
    """Admin veya Şantiye Şefi: bir usta/personele doğrudan görev (sorunlu daire) atar.
    Görev bir Kusur olarak açılır ve dashboard'daki sorunlu dairelerde görünür.
    Şef yalnızca kendi şantiye(ler)indeki kişilere atayabilir."""
    model = Kusur
    form_class = GorevAtaForm
    template_name = 'gorev_ata.html'
    success_url = reverse_lazy('dashboard')
    required_permission = 'can_manage_team'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request_user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        # G8: aynı konuma daha önce kayıt açılmışsa UYAR, engelleme (bkz. KusurEkleView).
        if tekrar_uyarisi_gerek(self, form):
            return self.form_invalid(form)

        form.instance.created_by = self.request.user
        form.instance.status = 'OPEN'
        response = super().form_valid(form)  # form.save() şantiyeyi atanan kişiden belirler

        # Varsa ek fotoğrafları kaydet
        for f in self.request.FILES.getlist('initial_image'):
            KusurIlkGorseli.objects.create(defect=self.object, image=f, yukleyen=self.request.user)

        KusurGecmisi.objects.create(
            defect=self.object,
            old_status='OPEN',
            new_status='OPEN',
            changed_by=self.request.user,
            rejection_reason="Görev yönetici tarafından doğrudan atandı."
        )

        # Atanan kişiye + şef(ler)e anlık bildirim
        _bildir_yeni_is(self.object, self.request.user)

        adlar = ", ".join(u.get_full_name() or u.username for u in self.object.atanan_ustalar.all())
        messages.success(self.request, f"Görev oluşturuldu ve şu ustalara atandı: {adlar}. Bildirim gönderildi.")
        return response



class KusurDetailView(LoginRequiredMixin, KusurEkraniMixin, DetailView):
    model = Kusur
    template_name = 'kusur_detay.html'
    context_object_name = 'kusur'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
            
        kusur = self.get_object()
        user = request.user
        profile = user.userprofile
        
        # 0. Şantiye izolasyonu: admin değilse yalnızca kendi şantiyesindeki kaydı görebilir
        if not can_access_record(user, kusur):
            messages.error(request, "Bu kusur kaydını görüntüleme yetkiniz yok.")
            return redirect('dashboard')

        # 1. Şantiye şefi veya tümünü görme yetkisine sahip amirler
        if profile.can_view_all_defects:
            return super().dispatch(request, *args, **kwargs)

        # 2. Kısım şefi (kendi ustalarının kusurlarını görebilir)
        if profile.role and profile.role.name == 'Kısım Şefi':
            if kusur.assigned_to and kusur.assigned_to.userprofile.parent_manager == user:
                return super().dispatch(request, *args, **kwargs)

        # 3. Taşeron usta (kendisine atanan kusurları görebilir) — G9: çoklu usta
        if atanan_usta_mi(kusur, user):
            return super().dispatch(request, *args, **kwargs)

        messages.error(request, "Bu kusur kaydını görüntüleme yetkiniz yok.")
        return redirect('dashboard')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Kronolojik geçmiş
        context['gecmis'] = self.object.history.all().order_index_by_created_at() if hasattr(self.object.history.all(), 'order_index_by_created_at') else self.object.history.all().order_by('created_at')
        
        # Formları ekle
        context['basla_form'] = KusurBaslaForm()
        context['tamamla_form'] = KusurTamamlaForm()
        context['red_form'] = KusurRedForm()
        context['kontrol_form'] = KusurKontrolForm()
        # Güncel tur / önceki turlar ayrımı (red artık medya silmiyor)
        context.update(_revizyon_baglami(self.object))
        # G6: silme butonu — silen görünümle AYNI koşul
        context['silebilir'] = silebilir_mi(self.request.user, self.object)
        # G5: düzenleme butonu — düzenleyen görünümle AYNI koşul
        context['duzenlenebilir'] = duzenlenebilir_mi(self.request.user, self.object)
        # G9: İşe Başla / İşi Bitir butonları atanan TÜM ustalara görünmeli
        # (yalnız temsilciye değil) — durum akışıyla aynı koşul (atanan_usta_mi).
        context['kullanici_atanan_usta'] = atanan_usta_mi(self.object, self.request.user)
        # G11 — baypas butonunun görünürlüğü, görünümün kapısıyla AYNI
        # fonksiyondan gelir. Şablona ayrı bir koşul yazılsaydı ikisi gün gelir
        # ayrışır ve görünen buton 403 verirdi (ya da tersi: gizli ama açık kapı).
        context['baypas_edebilir'] = baypas_edebilir_mi(self.request.user, self.object)
        # G11 Bölüm 6 — ek kanıt formu; aynı yetkiyle görünür.
        context['ek_medya_form'] = EkMedyaForm()
        # G9: "Ustaları Düzenle" butonu — yetkili + açık görevde
        context['usta_yonetebilir'] = usta_yonetilebilir_mi(self.request.user, self.object)
        return context


# Durum Güncelleme Görünümü
@login_required
def kusur_durum_guncelle(request, pk):
    kusur = get_object_or_404(Kusur, pk=pk)
    user = request.user
    profile = user.userprofile

    if request.method != 'POST':
        return redirect('kusur_detay', pk=pk)

    # ŞANTİYE İZOLASYONU — 31 Tem'de bulundu ve ÖLÇÜLDÜ (G11 hazırlığı sırasında).
    #
    # Bu kapı yoktu: detay sayfası can_access_record ile korunuyordu (yukarıda,
    # KusurDetayView) ama durum değiştiren bu görünüm korunmuyordu. Yani kullanıcı
    # ekranda GÖREMEDİĞİ bir kaydı, adresini bilerek POST atıp değiştirebiliyordu.
    # Sınandı: A şantiyesinin şefi, B şantiyesindeki bir kusuru CLOSED yaptı.
    #
    # Alt yetki kontrolleri (aşağıdaki her dal) bunu YAKALAMIYORDU çünkü hepsi
    # "bu kişi bu İŞLEMİ yapabilir mi" sorusunu soruyor, "bu KAYDA erişebilir mi"
    # sorusunu değil. İkisi ayrı sorudur ve ikincisi tek merkezde yaşar
    # (views/kapsam.py — CLAUDE.md'deki en kritik kural).
    if not can_access_record(user, kusur):
        return HttpResponseForbidden("Bu kayda erişim yetkiniz yok.")

    action = request.POST.get('action')
    old_status = kusur.status
    new_status = old_status
    rejection_reason = None
    # Red anında ustanın o turdaki kapanış notu geçmişe kopyalanır (aşağıda).
    kapanis_notu_turu = ''
    revizyon_turu = kusur.revizyon_no

    # 1a. USTANIN İŞE BAŞLAMASI (OPEN -> IN_PROGRESS): giriş notu + foto/video zorunlu
    if action == 'basla':
        if old_status != 'OPEN':
            return HttpResponseForbidden("Bu kusur şu anda başlama aşamasında değil.")
        # G11 — baypas: şef/kısım şefi ustanın YERİNE yapabilir (bkz. baypas.py).
        # Usta yolu ile baypas yolu AYRI: usta "saha işçisiyim" bayrağıyla ve
        # kendisine atanmış olmakla geçer, şef rolündeki baypas yetkisiyle.
        baypas = baypas_edebilir_mi(user, kusur)
        if not baypas:
            if not profile.can_upload_completed_image:
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
            if not atanan_usta_mi(kusur, user):
                return HttpResponseForbidden("Bu kusur size atanmamış.")

        form = KusurBaslaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'IN_PROGRESS'
            kusur.status = new_status
            kusur.giris_notu = form.cleaned_data['giris_notu']
            kusur.save()

            for f in request.FILES.getlist('baslangic_foto'):
                KusurBaslangicKaniti.objects.create(defect=kusur, image=f, yukleyen=user)
            for v in request.FILES.getlist('baslangic_video'):
                KusurBaslangicKaniti.objects.create(defect=kusur, video=v, yukleyen=user)

            if baypas:
                rejection_reason = baypas_gecmis_notu(user, kusur, 'işe başladı')
                messages.success(request, "İşe başlama, ustanın yerine kaydedildi. İşlem geçmişe yazıldı.")
            else:
                messages.success(request, "İşe başlama kaydedildi. İşi bitirince tamamlama fotoğrafı ve kapanış notu ekleyin.")
        else:
            hata = form.non_field_errors() or form.errors.get('giris_notu')
            messages.error(request, hata[0] if hata else "İşe başlamak için giriş notu ve en az bir fotoğraf/video zorunludur.")
            return redirect('kusur_detay', pk=pk)

    # 1b. USTANIN İŞİ TAMAMLAMASI (IN_PROGRESS -> MASTER_CONTROL): bitmiş foto + kapanış notu zorunlu
    elif action == 'complete':
        # İki aşamalı akış: usta önce işe başlamış (IN_PROGRESS) olmalı
        if old_status != 'IN_PROGRESS':
            return HttpResponseForbidden("İşi bitirebilmek için önce 'İşe Başla' adımını tamamlamalısınız.")
        # G11 — baypas yolu (bkz. 'basla' dalındaki açıklama ve baypas.py).
        baypas = baypas_edebilir_mi(user, kusur)
        if not baypas:
            # Kullanıcının completed image yükleme yetkisi var mı ve kusur ona mı atanmış?
            if not profile.can_upload_completed_image:
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
            if not atanan_usta_mi(kusur, user):
                return HttpResponseForbidden("Bu kusur size atanmamış.")

        form = KusurTamamlaForm(request.POST, request.FILES)
        if form.is_valid():
            new_status = 'MASTER_CONTROL'
            kusur.status = new_status
            kusur.kapanis_notu = form.cleaned_data['kapanis_notu']

            # Kanıt foto ve/veya video olabilir; form en az birini garanti eder.
            files = request.FILES.getlist('completed_image')
            videos = request.FILES.getlist('completed_video')
            if files:
                kusur.completed_image = files[0] # Geriye dönük uyumluluk için ilk görseli tamamlanma fotoğrafı olarak kaydet
            kusur.save()

            # Tüm dosyaları KusurOnarimGorseli olarak kaydet (her satır tek medya).
            # revizyon damgası: hangi düzeltme turuna ait olduğu kalıcı olarak yazılır.
            for f in files:
                KusurOnarimGorseli.objects.create(defect=kusur, image=f, revizyon=kusur.revizyon_no, yukleyen=user)
            for v in videos:
                KusurOnarimGorseli.objects.create(defect=kusur, video=v, revizyon=kusur.revizyon_no, yukleyen=user)

            if baypas:
                rejection_reason = baypas_gecmis_notu(user, kusur, 'işi tamamladı')
                messages.success(request, "İş, ustanın yerine tamamlandı olarak işaretlendi ve kontrole gönderildi. İşlem geçmişe yazıldı.")
            else:
                messages.success(request, "İş tamamlandı olarak işaretlendi ve kısım şefi kontrolüne gönderildi.")
        else:
            hata = form.non_field_errors() or form.errors.get('kapanis_notu')
            messages.error(request, hata[0] if hata else "Kapanış notu ve en az bir fotoğraf/video zorunludur.")
            return redirect('kusur_detay', pk=pk)

    # 2. ONAYLAMA İŞLEMLERİ (Kısım Şefi veya Şantiye Şefi)
    elif action == 'approve':
        if old_status == 'MASTER_CONTROL':
            # Sadece o ustanın bağlı olduğu Kısım Şefi onaylayabilir!
            if not profile.role or profile.role.name != 'Kısım Şefi':
                return HttpResponseForbidden("Bu aşamada sadece Kısım Şefi onay verebilir.")
            if kusur.assigned_to.userprofile.parent_manager != user:
                return HttpResponseForbidden("Bu usta size bağlı değil.")
            
            # Kısım şefi kontrol fotoğrafları formu
            form = KusurKontrolForm(request.POST, request.FILES)
            if form.is_valid():
                # Onay görsellerini kaydet
                files = request.FILES.getlist('kontrol_gorseli')
                for f in files:
                    KusurKontrolGorseli.objects.create(defect=kusur, image=f, revizyon=kusur.revizyon_no, yukleyen=user)
                
                new_status = 'AWAITING_APPROVAL'
                kusur.status = new_status
                kusur.save()
                messages.success(request, "İş onaylandı ve Şantiye Şefi onayına gönderildi.")
            else:
                messages.error(request, "En az bir kontrol fotoğrafı yüklenmesi zorunludur.")
                return redirect('kusur_detay', pk=pk)
            
        elif old_status == 'AWAITING_APPROVAL':
            # Şantiye şefinin veya yetkilinin kapatma yetkisi var mı?
            is_authorized = profile.can_close_defect or (profile.role and profile.role.name == 'Şantiye Şefi')
            if not is_authorized:
                return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
            new_status = 'CLOSED'
            kusur.status = new_status
            kusur.approved_by = user
            kusur.save()
            messages.success(request, "Kusur kaydı başarıyla onaylandı ve kapatıldı.")
        else:
            messages.error(request, "Bu aşamada onay işlemi yapılamaz.")

    # 3. REDDETME / REVİZYON İŞLEMLERİ (Kısım Şefi veya Şantiye Şefi)
    elif action == 'reject':
        form = KusurRedForm(request.POST)
        if form.is_valid():
            if old_status == 'MASTER_CONTROL':
                # Sadece bağlı olduğu Kısım Şefi reddedebilir!
                if not profile.role or profile.role.name != 'Kısım Şefi':
                    return HttpResponseForbidden("Bu aşamada sadece Kısım Şefi red işlemi yapabilir.")
                if kusur.assigned_to.userprofile.parent_manager != user:
                    return HttpResponseForbidden("Bu usta size bağlı değil.")
                
                # İki aşamalı akış: iş zaten başlamış olduğundan IN_PROGRESS'e döner
                # (giriş notu + başlangıç kanıtı korunur, usta yalnızca tamamlamayı yineler).
                # HİÇBİR ŞEY SİLİNMEZ: ustanın fotoğrafları, videoları ve kapanış notu
                # o turun kanıtı olarak kalır; yeni tur numarasıyla üstüne yenisi eklenir.
                new_status = 'IN_PROGRESS'
                rejection_reason = form.cleaned_data['rejection_reason']
                kapanis_notu_turu = kusur.kapanis_notu
                kusur.status = new_status
                kusur.revizyon_no += 1
                kusur.save()
                messages.success(request, "İş reddedildi ve ustaya revizyon talebi gönderildi.")


            elif old_status == 'AWAITING_APPROVAL':
                # Şantiye Şefi/Yetkili red yetkisi
                is_authorized = profile.can_close_defect or (profile.role and profile.role.name == 'Şantiye Şefi')
                if not is_authorized:
                    return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok.")
                
                # Kanıtlar korunur (yukarıdaki MASTER_CONTROL dalıyla aynı gerekçe).
                new_status = 'IN_PROGRESS'
                rejection_reason = form.cleaned_data['rejection_reason']
                kapanis_notu_turu = kusur.kapanis_notu
                kusur.status = new_status
                kusur.revizyon_no += 1
                kusur.save()
                messages.success(request, "İş reddedildi ve tekrar düzeltilmesi için ustaya gönderildi.")
            else:
                messages.error(request, "Bu aşamada red işlemi yapılamaz.")
        else:
            messages.error(request, "Red gerekçesi yazılması zorunludur.")
            return redirect('kusur_detay', pk=pk)

    elif action == 'direct_close':
        if old_status != 'MASTER_CONTROL':
            return HttpResponseForbidden("Sadece Kısım Şefi Kontrolündeki kusurlar doğrudan kapatılabilir.")
        
        is_site_manager = profile.role and profile.role.name == 'Şantiye Şefi'
        is_admin = user.is_superuser or user.is_staff
        
        if not (is_site_manager or is_admin):
            return HttpResponseForbidden("Bu işlemi yapmaya yetkiniz yok. Sadece Şantiye Şefi veya Yönetici doğrudan kapatabilir.")
        
        new_status = 'CLOSED'
        kusur.status = new_status
        kusur.approved_by = user
        kusur.save()
        rejection_reason = "İş Şantiye Şefi tarafından doğrudan onaylandı ve kapatıldı."
        messages.success(request, "Kusur kaydı doğrudan onaylandı ve kapatıldı.")

    else:
        return HttpResponseForbidden("Geçersiz işlem.")

    # Durum değiştiyse log kaydı oluştur
    if new_status != old_status:
        KusurGecmisi.objects.create(
            defect=kusur,
            old_status=old_status,
            new_status=new_status,
            changed_by=user,
            rejection_reason=rejection_reason,
            kapanis_notu=kapanis_notu_turu,
            revizyon=revizyon_turu
        )
        # İş kapandıysa, bildirimi yapan kurum yetkilisine olumlu sonuç bildirimi
        if new_status == 'CLOSED':
            _bildir_sonuc(kusur, olumlu=True)

    return redirect('kusur_detay', pk=pk)


@login_required
def kusur_sil(request, pk):
    """G6 — kusur kaydını kalıcı olarak siler (ikizi: cimer_sil).
    Yetki, izolasyon ve dosya temizliği ortak akışta (bkz. ortak.kayit_sil_akisi)."""
    return kayit_sil_akisi(request, get_object_or_404(Kusur, pk=pk), 'dashboard')


@login_required
def kusur_usta_yonet(request, pk):
    """G9 — açık bir kusur görevine sonradan usta ekle/çıkar (ikizi: cimer_usta_yonet).
    Yetki, izolasyon, durum ve temsilci senkronu ortak akışta (bkz. usta_yonet_akisi)."""
    return usta_yonet_akisi(request, get_object_or_404(Kusur, pk=pk), 'dashboard')


@login_required
def kusur_ek_medya(request, pk):
    """G11 Bölüm 6 — kusura durumu değiştirmeden kanıt ekler (ikizi: cimer_ek_medya).
    Yetki, izolasyon ve geçmiş satırı ortak akışta (bkz. baypas.ek_medya_akisi)."""
    return ek_medya_akisi(request, get_object_or_404(Kusur, pk=pk), 'kusur_detay')


@login_required
def kusur_duzenle(request, pk):
    """G5 — açılmış kaydı düzeltir. Yetki, durum kilidi ve geçmiş satırı
    ortak akışta (bkz. duzenle.kayit_duzenle_akisi)."""
    return kayit_duzenle_akisi(
        request, get_object_or_404(Kusur, pk=pk), KusurDuzenleForm, 'kusur_detay')
