# -*- coding: utf-8 -*-
"""Kontrol paneli ve İş Analizi — verinin özetlendiği iki ekran."""
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, TemplateView
import json
from collections import defaultdict
from django.contrib.auth.models import User
from django.db.models import Min
from ..models import Kusur, KusurGecmisi, Santiye, CimerSikayet, CimerSikayetGecmisi

from .kapsam import KusurEkraniMixin, RoleRequiredMixin, apply_santiye_scope, disa_aktarabilir, gorunur_cimerler, gorunur_kusurlar, is_admin, secilebilir_santiyeler, user_santiye, yalnizca_kendi_isleri
from .ortak import _ada_filtresi, _ada_secenekleri, _arama_filtresi, _arama_temiz_baglantisi, _birlesik_sayfa, _sayfa_baglantisi, _sayfa_no


# Dashboard Görünümü
class DashboardView(LoginRequiredMixin, KusurEkraniMixin, ListView):
    model = Kusur
    template_name = 'dashboard.html'
    context_object_name = 'kusurlar'

    def get_queryset(self):
        user = self.request.user
        # Rol + şantiye kapsamı tek merkezden (bkz. gorunur_kusurlar)
        qs = gorunur_kusurlar(user)
        # Aktif şantiye sekmesi seçiliyse ona daralt
        sel = self.request.GET.get('santiye')
        if sel and sel.isdigit() and secilebilir_santiyeler(user).filter(id=sel).exists():
            qs = qs.filter(santiye_id=sel)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        user = self.request.user

        # 1. Rol + şantiye kapsamı tek merkezden gelir (usta yalnızca kendi işlerini görür)
        kusur_qs = gorunur_kusurlar(user)
        cimer_qs = gorunur_cimerler(user)

        # 1c. Şantiye sekmeleri (?santiye=<id>): admin tümünü, diğerleri yalnızca
        # çalıştıkları şantiyeleri seçebilir. Birden fazla şantiyede çalışan bir usta/şef
        # sekmelerle şantiyeler arasında geçiş yapar.
        secilebilir = secilebilir_santiyeler(user)
        active_santiye_id = 'all'
        sel = self.request.GET.get('santiye')
        if sel and sel.isdigit() and secilebilir.filter(id=sel).exists():
            kusur_qs = kusur_qs.filter(santiye_id=sel)
            cimer_qs = cimer_qs.filter(santiye_id=sel)
            active_santiye_id = sel
        # Sekme şeridi yalnızca birden fazla şantiyede çalışanlara gösterilir
        context['santiye_list'] = secilebilir if secilebilir.count() > 1 else Santiye.objects.none()
        context['active_santiye_id'] = active_santiye_id
        context['is_admin'] = is_admin(user)
        context['current_santiye'] = user_santiye(user)
        # G7: saha çalışanının paneli sadeleşir — metrik kartları, durum/ada
        # filtreleri ve CİMER şeridi gizlenir; kendi işlerinin listesi kalır
        # (bildirimi kaçıran usta işini oradan bulur). Dışa aktarma hem burada
        # hem view'da kapalı — buton gizlemek tek başına koruma değildir.
        context['sade_ekran'] = yalnizca_kendi_isleri(user)
        context['disa_aktarabilir'] = disa_aktarabilir(user)

        # 1d. Dinamik ada listesi (filtre butonları için) — kapsamdaki adalar.
        # Değer ada KİMLİĞİDİR, adı değil (bkz. _ada_secenekleri: aynı adlı
        # adalar farklı şantiyelerde birleşmesin diye).
        context['ada_list'], ada_adlari = _ada_secenekleri(kusur_qs, cimer_qs)

        # 2. Ada Filtresi
        kusur_qs, cimer_qs, ada_filter, ada_adi = _ada_filtresi(
            self.request, kusur_qs, cimer_qs, ada_adlari)
        context['active_ada'] = ada_filter
        # Bağlantı/karşılaştırma değeri kimlik, EKRANDA GÖRÜNEN ise addır.
        # İkisi karıştırılırsa başlıkta ada adı yerine numara basılır — bu hata
        # bu projede bir kez yaşandı (ada serbest metinden FK'ye dönerken).
        context['active_ada_adi'] = ada_adi

        # İstatistik Sayıları normal Kusurlar için (seçilen adaya göre süzülmüş)
        context['total_count'] = kusur_qs.count()
        context['open_count'] = kusur_qs.filter(status='OPEN').count()
        context['master_control_count'] = kusur_qs.filter(status='MASTER_CONTROL').count()
        context['awaiting_approval_count'] = kusur_qs.filter(status='AWAITING_APPROVAL').count()
        context['closed_count'] = kusur_qs.filter(status='CLOSED').count()
        # Kurum bildirimi: henüz ustası atanmamış kayıtlar ("açık iş" sayılmaz, ayrı kart).
        # Reddedilen talepler uç durumdur; İş Arşivi'ne girmez (yapılmış iş değil),
        # panelde kendi filtresiyle görünür.
        context['pending_assign_count'] = (
            kusur_qs.filter(status='PENDING_ASSIGN').count()
            + cimer_qs.filter(durum='PENDING_ASSIGN').count()
        )
        context['talep_red_count'] = (
            kusur_qs.filter(status='TALEP_RED').count()
            + cimer_qs.filter(durum='TALEP_RED').count()
        )

        # 3. Durum Filtresi
        status_filter = self.request.GET.get('status')
        if status_filter in ['PENDING_ASSIGN', 'OPEN', 'MASTER_CONTROL', 'AWAITING_APPROVAL', 'CLOSED', 'TALEP_RED']:
            kusur_qs = kusur_qs.filter(status=status_filter)

            # Cimer durum eşleme
            cimer_status = {
                'MASTER_CONTROL': 'IN_PROGRESS',
                'AWAITING_APPROVAL': 'CONTROL',
                'CLOSED': 'CLOSED',
                'PENDING_ASSIGN': 'PENDING_ASSIGN',
                'TALEP_RED': 'TALEP_RED',
            }.get(status_filter, 'OPEN')

            cimer_qs = cimer_qs.filter(durum=cimer_status)
            context['active_filter'] = status_filter
        else:
            context['active_filter'] = 'all'

        # 4. Arama (?ara=) — DB'de süzer, bkz. _arama_filtresi.
        # Durum filtresinden SONRA, yani üstteki sayaç kartlarından sonra uygulanır:
        # kartlar bilerek kapsamın tamamını gösterir, liste ise süzülür. Durum
        # filtresi de tam olarak böyle davranıyor; arama ondan farklı olmamalı.
        kusur_qs, cimer_qs, arama = _arama_filtresi(self.request, kusur_qs, cimer_qs)
        context['arama'] = arama
        context['arama_temiz'] = _arama_temiz_baglantisi(self.request)

        # Tag and Combine (kapak fotoğrafı + usta için prefetch/select — N+1 önlenir)
        # SAYFALAMA: eskiden kapsamdaki TÜM kusur ve CİMER kayıtları belleğe alınıp
        # Python'da sıralanıyor ve şablonda tek sayfada basılıyordu. 10 bin kayıtlık
        # bir şantiyede her panel açılışı 10 bin nesne demekti.
        # SIRALAMA: panelde İLK GİREN EN ÜSTTE (artan=True). Gerekçe iş akışıdır:
        # kayıtlar girildikleri sırayla takip edilsin, bir iş kısım şefine gidene
        # kadar araya yeni iş girip sırayı bozmasın. Arşiv bunun tersini korur —
        # orada aranan "en son kapanan"dır.
        kalemler, sayfa_no, toplam_kayit, sayfa_sayisi = _birlesik_sayfa(
            kusur_qs.select_related('assigned_to').prefetch_related('ilk_gorseller', 'atanan_ustalar'),
            cimer_qs.select_related('atanan_usta').prefetch_related('ilk_gorseller', 'atanan_ustalar'),
            _sayfa_no(self.request), 'created_at', 'created_at', artan=True)

        cimer_status_map = {
            'PENDING_ASSIGN': 'PENDING_ASSIGN',
            'OPEN': 'OPEN',
            'IN_PROGRESS': 'MASTER_CONTROL',
            'CONTROL': 'AWAITING_APPROVAL',
            'CLOSED': 'CLOSED',
            'TALEP_RED': 'TALEP_RED',
        }
        tum_isler = []
        for nesne, _tarih in kalemler:
            if isinstance(nesne, CimerSikayet):
                nesne.is_cimer = True
                nesne.status = cimer_status_map.get(nesne.durum, 'OPEN')
            else:
                nesne.is_cimer = False
            tum_isler.append(nesne)

        context['tum_isler'] = tum_isler
        context['kusurlar'] = tum_isler  # Geriye dönük uyum için
        context['sayfa_no'] = sayfa_no
        context['sayfa_sayisi'] = sayfa_sayisi
        context['toplam_kayit'] = toplam_kayit
        context['sayfa_baglantisi'] = _sayfa_baglantisi(self.request)
        
        # CİMER Şikayet İstatistikleri (Ada Filtreli ve Genel) — kapsam yine tek merkezden
        cimer_stats_qs = gorunur_cimerler(user)
        # Seçili şantiye sekmesi herkes için geçerli (yalnızca admin için değil).
        if active_santiye_id != 'all':
            cimer_stats_qs = cimer_stats_qs.filter(santiye_id=active_santiye_id)

        # Ada filtresi burada da KİMLİKLE uygulanır; ada adına düşülürse bu
        # sayaç yukarıdaki listeyle çelişir (liste bir şantiyeyi gösterir,
        # sayaç iki şantiyeyi sayar).
        if ada_filter and ada_filter != 'all':
            if ada_filter.isdigit():
                cimer_stats_qs = cimer_stats_qs.filter(ada_id=ada_filter)
            else:
                cimer_stats_qs = cimer_stats_qs.filter(ada__ad=ada_filter)

        context['cimer_total_count'] = cimer_stats_qs.count()
        # "Bekleyen" = sonuçlanmamış (kapatılmamış ve reddedilmemiş)
        context['cimer_pending_count'] = cimer_stats_qs.exclude(durum__in=['CLOSED', 'TALEP_RED']).count()

        return context


