#!/usr/bin/env bash
# C6 (olcum kaydi) + C7 (kapasite ayarlari) — CANLI SUNUCUDA calisir.
#
# NEDEN AYRI BIR BETIK: nginx site dosyasi (/etc/nginx/sites-available/santiye)
# depodaki sablonun ESI DEGILDIR — certbot ona SSL satirlarini sonradan ekledi.
# Sablonu oldugu gibi kopyalamak siteyi HTTPS'ten dusurur. Bu yuzden canli dosya
# TEMEL ALINIR ve uzerine yalnizca gereken satirlar eklenir (28 Tem'de nginx gzip
# isi de boyle yapilmisti).
#
# IDEMPOTENT: iki kez calistirilirsa ikinci kez hicbir sey degistirmez.
# GERI ALMA: her dosyanin zaman damgali yedegi alinir; `nginx -t` basarisiz olursa
# betik degisiklikleri KENDI GERI ALIR ve sifir olmayan kodla ciker.
#
# Kullanim (sunucuda, root):  bash /opt/santiye/deploy/c6_c7_uygula.sh
set -euo pipefail

NGINX_CONF=/etc/nginx/nginx.conf
SITE=/etc/nginx/sites-available/santiye
UNIT=/etc/systemd/system/santiye.service
KAYNAK_UNIT=/opt/santiye/deploy/santiye.service
DAMGA=$(date +%F_%H%M)

LOG_FORMAT_SATIRI="    log_format santiye_zamanli '\$remote_addr - \$remote_user [\$time_local] \"\$request\" \$status \$body_bytes_sent \"\$http_referer\" \"\$http_user_agent\" sure=\$request_time upstream=\$upstream_response_time';"

echo "=== C6 + C7 uygulaniyor ($DAMGA) ==="

# --- 0) Yedekler -----------------------------------------------------------
cp -a "$NGINX_CONF" "$NGINX_CONF.yedek-$DAMGA"
cp -a "$SITE"       "$SITE.yedek-$DAMGA"
[ -f "$UNIT" ] && cp -a "$UNIT" "$UNIT.yedek-$DAMGA"
echo "[1/6] Yedekler alindi (.yedek-$DAMGA)"

geri_al() {
  echo "!!! HATA — degisiklikler geri aliniyor"
  cp -a "$NGINX_CONF.yedek-$DAMGA" "$NGINX_CONF"
  cp -a "$SITE.yedek-$DAMGA"       "$SITE"
  [ -f "$UNIT.yedek-$DAMGA" ] && cp -a "$UNIT.yedek-$DAMGA" "$UNIT"
  systemctl daemon-reload || true
  # Yalniz dosyalari geri koymak yetmez: hatanin restart'tan SONRA cikmis olma
  # ihtimali var (servis ayaga kalkmadi). Eski haliyle mutlaka tekrar baslat,
  # yoksa site geri alinmis ama KAPALI kalir.
  systemctl reload nginx || systemctl restart nginx || true
  systemctl restart santiye || true
  echo -n "geri alma sonrasi servis: "; systemctl is-active santiye || true
  exit 1
}

# --- 1) C6: log_format tanimi (YALNIZ http blogunda tanimlanabilir) --------
if grep -q 'log_format santiye_zamanli' "$NGINX_CONF"; then
  echo "[2/6] log_format zaten var — atlandi"
else
  # `http {` satirindan HEMEN SONRA ekle. Tanim, kendisine atif yapan
  # access_log satirindan once gelmek zorunda.
  sed -i "/^http {/a\\
$LOG_FORMAT_SATIRI" "$NGINX_CONF"
  echo "[2/6] log_format santiye_zamanli eklendi"
fi

# --- 2) C6: site blogu bu bicimi kullansin --------------------------------
if grep -q 'access_log /var/log/nginx/access.log santiye_zamanli' "$SITE"; then
  echo "[3/6] access_log zaten zamanli — atlandi"
else
  sed -i "/client_max_body_size 220M;/a\\
    access_log /var/log/nginx/access.log santiye_zamanli;" "$SITE"
  echo "[3/6] access_log -> santiye_zamanli"
fi

# --- 3) C7: yukleme tamponu ac --------------------------------------------
if grep -q 'proxy_request_buffering on;' "$SITE"; then
  echo "[4/6] proxy_request_buffering zaten on — atlandi"
elif grep -q 'proxy_request_buffering off;' "$SITE"; then
  sed -i "s|proxy_request_buffering off;|proxy_request_buffering on;\n        client_body_buffer_size 256k;|" "$SITE"
  echo "[4/6] proxy_request_buffering off -> on (+ client_body_buffer_size 256k)"
else
  echo "[4/6] UYARI: proxy_request_buffering satiri bulunamadi — elle bakilmali"
fi

# --- 4) nginx dogrula ------------------------------------------------------
if ! nginx -t; then geri_al; fi
echo "[5/6] nginx -t BASARILI"

# --- 5) C6+C7: gunicorn birimi (thread + erisim kaydi) --------------------
# Bu dosya depodan gelir (git archive ile /opt/santiye'ye acildi).
if ! cmp -s "$KAYNAK_UNIT" "$UNIT"; then
  cp -a "$KAYNAK_UNIT" "$UNIT"
  systemctl daemon-reload
  # ExecStart'taki erisim kaydi bicimi '%' iceriyor; systemd'de literal '%' icin
  # '%%' yazilmasi gerekir. Yanlis yazilirsa systemd "Unknown specifier" der ve
  # servis BASLAMAZ. Restart'tan ONCE dogrula — sonra degil.
  if ! systemd-analyze verify "$UNIT"; then geri_al; fi
  echo "[6/6] santiye.service guncellendi + dogrulandi"
else
  echo "[6/6] santiye.service zaten guncel"
fi

# --- 6) Devreye al ---------------------------------------------------------
systemctl reload nginx          # kesintisiz
systemctl restart santiye       # ~3 sn kesinti (ExecStart degisti, reload yetmez)

sleep 3
# Servis ayaga kalkmadiysa ESKI birime don ve tekrar baslat: site asagida kalmasin.
if ! systemctl is-active --quiet santiye; then
  echo "!!! santiye BASLAMADI — eski birime donuluyor"
  journalctl -u santiye -n 20 --no-pager || true
  geri_al
fi
echo
echo "=== SONUC ==="
echo -n "servis: "; systemctl is-active santiye
echo -n "worker/thread: "; systemctl show santiye -p ExecStart --value | grep -o '\-\-threads [0-9]*' || echo "THREAD YOK — BAK!"
echo "--- son erisim kayitlari (sure alani gorunmeli) ---"
tail -3 /var/log/nginx/access.log || true
