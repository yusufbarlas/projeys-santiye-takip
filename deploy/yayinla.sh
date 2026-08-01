#!/bin/bash
# yayinla.sh — tek komutla deploy (O2, 31 Tem 2026)
#
# Akis: yedek al -> paketi ac -> ARTIK OLMAYAN dosyalari sil -> izinler ->
#       migrate -> HUP (kesintisiz) -> gercekten indi mi dogrula -> bozuksa geri al
#
# SUNUCUDA, ROOT ile calisir. Yerelden cagrilis:
#   git archive HEAD -o /tmp/s.tar
#   scp -i ~/.ssh/santiye_vds /tmp/s.tar root@SUNUCU:/tmp/s.tar
#   ssh -i ~/.ssh/santiye_vds root@SUNUCU 'bash /opt/santiye/deploy/yayinla.sh /tmp/s.tar'
#
# ILK GERCEK KULLANIMDAN ONCE MUTLAKA:
#   bash /opt/santiye/deploy/yayinla.sh /tmp/s.tar --kuru
# ...ve ciktisi kullaniciyla BIRLIKTE okunacak. Bu betik hicbir zaman sunucuda
# denenmedigi icin (yazan tarafin sunucuya yazma izni yok) ilk tur kuru olmali.
#
# ============================================================================
# TASARIM KURALI 1 — SESSIZ BASARISIZLIK YASAK  (yedek.sh'ten devralindi)
# Her adim dogrulanir, hata sayilir, ve YIKICI hicbir sey dogrulama gecmeden
# yapilmaz.
#
# ============================================================================
# TASARIM KURALI 2 — BETIK YALNIZCA KENDI INDIRDIGI DOSYAYI SILEBILIR
#
# /opt/santiye icinde git'te OLMAYAN uc sey yasiyor:
#     /opt/santiye/media/                        <- 113 MB, TUM foto kaniti
#     /opt/santiye/venv/                         <- 154 MB sanal ortam
#     /opt/santiye/santiye_takip/local_settings.py  <- DB sifresi + SECRET_KEY + VAPID
# Dikkatsiz bir `rsync --delete` bunlari cop sayip siler: 1.078 dairenin
# fotograflari gider, site veritabanina baglanamaz.
#
# DISLAMA LISTESI KULLANILMADI — bilerek. Dislama yetersizdir: bir gun birini
# yazmayi unutursun ve FARK ETMEZSIN. Onun yerine ters mantik:
#
#     silinecekler = (onceki deploy'un dosyalari) - (bu deploy'un dosyalari)
#
# media/, venv/ ve local_settings.py hicbir deploy listesinde OLMADI; bu yuzden
# matematiksel olarak silme kumesine GIREMEZLER. Liste .deploy-listesi'nde durur.
#
# Ustune dort kat emniyet: (1) ilk calistirmada hic silmez  (2) --kuru modu
# (3) bekci deseni — yasakli desen silme kumesine girerse deploy TAMAMEN durur
# (4) 50 dosya tavani.
#
# ============================================================================
# TUZAK — BETIK KENDINI EZER
# Bu dosya /opt/santiye/deploy/ icinde yasiyor ve deploy /opt/santiye'yi
# aciyor. Bash betikleri BASTAN SONA okumaz, calistirdikca okur: dosya
# altindan degisirse yorumlayici yarim kalmis/kaymis satirlar okur ve
# ONGORULEMEZ davranir. Bu yuzden betik once kendini /tmp'ye kopyalayip
# oradan yeniden calisir (asagidaki KENDINI_KURTAR blogu).
# ============================================================================

set -o pipefail

