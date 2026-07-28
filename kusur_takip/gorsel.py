"""Yüklenen fotoğrafları küçültme ve TÜREV üretimi.

--- KULLANICI KARARI (28 Tem 2026) — BU KURALI DEĞİŞTİRME ---
YÜKLENEN ORİJİNAL DOSYAYA ASLA DOKUNULMAZ. Ne küçültülür, ne yeniden kodlanır,
ne EXIF'i silinir. Gerekçe kullanıcının kendi sözleriyle: fotoğraflar bu sistemin
en önemli varlığı; kusura ulaşıldığında imalatın canlı ve net görünmesi gerekiyor.
Yakınlaştırma, baskı ve kanıt değeri korunmalı.

Disk bunun bedelini öder ve bu BİLEREK kabul edildi: disk dolarsa çözüm dosyayı
bozmak değil, ana sunucunun yanına devasa diskli bir depolama sunucusu almaktır
(aynı gerekçeyle video sıkıştırma da iptal edildi).

--- PEKİ HIZ NEREDEN GELİYOR: TÜREVLER ---
Orijinal dokunulmadan dururken, yanına küçük kopyalar üretilir:

    turev/liste/<orijinal yol>.jpg    ~20 KB   — panel/liste küçük resmi (320 px)
    turev/goster/<orijinal yol>.jpg   ~200 KB  — detay ekranı galerisi (1600 px)

Ekranlar türevi gösterir, orijinal yalnızca istendiğinde indirilir. Panelde 20
satırlık bir liste böylece ~50 MB yerine ~400 KB indirir.

TASARIM: türevler VERİTABANINDA DEĞİL, yol kuralıyla diskte yaşar. Böylece 10 ayrı
ImageField için 20 yeni alan ve migration gerekmez; türev yoksa şablon sessizce
orijinale döner, yani kırık resim OLUŞAMAZ.
"""
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import InMemoryUploadedFile
from PIL import Image, ImageOps

# (genişlik, yükseklik) üst sınırı — oran korunur, taşan kenar bu değere iner
BOYUT_KAPAK = (1600, 900)
BOYUT_PROFIL = (400, 400)
BOYUT_VARSAYILAN = (1600, 1600)

KALITE = 82


def kucult(dosya, en_buyuk=BOYUT_VARSAYILAN, kalite=KALITE):
    """Yüklenen görseli küçültüp JPEG olarak döndürür.

    Görsel açılamazsa (bozuk dosya, desteklenmeyen biçim) dosya olduğu gibi
    döndürülür — yükleme, küçültme yüzünden hiçbir zaman başarısız olmaz.
    """
    if not dosya:
        return dosya

    try:
        img = Image.open(dosya)
        # Telefon fotoğraflarındaki EXIF dönüş bilgisini uygula (yan yatmasın)
        img = ImageOps.exif_transpose(img)

        if img.mode in ('RGBA', 'LA', 'P'):
            arka = Image.new('RGB', img.size, (255, 255, 255))
            img = img.convert('RGBA')
            arka.paste(img, mask=img.split()[-1])
            img = arka
        elif img.mode != 'RGB':
            img = img.convert('RGB')

        img.thumbnail(en_buyuk, Image.Resampling.LANCZOS)

        tampon = BytesIO()
        img.save(tampon, format='JPEG', quality=kalite, optimize=True)
        tampon.seek(0)

        ad = getattr(dosya, 'name', 'gorsel')
        yeni_ad = ad.rsplit('.', 1)[0] + '.jpg'

        return InMemoryUploadedFile(
            tampon, 'ImageField', yeni_ad, 'image/jpeg', tampon.getbuffer().nbytes, None
        )
    except Exception:
        # Küçültme başarısızsa orijinali kullan — kullanıcı yüklemesi kaybolmasın
        if hasattr(dosya, 'seek'):
            dosya.seek(0)
        return dosya


# ---------------------------------------------------------------------------
#  TÜREVLER — orijinali bozmadan hız
# ---------------------------------------------------------------------------

TUREV_KOKU = 'turev'

#: ad -> (en büyük boyut, JPEG kalitesi)
#
# YALNIZCA 'liste' VAR — ve bu bilinçli. İlk sürümde 1600 px'lik bir 'goster'
# türevi de üretiliyordu; canlıda ölçülünce iki şey görüldü:
#   1. Hiçbir yer onu kullanmıyordu. Kullanıcı kararı gereği fotoğrafa tıklayınca
#      ORİJİNAL açılır; galeri küçük resimleri de 'liste' kullanır. Müşterisi yoktu.
#   2. 8 dosyada orijinalden BÜYÜK çıktı (317.739 -> 357.760 bayt). Çünkü o
#      fotoğraflar zaten 1600 px'in altındaydı ve kendi sıkıştırmaları kalite
#      82'den verimliydi; yeniden kodlamak onları şişirdi.
# Yeni bir boyut eklemeden önce sor: bunu kim kullanacak?
TUREV_BOYUTLARI = {
    'liste': ((320, 320), 70),     # panel/liste/galeri küçük resmi
}

#: Türev, orijinalin en fazla bu oranı kadar olabilir; değilse kaydedilmez.
#: (Yukarıdaki 2. maddenin kalıcı koruması — bkz. turev_uret.)
TUREV_AZAMI_ORAN = 0.8


