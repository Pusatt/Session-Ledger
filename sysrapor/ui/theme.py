"""Windows 11 benzeri sade, nötr açık/koyu tema."""
from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Tokens:
    name: str
    window: str
    surface: str
    surface_alt: str
    subtle: str
    border: str
    border_strong: str
    text: str
    text_muted: str
    text_faint: str
    accent: str
    accent_hover: str
    accent_text: str
    selection: str
    bar: str
    bar_track: str


LIGHT = Tokens(
    name="light", window="#F3F3F3", surface="#FFFFFF", surface_alt="#FAFAFA", subtle="#F0F0F0",
    border="#E5E5E5", border_strong="#D1D1D1", text="#1A1A1A", text_muted="#5C5C5C", text_faint="#8A8A8A",
    accent="#005FB8", accent_hover="#1A6FC0", accent_text="#FFFFFF", selection="#DCEBF8",
    bar="#3A79C2", bar_track="#EDEDED",
)
DARK = Tokens(
    name="dark", window="#1F1F1F", surface="#2A2A2A", surface_alt="#262626", subtle="#323232",
    border="#363636", border_strong="#454545", text="#F2F2F2", text_muted="#B4B4B4", text_faint="#858585",
    accent="#4CA8E8", accent_hover="#62B4EC", accent_text="#0B1A26", selection="#1F3A52",
    bar="#5AA9E0", bar_track="#353535",
)


def system_prefers_dark() -> bool:
    try:
        scheme = QGuiApplication.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    except Exception:
        pass
    if sys.platform == "win32":  # Salt okunur kayıt defteri kontrolü
        from ..winenv import winreg

        if winreg is not None:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                                    0, winreg.KEY_READ) as k:
                    v, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
                    return int(v) == 0
            except OSError:
                pass
    return False


def ui_font() -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"])
    f.setPointSizeF(9.75)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def mono_font() -> QFont:
    f = QFont()
    f.setFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Monospace"])
    f.setStyleHint(QFont.StyleHint.Monospace)
    f.setPointSizeF(9.5)
    return f


def apply(app: QApplication, t: Tokens) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    c = QColor
    pal.setColor(QPalette.ColorRole.Window, c(t.window))
    pal.setColor(QPalette.ColorRole.WindowText, c(t.text))
    pal.setColor(QPalette.ColorRole.Base, c(t.surface))
    pal.setColor(QPalette.ColorRole.AlternateBase, c(t.surface_alt))
    pal.setColor(QPalette.ColorRole.Text, c(t.text))
    pal.setColor(QPalette.ColorRole.Button, c(t.surface))
    pal.setColor(QPalette.ColorRole.ButtonText, c(t.text))
    pal.setColor(QPalette.ColorRole.Highlight, c(t.selection))
    pal.setColor(QPalette.ColorRole.HighlightedText, c(t.text))
    pal.setColor(QPalette.ColorRole.ToolTipBase, c(t.surface))
    pal.setColor(QPalette.ColorRole.ToolTipText, c(t.text))
    pal.setColor(QPalette.ColorRole.PlaceholderText, c(t.text_faint))
    pal.setColor(QPalette.ColorRole.Link, c(t.accent))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, c(t.text_faint))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(t))