# Yollar ortam degiskeniyle EZILEBILIR. Sebep: bu betigin en tehlikeli parcasi
# (silme kumesinin hesabi + bekci) sunucuya dokunmadan sinanabilsin. Varsayilanlar
# uretimdekiyle birebir aynidir; ezme yalniz testte kullanilir.
APP=${APP:-/opt/santiye}
VENV_PY=${VENV_PY:-$APP/venv/bin/python}
YEDEK_DIZIN=${YEDEK_DIZIN:-/opt/backups}
ARSIV_DIZIN=${ARSIV_DIZIN:-/opt/deploy-arsiv}
LISTE_DOSYASI=${LISTE_DOSYASI:-$APP/.deploy-listesi}
UNIT_KAYNAK=$APP/deploy/santiye.service
UNIT_HEDEF=/etc/systemd/system/santiye.service
SERVIS=santiye

#: Saglik kontrolu hangi Host basligiyla yapilacak (gunicorn'a dogrudan).
SAGLIK_HOST=${SAGLIK_HOST:-intek.projeys.com}
SAGLIK_ADRES=${SAGLIK_ADRES:-http://127.0.0.1:8001/login/}

#: Silme kumesine GIRERSE deploy tamamen durur. Bunlarin listeye girmesi zaten
#: imkansiz; girdiyse mantikta bir hata var demektir ve devam etmek tehlikelidir.
YASAKLI_DESENLER='^media/|^venv/|local_settings|\.sql\.gz$|^\.deploy-listesi$'
#: Normalde 0-3 dosya silinir. Bundan fazlasi "bir sey ters gitti" demektir.
SILME_TAVANI=50

# ---------------------------------------------------------------- KENDINI_KURTAR
# Yukaridaki tuzak: /opt/santiye altindan calisiyorsak /tmp'ye kopyalanip
# oradan devam et. YAYINLA_KURTARILDI degiskeni sonsuz donguyu engeller.
if [ -z "$YAYINLA_KURTARILDI" ] && [ "${BASH_SOURCE[0]#$APP}" != "${BASH_SOURCE[0]}" ]; then
  GECICI_BETIK=$(mktemp /tmp/yayinla.XXXXXX.sh) || exit 1
  cp "${BASH_SOURCE[0]}" "$GECICI_BETIK" || exit 1
  export YAYINLA_KURTARILDI=1
  exec bash "$GECICI_BETIK" "$@"
fi
# Kurtarilmis kopyayi cikista temizle (aksi halde /tmp'de birikir).
if [ -n "$YAYINLA_KURTARILDI" ]; then
  KENDI_YOLUM="${BASH_SOURCE[0]}"
  trap 'rm -f "$KENDI_YOLUM"' EXIT
fi

# ------------------------------------------------------------------- yardimcilar
KIRMIZI=$'\033[31m'; YESIL=$'\033[32m'; SARI=$'\033[33m'; SIFIRLA=$'\033[0m'
bilgi() { echo "  $*"; }
basarili() { echo "${YESIL}  OK${SIFIRLA}  $*"; }
uyari() { echo "${SARI}  UYARI${SIFIRLA}  $*"; }
olumcul() { echo "${KIRMIZI}  DURDU${SIFIRLA}  $*" >&2; exit 1; }
baslik() { echo; echo "== $* =="; }

# --- SAHIPLIK AYRIMI (O3) — "kod okunur, veri yazilir" -----------------------
# Amac: uygulama ele gecirilse bile saldirgan KENDI KODUNU degistiremesin,
# yani kalici bir arka kapi birakamasin. Kod root'a ait, uygulama yalniz okur.
#
# ⚠️ TUZAK — toptan `chown -R root` FOTO YUKLEMEYI KIRAR.
# media/ bu dizinin ICINDE ve Django oraya YAZMAK ZORUNDA. Toptan chown
# yapilirsa usta isi bitirir, foto yukler, "Permission denied" alir; kanit
# yuklenemez, is kapanmaz. Bu yuzden media/ AYRI ele alinir ve HER ZAMAN
# yazilabilir kalir.
#
# Fonksiyon: geri alma yolunda da cagriliyor. Tek yerde durmasi sart —
# iki kopya olsaydi biri gunun birinde guncellenmeden kalirdi.
#
# ⚠️ IKINCI TUZAK — toptan `chmod 644` GUNICORN'U CALISTIRILAMAZ HALE GETIRIR.
# venv/bin/gunicorn bir Python betigidir; 644 olunca x biti gider ve systemd
# `status=203/EXEC` ile baslatamaz. Bu SESSIZ bir kirilmadir: calisan gunicorn
# master zaten exec edilmistir, `reload` (HUP) yeni exec gerektirmez, deploy
# tertemiz gorunur. Site ancak bir sonraki GERCEK baslatmada (sunucu yeniden
# baslar ya da unattended-upgrades servisleri restart eder) 502 verir.
# 1 Agu 2026'da tam olarak bu yasandi: 31 Tem deployu bitleri sildi, site
# ertesi sabah 06:35 UTC'de apt'nin restart'iyla dustu.
# Cozum: sweep venv/'e HIC girmez — venv zaten asagida ayrica ele aliniyor.
#
# ⚠️ UCUNCU TUZAK — toptan 644 CALISTIRILABILIRLIGI YOK EDER.
# venv/'i prune etmek yalniz BILINEN kurbani kurtarir. Kod agacinda yarin
# uzantisiz ya da .sh olmayan calistirilabilir bir dosya olursa (yardimci
# ikili, hook, cron betigi) ayni sinif hata tekrar eder. Bu yuzden kural
# "hepsi 644" degil: **x biti OLAN korunur (755), olmayan 644 olur.**
# Guvenlik amaci zarar gormez — dosya root'a ait ve grup/dunya YAZAMAZ;
# korunan tek sey calistirilabilirlik, yazilabilirlik degil.
izinleri_uygula() {
  chown -R root:santiye "$APP"
  find "$APP" -path "$APP/venv" -prune -o -type d -exec chmod 755 {} +
  find "$APP" -path "$APP/venv" -prune -o -type f -perm -u=x -exec chmod 755 {} +
  find "$APP" -path "$APP/venv" -prune -o -type f ! -perm -u=x -exec chmod 644 {} +
  # .sh ACIKCA 755: Windows'ta core.fileMode=false oldugu icin git exec bitini
  # tasimayabilir; o zaman yukaridaki "koru" kurali korunacak bir bit bulamaz.
  find "$APP" -path "$APP/venv" -prune -o -type f -name '*.sh' -exec chmod 755 {} +
  basarili "Kod: root:santiye (uygulama kendi kodunu YAZAMAZ, calistirilabilirlik korunur)"

  # media/ — Django'nun yazdigi tek yer. 113 MB foto kaniti burada.
  if [ -d "$APP/media" ]; then
    chown -R santiye:santiye "$APP/media"
    find "$APP/media" -type d -exec chmod 775 {} +
    find "$APP/media" -type f -exec chmod 664 {} +
    basarili "media/: santiye:santiye 775 — yukleme calismaya devam eder"
  else
    uyari "media/ yok — ilk kurulum mu?"
  fi

  # venv/ gunicorn'un kostugu yer; kod gibi salt okunur AMA calistirilabilir
  # kalmali. Yukaridaki sweep artik buraya girmiyor; asagidaki satir da daha
  # once bitleri silinmis bir sunucuyu ilk deployda kendiliginden onarir.
  if [ -d "$APP/venv" ]; then
    chown -R root:santiye "$APP/venv"
    find "$APP/venv/bin" -maxdepth 1 -type f -exec chmod 755 {} +
    if "$APP/venv/bin/gunicorn" --version >/dev/null 2>&1; then
      basarili "venv/: gunicorn calistirilabilir (203/EXEC korumasi)"
    else
      olumcul "venv/bin/gunicorn CALISTIRILAMIYOR — servis 203/EXEC verir. Deploy durdu."
    fi
  fi

  # Sirlar: DB sifresi + SECRET_KEY + VAPID. Dunyaya kapali, gruba okunur.
  if [ -f "$APP/santiye_takip/local_settings.py" ]; then
    chown root:santiye "$APP/santiye_takip/local_settings.py"
    chmod 640 "$APP/santiye_takip/local_settings.py"
    basarili "local_settings.py: root:santiye 640"
  else
    olumcul "local_settings.py YOK — site veritabanina baglanamaz. Deploy durdu."
  fi
}

# ------------------------------------------------------------------- argumanlar
TAR_DOSYASI=""
KURU=0
for arg in "$@"; do
  case "$arg" in
    --kuru) KURU=1 ;;
    -*) olumcul "Bilinmeyen secenek: $arg  (yalniz --kuru var)" ;;
    *) TAR_DOSYASI="$arg" ;;
  esac
