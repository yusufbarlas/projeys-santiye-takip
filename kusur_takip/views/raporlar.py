# -*- coding: utf-8 -*-
"""Dışa aktarma (Excel/CSV/PDF) ve İş Arşivi.

DİKKAT: dışa aktarım kümenin TAMAMINI verir, sayfalanmaz — eksik rapor indiren
kullanıcı bunu fark etmez."""
from django.shortcuts import redirect
import csv
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse, HttpResponseForbidden
from django.views.generic import ListView, TemplateView
from django.contrib.auth.models import User
from django.db.models import Q
from django.utils import timezone
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer
from ..models import Kusur, Santiye, Puantaj, CimerSikayet
from ..export import xlsx_response, pdf_response, pdf_stilleri, pdf_tablosu, ozet_kartlari, imza_alani, pdf_gorsel_izgarasi

from .kapsam import DisaAktarimMixin, KusurEkraniMixin, apply_santiye_scope, disa_aktarabilir, gorunur_cimerler, gorunur_kusurlar, is_admin, kusur_ekranlari_gorur, secilebilir_santiyeler
from .ortak import GORSEL_ILISKILERI, _ada_secenekleri, _arama_filtresi, _arama_temiz_baglantisi, _arama_terimi, _birlesik_sayfa, _gorsel_kaynaklari, _sayfa_baglantisi, _sayfa_no, _tarih_ayikla, usta_adlari


# --- DIŞA AKTARMA (EXCEL/CSV + YAZDIRILABİLİR PDF RAPORU) ---

def _csv_response(filename, header, rows):
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    resp.write('﻿')  # Excel'in Türkçe karakterleri doğru açması için BOM
    w = csv.writer(resp, delimiter=';')
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    return resp


def _puantaj_scope(request):
    """Puantaj kapsamı: şef/admin şantiyesindekiler, usta kendi kayıtları."""
    user = request.user
    if is_admin(user) or getattr(user.userprofile, 'can_manage_team', False):
        qs = apply_santiye_scope(Puantaj.objects.all(), user)
    else:
        qs = Puantaj.objects.filter(usta=user)
    return qs.select_related('usta', 'santiye').exclude(durum='ACTIVE').order_by('-giris')


@login_required
def kusur_export_csv(request):
    if not kusur_ekranlari_gorur(request.user):
        return redirect('puantaj')
    # G7: saha çalışanı hiç dışa aktaramaz — buton gizli olsa da adres yazılabilir
    if not disa_aktarabilir(request.user):
        return HttpResponseForbidden("Dışa aktarma yetkiniz bulunmuyor.")
    # Rol kapsamı şart: usta, panelde göremediği işleri dosya olarak da indirememeli
    qs = gorunur_kusurlar(
        request.user, Kusur.objects.select_related('santiye', 'ada', 'blok', 'daire', 'mahal')
        .prefetch_related('atanan_ustalar')
    ).order_by('-created_at')
    rows = [[
        k.title, k.santiye.name if k.santiye else '', k.ada.ad, k.blok.ad, f"{k.daire.ad} / {k.mahal.ad}",
        # G9: bir kayda birden fazla usta atanabilir; atanmamışsa 'Atanmadı'
        usta_adlari(k),
        k.get_status_display(), k.created_at.strftime('%d.%m.%Y %H:%M'),
    ] for k in qs]
    return _csv_response('kusurlar.csv',
                         ['Başlık', 'Şantiye', 'Ada', 'Blok', 'Daire/Mahal', 'Atanan Usta', 'Durum', 'Oluşturulma'],
                         rows)


@login_required
def puantaj_export_csv(request):
    qs = _puantaj_scope(request)
    rows = [[
        (p.usta.get_full_name() or p.usta.username),
        p.santiye.name if p.santiye else '',
        p.giris.strftime('%d.%m.%Y'),
        p.giris.strftime('%H:%M'),
        p.cikis.strftime('%H:%M') if p.cikis else '-',
        p.calisma_str, p.mola_str, p.get_durum_display(),
    ] for p in qs]
    return _csv_response('puantaj.csv',
                         ['Usta', 'Şantiye', 'Tarih', 'Giriş', 'Çıkış', 'Çalışma', 'Mola', 'Durum'],
                         rows)


