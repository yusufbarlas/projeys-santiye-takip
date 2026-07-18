"""Excel (.xlsx) ve PDF çıktı yardımcıları.

Türkçe karakterler için PDF'te gömülü TTF font kullanılır: standart Helvetica
WinAnsi ile sınırlıdır ve 'ş / ğ / ı / İ' harflerini basamaz. reportlab ile
birlikte gelen Vera.ttf bu harfleri içerir ve her platformda (Windows + Linux
sunucu) bulunur — dışarıdan font kurmaya gerek kalmaz.
"""
import math
import os
from urllib.parse import quote

import reportlab
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

# --- Font kaydı (Türkçe karakter desteği) ---
FONT = 'Govde'
FONT_BOLD = 'GovdeBold'
_FONT_DIR = os.path.join(os.path.dirname(reportlab.__file__), 'fonts')


def _fontlari_kaydet():
    if FONT in pdfmetrics.getRegisteredFontNames():
        return
    pdfmetrics.registerFont(TTFont(FONT, os.path.join(_FONT_DIR, 'Vera.ttf')))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, os.path.join(_FONT_DIR, 'VeraBd.ttf')))
    pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=FONT_BOLD)


def _dosya_adi_basligi(filename):
    """Türkçe karakterli dosya adlarının tarayıcıda bozulmaması için RFC 5987."""
    return f"attachment; filename*=UTF-8''{quote(filename)}"


# ===================== EXCEL (.xlsx) =====================

_BASLIK_DOLGU = PatternFill('solid', fgColor='1F2937')
_BASLIK_YAZI = Font(bold=True, color='FFFFFF', size=11)
_KENAR = Border(*[Side(style='thin', color='D1D5DB')] * 4)

# Uzun serbest metin taşıyan sütunlar: dar tutulup metin kaydırılır (yandaki hücreye taşmasın)
GENIS_SUTUNLAR = {
    'açıklama', 'detay', 'şikayet metni', 'not', 'gerekçe', 'konum', 'durum geçmişi',
    'değer',            # künye sekmesindeki serbest metin sütunu
    'çalıştığı şantiyeler', 'iş başlığı', 'başlık',
}
GENIS_SUTUN_GENISLIGI = 45
EN_DAR = 10
EN_GENIS = 32   # normal sütunlar için üst sınır

# Kaydırılan hücrelerin satır yüksekliği (yarım görünmesini önler)
_SATIR_PUANI = 15          # bir metin satırının yaklaşık punto yüksekliği
_EN_FAZLA_METIN_SATIRI = 12  # aşırı uzun metinlerde yükseklik üst sınırı


def _en_uzun_parca(deger):
    """Bir hücre değerinin (satır sonlarına göre) en uzun tek satırının uzunluğu."""
    if deger is None:
        return 0
    return max((len(p) for p in str(deger).split('\n')), default=0)


def _sutun_plani(basliklar, satirlar):
    """Her sütun için (kaydır?, genişlik) belirler.
    - Bilinen uzun-metin sütunları: sabit geniş + kaydırma.
    - Beklenmedik uzun içerik taşıyan sütunlar: üst sınıra sabitlenip kaydırılır
      (yandaki hücrenin üstüne taşmaz, yarım kalmaz).
    - Diğerleri: içeriğe göre ölçülür, taşmayacak kadar geniş."""
    kaydir, genislikler = [], []
    for i, baslik in enumerate(basliklar):
        en_uzun = len(str(baslik))
        for s in satirlar:
            if i < len(s):
                en_uzun = max(en_uzun, _en_uzun_parca(s[i]))

        genis_metin = baslik.strip().lower() in GENIS_SUTUNLAR
        wrap = genis_metin or en_uzun > EN_GENIS
        kaydir.append(wrap)
        if genis_metin:
            genislikler.append(GENIS_SUTUN_GENISLIGI)
        elif wrap:
            genislikler.append(EN_GENIS)
        else:
            genislikler.append(max(EN_DAR, min(en_uzun + 3, EN_GENIS)))
    return kaydir, genislikler