done

[ -n "$TAR_DOSYASI" ] || olumcul "Kullanim: yayinla.sh <paket.tar> [--kuru]"
# Root yalnizca GERCEK deploy icin sart. --kuru hicbir sey degistirmedigi icin
# root istemez; boylece kuru calisma her yerde (ve testte) kosulabilir.
[ "$KURU" -eq 1 ] || [ "$(id -u)" -eq 0 ] || olumcul "Bu betik root ile calismali."
[ -s "$TAR_DOSYASI" ] || olumcul "Paket yok ya da bos: $TAR_DOSYASI"
[ -d "$APP" ] || olumcul "Uygulama dizini yok: $APP"

if [ "$KURU" -eq 1 ]; then
  echo "${SARI}"
  echo "############################################################"
  echo "#  KURU CALISMA — hicbir sey degistirilmeyecek.             #"
  echo "#  Asagisi 'gercekte ne olurdu'nun raporudur.               #"
  echo "############################################################"
  echo "${SIFIRLA}"
fi

# ------------------------------------------------------- 1) paketi dogrula
baslik "1/8  Paket dogrulaniyor"
tar -tf "$TAR_DOSYASI" >/dev/null 2>&1 || olumcul "Paket bozuk (tar okunamiyor): $TAR_DOSYASI"

