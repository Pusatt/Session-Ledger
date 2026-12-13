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
title Sistem Gunluk Raporu - PyInstaller derleme
echo ============================================================
echo  Sistem Gunluk Raporu - PyInstaller derleme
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

set "STEP=6/7 Eski derleme klasorleri temizleniyor"
echo.
echo [%STEP%]
rem Ara dosyalar proje klasorune degil gecici klasore yazilir; eski "build" klasoru kafa karistirmasin diye silinir.
set "WORK=%TEMP%\SistemRaporu_pyi_build"
if exist "build" rmdir /s /q "build"
if exist "%WORK%" rmdir /s /q "%WORK%"
if exist "dist" rmdir /s /q "dist"
if exist "dist" goto :distlocked

set "STEP=7/7 PyInstaller ile EXE olusturuluyor (UPX kapali)"
echo.
echo [%STEP%]
set "ONEFILE="
if /i "%~1"=="onefile" set "ONEFILE=1"
if /i "%~2"=="onefile" set "ONEFILE=1"
"%VPY%" -m PyInstaller --clean --noconfirm --workpath "%WORK%" --distpath "%CD%\dist" SistemRaporu.spec
if errorlevel 1 goto :fail
if exist "%WORK%" rmdir /s /q "%WORK%"
if exist "build" rmdir /s /q "build"

set "STEP=Cikti dogrulaniyor"
echo.
echo [%STEP%]
if defined ONEFILE goto :check_onefile
set "OUTDIR=%CD%\dist\SistemRaporu"
set "OUTEXE=%OUTDIR%\SistemRaporu.exe"
if not exist "%OUTEXE%" goto :noexe
if not exist "%OUTDIR%\_internal" goto :nodll
"%VPY%" -c "import sys,os; d=os.path.join(r'%OUTDIR%','_internal','python%%d%%d.dll' %% sys.version_info[:2]); print('   Kontrol:', d); sys.exit(0 if os.path.isfile(d) else 1)"
if errorlevel 1 goto :nodll
goto :success
:check_onefile
set "OUTDIR=%CD%\dist"
set "OUTEXE=%OUTDIR%\SistemRaporu.exe"
if not exist "%OUTEXE%" goto :noexe
for %%F in ("%OUTEXE%") do set "OUTSIZE=%%~zF"
set /a OUTMB=%OUTSIZE% / 1048576
echo   Tek dosya olusturuldu: %OUTEXE%  (%OUTMB% MB)
if %OUTMB% LSS 10 goto :noexe
echo.
echo   NOT: Tek dosyali surum baska bir bilgisayara tek basina kopyalanabilir; Python gerekmez.
echo   Her acilista kendini gecici klasore actigi icin ilk acilis birkac saniye surebilir.
echo   Antivirus uyari olasiligi klasor surumune gore biraz daha yuksektir.
goto :success

:distlocked
echo.
echo HATA: "dist" klasoru silinemedi. SistemRaporu.exe acik olabilir; kapatip tekrar deneyin.
goto :end_fail

:noexe
echo.
echo HATA: Derleme bitti ama %OUTEXE% bulunamadi.
echo Antivirus programi dosyayi karantinaya almis olabilir; karantina listesini kontrol edin.
goto :end_fail

:nodll
echo.
echo HATA: %OUTDIR%\_internal icinde Python DLL dosyasi yok.
echo Antivirus programi dosyayi silmis/karantinaya almis olabilir. Karantinadan geri yukleyip
echo proje klasorunu Windows Guvenligi ^> Dislamalar listesine ekleyin ve betigi tekrar calistirin.
goto :end_fail

:success

:success
echo.
echo ============================================================
echo  BASARILI. Programi SADECE su konumdan calistirin:
echo    %OUTEXE%
echo.
if defined ONEFILE echo  Bu tek dosyadir; baska bilgisayara yalnizca bu exe'yi gondermeniz yeterli.
if not defined ONEFILE echo  Not: Klasor surumunde SistemRaporu.exe, yanindaki "_internal" klasoru ile birlikte calisir.
if not defined ONEFILE echo  Baska bilgisayara TEK EXE gondermek icin build_tek_dosya.bat dosyasini kullanin.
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
