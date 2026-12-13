"""Session Ledger (Sistem Günlük Raporu) - giriş noktası.

Uygulama yalnızca elle çalıştırıldığında yerel günlük dosyalarını salt okunur
olarak tarar; arka planda kalmaz, ağ bağlantısı açmaz, kayıt defterine yazmaz.
"""
# --- Nuitka derleme ayarlari (build_nuitka.bat bunlari kullanir; --mode komut satirindan verilir)
# nuitka-project: --enable-plugins=pyside6
# nuitka-project: --msvc=latest
# nuitka-project: --windows-console-mode=disable
# nuitka-project: --windows-icon-from-ico={MAIN_DIRECTORY}/assets/app.ico
# nuitka-project: --include-data-files={MAIN_DIRECTORY}/assets/app.ico=assets/app.ico
# nuitka-project: --nofollow-import-to=tkinter,unittest,pytest,_pytest,tests,setuptools,pip
# nuitka-project: --company-name=Session Ledger
# nuitka-project: --product-name=Sistem Günlük Raporu
# nuitka-project: --file-description=Sistem Günlük Raporu
# nuitka-project: --file-version=1.1.0.0
# nuitka-project: --product-version=1.1.0.0
# nuitka-project: --copyright=© 2026 Session Ledger katkıcıları. MIT Lisansı.
# nuitka-project: --output-filename=SistemRaporu.exe
# nuitka-project: --output-dir={MAIN_DIRECTORY}/dist_nuitka
# nuitka-project: --remove-output
# nuitka-project: --assume-yes-for-downloads
from __future__ import annotations

import os
import sys
from pathlib import Path


def resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def main() -> int:
    # Ağ ve erişilebilirlik dışı Qt eklentilerinin gereksiz yüklenmesini önle
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtWidgets import QApplication

    from sysrapor import APP_ID, APP_NAME, __version__
    from sysrapor.archive import Archive
    from sysrapor.ui import theme
    from sysrapor.ui.main_window import MainWindow

    if sys.platform == "win32":
        try:  # Görev çubuğunda doğru simge/gruplama için (yalnızca süreç içi ayar)
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"Local.{APP_ID}.{__version__}")
        except Exception:
            pass

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setFont(theme.ui_font())

    icon_file = resource_path("assets/app.ico")
    icon = QIcon(str(icon_file)) if icon_file.exists() else None
    if icon:
        app.setWindowIcon(icon)

    archive = Archive()
    win = MainWindow(archive, icon)
    win.show()
    code = app.exec()
    archive.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