# DİKKAT: DisaAktarimMixin, KusurEkraniMixin'den ÖNCE gelmeli. İkisi de
# UserPassesTestMixin'dir ve Django yalnızca MRO'daki İLK test_func'ı çalıştırır —
# sıra ters olsaydı dışa aktarma denetimi hiç çalışmaz, usta rapor ekranını
# açabilirdi. Bu sessiz bir hataydı, testle yakalandı (tests/test_usta_ekrani.py).
class KusurRaporView(LoginRequiredMixin, DisaAktarimMixin, ListView):
    """Yazdırılabilir (PDF olarak kaydedilebilir) kusur raporu."""
    template_name = 'rapor_kusur.html'
    context_object_name = 'kusurlar'

    def get_queryset(self):
        # Rol kapsamı şart: usta yalnızca kendi işlerini yazdırabilir
        return gorunur_kusurlar(
            self.request.user, Kusur.objects.select_related('santiye').prefetch_related('atanan_ustalar')
        ).order_by('-created_at')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['now'] = timezone.now()
        return ctx


class PuantajRaporView(LoginRequiredMixin, ListView):
    """Yazdırılabilir puantaj raporu."""
    template_name = 'rapor_puantaj.html'
    context_object_name = 'puantajlar'

    def get_queryset(self):
        return _puantaj_scope(self.request)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['now'] = timezone.now()
        return ctx


# --- GENEL İŞ ARŞİVİ (TAMAMLANMIŞ İŞLER) ---

def _arsiv_filtreleri(request, ada_haric=False):
    """Arşiv ekranının ortak kapsamı ve filtreleri.
    Kapsam: admin tümünü, şef kendi şantiyelerini, usta kendi işlerini görür.

    `ada_haric=True` ada filtresini ATLAR — ada açılır listesini kurarken
    kullanılır. Liste ada filtresi uygulanmış kümeden türetilseydi, kullanıcı
    bir ada seçtiği anda listede yalnız o ada kalır ve başka adaya geçemezdi.
    """
    user = request.user

    # Rol + şantiye kapsamı tek merkezden; arşiv yalnızca tamamlanmış işleri gösterir
    kusur_qs = gorunur_kusurlar(user, Kusur.objects.filter(status='CLOSED'))
    cimer_qs = gorunur_cimerler(user, CimerSikayet.objects.filter(durum='CLOSED'))

    secilebilir = secilebilir_santiyeler(user)
    f = {
        'santiye': request.GET.get('santiye', ''),
        'ada': request.GET.get('ada', ''),
        'usta': request.GET.get('usta', ''),
        'tur': request.GET.get('tur', ''),
        'bas': request.GET.get('bas', ''),
        'bit': request.GET.get('bit', ''),
        'ara': _arama_terimi(request),
    }

    if f['santiye'].isdigit() and secilebilir.filter(id=f['santiye']).exists():
        kusur_qs = kusur_qs.filter(santiye_id=f['santiye'])
        cimer_qs = cimer_qs.filter(santiye_id=f['santiye'])
    if f['ada'] and not ada_haric:
        # Ada KİMLİĞİ ile süzülür: aynı adlı adalar farklı şantiyelerde
        # bulunabilir ve ada adına göre süzmek onları birleştirir
        # (bkz. _ada_secenekleri). Sayısal olmayan değer eski kaydedilmiş
        # bağlantılardan gelir; o yol çalışmaya devam eder.
        if f['ada'].isdigit():
            kusur_qs = kusur_qs.filter(ada_id=f['ada'])
            cimer_qs = cimer_qs.filter(ada_id=f['ada'])
        else:
            kusur_qs = kusur_qs.filter(ada__ad=f['ada'])
            cimer_qs = cimer_qs.filter(ada__ad=f['ada'])
    if f['usta'].isdigit():
        # G9: usta filtresi M2M üzerinden — temsilci olmasa da atananlardan biriyse
        # eşleşir. M2M join satır çoğaltır → distinct() (aşağıda order_by ile birlikte).
        kusur_qs = kusur_qs.filter(atanan_ustalar=f['usta']).distinct()
        cimer_qs = cimer_qs.filter(atanan_ustalar=f['usta']).distinct()

    bas = _tarih_ayikla(f['bas'])
    bit = _tarih_ayikla(f['bit'])
    if bas:
        kusur_qs = kusur_qs.filter(updated_at__date__gte=bas)
        cimer_qs = cimer_qs.filter(created_at__date__gte=bas)
    if bit:
        kusur_qs = kusur_qs.filter(updated_at__date__lte=bit)
        cimer_qs = cimer_qs.filter(created_at__date__lte=bit)

    if f['tur'] == 'KUSUR':
        cimer_qs = cimer_qs.none()
    elif f['tur'] == 'CIMER':
        kusur_qs = kusur_qs.none()

    # Arama diğer filtrelerle AYNI yerde uygulanır; böylece ekran, yazdırma,
    # Excel ve PDF hepsi aynı kümeyi görür. Kullanıcının arayıp sonra "Excel"e
    # bastığında aradığından fazlasını indirmesi şaşırtıcı olurdu.
    kusur_qs, cimer_qs, _terim = _arama_filtresi(request, kusur_qs, cimer_qs)

    kusur_qs = kusur_qs.select_related('santiye', 'approved_by').prefetch_related('atanan_ustalar').order_by('-updated_at')
    cimer_qs = cimer_qs.select_related('santiye', 'approved_by').prefetch_related('atanan_ustalar').order_by('-created_at')
    return kusur_qs, cimer_qs, f, secilebilir