def stylesheet(t: Tokens) -> str:
    return f"""
QWidget {{ color: {t.text}; }}
QMainWindow, QWidget#root {{ background: {t.window}; }}
QToolTip {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border_strong};
           padding: 4px 6px; border-radius: 4px; }}

QLabel#title {{ font-size: 15pt; font-weight: 600; }}
QLabel#subtitle {{ color: {t.text_muted}; }}
QLabel#muted {{ color: {t.text_muted}; }}
QLabel#faint {{ color: {t.text_faint}; }}
QLabel#sectionTitle {{ font-weight: 600; font-size: 10.5pt; }}

/* Özet kartları */
QFrame#card {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 8px; }}
QLabel#cardCaption {{ color: {t.text_muted}; font-size: 9pt; }}
QLabel#cardValue {{ font-size: 18pt; font-weight: 600; }}
QLabel#cardHint {{ color: {t.text_faint}; font-size: 8.75pt; }}

/* Düğmeler */
QPushButton {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-bottom-color: {t.border_strong};
              border-radius: 5px; padding: 6px 14px; min-height: 20px; }}
QPushButton:hover {{ background: {t.surface_alt}; }}
QPushButton:pressed {{ background: {t.subtle}; color: {t.text_muted}; }}
QPushButton:disabled {{ color: {t.text_faint}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.accent_text}; border: 1px solid {t.accent}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {t.accent_hover}; border-color: {t.accent_hover}; }}
QPushButton#primary:disabled {{ background: {t.border_strong}; border-color: {t.border_strong}; color: {t.text_faint}; }}
QToolButton#ghost {{ background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 5px 8px;
                     color: {t.text_muted}; }}
QToolButton#ghost:hover {{ background: {t.subtle}; color: {t.text}; }}

/* Bölümlü aralık seçici */
QFrame#segmented {{ background: {t.subtle}; border: 1px solid {t.border}; border-radius: 6px; }}
QPushButton#segment {{ background: transparent; border: none; border-radius: 4px; padding: 5px 14px;
                       color: {t.text_muted}; }}
QPushButton#segment:hover {{ color: {t.text}; }}
QPushButton#segment:checked {{ background: {t.surface}; color: {t.text}; font-weight: 600;
                               border: 1px solid {t.border}; }}

/* Arama */
QLineEdit {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-bottom: 1px solid {t.text_faint};
            border-radius: 5px; padding: 6px 10px; selection-background-color: {t.accent};
            selection-color: {t.accent_text}; }}
QLineEdit:focus {{ border-bottom: 2px solid {t.accent}; }}

/* Sekmeler */
QTabWidget::pane {{ border: 1px solid {t.border}; border-radius: 8px; background: {t.surface}; top: -1px; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; border: none; padding: 8px 2px 9px 2px; margin-right: 22px;
               color: {t.text_muted}; border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {t.text}; }}
QTabBar::tab:selected {{ color: {t.text}; font-weight: 600; border-bottom: 2px solid {t.accent}; }}

/* Tablolar */
QTableView {{ background: {t.surface}; alternate-background-color: {t.surface_alt}; border: none;
             gridline-color: transparent; selection-background-color: {t.selection}; selection-color: {t.text};
             outline: 0; }}
QTableView::item {{ padding: 0 10px; border-bottom: 1px solid {t.border}; }}
QTableView::item:selected {{ background: {t.selection}; color: {t.text}; }}
QHeaderView {{ background: {t.surface}; }}
QHeaderView::section {{ background: {t.surface}; color: {t.text_muted}; border: none;
                       border-bottom: 1px solid {t.border_strong}; padding: 8px 10px; font-weight: 600; font-size: 9pt; }}
QHeaderView::section:hover {{ color: {t.text}; }}
QTableCornerButton::section {{ background: {t.surface}; border: none; }}

QPlainTextEdit {{ background: {t.surface}; border: none; padding: 14px 16px;
                  selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}

QStatusBar {{ background: {t.window}; color: {t.text_muted}; border-top: 1px solid {t.border}; }}
QStatusBar QLabel {{ color: {t.text_muted}; padding: 0 6px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t.border_strong}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t.text_faint}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t.border_strong}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QSplitter::handle {{ background: transparent; }}
QMenu {{ background: {t.surface}; border: 1px solid {t.border_strong}; border-radius: 6px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t.subtle}; }}
"""


def set_dark_titlebar(widget, dark: bool) -> None:
    """Windows 10/11'de başlık çubuğunu temaya uydurur (yalnızca görünüm)."""
    if sys.platform != "win32":
        return
    try:  # pragma: no cover
        import ctypes

        hwnd = int(widget.winId())
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (yeni / eski)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
    except Exception:
        pass
