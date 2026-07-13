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

REM [1/4] Django kurulu degilse bagimliliklari kur (sadece ilk calistirmada)
"%PY%" -c "import django" 2>nul || (
    echo [1/4] Bagimliliklar kuruluyor... ^(ilk calistirma^)
    "%PY%" -m pip install -r requirements.txt || goto :hata
)

REM [2/4] Veritabani semasini guncelle
echo [2/4] Veritabani guncelleniyor...
"%PY%" manage.py migrate --noinput || goto :hata

REM [3/4] Rolleri ve kullanicilari hazirla (idempotent - varsa atlar)
echo [3/4] Roller ve kullanicilar hazirlaniyor...
"%PY%" manage.py kurulum || goto :hata

REM [4/4] Tarayiciyi 4 sn sonra ac ve sunucuyu baslat
echo [4/4] Sunucu baslatiliyor...  Adres: http://127.0.0.1:8000/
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
