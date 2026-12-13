# -*- mode: python ; coding: utf-8 -*-
# PyInstaller yapılandırması - UPX KAPALI, konsol penceresi yok, yönetici izni istemez.
#
# Varsayılan: klasör (onedir) çıktısı -> dist\SistemRaporu\SistemRaporu.exe
#   Antivirüs yanlış pozitiflerini en aza indirir ve daha hızlı açılır.
# Tek dosya istenirse:  set ONEFILE=1  &&  pyinstaller --clean --noconfirm SistemRaporu.spec
import os

ONEFILE = os.environ.get("ONEFILE") == "1"
APP = "SistemRaporu"

# Kullanılmayan Qt modülleri ve Python paketleri pakete girmesin
EXCLUDES = [
    "tkinter", "unittest", "pydoc", "doctest", "pytest", "_pytest", "setuptools", "pip",
    "PySide6.QtNetwork", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel",
    "PySide6.QtWebSockets", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtSql", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.Qt3DCore",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtSerialPort", "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets", "PySide6.QtSvg", "PySide6.QtSvgWidgets", "PySide6.QtXml",
    "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("assets/app.ico", "assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe_kwargs = dict(
    name=APP,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                 # UPX kesinlikle kullanılmıyor
    upx_exclude=[],
    console=False,             # Pencereli uygulama
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app.ico",
    version="version_info.txt",
    uac_admin=False,           # requestedExecutionLevel = asInvoker
    uac_uiaccess=False,
)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **exe_kwargs)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **exe_kwargs)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[], name=APP)