def turev_yolu(yol, ad):
    """'kusurlar/baslangic/a.png' + 'liste' -> 'turev/liste/kusurlar/baslangic/a.jpg'

    Uzantı DAİMA .jpg olur: türev her zaman JPEG'dir. Orijinalin uzantısı korunsaydı
    (.png gibi) nginx dosyayı image/png diye sunar, içerik JPEG olurdu."""
    koksuz = yol.rsplit('.', 1)[0] if '.' in yol else yol
    return '{}/{}/{}.jpg'.format(TUREV_KOKU, ad, koksuz)


def orijinal_yolu(turev):
    """turev_yolu'nun tersi — hangi orijinale ait? Türev değilse None.

    C10 yetkilendirmesi bunu kullanır: türevin görünürlüğü, orijinalinkiyle
    AYNIDIR. Ayrı bir kural tanımlanmaz.

    DİKKAT: uzantı geri getirilemez (türev daima .jpg). Bu yüzden çağıran taraf
    uzantısız gövdeyi kullanarak eşleştirme yapar."""
    onek = TUREV_KOKU + '/'
    if not turev.startswith(onek):
        return None
    kalan = turev[len(onek):]
    if '/' not in kalan:
        return None
    ad, yol = kalan.split('/', 1)
    if ad not in TUREV_BOYUTLARI:
        return None
    return yol


def turev_uret(yol):
    """`yol`daki orijinalden eksik türevleri üretir. ORİJİNALE DOKUNMAZ.

    Sessizdir: görsel olmayan dosya (video), bozuk dosya ya da disk hatası
    türev üretimini atlatır — ekranlar orijinale döner, hiçbir şey kırılmaz."""
    if not yol:
        return
    try:
        with default_storage.open(yol, 'rb') as f:
            ham = f.read()
    except Exception:
        return

    for ad, (boyut, kalite) in TUREV_BOYUTLARI.items():
        hedef = turev_yolu(yol, ad)
        try:
            if default_storage.exists(hedef):
                continue
            # ContentFile'a AD VERİLMEK ZORUNDA: adsız ContentFile'ın `name`'i
            # None'dır, kucult() içindeki `ad.rsplit('.')` AttributeError verir,
            # bu da except tarafından yutulur ve türev SESSİZCE üretilmez.
            # (Tam olarak bu yaşandı; testler yakaladı.)
            kucuk = kucult(ContentFile(ham, name='turev.jpg'), boyut, kalite)
            # kucult görsel açamazsa VERDİĞİMİZ NESNEYİ geri döndürür. O hâlde bu
            # bir görsel değildir (video vb.) — ham baytları "türev" diye ikinci kez
            # yazmak diski boşuna iki katına çıkarırdı.
            if not isinstance(kucuk, InMemoryUploadedFile):
                return

            # BOYUT KORUMASI: "küçük kopya" büyükse kaydetme.
            # Zaten küçük ve iyi sıkıştırılmış bir fotoğrafı yeniden kodlamak onu
            # BÜYÜTEBİLİR — canlıda yaşandı (317.739 -> 357.760 bayt). Kaydetmemek
            # zararsızdır: turev_url türev yoksa sessizce orijinali döndürür,
            # yani ekran doğru çalışmaya devam eder, sadece o dosya için kazanç olmaz.
            if kucuk.size >= len(ham) * TUREV_AZAMI_ORAN:
                continue

            default_storage.save(hedef, kucuk)
        except Exception:
            continue


def turev_uret_arkaplan(yol):
    """Türev üretimini isteğin dışına taşır (push.py ile aynı kalıp).

    8 MB'lık bir fotoğraftan iki türev üretmek ~1 saniye CPU demektir; bunu istek
    içinde yapmak kullanıcıyı yükleme sonrası bekletir ve 2 çekirdekli sunucuda
    worker'ı meşgul eder."""
    from django.conf import settings
    from .tenant import arkaplan_calistir
    if not getattr(settings, 'TUREV_ARKAPLAN', True):
        turev_uret(yol)          # testlerde belirlilik için senkron
        return
    # `turev_uret` bugün yalnız dosya sistemine dokunuyor, yani düz Thread de
    # çalışırdı. Yine de ortak yardımcı kullanılıyor: ileride birinin buraya bir
    # ORM satırı eklemesi çok olası ve o gün sessizce YANLIŞ VERİTABANINA yazardı
    # (bkz. tenant.arkaplan_calistir — push.py'de tam olarak bu yaşandı).
    return arkaplan_calistir(turev_uret, yol)


def turev_url(dosya, ad='liste'):
    """Türev varsa onun URL'i, yoksa ORİJİNALİN URL'i. Dosya yoksa ''.

    Geri düşüş bilinçlidir: türev henüz üretilmemişse (arka plan işi bitmediyse
    ya da eski bir dosyaysa) ekranda kırık resim değil, orijinal görünür."""
    if not dosya:
        return ''
    try:
        hedef = turev_yolu(dosya.name, ad)
        if default_storage.exists(hedef):
            return default_storage.url(hedef)
    except Exception:
        pass
    try:
        return dosya.url
    except Exception:
        return ''