def _arsiv_kalemi_kusur(k):
    return {
        'tur': 'Kusur',
        'baslik': k.title,
        'santiye': k.santiye.name if k.santiye else '—',
        'ada': k.ada.ad,
        'konum': k.location,
        'yapan': usta_adlari(k, bos='—'),
        'onaylayan': (k.approved_by.get_full_name() or k.approved_by.username) if k.approved_by else '—',
        'acilis': k.created_at,
        'kapanis': k.updated_at,
        'aciklama': k.description,
        'obj': k,
    }


def _arsiv_kalemi_cimer(c):
    return {
        'tur': 'CİMER',
        'baslik': c.baslik,
        'santiye': c.santiye.name if c.santiye else '—',
        'ada': c.ada.ad,
        'konum': c.location,
        'yapan': usta_adlari(c, bos='—'),
        'onaylayan': (c.approved_by.get_full_name() or c.approved_by.username) if c.approved_by else '—',
        'acilis': c.created_at,
        'kapanis': c.created_at,
        'aciklama': c.detay,
        'obj': c,
    }


def _arsiv_kalemleri(kusur_qs, cimer_qs):
    """Kusur ve CİMER kayıtlarını ortak bir listede birleştirir (tarihe göre).

    SAYFALANMAZ — çağıranı Excel/PDF dışa aktarımı ve yazdırma ekranıdır, hepsi
    kümenin TAMAMINI ister. Ekranda listeleme için `_birlesik_sayfa` kullanılır.
    """
    kalemler = ([_arsiv_kalemi_kusur(k) for k in kusur_qs]
                + [_arsiv_kalemi_cimer(c) for c in cimer_qs])
    kalemler.sort(key=lambda x: x['kapanis'], reverse=True)
    return kalemler


class IsArsiviView(LoginRequiredMixin, KusurEkraniMixin, TemplateView):
    """Tamamlanmış işlerin arşivi: kapatılmış kusurlar + çözülmüş CİMER şikayetleri."""
    template_name = 'is_arsivi.html'

    #: Yazdırma sürümü bunu False yapar — kâğıda basılan liste bölünmemeli.
    sayfalanir = True

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        kusur_qs, cimer_qs, f, secilebilir = _arsiv_filtreleri(self.request)

        if self.sayfalanir:
            sayfa_kalemleri, sayfa_no, toplam, sayfa_sayisi = _birlesik_sayfa(
                kusur_qs, cimer_qs, _sayfa_no(self.request), 'updated_at', 'created_at')
            kalemler = [
                _arsiv_kalemi_kusur(n) if isinstance(n, Kusur) else _arsiv_kalemi_cimer(n)
                for n, _tarih in sayfa_kalemleri
            ]
            ctx['sayfa_no'] = sayfa_no
            ctx['sayfa_sayisi'] = sayfa_sayisi
            ctx['toplam_kayit'] = toplam
            ctx['sayfa_baglantisi'] = _sayfa_baglantisi(self.request)
        else:
            kalemler = _arsiv_kalemleri(kusur_qs, cimer_qs)
            toplam = len(kalemler)

        ctx['kalemler'] = kalemler
        # SAYAÇLAR VE FİLTRE LİSTELERİ KÜMENİN TAMAMINDAN gelir, sayfadan değil.
        # Sayfadan hesaplanırsa kullanıcı "3 kayıt" görür ama arşivde 3.000 vardır;
        # ada/usta açılır listeleri de yalnızca o sayfadakileri gösterirdi, yani
        # filtreyle ulaşılabilir veri sayfaya göre değişirdi.
        ctx['toplam'] = toplam
        ctx['kusur_sayisi'] = kusur_qs.count()
        ctx['cimer_sayisi'] = cimer_qs.count()
        ctx['filtre'] = f
        ctx['santiye_list'] = secilebilir
        # (id, etiket) çiftleri — filtre ada kimliğiyle çalışır (bkz. _ada_secenekleri).
        # Kapsam: filtre UYGULANMIŞ queryset'ten değil, ada filtresiz kümeden
        # türetilmeli ki kullanıcı bir ada seçtikten sonra diğerlerine geçebilsin.
        ada_kusur_qs, ada_cimer_qs, _f2, _s2 = _arsiv_filtreleri(self.request, ada_haric=True)
        ctx['ada_list'] = _ada_secenekleri(ada_kusur_qs, ada_cimer_qs)[0]
        # Filtre listesi: arşivde işi görünen kişiler
        ctx['usta_list'] = sorted(
            User.objects.filter(
                Q(assigned_kusurlar__in=kusur_qs) | Q(assigned_cimer_sikayetleri__in=cimer_qs)
            ).distinct(),
            key=lambda u: (u.get_full_name() or u.username),
        )
        ctx['arama'] = f['ara']
        ctx['arama_temiz'] = _arama_temiz_baglantisi(self.request)
        ctx['sorgu'] = self.request.GET.urlencode()
        ctx['now'] = timezone.now()
        # G7: dışa aktarma butonları saha çalışanına gösterilmez
        ctx['disa_aktarabilir'] = disa_aktarabilir(self.request.user)
        return ctx