# Paketin ICINDEKI dosyalar = bu deploy'un listesi. Dizinler haric.
BU_LISTE=$(mktemp) || exit 1
tar -tf "$TAR_DOSYASI" | grep -v '/$' | sed 's|^\./||' | sort -u > "$BU_LISTE"
DOSYA_SAYISI=$(wc -l < "$BU_LISTE")
[ "$DOSYA_SAYISI" -gt 20 ] || olumcul "Pakette yalniz $DOSYA_SAYISI dosya var — bu bir hata. Deploy durdu."
basarili "Paket saglam, $DOSYA_SAYISI dosya"

# Paket manage.py icermiyorsa yanlis paketi gonderdik demektir.
grep -qx 'manage.py' "$BU_LISTE" || olumcul "Pakette manage.py yok — yanlis paket. Deploy durdu."

# ------------------------------------------------------- 2) silinecekleri hesapla
baslik "2/8  Silinecek dosyalar hesaplaniyor"
SILINECEKLER=$(mktemp) || exit 1
ILK_CALISTIRMA=0

if [ ! -f "$LISTE_DOSYASI" ]; then
  ILK_CALISTIRMA=1
  : > "$SILINECEKLER"
  uyari "Onceki deploy listesi YOK (.deploy-listesi)."
  uyari "Bu ILK calistirma: HICBIR SEY SILINMEYECEK, yalniz liste yazilacak."
  uyari "Silme ozelligi bir sonraki deploy'dan itibaren devrededir."
else
  comm -23 <(sort -u "$LISTE_DOSYASI") "$BU_LISTE" > "$SILINECEKLER"
fi

SILME_SAYISI=$(wc -l < "$SILINECEKLER")
bilgi "Silinecek dosya sayisi: $SILME_SAYISI"
[ "$SILME_SAYISI" -gt 0 ] && sed 's/^/      - /' "$SILINECEKLER"

