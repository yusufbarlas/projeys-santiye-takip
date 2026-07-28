#!/bin/bash
# Gunluk yedek — TUM PostgreSQL veritabanlari (santiye_takip + projeys_master +
# her firmanin projeys_<firma> DB'si) + yuklenen dosyalar (media).
# Cron (root) ile 03:30 UTC'de calisir: /etc/cron.d/santiye-yedek
# 'postgres' sistem kullanicisi PG'ye peer ile SIFRESIZ baglanir; bu yuzden
# script'te DB sifresi TUTULMAZ.
#
# Geri yukleme (tek DB):
#   runuser -u postgres -- psql -c 'CREATE DATABASE geri_yukleme'
#   zcat /opt/backups/db_projeys_intek_*.sql.gz | runuser -u postgres -- psql -d geri_yukleme
#
# TASARIM KURALI — SESSIZ BASARISIZLIK YASAK.
# Onceki surumde her adim '2>/dev/null ... || true' ile susturulmustu ve
# 'set -o pipefail' yoktu; boru hattinin cikis kodu daima gzip'inki oluyordu.
# Sonuc: pg_dump cokse bile geriye 'basarili gorunen' bozuk bir .gz kaliyordu.
# Daha kotusu, 14 gunluk temizlik KOSULSUZ calisiyordu — yani fark edilmeyen
# bir ariza 14 gun surerse elde HIC yedek kalmiyordu.
# Artik: her dosya uretildikten sonra dogrulanir, hata sayilir, ve temizlik
# YALNIZCA her sey basariliysa yapilir.

set -o pipefail

TS=$(date +%F_%H%M)
YEDEK_DIZIN=/opt/backups
DURUM_DOSYASI="$YEDEK_DIZIN/SON_DURUM.txt"
mkdir -p "$YEDEK_DIZIN"

HATA=0
RAPOR=""

# Bir gzip dosyasinin gercekten saglam oldugunu dogrular.
# Uc kontrol: dosya var ve makul boyutta · gzip acilabiliyor · beklenen
# bitis satirini iceriyor (pg_dump yarida kesilmisse bu satir OLMAZ).
dogrula() {
  local DOSYA="$1" ASGARI_BYTE="$2" BITIS_DESENI="$3" AD="$4"

  if [ ! -s "$DOSYA" ]; then
    RAPOR="$RAPOR\n  HATA: $AD — dosya yok ya da bos"
    HATA=$((HATA + 1)); return 1
  fi

  local BOYUT
  BOYUT=$(stat -c %s "$DOSYA")
  if [ "$BOYUT" -lt "$ASGARI_BYTE" ]; then
    RAPOR="$RAPOR\n  HATA: $AD — $BOYUT byte, beklenen en az $ASGARI_BYTE"
    HATA=$((HATA + 1)); return 1
  fi

  if ! gzip -t "$DOSYA" 2>/dev/null; then
    RAPOR="$RAPOR\n  HATA: $AD — gzip bozuk"
    HATA=$((HATA + 1)); return 1
  fi

  # Yarida kesilmis dump'i yakalayan asil kontrol.
  if [ -n "$BITIS_DESENI" ] && ! zgrep -q "$BITIS_DESENI" "$DOSYA"; then
    RAPOR="$RAPOR\n  HATA: $AD — dump tamamlanmamis (bitis satiri yok)"
    HATA=$((HATA + 1)); return 1
  fi

  RAPOR="$RAPOR\n  OK: $AD ($BOYUT byte)"
  return 0
}

# Yedeklenecek veritabanlari: sabit ikisi + 'projeys_' ile baslayan tum firma DB'leri.
DBLER=$(runuser -u postgres -- psql -tAc \
  "SELECT datname FROM pg_database WHERE datname='santiye_takip' OR datname LIKE 'projeys\_%'")

if [ -z "$DBLER" ]; then
  RAPOR="$RAPOR\n  HATA: veritabani listesi bos — PG'ye baglanilamadi mi?"
  HATA=$((HATA + 1))
fi

for DB in $DBLER; do
  # --clean --if-exists: dump kendi icinde eski nesneleri dusurur (geri yukleme tek adim).
  DOSYA="$YEDEK_DIZIN/db_${DB}_$TS.sql.gz"
  runuser -u postgres -- pg_dump --clean --if-exists "$DB" | gzip > "$DOSYA"
  # pg_dump her dump'in sonuna bu satiri yazar; yoksa dump yarida kesilmistir.
  dogrula "$DOSYA" 1000 'PostgreSQL database dump complete' "db_$DB"
done

# Rol tanimlari (sifre hash'i dahil) — temiz sunucuya geri yuklerken gerekir.
ROL_DOSYASI="$YEDEK_DIZIN/roller_$TS.sql.gz"
runuser -u postgres -- pg_dumpall --roles-only | gzip > "$ROL_DOSYASI"
dogrula "$ROL_DOSYASI" 200 'ROLE' 'roller'