class IsArsiviYazdirView(DisaAktarimMixin, IsArsiviView):
    """Arşivin yazdırılabilir (temiz) sürümü. Kâğıda TÜM kayıtlar basılır."""
    template_name = 'is_arsivi_yazdir.html'
    sayfalanir = False


@login_required
def is_arsivi_excel(request):
    if not kusur_ekranlari_gorur(request.user):
        return redirect('puantaj')
    if not disa_aktarabilir(request.user):
        return HttpResponseForbidden("Dışa aktarma yetkiniz bulunmuyor.")
    kusur_qs, cimer_qs, f, _ = _arsiv_filtreleri(request)
    kalemler = _arsiv_kalemleri(kusur_qs, cimer_qs)
    satirlar = [[
        k['tur'], k['baslik'], k['santiye'], k['ada'], k['konum'], k['yapan'], k['onaylayan'],
        k['acilis'].strftime('%d.%m.%Y'), k['kapanis'].strftime('%d.%m.%Y'), k['aciklama'],
    ] for k in kalemler]

    return xlsx_response('is_arsivi.xlsx', [
        ('İş Arşivi',
         ['Tür', 'Başlık', 'Şantiye', 'Ada', 'Konum', 'İşi Yapan', 'Onaylayan', 'Açılış', 'Kapanış', 'Açıklama'],
         satirlar),
    ])


#: Arşiv PDF'ine fotoğraf gömülen en fazla kayıt sayısı.
#:
#: Sınır dosya boyutu içindir, estetik için değil: her kaydın 3-4 fotoğrafı var
#: ve 500 kayıtlık bir arşiv yüzlerce MB'lık, açılamayan bir PDF üretir. Sınır
#: aşıldığında fotoğraflar SESSİZCE atlanmaz — PDF'in başına neden atlandığını
#: ve ne yapılacağını söyleyen bir not düşülür.
ARSIV_PDF_FOTOGRAF_SINIRI = 50


def _arsiv_fotograf_bolumu(kalemler, s):
    """Arşiv PDF'inin sonuna eklenen 'Kayıt Fotoğrafları' bölümü.

    Özet tablo olduğu gibi KALIR (kullanıcılar ona alışkın); fotoğraflar onun
    ARDINDAN, kayıt kayıt eklenir. Böylece tablo hâlâ hızlı taranabilir bir
    dizin, fotoğraflar ise kanıt eki olur.

    Görseli olmayan kayıt hiç başlık açmaz — boş "Fotoğraflar" başlıkları
    sayfayı şişirirdi.
    """
    if len(kalemler) > ARSIV_PDF_FOTOGRAF_SINIRI:
        return [
            Spacer(1, 6 * mm),
            Paragraph(
                f"<b>Fotoğraflar eklenmedi.</b> Bu çıktıda {len(kalemler)} kayıt var; "
                f"fotoğraflı sürüm en fazla {ARSIV_PDF_FOTOGRAF_SINIRI} kayıt içindir "
                "(daha fazlası açılamayacak kadar büyük bir dosya üretir). "
                "Fotoğrafları görmek için şantiye, ada, kişi ya da tarih filtresiyle "
                "listeyi daraltıp yeniden indirin.",
                s['metin']),
        ]

    akis = []
    for k in kalemler:
        izgara = pdf_gorsel_izgarasi(_gorsel_kaynaklari(k['obj']))
        if izgara is None:
            continue
        if not akis:
            akis += [Spacer(1, 8 * mm), Paragraph("KAYIT FOTOĞRAFLARI", s['baslik'])]
        akis += [
            Spacer(1, 4 * mm),
            Paragraph(f"<b>{k['tur']} · {k['baslik']}</b> — {k['konum']} "
                      f"({k['kapanis']:%d.%m.%Y})", s['metin']),
            izgara,
        ]
    return akis