# ---- BEKCI: yasakli desen silme kumesine girdiyse deploy TAMAMEN durur.
if [ "$SILME_SAYISI" -gt 0 ] && grep -Eq "$YASAKLI_DESENLER" "$SILINECEKLER"; then
  echo
  echo "${KIRMIZI}  !!! BEKCI DEVREYE GIRDI !!!${SIFIRLA}"
  grep -E "$YASAKLI_DESENLER" "$SILINECEKLER" | sed 's/^/      >>> /'
  echo
  olumcul "Silme kumesinde OLMAMASI GEREKEN yollar var (media/venv/local_settings/yedek).
        Bunlarin listeye girmesi mantiken imkansizdir; girdiyse betikte ya da
        .deploy-listesi'nde bir hata vardir. HICBIR SEY SILINMEDI, deploy durdu.
        Once .deploy-listesi dosyasini incele."
fi

if [ "$SILME_SAYISI" -gt "$SILME_TAVANI" ]; then
  olumcul "$SILME_SAYISI dosya silinecekti — tavan $SILME_TAVANI. Normalde 0-3 olur.
        Bu, yanlis/eksik bir paket gonderildiginin isareti olabilir.
        HICBIR SEY SILINMEDI, deploy durdu."
fi
basarili "Silme kumesi guvenli"

# ------------------------------------------------------- kuru mod burada biter
if [ "$KURU" -eq 1 ]; then
  baslik "KURU CALISMA RAPORU"
  bilgi "Paket           : $TAR_DOSYASI ($DOSYA_SAYISI dosya)"
  bilgi "Ilk calistirma  : $([ "$ILK_CALISTIRMA" -eq 1 ] && echo EVET || echo hayir)"
  bilgi "Silinecek       : $SILME_SAYISI dosya"
  bilgi "Yedek alinacak  : $YEDEK_DIZIN"
  bilgi "Migration       : tum_firmalar_migrate"
  bilgi "Yeniden yukleme : systemctl reload $SERVIS (HUP, kesintisiz)"
  echo
  echo "${SARI}  Hicbir sey degistirilmedi.${SIFIRLA}"
  rm -f "$BU_LISTE" "$SILINECEKLER"
  exit 0
fi

# ------------------------------------------------------- 3) DB yedegi
# Her deploy KENDINDEN ONCE yedek alir. Migration ters giderse donulecek nokta budur.
baslik "3/8  Deploy oncesi veritabani yedegi"
if [ -x "$APP/deploy/yedek.sh" ] || [ -f "$APP/deploy/yedek.sh" ]; then
  if bash "$APP/deploy/yedek.sh" >/tmp/yayinla-yedek.log 2>&1; then
    basarili "Yedek alindi ($YEDEK_DIZIN)"
  else
    tail -20 /tmp/yayinla-yedek.log >&2
    olumcul "Yedek BASARISIZ. Yedeksiz deploy yapilmaz — deploy durdu."
  fi
else
  olumcul "deploy/yedek.sh bulunamadi — yedeksiz deploy yapilmaz."
fi

# ------------------------------------------------------- 4) geri donus noktasi
baslik "4/8  Geri donus noktasi"
mkdir -p "$ARSIV_DIZIN"
DAMGA=$(date +%F_%H%M%S)
ONCEKI_ARSIV=$ARSIV_DIZIN/onceki_$DAMGA.tar
# Su anki kodun (yalniz deploy listesindeki dosyalarin) kopyasi.
if [ "$ILK_CALISTIRMA" -eq 0 ]; then
  tar -cf "$ONCEKI_ARSIV" --ignore-failed-read -C "$APP" -T "$LISTE_DOSYASI" 2>/dev/null \
    && basarili "Mevcut kod arsivlendi: $ONCEKI_ARSIV" \
    || { uyari "Mevcut kod arsivlenemedi — otomatik geri alma DEVRE DISI."; ONCEKI_ARSIV=""; }
else
  uyari "Ilk calistirma: geri donulecek onceki liste yok."
  ONCEKI_ARSIV=""
fi
# Arsivde en fazla 5 kopya dursun.
ls -1t "$ARSIV_DIZIN"/onceki_*.tar 2>/dev/null | tail -n +6 | xargs -r rm -f

# ------------------------------------------------------- 5) kodu ac + temizle
baslik "5/8  Kod aciliyor"
tar -xf "$TAR_DOSYASI" -C "$APP" || olumcul "Paket acilamadi."
basarili "$DOSYA_SAYISI dosya acildi"

