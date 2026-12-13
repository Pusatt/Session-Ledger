@echo off
setlocal EnableExtensions
cd /d "%~dp0"
rem VS Code (Code Runner vb.) icinden calisinca "pause" sonsuza kadar bekler; orada atla.
set "DOPAUSE=1"
if defined VSCODE_PID set "DOPAUSE="
if defined VSCODE_CWD set "DOPAUSE="
if defined TERM_PROGRAM set "DOPAUSE="
if /i "%~1"=="nopause" set "DOPAUSE="
if /i "%~2"=="nopause" set "DOPAUSE="
title Sistem Gunluk Raporu - Nuitka derleme
echo ============================================================
echo  Sistem Gunluk Raporu - Nuitka derleme
echo  Klasor: %CD%
echo ============================================================
echo.

set "STEP=0/7 Proje dosyalari kontrol ediliyor"
echo [%STEP%]
if not exist "main.py" goto :nofiles
if not exist "requirements-build.txt" goto :nofiles
if not exist "requirements-dev.txt" goto :nofiles

set "STEP=1/7 Python araniyor"
echo.
echo [%STEP%]
set "PY="
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto :havepy
python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=python"
if not defined PY goto :nopython
:havepy
echo   Kullanilan komut: %PY%
%PY% -c "import sys; print('   Python', sys.version.split()[0], '-', sys.executable)"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 goto :oldpython

set "STEP=2/7 Sanal ortam (.venv) hazirlaniyor"
echo.
echo [%STEP%]
if exist ".venv\Scripts\python.exe" goto :venvok
if exist ".venv" rmdir /s /q ".venv"
%PY% -m venv .venv
if errorlevel 1 goto :fail
:venvok
set "VPY=%CD%\.venv\Scripts\python.exe"
if not exist "%VPY%" goto :fail
"%VPY%" -c "import sys; print('   Sanal ortam Python', sys.version.split()[0])"

set "STEP=3/7 pip guncelleniyor"
echo.
echo [%STEP%]
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 echo   Uyari: pip guncellenemedi, mevcut surumle devam ediliyor.

set "STEP=4/7 Paketler kuruluyor (internet gerekir, ilk seferde birkac dakika surebilir)"
echo.
echo [%STEP%]
"%VPY%" -m pip install -r requirements-build.txt -r requirements-dev.txt
if errorlevel 1 goto :fail

set "STEP=5/7 Testler calistiriliyor (sadece kontrol amacli, derlemeyi durdurmaz)"
echo.
echo [%STEP%]
if /i "%~1"=="notest" goto :skiptests
if /i "%~2"=="notest" goto :skiptests
"%VPY%" -m pytest -q -p no:cacheprovider tests
if errorlevel 1 echo   UYARI: Bazi testler basarisiz oldu. Derlemeye yine de devam ediliyor.
if errorlevel 1 echo   Bu ciktiyi gonderirseniz sorunu inceleyebilirim.
goto :aftertests
:skiptests
echo   Testler atlandi.
:aftertests

set "STEP=6/7 Eski derleme klasoru temizleniyor"
echo.
echo [%STEP%]
if exist "dist_nuitka" rmdir /s /q "dist_nuitka"
if exist "dist_nuitka" goto :fail

set "STEP=7/7 Nuitka ile derleniyor (Visual Studio Build Tools gerekir, 5-15 dk surebilir)"
echo.
echo [%STEP%]
set "MODE=standalone"
if /i "%~1"=="onefile" set "MODE=onefile"
rem Surum bilgisi, simge ve diger ayarlar main.py icindeki "# nuitka-project:" satirlarindadir.
"%VPY%" -m nuitka --mode=%MODE% main.py
if errorlevel 1 goto :fail
set "OUTDIR=%CD%\dist_nuitka\main.dist"
if /i "%MODE%"=="onefile" set "OUTDIR=%CD%\dist_nuitka"
set "OUTEXE=%OUTDIR%\SistemRaporu.exe"
if not exist "%OUTEXE%" goto :fail
goto :success

:success
echo.
echo ============================================================
echo  BASARILI. Programi su konumdan calistirin:
echo    %OUTEXE%
echo ============================================================
echo.
if defined DOPAUSE start "" explorer.exe "%OUTDIR%"
if defined DOPAUSE pause
exit /b 0

:nofiles
echo.
echo HATA: main.py veya requirements dosyalari bu klasorde bulunamadi.
echo Zip dosyasini once bir klasore CIKARIN (sag tik ^> Tumunu ayikla),
echo sonra cikan klasordeki bat dosyasini calistirin. Zip icinden dogrudan calismaz.
goto :end_fail

:nopython
echo.
echo HATA: Python bulunamadi.
echo  1) https://www.python.org/downloads/ adresinden Python 3.12 veya 3.13 kurun.
echo  2) Kurulumun ilk ekraninda "Add python.exe to PATH" kutusunu isaretleyin.
echo  3) Ayarlar ^> Uygulamalar ^> Gelismis uygulama ayarlari ^> Uygulama yurutme diger adlari
echo     altindaki "python.exe" ve "python3.exe" (Microsoft Store) kisayollarini kapatin.
echo  4) Bu pencereyi kapatip bat dosyasini yeniden calistirin.
goto :end_fail

:oldpython
echo.
echo HATA: Python 3.10 veya ustu gerekiyor. Lutfen Python 3.12 / 3.13 kurun.
goto :end_fail

:fail
echo.
echo ============================================================
echo  HATA: Su adimda durdu:
echo    %STEP%
echo  Yukaridaki son hata satirlarini kopyalayip gonderebilirsiniz.
echo ============================================================
goto :end_fail

:end_fail
echo.
if defined DOPAUSE pause
exit /b 1
