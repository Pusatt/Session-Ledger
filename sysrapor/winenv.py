"""Windows ortam keşfi: kayıt defteri (yalnızca okuma), sabit diskler, kullanıcı klasörleri.

Kayıt defteri anahtarları yalnızca KEY_READ ile açılır; hiçbir değer yazılmaz.
Windows dışı sistemlerde fonksiyonlar boş sonuç döndürür (testler için).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

try:  # pragma: no cover - yalnızca Windows
    import winreg  # type: ignore
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore


def _expand(value: str) -> str:
    return os.path.expandvars(value) if value else value


def reg_read(hive_name: str, subkey: str, value_name: str) -> str | None:
    """Kayıt defterinden tek bir değeri salt okunur okur. hive_name: 'HKCU' | 'HKLM'."""
    if winreg is None:
        return None
    hive = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}.get(hive_name)
    if hive is None:
        return None
    views = [0]
    if hive_name == "HKLM":
        views = [winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY]
    for view in views:
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | view) as key:
                val, _typ = winreg.QueryValueEx(key, value_name)
                if isinstance(val, str) and val:
                    return _expand(val)
        except OSError:
            continue
    return None


def fixed_drives() -> list[Path]:
    """Yalnızca sabit (yerel) diskleri döndürür; çıkarılabilir/ağ sürücülerine dokunmaz."""
    if not IS_WINDOWS:
        return []
    drives: list[Path] = []
    try:  # pragma: no cover - yalnızca Windows
        import ctypes

        kernel32 = ctypes.windll.kernel32
        mask = kernel32.GetLogicalDrives()
        for i in range(26):
            if mask & (1 << i):
                root = f"{chr(65 + i)}:\\"
                if kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) == 3:  # DRIVE_FIXED
                    drives.append(Path(root))
    except Exception:
        drives = [Path("C:\\")]
    return drives


def env_path(name: str) -> Path | None:
    v = os.environ.get(name)
    return Path(v) if v else None


def appdata() -> Path | None:
    return env_path("APPDATA")


def local_appdata() -> Path | None:
    return env_path("LOCALAPPDATA")


def program_data() -> Path:
    return env_path("ProgramData") or Path("C:\\ProgramData")


def documents_folders() -> list[Path]:
    """Belgeler klasörlerini (OneDrive yönlendirmeleri dahil) toplar."""
    cands: list[str | None] = []
    for sub in (
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
    ):
        cands.append(reg_read("HKCU", sub, "Personal"))
        # Bilinen klasör GUID'i (Belgeler)
        cands.append(reg_read("HKCU", sub, "{F42EE2D3-909F-4907-8871-4C22FC0BF756}"))
    home = Path.home()
    cands.append(str(home / "Documents"))
    cands.append(str(home / "Belgeler"))
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        base = os.environ.get(var)
        if base:
            cands.append(os.path.join(base, "Documents"))
            cands.append(os.path.join(base, "Belgeler"))
    # Kullanıcı klasöründeki OneDrive* dizinleri
    try:
        for p in home.iterdir():
            if p.name.lower().startswith("onedrive") and p.is_dir():
                cands.append(str(p / "Documents"))
                cands.append(str(p / "Belgeler"))
    except OSError:
        pass
    from .fileio import is_dir, unique_paths

    return [p for p in unique_paths(c for c in cands if c) if is_dir(p)]