def _satir_yuksekligi(satir, kaydir, genislikler):
    """Kaydırılan sütunlardaki metne göre satırın kaç metin-satırı gerektirdiği."""
    en_cok = 1
    for i, deger in enumerate(satir):
        if i < len(kaydir) and kaydir[i] and deger not in (None, ''):
            genislik = max(genislikler[i] - 2, 1)  # kenar payı
            gereken = sum(max(1, math.ceil(len(parca) / genislik))
                          for parca in str(deger).split('\n'))
            en_cok = max(en_cok, gereken)
    return en_cok


def _hucre_degeri(deger):
    """Sayı gibi görünen metinleri gerçek sayıya çevirir — Excel'de toplanabilsin."""
    if isinstance(deger, bool) or deger is None:
        return '' if deger is None else deger
    if isinstance(deger, (int, float)):
        return deger
    return deger


def xlsx_response(filename, sayfalar):
    """Çok sekmeli Excel dosyası üretir.

    sayfalar: [(sekme_adi, [başlıklar], [[satır], ...]), ...]

    Biçim: başlık satırı sabit + otomatik filtre; uzun metin sütunlarında hücre içi
    kaydırma (metin yandaki hücrenin üstüne taşmaz); sayılar gerçek sayı olarak yazılır.
    """
    wb = Workbook()
    wb.remove(wb.active)

    for sekme_adi, basliklar, satirlar in sayfalar:
        ws = wb.create_sheet(title=sekme_adi[:31])  # Excel sekme adı sınırı
        n = len(basliklar)

        # Sütun tipini/genişliğini içeriğe göre planla (taşma/yarım görünme olmasın)
        kaydir, genislikler = _sutun_plani(basliklar, satirlar)

        # Başlık satırı
        ws.append(list(basliklar))
        for hucre in ws[1]:
            hucre.fill = _BASLIK_DOLGU
            hucre.font = _BASLIK_YAZI
            hucre.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            hucre.border = _KENAR
        ws.row_dimensions[1].height = 28

        # Veri satırları
        for satir in satirlar:
            ws.append([_hucre_degeri(h) for h in satir])
            son = ws.max_row
            for i in range(1, n + 1):
                hucre = ws.cell(row=son, column=i)
                hucre.border = _KENAR
                wrap = kaydir[i - 1] if i - 1 < len(kaydir) else False
                # Sayılar sağa (Excel varsayılanı korunur), metin sola; kaydırılanlar üstten
                hucre.alignment = Alignment(vertical='top', wrap_text=wrap)
            metin_satiri = _satir_yuksekligi(satir, kaydir, genislikler)
            if metin_satiri > 1:
                ws.row_dimensions[son].height = min(metin_satiri, _EN_FAZLA_METIN_SATIRI) * _SATIR_PUANI

        # Sütun genişlikleri
        for i, genislik in enumerate(genislikler, start=1):
            ws.column_dimensions[get_column_letter(i)].width = genislik

        ws.freeze_panes = 'A2'   # başlık satırı kaydırırken sabit kalır
        if satirlar:
            # Başlıklara filtre okları — kullanıcı Excel'de kendi süzmesini yapabilsin
            ws.auto_filter.ref = f"A1:{get_column_letter(n)}{len(satirlar) + 1}"

    resp = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    resp['Content-Disposition'] = _dosya_adi_basligi(filename)
    wb.save(resp)
    return resp


# ===================== PDF =====================