# Kusur Bildirimi Ekleme Görünümü

# --- İŞ ANALİZİ VE İSTATİSTİK MODÜLÜ ---

def _ilk_gecis_zamanlari(gecmis_modeli, kayit_qs, durum):
    """kayıt id -> o duruma İLK geçişin zamanı. TEK sorgu.

    Süre hesapları bunu döngü içinde `kayit.history.filter(...)` ile arıyordu;
    `prefetch_related('history')` bunu KURTARMAZ, çünkü önceden çekilmiş bir
    ilişkide `.filter()` çağırmak önbelleği atlayıp yeni sorgu açar. Geçmiş bir
    kez boşuna toplu çekilip sonra kayıt kayıt yeniden sorgulanıyordu.

    DAVRANIŞ BİRLEŞTİRİLDİ: kapanış zamanı sayfanın iki yerinde iki farklı
    şekilde bulunuyordu. Ada bazlı ortalama `order_by('created_at').first()` ile
    İLK 'CLOSED' kaydını alıyordu; trend grafiği ve genel ortalama ise düz
    `.first()` ile — model `ordering = ['-created_at']` olduğu için — SON
    kaydını. Aynı sayfa aynı soruya iki cevap veriyordu. Artık her yerde İLK
    geçiş kullanılır: "iş ne zaman çözüldü"nün cevabı ilk çözümdür. Tek
    kapanışlı normal akışta iki tanım da aynı sonucu verir.
    """
    return dict(
        gecmis_modeli.objects
        .filter(defect__in=kayit_qs, new_status=durum)
        .values('defect_id')
        .annotate(ilk=Min('created_at'))
        .values_list('defect_id', 'ilk')
    )


