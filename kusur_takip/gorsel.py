"""Yüklenen fotoğrafları küçültme.

Telefondan çekilen bir fotoğraf 4–8 MB olabiliyor. Ham haliyle saklanırsa hem disk
şişer hem de sayfalar (özellikle sahadaki mobil bağlantıda) yavaş açılır. Kaydetmeden
önce görsel makul bir boyuta indirilir ve JPEG'e çevrilir.

Not: Bu, kusur fotoğraflarındaki kanıt değerini bozmayacak kadar yüksek çözünürlük
bırakır (uzun kenar 1600 px) — sadece gereksiz ham veriyi atar.
"""
from io import BytesIO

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