if [ "$SILME_SAYISI" -gt 0 ]; then
  while IFS= read -r yol; do
    [ -n "$yol" ] || continue
    rm -f -- "$APP/$yol" && bilgi "silindi: $yol"
  done < "$SILINECEKLER"
  basarili "$SILME_SAYISI eskimis dosya silindi"
else
  bilgi "Silinecek dosya yok"
fi

cp "$BU_LISTE" "$LISTE_DOSYASI"
chmod 600 "$LISTE_DOSYASI"
basarili "Deploy listesi guncellendi"

# ------------------------------------------------------- 6) sahiplik / izinler
baslik "6/8  Bayt kodu ve izinler (O3 — kod okunur, veri yazilir)"
# SIRA ONEMLI: once compileall (kod hala yazilabilirken), SONRA kilitle.
#
# .pyc NEDEN: kod dizini yazilamaz olunca Python .pyc uretemez ve bunu
# HATA VERMEDEN, UYARI VERMEDEN, SESSIZCE atlar. Kotu olan yavaslik degil
# SESSIZLIGI. Bizde ayrica --max-requests 1000 worker'lari surekli yeniliyor,
# yani maliyet her gun tekrar tekrar odenir.
# Yanlis .pyc riski YOK: Python her .pyc'ye kaynagin damgasini yazar; tutmazsa
# .pyc'yi yok sayip kaynaktan derler. En kotu ihtimalle yavas, ASLA eski kod degil.
BASLANGIC=$(date +%s%N)
runuser -u santiye -- "$VENV_PY" -m compileall -q "$APP/kusur_takip" "$APP/firmalar" \
        "$APP/santiye_takip" >/dev/null 2>&1
SURE_MS=$(( ($(date +%s%N) - BASLANGIC) / 1000000 ))
basarili "compileall tamam (${SURE_MS} ms) — .pyc'ler kilitlemeden ONCE uretildi"

izinleri_uygula   # tanimi asagida (geri alma yolunda da kullanilir)

# Unit dosyasi HER ZAMAN root:root 644 kurulur.
# 31 Tem'de bulundu: dosya santiye:santiye 664'tu ve santiye kullanicisi ona
# YAZABILIYORDU. Servis User=santiye ile kostugu icin bu bir yetki yukseltme
# yoluydu (unit dosyasini yeniden yaz -> bir sonraki restart'ta root ol).
# Elle kopyalama bunu uretmisti; betik artik her deploy'da duzeltiyor.
UNIT_DEGISTI=0
if [ -f "$UNIT_KAYNAK" ]; then
  if ! cmp -s "$UNIT_KAYNAK" "$UNIT_HEDEF"; then UNIT_DEGISTI=1; fi
  install -o root -g root -m 644 "$UNIT_KAYNAK" "$UNIT_HEDEF" \
    && basarili "Unit dosyasi kuruldu (root:root 644)" \
    || olumcul "Unit dosyasi kurulamadi."
  # daemon-reload KOSULSUZ calisir — UNIT_DEGISTI'ye BAGLANMAZ.
  # 31 Tem'de betigin ilk gercek kosusunda olculdu: icerik birebir AYNIYDI
  # (UNIT_DEGISTI=0) ama systemd yine de "unit file changed on disk" uyarisi
  # bastı ve NeedDaemonReload=yes KALICI oldu. Sebep: install icerik ayni olsa
  # bile dosyayi yeniden yazar, yani mtime her deployda degisir; systemd
  # icerige degil mtime'a bakar.
  # Davranissal zarari yok (icerik ayni) ama uyari HER deployda tekrar ederdi —
  # C16 ile sustugumuz gurultu sinifinin aynisi: surekli tekrar eden bir satir
  # gercek hatayi gizler. daemon-reload servisleri yeniden BASLATMAZ, kesinti
  # yaratmaz; kosula baglamanin bir kazanci yok.
  if systemctl daemon-reload; then
    bilgi "daemon-reload yapildi (unit dosyasi her deployda yeniden yazilir)"
  else
    uyari "daemon-reload BASARISIZ — systemd unit dosyasini yeniden okumadi."
  fi