def _gecen_saat(baslangic, bitis):
    """İki zaman arası saat; geriye giden (bozuk) kayıtlarda 0."""
    return max((bitis - baslangic).total_seconds(), 0) / 3600.0


class IsAnaliziView(LoginRequiredMixin, RoleRequiredMixin, TemplateView):
    template_name = 'is_analizi.html'
    required_permission = 'can_manage_team'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Etkileşimli Filtreler
        ada_filter = self.request.GET.get('ada', 'all')
        timeframe = self.request.GET.get('timeframe', 'all')
        
        user = self.request.user

        # Base querysets — şantiye izolasyonu uygulanmış
        kusur_qs = apply_santiye_scope(Kusur.objects.all(), user)
        cimer_qs = apply_santiye_scope(CimerSikayet.objects.all(), user)

        # Şantiye sekmeleri: admin tümünü, çoklu şantiyedeki şef/usta kendi şantiyelerini seçer
        secilebilir = secilebilir_santiyeler(user)
        active_santiye_id = 'all'
        sel = self.request.GET.get('santiye')
        if sel and sel.isdigit() and secilebilir.filter(id=sel).exists():
            kusur_qs = kusur_qs.filter(santiye_id=sel)
            cimer_qs = cimer_qs.filter(santiye_id=sel)
            active_santiye_id = sel
        context['santiye_list'] = secilebilir if secilebilir.count() > 1 else Santiye.objects.none()
        context['active_santiye_id'] = active_santiye_id
        context['is_admin'] = is_admin(user)
        context['current_santiye'] = user_santiye(user)

        # Bu kapsamdaki adalar (ada filtresi uygulanmadan önce) — dinamik grafikler için.
        # GRUPLAMA ANAHTARI ADA KİMLİĞİDİR, adı değil: aynı adlı adalar farklı
        # şantiyelerde bulunabilir ve ada adına göre gruplanırsa iki ayrı adanın
        # sayıları tek çubukta toplanır (bkz. _ada_secenekleri).
        secenekler, ada_adlari = _ada_secenekleri(kusur_qs, cimer_qs)
        ada_keys = [ada_id for ada_id, _etiket in secenekler]
        ada_labels = [etiket for _id, etiket in secenekler]
        context['ada_list'] = secenekler

        kusur_qs, cimer_qs, ada_filter, ada_adi = _ada_filtresi(
            self.request, kusur_qs, cimer_qs, ada_adlari)
        context['active_ada'] = ada_filter
        context['active_ada_adi'] = ada_adi
            
        # Zaman aralığı filtreleme
        from django.utils import timezone
        from datetime import timedelta
        if timeframe == '30':
            start_date = timezone.now() - timedelta(days=30)
            kusur_qs = kusur_qs.filter(created_at__gte=start_date)
            cimer_qs = cimer_qs.filter(created_at__gte=start_date)
            context['active_timeframe'] = '30'
        elif timeframe == '90':
            start_date = timezone.now() - timedelta(days=90)
            kusur_qs = kusur_qs.filter(created_at__gte=start_date)
            cimer_qs = cimer_qs.filter(created_at__gte=start_date)
            context['active_timeframe'] = '90'
        else:
            context['active_timeframe'] = 'all'

        # ------------------------------------------------------------------
        # VERİ TOPLAMA — sayfanın bütün sayımları ve süre hesapları buradan çıkar.
        #
        # Eskiden her bölüm kendi sorgularını atıyordu: ada başına 12, usta
        # başına 6 `count()` ve üstüne her kayıt için ayrı bir geçmiş sorgusu.
        # Sorgu sayısı ≈ 10 × ada + kapalı kayıt sayısı; 10 bin kayıtlık bir
        # şantiyede ~12.000 sorgu, yani gunicorn zaman aşımı demekti.
        #
        # Şimdi kayıtlar TEK sorguda çekilip gruplama Python'da yapılıyor.
        # Toplam sorgu sabit (~10) ve veri büyüdükçe DEĞİŞMİYOR. Kayıtlar model
        # nesnesi olarak değil `values_list` demetleri olarak geldiği için
        # bellek yükü küçük — bu sayfa zaten tüm kümenin ortalamasını almak
        # zorunda, sayfalanabilir bir liste değil.
        # ------------------------------------------------------------------
        # order_by(): sıralama burada işe yaramaz (hepsi gruplanacak), ama model
        # Meta'sından gelen '-created_at' DB'ye gereksiz bir sıralama yaptırır.
        # G9 NOTU: usta kırılımı TEMSİLCİ ustayı (assigned_to_id/atanan_usta_id)
        # kullanır, M2M'deki ikinci ustaları değil. Bu bilinçli: İş Analizi'nin
        # values_list tabanlı sabit-sorgu tasarımı M2M ile bozulur ve bu ekran
        # zaten bir performans borcudur (bkz. C2 — İş Analizi bellek tavanı).
        # Çoğu iş tek ustadır; çoklu-usta kırılımı o borçla birlikte ele alınacak.
        kusur_kayitlari = list(kusur_qs.order_by().values_list(
            'id', 'assigned_to_id', 'ada_id', 'status',
            'created_at', 'updated_at', 'completed_image'))
        cimer_kayitlari = list(cimer_qs.order_by().values_list(
            'id', 'atanan_usta_id', 'ada_id', 'durum', 'created_at'))

        kusur_mc_zamani = _ilk_gecis_zamanlari(KusurGecmisi, kusur_qs, 'MASTER_CONTROL')
        kusur_kapanis_zamani = _ilk_gecis_zamanlari(KusurGecmisi, kusur_qs, 'CLOSED')
        cimer_kapanis_zamani = _ilk_gecis_zamanlari(CimerSikayetGecmisi, cimer_qs, 'CLOSED')

        # Ada / usta / durum kırılımları ve süre birikimleri — hepsi tek geçişte.
        kusur_ada_sayisi = defaultdict(int)
        cimer_ada_sayisi = defaultdict(int)
        kusur_durum_sayisi = defaultdict(int)
        cimer_durum_sayisi = defaultdict(int)
        ada_kusur_durum = defaultdict(lambda: defaultdict(int))
        ada_cimer_durum = defaultdict(lambda: defaultdict(int))
        usta_kusur_durum = defaultdict(lambda: defaultdict(int))
        usta_cimer_durum = defaultdict(lambda: defaultdict(int))
        usta_sure = defaultdict(lambda: [0.0, 0])   # usta_id -> [toplam saat, adet]
        ada_sure = defaultdict(lambda: [0.0, 0])    # ada KİMLİĞİ -> [toplam saat, adet]

        for kid, usta_id, ada_id, durum, olusma, guncelleme, tamamlama_foto in kusur_kayitlari:
            kusur_ada_sayisi[ada_id] += 1
            kusur_durum_sayisi[durum] += 1
            ada_kusur_durum[ada_id][durum] += 1
            usta_kusur_durum[usta_id][durum] += 1

            # Usta hızı: işin ustadan çıktığı an = usta kontrolüne ilk geçiş.
            # Geçmiş kaydı yoksa tamamlanma fotoğrafı varsa son güncelleme
            # kabul edilir (eski kayıtlar için tolerans). OPEN sayılmaz.
            if durum != 'OPEN':
                bitis = kusur_mc_zamani.get(kid) or (guncelleme if tamamlama_foto else None)
                if bitis:
                    usta_sure[usta_id][0] += _gecen_saat(olusma, bitis)
                    usta_sure[usta_id][1] += 1

            # Ada hızı: yalnızca kapanmış işler.
            if durum == 'CLOSED':
                ada_sure[ada_id][0] += _gecen_saat(
                    olusma, kusur_kapanis_zamani.get(kid, guncelleme))
                ada_sure[ada_id][1] += 1

        for cid, usta_id, ada_id, durum, olusma in cimer_kayitlari:
            cimer_ada_sayisi[ada_id] += 1
            cimer_durum_sayisi[durum] += 1
            ada_cimer_durum[ada_id][durum] += 1
            usta_cimer_durum[usta_id][durum] += 1

        # 1. Ada Bazında Kusur Dağılımı (Yoğunluk) - Normal Kusur ve CİMER Ayrı Veri Setleri
        # ada_labels / ada_keys yukarıda dinamik olarak hesaplandı (bu kapsamdaki gerçek adalar)
        ada_values_defect = [kusur_ada_sayisi[k] for k in ada_keys]
        ada_values_cimer = [cimer_ada_sayisi[k] for k in ada_keys]
        ada_values = [d + c for d, c in zip(ada_values_defect, ada_values_cimer)]

        context['ada_labels'] = json.dumps(ada_labels)
        context['ada_values_defect'] = json.dumps(ada_values_defect)
        context['ada_values_cimer'] = json.dumps(ada_values_cimer)
        context['ada_values'] = json.dumps(ada_values)

        # 2. Usta Sorumluluk, Başarı ve Performansı (Birleşik)
        subcontractors = User.objects.filter(userprofile__role__name='Taşeron Usta').select_related('userprofile')
        usta_names = []
        usta_open = []
        usta_closed = []
        usta_avg_hours = []

        fastest_usta_name = "Yok"
        fastest_usta_time = float('inf')
        slowest_usta_name = "Yok"
        slowest_usta_time = 0.0
        
        leaderboard = []

        for sub in subcontractors:
            name = sub.get_full_name() or sub.username
            usta_names.append(name)

            # Sayımlar yukarıdaki tek geçişten okunuyor (eskiden usta başına 6 sorgu).
            k_durum = usta_kusur_durum[sub.id]
            c_durum = usta_cimer_durum[sub.id]

            def_total = sum(k_durum.values())
            def_open = k_durum['OPEN']
            def_closed = k_durum['CLOSED']

            cim_total = sum(c_durum.values())
            cim_open = c_durum['OPEN'] + c_durum['IN_PROGRESS'] + c_durum['CONTROL']
            cim_closed = c_durum['CLOSED']

            total_assigned = def_total + cim_total
            total_open = def_open + cim_open
            total_closed = def_closed + cim_closed

            usta_open.append(total_open)
            usta_closed.append(total_closed)

            sub_total_hours, sub_completed_count = usta_sure[sub.id]
            avg_h = round(sub_total_hours / sub_completed_count, 1) if sub_completed_count > 0 else 0.0
            usta_avg_hours.append(avg_h)
            
            if sub_completed_count > 0:
                if avg_h < fastest_usta_time:
                    fastest_usta_time = avg_h
                    fastest_usta_name = name
                if avg_h > slowest_usta_time:
                    slowest_usta_time = avg_h
                    slowest_usta_name = name
                    
            completion_rate = round((total_closed / total_assigned * 100), 1) if total_assigned > 0 else 0.0
            leaderboard.append({
                'name': name,
                'total': total_assigned,
                'closed': total_closed,
                'open': total_open,
                'rate': completion_rate,
                'avg_hours': avg_h
            })

        if fastest_usta_time == float('inf'):
            fastest_usta_time = 0.0

        # Liderlik Tablosunu Sırala: Tamamlama oranına göre azalan, ardından çözüm süresine göre artan
        leaderboard.sort(key=lambda x: (-x['rate'], x['avg_hours'] if x['avg_hours'] > 0 else 9999))
        context['leaderboard'] = leaderboard

        context['usta_names'] = json.dumps(usta_names)
        context['usta_open'] = json.dumps(usta_open)
        context['usta_closed'] = json.dumps(usta_closed)
        context['usta_avg_hours'] = json.dumps(usta_avg_hours)
        
        context['fastest_usta_name'] = fastest_usta_name
        context['fastest_usta_time'] = fastest_usta_time
        context['slowest_usta_name'] = slowest_usta_name
        context['slowest_usta_time'] = slowest_usta_time

        # 3. Ada Bazında Çözüm Süresi Kıyaslaması ve Detaylı Analiz (Birleşik)
        ada_analytics = []
        ada_closed_times = []
        
        fastest_ada_name = "Yok"
        fastest_ada_time = float('inf')
        slowest_ada_name = "Yok"
        slowest_ada_time = 0.0

        for key, name in zip(ada_keys, ada_labels):
            # Eskiden ada başına 10 count + kapalı kayıt başına 1 geçmiş sorgusu vardı.
            k_durum = ada_kusur_durum[key]
            c_durum = ada_cimer_durum[key]

            total_c = sum(k_durum.values()) + sum(c_durum.values())
            open_c = k_durum['OPEN'] + c_durum['OPEN']
            master_c = k_durum['MASTER_CONTROL'] + c_durum['IN_PROGRESS']
            awaiting_c = k_durum['AWAITING_APPROVAL'] + c_durum['CONTROL']
            closed_c = k_durum['CLOSED'] + c_durum['CLOSED']

            ada_total_hours, ada_closed_count = ada_sure[key]
            avg_h = round(ada_total_hours / ada_closed_count, 1) if ada_closed_count > 0 else 0.0
            ada_closed_times.append(avg_h)
            
            ada_analytics.append({
                'name': name,
                'total': total_c,
                'open': open_c,
                'master': master_c,
                'awaiting': awaiting_c,
                'closed': closed_c,
                'avg_hours': avg_h
            })

            if ada_closed_count > 0:
                if avg_h < fastest_ada_time:
                    fastest_ada_time = avg_h
                    fastest_ada_name = name
                if avg_h > slowest_ada_time:
                    slowest_ada_time = avg_h
                    slowest_ada_name = name

        if fastest_ada_time == float('inf'):
            fastest_ada_time = 0.0

        context['ada_closed_times'] = json.dumps(ada_closed_times)
        context['ada_analytics'] = ada_analytics
        context['fastest_ada_name'] = fastest_ada_name
        context['fastest_ada_time'] = fastest_ada_time
        context['slowest_ada_name'] = slowest_ada_name
        context['slowest_ada_time'] = slowest_ada_time

        # 4. Zaman İçindeki Kusur Eğilimi (Birleşik)
        created_by_month = defaultdict(int)
        closed_by_month = defaultdict(int)
        total_days = 0.0
        closed_count = 0
        months_set = set()
        
        for kid, _usta, _ada, durum, olusma, guncelleme, _foto in kusur_kayitlari:
            c_month = olusma.strftime('%Y-%m')
            created_by_month[c_month] += 1
            months_set.add(c_month)

            if durum == 'CLOSED':
                closed_time = kusur_kapanis_zamani.get(kid, guncelleme)
                cl_month = closed_time.strftime('%Y-%m')
                closed_by_month[cl_month] += 1
                months_set.add(cl_month)

                total_days += max((closed_time - olusma).total_seconds(), 0) / 86400.0
                closed_count += 1

        for cid, _usta, _ada, durum, olusma in cimer_kayitlari:
            c_month = olusma.strftime('%Y-%m')
            created_by_month[c_month] += 1
            months_set.add(c_month)

            if durum == 'CLOSED':
                # Geçmiş kaydı yoksa oluşma anı: süre 0 çıkar (eski davranış korundu).
                closed_time = cimer_kapanis_zamani.get(cid, olusma)
                cl_month = closed_time.strftime('%Y-%m')
                closed_by_month[cl_month] += 1
                months_set.add(cl_month)

                total_days += max((closed_time - olusma).total_seconds(), 0) / 86400.0
                closed_count += 1

        sorted_months = sorted(list(months_set))
        if not sorted_months:
            from django.utils import timezone
            sorted_months = [timezone.now().strftime('%Y-%m')]
            
        trend_created = [created_by_month[m] for m in sorted_months]
        trend_closed = [closed_by_month[m] for m in sorted_months]
        
        context['trend_months'] = json.dumps(sorted_months)
        context['trend_created'] = json.dumps(trend_created)
        context['trend_closed'] = json.dumps(trend_closed)
        
        # Genel Metrikler (Birleşik ve Filtrelenmiş)
        # Hepsi yukarıdaki tek geçişten; eskiden burada 12 ayrı count() sorgusu vardı.
        kusur_toplam = len(kusur_kayitlari)
        cimer_toplam = len(cimer_kayitlari)
        kusur_acik = kusur_toplam - kusur_durum_sayisi['CLOSED']
        cimer_acik = cimer_toplam - cimer_durum_sayisi['CLOSED']

        context['avg_days'] = round(total_days / closed_count, 1) if closed_count > 0 else 0.0
        context['total_defects'] = kusur_toplam + cimer_toplam
        context['closed_defects'] = kusur_durum_sayisi['CLOSED'] + cimer_durum_sayisi['CLOSED']
        context['open_defects'] = kusur_durum_sayisi['OPEN'] + cimer_durum_sayisi['OPEN']
        context['master_control_defects'] = kusur_durum_sayisi['MASTER_CONTROL'] + cimer_durum_sayisi['IN_PROGRESS']
        context['awaiting_approval_defects'] = kusur_durum_sayisi['AWAITING_APPROVAL'] + cimer_durum_sayisi['CONTROL']
        context['cimer_active_count'] = cimer_acik

        # Proje Sağlık Skoru
        total_issues = kusur_toplam + cimer_toplam

        if total_issues == 0:
            health_score = 100
        else:
            deductions = (kusur_acik * 3) + (cimer_acik * 8)
            health_score = max(100 - deductions, 0)
            
        if health_score >= 90:
            health_label = "Mükemmel (A+)"
            health_color = "#10b981"
        elif health_score >= 75:
            health_label = "İyi (B)"
            health_color = "#34d399"
        elif health_score >= 50:
            health_label = "Orta (C)"
            health_color = "#f59e0b"
        else:
            health_label = "Kritik (D)"
            health_color = "#f43f5e"
            
        context['health_score'] = health_score
        context['health_label'] = health_label
        context['health_color'] = health_color

        # CİMER Başarı Oranı
        cimer_closed_total = cimer_durum_sayisi['CLOSED']
        cimer_total_all = cimer_toplam
        context['cimer_success_rate'] = round((cimer_closed_total / cimer_total_all * 100), 1) if cimer_total_all > 0 else 100.0
        
        return context


# CİMER Şikayet Listesi Görünümü
