#!/usr/bin/env bash
# C10 — /media/ yetkili sunum. CANLI SUNUCUDA calisir.
#
# Yaptigi tek nginx degisikligi: `location /korumali-medya/` (internal) blogunu
# eklemek. /media/ istekleri ESKISI GIBI Django'ya gitmeye devam eder — degisen
# sey, Django'nun artik dosyayi okumayip bu bloga devretmesidir.
#
# `internal` OLMAZSA GUVENLIK ACIGI ACILIR: blok disaridan dogrudan cagrilabilir
# hale gelir ve yetki kontrolu atlatilir. Betik bunu kurulumdan sonra DOGRULAR.
#
# NEDEN SABLON KOPYALANMIYOR: canli site dosyasina certbot SSL satirlarini ekledi;
# depodaki sablon onun esi degildir ve oldugu gibi indirilirse site HTTPS'ten duser.
# Canli dosya temel alinir, uzerine yalnizca yeni blok eklenir.
#
# IDEMPOTENT + kendi kendine geri alir.
# Kullanim (sunucuda, root):  bash /opt/santiye/deploy/c10_uygula.sh
set -euo pipefail

SITE=/etc/nginx/sites-available/santiye
DAMGA=$(date +%F_%H%M)

echo "=== C10 uygulaniyor ($DAMGA) ==="

cp -a "$SITE" "$SITE.yedek-$DAMGA"
echo "[1/5] Yedek alindi ($SITE.yedek-$DAMGA)"

geri_al() {
  echo "!!! HATA — geri aliniyor"
  cp -a "$SITE.yedek-$DAMGA" "$SITE"
  systemctl reload nginx || systemctl restart nginx || true
  systemctl restart santiye || true
  echo -n "geri alma sonrasi servis: "; systemctl is-active santiye || true
  exit 1
}

# --- 1) nginx: internal medya blogu -----------------------------------------
if grep -q 'korumali-medya' "$SITE"; then
  echo "[2/5] /korumali-medya/ zaten var — atlandi"
else
  # ILK `location / {` satirindan HEMEN ONCE ekle. Dosyada iki server blogu var
  # (443 servis + 80 yonlendirme); yonlendirme blogunda `location` YOKTUR, bu
  # yuzden ilk eslesme dogru bloktur. awk bayrakla yalniz ilkinde tetiklenir.
  awk '
    !eklendi && /^[[:space:]]*location \/ \{/ {
      print "    # --- C10: yetkili medya sunumu ---"
      print "    # YALNIZ Django'\''nun X-Accel-Redirect basligiyla tetiklenir; tarayiciya"
      print "    # dogrudan yazilirsa nginx 404 doner. `internal` kaldirilirsa yetki"
      print "    # kontrolu ATLATILIR — bu satir guvenligin kendisidir."
      print "    location /korumali-medya/ {"
      print "        internal;"
      print "        alias /opt/santiye/media/;"
      print "        gzip off;                 # foto/video zaten sikistirilmis"
      print "        add_header Cache-Control \"private, max-age=2592000\";"
      print "        expires 30d;"
      print "    }"
      print ""
      eklendi = 1
    }
    { print }
  ' "$SITE" > "$SITE.yeni"

  if ! grep -q 'korumali-medya' "$SITE.yeni"; then
    echo "!!! Blok eklenemedi (location / bulunamadi) — dosya degistirilmedi"
    rm -f "$SITE.yeni"; exit 1
  fi
  mv "$SITE.yeni" "$SITE"
  echo "[2/5] /korumali-medya/ (internal) eklendi"
fi

# --- 2) Dogrula --------------------------------------------------------------
if ! nginx -t; then geri_al; fi
echo "[3/5] nginx -t BASARILI"

systemctl reload nginx
systemctl restart santiye        # Python kodu degisti (urls.py, views/)
sleep 3
if ! systemctl is-active --quiet santiye; then
  echo "!!! santiye BASLAMADI"
  journalctl -u santiye -n 20 --no-pager || true
  geri_al
fi
echo "[4/5] nginx reload + santiye restart tamam"

# --- 3) GUVENLIK DOGRULAMASI -------------------------------------------------
# `internal` gercekten calisiyor mu? Disaridan dogrudan cagrilinca 404 gelmeli.
# Gelmiyorsa blok disariya acik demektir ve bu, kapatmaya calistigimiz acigin
# ta kendisidir — o durumda kurulumu geri al.
KOD=$(curl -s -o /dev/null -w '%{http_code}' https://intek.projeys.com/korumali-medya/ || echo 000)
echo -n "[5/5] /korumali-medya/ disaridan: $KOD "
if [ "$KOD" = "404" ]; then
  echo "(dogru — internal calisiyor)"
else
  echo "(BEKLENEN 404 DEGIL!)"
  geri_al
fi

echo
echo "=== SONUC ==="
echo -n "servis: "; systemctl is-active santiye
echo "medya artik yetki kontrolunden geciyor (bkz. views/kapsam.py:medya_erisebilir)"