# Yuklenen dosyalar (kusur/CIMER gorselleri, video kanitlari).
#
# --- C13: MEDYA HAFTALIK, GUNLUK DEGIL (28 Tem) ---
# Onceden her gun aliniyordu ve 14 gun saklaniyordu -> medya diskte 15 kez
# duruyordu (1 asil + 14 yedek). Yani medya buyudukce disk 15 KAT hizli doluyordu;
# olculdu: 24 MB'lik medyaya karsilik yedek dizini 330 MB.
# Medya DEGISMEZ veridir (yuklenen dosyanin uzerine yazilmaz), bu yuzden gunluk
# kopyalamanin karsiligi yok. Pazar gunleri alinir; 14 gunluk temizlikle elde
# daima 2 kopya kalir.
# ILK CALISMA ISTISNASI: hic medya yedegi yoksa gun beklemeden bir tane alinir —
# yoksa yeni kurulan sunucu pazara kadar yedeksiz kalirdi.
MEDIA_VAR=$(find "$YEDEK_DIZIN" -name 'media_*.tar.gz' -print -quit 2>/dev/null)
if [ "$(date +%u)" -eq 7 ] || [ -z "$MEDIA_VAR" ]; then
  # Asgari boyut yok: yeni kurulumda media gercekten bos olabilir. Bunun yerine
  # tar'in kendi butunluk kontrolu yapilir.
  MEDIA_DOSYASI="$YEDEK_DIZIN/media_$TS.tar.gz"
  tar -czf "$MEDIA_DOSYASI" -C /opt/santiye media
  if ! tar -tzf "$MEDIA_DOSYASI" >/dev/null 2>&1; then
    RAPOR="$RAPOR\n  HATA: media — arsiv okunamiyor"
    HATA=$((HATA + 1))
  else
    RAPOR="$RAPOR\n  OK: media ($(stat -c %s "$MEDIA_DOSYASI") byte)"
  fi
else
  RAPOR="$RAPOR\n  ATLANDI: media (haftalik — pazar gunu alinir)"
fi

# ---- Temizlik: YALNIZCA her sey basariliysa. ----
# Bugunun yedegi supheliyse eski saglam yedeklere DOKUNMA.
if [ "$HATA" -eq 0 ]; then
  find "$YEDEK_DIZIN" -name 'db_*.sql.gz'     -mtime +14 -delete
  find "$YEDEK_DIZIN" -name 'roller_*.sql.gz' -mtime +14 -delete
  find "$YEDEK_DIZIN" -name 'media_*.tar.gz'  -mtime +14 -delete
  RAPOR="$RAPOR\n  14 gunden eski yedekler temizlendi"
else
  RAPOR="$RAPOR\n  TEMIZLIK ATLANDI — hata varken eski yedek silinmez"
fi

# ---- C11: DISK IZLEME (28 Tem) ----
# Amac: "nesne depolamaya ne zaman gecmeli / diski ne zaman buyutmeli" karari
# TAHMINLE degil GERCEK VERIYLE verilsin. 28 Tem'de disk %15'ti (57 GB'in 8,1 GB'i)
# ve medya 24 MB idi; buyume hizi bilinmiyordu, tum hesaplar varsayima dayaniyordu.
# Esik %60: bu noktada hala rahat hareket alani var (disk buyutme, medya tasima).
# Bu bir UYARIDIR, hata degil — yedek basarili sayilmaya devam eder ve cikis kodu
# 0 kalir. Aksi halde disk dolmaya basladigi gun yedek "basarisiz" gorunur ve
# 14 gunluk temizlik durur; yani disk sorunu YEDEK sorununa donusurdu.
DISK_ESIK=60
DISK_YUZDE=$(df --output=pcent / 2>/dev/null | tail -1 | tr -dc '0-9')
[ -z "$DISK_YUZDE" ] && DISK_YUZDE=0
MEDYA_BOYUT=$(du -sh /opt/santiye/media 2>/dev/null | cut -f1)

DISK_SATIRI="disk: %$DISK_YUZDE (esik %$DISK_ESIK) · medya: ${MEDYA_BOYUT:-?}"
if [ "$DISK_YUZDE" -ge "$DISK_ESIK" ]; then
  DISK_SATIRI="UYARI: DISK %$DISK_YUZDE — esik %$DISK_ESIK asildi. Diski buyutme ya da medyayi tasima zamani. (medya: ${MEDYA_BOYUT:-?})"
fi

# Durum dosyasi: disaridan izlenebilsin diye ilk satir tek kelime.
# 'BASARILI' degilse bir sorun var demektir.
# Disk satiri IKINCI siradadir; `head -2 SON_DURUM.txt` hem sonucu hem diski verir.
{
  if [ "$HATA" -eq 0 ]; then echo "BASARILI"; else echo "HATALI"; fi
  echo "$DISK_SATIRI"
  echo "tarih: $(date -Is)"
  echo "hata sayisi: $HATA"
  echo -e "$RAPOR"
} > "$DURUM_DOSYASI"

# Sifir olmayan cikis kodu: cron root'a e-posta atar (yapilandirilmissa) ve
# disaridaki her turlu kontrol bunu gorebilir.
if [ "$HATA" -ne 0 ]; then
  echo "YEDEK BASARISIZ — $HATA hata. Ayrinti: $DURUM_DOSYASI" >&2
  exit 1
fi
exit 0