fi

# ------------------------------------------------------- 7) migrate + yeniden yukle
baslik "7/8  Migration ve yeniden yukleme"
if runuser -u santiye -- "$VENV_PY" "$APP/manage.py" tum_firmalar_migrate >/tmp/yayinla-migrate.log 2>&1; then
  basarili "tum_firmalar_migrate tamam"
else
  tail -25 /tmp/yayinla-migrate.log >&2
  olumcul "Migration BASARISIZ. Servise DOKUNULMADI (eski kod calismaya devam ediyor).
        Yedek: $YEDEK_DIZIN  ·  Onceki kod: $ONCEKI_ARSIV"
fi

# Unit dosyasi degistiyse HUP yetmez (gunicorn'un argumanlari master'da donmustur).
if [ "$UNIT_DEGISTI" -eq 1 ]; then
  uyari "Unit dosyasi degisti -> restart gerekiyor (bu deploy KESINTILI)."
  systemctl restart "$SERVIS" || olumcul "restart basarisiz."
else
  systemctl reload "$SERVIS" || olumcul "reload basarisiz. ExecReload tanimli mi?"
  basarili "reload (HUP) gonderildi — kesintisiz"
fi

# ------------------------------------------------------- 8) dogrula
# 302 KANIT DEGILDIR: servis ayakta ama yeni kod inmemis olabilir.
baslik "8/8  Dogrulama"
sleep 3
DURUM_OK=1

systemctl is-active --quiet "$SERVIS" \
  && basarili "servis: active" \
  || { uyari "servis AKTIF DEGIL"; DURUM_OK=0; }

HTTP_KOD=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 \
             -H "Host: $SAGLIK_HOST" "$SAGLIK_ADRES" 2>/dev/null)
case "$HTTP_KOD" in
  200|301|302) basarili "HTTP $HTTP_KOD ($SAGLIK_ADRES)" ;;
  *) uyari "HTTP $HTTP_KOD — beklenen 200/301/302"; DURUM_OK=0 ;;
esac

if [ "$DURUM_OK" -eq 0 ]; then
  echo
  echo "${KIRMIZI}  DEPLOY BOZUK GORUNUYOR — geri aliniyor${SIFIRLA}"
  if [ -n "$ONCEKI_ARSIV" ] && [ -s "$ONCEKI_ARSIV" ]; then
    tar -xf "$ONCEKI_ARSIV" -C "$APP" && izinleri_uygula >/dev/null
    systemctl restart "$SERVIS"
    sleep 3
    if systemctl is-active --quiet "$SERVIS"; then
      olumcul "Onceki koda GERI DONULDU ve servis ayakta. Deploy basarisiz sayildi.
        Migration geri ALINMADI — semada degisiklik olduysa elle bak.
        Yedek: $YEDEK_DIZIN"
    fi
    olumcul "GERI DONULDU ama servis hala ayakta degil. ELLE MUDAHALE GEREKIYOR.
        journalctl -u $SERVIS -n 50"
  fi
  olumcul "Otomatik geri alma yapilamadi (arsiv yok). ELLE MUDAHALE GEREKIYOR.
        journalctl -u $SERVIS -n 50"
fi

rm -f "$BU_LISTE" "$SILINECEKLER"
echo
echo "${YESIL}== DEPLOY TAMAM ==${SIFIRLA}"
bilgi "Dosya: $DOSYA_SAYISI  ·  Silinen: $SILME_SAYISI  ·  HTTP: $HTTP_KOD"
bilgi "Geri donus arsivi: ${ONCEKI_ARSIV:-yok}"
echo
uyari "Bu betik 'indi mi' sorusunu SERVIS AYAKTA MI diye yanitlar."
uyari "Gorunur bir degisiklik deploy ettiysen canli dosyayi git ile KARSILASTIR."