def pdf_stilleri():
    """Belgelerde ortak kullanılan paragraf stilleri."""
    _fontlari_kaydet()
    temel = getSampleStyleSheet()
    return {
        'baslik': ParagraphStyle('baslik', parent=temel['Title'], fontName=FONT_BOLD,
                                 fontSize=16, spaceAfter=2, textColor=colors.HexColor('#111827')),
        'altbaslik': ParagraphStyle('altbaslik', parent=temel['Normal'], fontName=FONT,
                                    fontSize=9, alignment=TA_CENTER,
                                    textColor=colors.HexColor('#6B7280'), spaceAfter=10),
        'bolum': ParagraphStyle('bolum', parent=temel['Heading2'], fontName=FONT_BOLD,
                                fontSize=11.5, spaceBefore=12, spaceAfter=6,
                                textColor=colors.HexColor('#1F2937')),
        'metin': ParagraphStyle('metin', parent=temel['Normal'], fontName=FONT,
                                fontSize=9, leading=13),
        'kucuk': ParagraphStyle('kucuk', parent=temel['Normal'], fontName=FONT,
                                fontSize=7.5, leading=10, textColor=colors.HexColor('#6B7280')),
        'hucre': ParagraphStyle('hucre', parent=temel['Normal'], fontName=FONT,
                                fontSize=8, leading=10.5),
    }


def pdf_tablosu(basliklar, satirlar, genislikler=None, hizala_sag=()):
    """Standart görünümlü PDF tablosu. Uzun metinler hücre içinde kaydırılır."""
    stiller = pdf_stilleri()
    veri = [[Paragraph(f"<b>{b}</b>", stiller['hucre']) for b in basliklar]]
    for satir in satirlar:
        veri.append([
            h if isinstance(h, Paragraph) else Paragraph(str(h if h is not None else '—'), stiller['hucre'])
            for h in satir
        ])

    t = Table(veri, colWidths=genislikler, repeatRows=1)
    stil = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1F2937')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, -1), FONT),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#D1D5DB')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F9FAFB')]),
    ]
    for sutun in hizala_sag:
        stil.append(('ALIGN', (sutun, 0), (sutun, -1), 'RIGHT'))
    t.setStyle(TableStyle(stil))
    return t


def kunye_tablosu(satirlar, genislikler=(45 * mm, 125 * mm)):
    """Etiket-değer çiftlerinden oluşan künye kutusu (kişi bilgileri vb.)."""
    stiller = pdf_stilleri()
    veri = [
        [Paragraph(f"<b>{etiket}</b>", stiller['hucre']),
         Paragraph(str(deger if deger not in (None, '') else '—'), stiller['hucre'])]
        for etiket, deger in satirlar
    ]
    t = Table(veri, colWidths=genislikler)
    t.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), FONT),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#E5E7EB')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F3F4F6')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    return t


def _gorsel_flowable(kaynak, genislik, en_fazla_yukseklik):
    """Tek görseli en-boy oranını koruyarak verilen genişliğe sığdırır.
    kaynak: dosya yolu ya da açık dosya nesnesi. Okunamazsa None döner (arşivi engellemez)."""
    try:
        gp, gy = ImageReader(kaynak).getSize()
        if gp <= 0 or gy <= 0:
            return None
        oran = gy / gp
        yuk = genislik * oran
        if yuk > en_fazla_yukseklik:
            yuk = en_fazla_yukseklik
            genislik = yuk / oran
        img = Image(kaynak, width=genislik, height=yuk)
        img.hAlign = 'LEFT'
        return img
    except Exception:
        return None


def pdf_gorsel_izgarasi(gorseller, sutun=3, alan_genisligi=170 * mm, en_fazla_yukseklik=45 * mm):
    """Görselleri ilgili kaydın altında yan yana (ızgara) yerleştirir — dağınık durmasın.

    gorseller: [(kaynak, altyazı), ...]; kaynak dosya yolu ya da dosya nesnesi.
    Okunamayan görseller sessizce atlanır. Okunabilir görsel yoksa None döner
    (çağıran o zaman hiçbir şey eklememeli)."""
    stiller = pdf_stilleri()
    ara = 4 * mm
    hucre_gen = (alan_genisligi - ara * (sutun - 1)) / sutun

    hucreler = []
    for kaynak, altyazi in gorseller:
        img = _gorsel_flowable(kaynak, hucre_gen, en_fazla_yukseklik)
        if img is None:
            continue
        parcalar = [img]
        if altyazi:
            parcalar.append(Paragraph(altyazi, stiller['kucuk']))
        hucreler.append(parcalar)

    if not hucreler:
        return None

    satirlar = []
    for i in range(0, len(hucreler), sutun):
        satir = hucreler[i:i + sutun]
        satir += [''] * (sutun - len(satir))   # son satırı boş hücrelerle tamamla
        satirlar.append(satir)

    t = Table(satirlar, colWidths=[hucre_gen] * sutun)
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), ara),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    return t


