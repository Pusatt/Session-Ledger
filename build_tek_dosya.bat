@echo off
rem Baska bilgisayara gonderilebilecek TEK DOSYA exe olusturur: dist\SistemRaporu.exe
rem (UPX kapali, yonetici izni istemez, surum bilgisi ve simge ayni.)
call "%~dp0build_pyinstaller.bat" onefile %1
