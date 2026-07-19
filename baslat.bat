@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==============================================
echo    SANTIYE TAKIP - Otomatik Baslatma
echo ==============================================
echo.

REM [0/4] Python yorumlayicisini bul: once venv, sonra sistem PATH
set "PY="
if exist "%~dp0venv\Scripts\python.exe" (
    set "PY=%~dp0venv\Scripts\python.exe"
) else (
    where python >nul 2>nul && set "PY=python"
)

if not defined PY (
    echo [HATA] Python bulunamadi.
    echo   - Proje icinde venv klasoru yok VE sistemde 'python' PATH'te degil.
    echo   - Python 3'u kurup "Add to PATH" secenegini isaretleyin ya da venv olusturun.
    echo.
    pause
    exit /b 1
)
echo Python: %PY%
echo.

REM [1/5] Django kurulu degilse bagimliliklari kur (sadece ilk calistirmada)
"%PY%" -c "import django" 2>nul || (
    echo [1/5] Bagimliliklar kuruluyor... ^(ilk calistirma^)
    "%PY%" -m pip install -r requirements.txt || goto :hata
)

REM [2/5] MySQL/MariaDB calisiyor mu? Degilse baslatmayi dene.
REM   NOT: Bu adim YALNIZCA yerel gelistirme icindir. Canli sunucuda (Linux)
REM   MariaDB'yi systemd yonetir; bu .bat orada hic calismaz.
echo [2/5] MySQL kontrol ediliyor...
call :mysql_hazirla || goto :hata

REM [3/5] Veritabani semasini guncelle
echo [3/5] Veritabani guncelleniyor...
"%PY%" manage.py migrate --noinput || goto :hata

REM [4/5] Rolleri ve kullanicilari hazirla (idempotent - varsa atlar)
echo [4/5] Roller ve kullanicilar hazirlaniyor...
"%PY%" manage.py kurulum || goto :hata

REM [5/5] Tarayiciyi 4 sn sonra ac ve sunucuyu baslat
echo [5/5] Sunucu baslatiliyor...  Adres: http://127.0.0.1:8000/
echo       Durdurmak icin bu pencerede CTRL+C yapin.
echo.
start "" /min cmd /c "timeout /t 4 >nul & start "" http://127.0.0.1:8000/"
"%PY%" manage.py runserver
goto :son

:hata
echo.
echo [HATA] Yukaridaki adimlardan biri basarisiz oldu. Mesaji okuyun.
echo.

:son
pause
goto :eof


REM ============================================================
REM  Alt yordam: MySQL/MariaDB'yi hazir et (yerel gelistirme)
REM   - Zaten calisiyorsa (3306 acik) dokunma.
REM   - Kapaliysa MYSQLD_PATH (yoksa XAMPP varsayilani) ile baslat.
REM   - Hicbiri yoksa net uyari verip hata dondur (cokme yok).
REM ============================================================
:mysql_hazirla
"%PY%" -c "import socket,sys; s=socket.socket(); s.settimeout(1); r=s.connect_ex(('127.0.0.1',3306)); s.close(); sys.exit(0 if r==0 else 1)"
if not errorlevel 1 (
    echo       MySQL zaten calisiyor.
    exit /b 0
)
if defined MYSQLD_PATH (
    set "MYSQLD=%MYSQLD_PATH%"
) else (
    set "MYSQLD=C:\xampp\mysql\bin\mysqld.exe"
)
if not exist "%MYSQLD%" (
    echo [HATA] MySQL calismiyor ve otomatik bulunamadi.
    echo   Cozum: XAMPP Control Panel'den MySQL'i "Start" edin, VEYA
    echo          MYSQLD_PATH ortam degiskenine mysqld.exe tam yolunu verin.
    exit /b 1
)
for %%d in ("%MYSQLD%") do set "MYSQLD_DIR=%%~dpd"
echo       MySQL kapali, baslatiliyor...
if exist "%MYSQLD_DIR%my.ini" (
    start "MariaDB" /min "%MYSQLD%" --defaults-file="%MYSQLD_DIR%my.ini"
) else (
    start "MariaDB" /min "%MYSQLD%"
)
for /l %%i in (1,1,15) do (
    "%PY%" -c "import socket,sys; s=socket.socket(); s.settimeout(1); r=s.connect_ex(('127.0.0.1',3306)); s.close(); sys.exit(0 if r==0 else 1)"
    if not errorlevel 1 (
        echo       MySQL basladi.
        exit /b 0
    )
    "%PY%" -c "import time; time.sleep(1)"
)
echo [HATA] MySQL baslatildi ama 3306 portu 15 sn icinde acilmadi.
exit /b 1