def ozet_kartlari(kartlar):
    """Yan yana özet kutuları: [(etiket, değer), ...]"""
    stiller = pdf_stilleri()
    ust = [Paragraph(f"<b>{deger}</b>", ParagraphStyle(
        'k', parent=stiller['hucre'], fontName=FONT_BOLD, fontSize=13, alignment=TA_CENTER)) for _, deger in kartlar]
    alt = [Paragraph(etiket, ParagraphStyle(
        'e', parent=stiller['kucuk'], alignment=TA_CENTER)) for etiket, _ in kartlar]

    genislik = 170 * mm / max(len(kartlar), 1)
    t = Table([ust, alt], colWidths=[genislik] * len(kartlar))
    t.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.4, colors.HexColor('#E5E7EB')),
        ('INNERGRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#E5E7EB')),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F9FAFB')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
        ('BOTTOMPADDING', (0, 1), (-1, 1), 8),
    ]))
    return t


def imza_alani(etiketler=('Hazırlayan', 'Onaylayan')):
    """Belgenin altına imza kutuları."""
    stiller = pdf_stilleri()
    bosluk = Paragraph('<br/><br/><br/>', stiller['kucuk'])
    ust = [bosluk] * len(etiketler)
    alt = [Paragraph(f"<b>{e}</b>", ParagraphStyle('i', parent=stiller['kucuk'], alignment=TA_CENTER))
           for e in etiketler]
    genislik = 170 * mm / max(len(etiketler), 1)
    t = Table([ust, alt], colWidths=[genislik] * len(etiketler))
    t.setStyle(TableStyle([
        ('LINEABOVE', (0, 1), (-1, 1), 0.5, colors.HexColor('#9CA3AF')),
        ('TOPPADDING', (0, 1), (-1, 1), 4),
    ]))
    return t


class _Sayfali(SimpleDocTemplate):
    """Her sayfanın altına 'Sayfa X / Y' ve belge adı basar."""

    def __init__(self, *args, altbilgi='', **kwargs):
        super().__init__(*args, **kwargs)
        self._altbilgi = altbilgi

    def afterFlowable(self, flowable):
        pass


def _sayfa_dibi(canvas, doc, altbilgi):
    _fontlari_kaydet()
    canvas.saveState()
    canvas.setFont(FONT, 7.5)
    canvas.setFillColor(colors.HexColor('#9CA3AF'))
    canvas.drawString(20 * mm, 12 * mm, altbilgi)
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Sayfa {canvas.getPageNumber()}")
    canvas.setStrokeColor(colors.HexColor('#E5E7EB'))
    canvas.line(20 * mm, 15 * mm, A4[0] - 20 * mm, 15 * mm)
    canvas.restoreState()


def pdf_response(filename, icerik, baslik='', altbilgi=''):
    """icerik: reportlab flowable listesi. Başlık ve alt bilgi otomatik eklenir."""
    _fontlari_kaydet()
    resp = HttpResponse(content_type='application/pdf')
    resp['Content-Disposition'] = _dosya_adi_basligi(filename)

    doc = SimpleDocTemplate(
        resp, pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=20 * mm,
        title=baslik or filename, author='Şantiye Takip',
    )
    cizici = lambda c, d: _sayfa_dibi(c, d, altbilgi or baslik)
    doc.build(list(icerik), onFirstPage=cizici, onLaterPages=cizici)
    return resp