@login_required
def is_arsivi_pdf(request):
    if not kusur_ekranlari_gorur(request.user):
        return redirect('puantaj')
    if not disa_aktarabilir(request.user):
        return HttpResponseForbidden("Dışa aktarma yetkiniz bulunmuyor.")
    kusur_qs, cimer_qs, f, _ = _arsiv_filtreleri(request)
    # Görseller PDF'e gömülecek: ilişkileri önden çek, yoksa kayıt başına dört
    # ayrı sorgu açılır (50 kayıtta 200 sorgu). Ekran tarafı bunu ISTEMEZ, o
    # yüzden prefetch ortak filtreye değil YALNIZCA buraya konuldu.
    kusur_qs = kusur_qs.prefetch_related(*GORSEL_ILISKILERI)
    cimer_qs = cimer_qs.prefetch_related(*GORSEL_ILISKILERI)
    kalemler = _arsiv_kalemleri(kusur_qs, cimer_qs)
    kusur_sayisi = sum(1 for k in kalemler if k['tur'] == 'Kusur')
    cimer_sayisi = len(kalemler) - kusur_sayisi

    # Aktif filtreleri okunur biçimde yaz
    notlar = []
    if f['santiye'].isdigit():
        st = Santiye.objects.filter(id=f['santiye']).first()
        if st:
            notlar.append(f"Şantiye: {st.name}")
    if f['ada']:
        notlar.append(f"Ada: {f['ada']}")
    if f['usta'].isdigit():
        u = User.objects.filter(id=f['usta']).first()
        if u:
            notlar.append(f"İşi Yapan: {u.get_full_name() or u.username}")
    if f['tur']:
        notlar.append(f"Tür: {f['tur']}")
    if f['bas'] or f['bit']:
        notlar.append(f"Tarih: {f['bas'] or '...'} — {f['bit'] or '...'}")

    s = pdf_stilleri()
    akis = [
        Paragraph("TAMAMLANMIŞ İŞLER ARŞİVİ", s['baslik']),
        Paragraph(f"{'  ·  '.join(notlar) if notlar else 'Tüm kayıtlar'}  ·  "
                  f"Rapor tarihi: {timezone.now():%d.%m.%Y %H:%M}", s['altbaslik']),
        ozet_kartlari([
            ('Toplam Kayıt', len(kalemler)),
            ('Kapatılan Kusur', kusur_sayisi),
            ('Çözülen CİMER', cimer_sayisi),
        ]),
        Spacer(1, 6 * mm),
    ]

    if kalemler:
        satirlar = [[
            k['tur'], k['baslik'], k['santiye'], k['konum'], k['yapan'],
            k['kapanis'].strftime('%d.%m.%Y'),
        ] for k in kalemler]
        akis.append(pdf_tablosu(
            ['Tür', 'İş Başlığı', 'Şantiye', 'Konum', 'İşi Yapan', 'Kapanış'],
            satirlar,
            genislikler=[16 * mm, 42 * mm, 26 * mm, 38 * mm, 28 * mm, 20 * mm],
        ))
        akis += _arsiv_fotograf_bolumu(kalemler, s)
    else:
        akis.append(Paragraph("Seçilen ölçütlere uyan tamamlanmış iş bulunmuyor.", s['metin']))

    akis += [Spacer(1, 10 * mm), imza_alani(('Hazırlayan', 'Şantiye Şefi', 'Onaylayan'))]

    return pdf_response('is_arsivi.pdf', akis,
                        baslik='Tamamlanmış İşler Arşivi',
                        altbilgi='Şantiye Takip · İş Arşivi')
