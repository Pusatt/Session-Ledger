"""Güvenli, salt okunur dosya erişimi yardımcıları.

Hiçbir fonksiyon dosya yazmaz, silmez veya kilitlemez. Tüm hatalar yutulur ve
boş sonuç döndürülür; böylece erişilemeyen bir dosya taramayı durdurmaz.
"""
from __future__ import annotations

import gzip
import os
from datetime import datetime
from pathlib import Path

MAX_BYTES = 64 * 1024 * 1024  # Tek dosya için okuma üst sınırı


def _decode(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1254", errors="replace")


def read_text(path: os.PathLike | str, max_bytes: int = MAX_BYTES) -> str:
    """Metin dosyasını salt okunur açar; .gz ise açarak okur. Hata durumunda ''."""
    p = Path(path)
    try:
        with open(p, "rb") as fh:  # yalnızca okuma kipi
            if p.suffix.lower() == ".gz":
                with gzip.GzipFile(fileobj=fh, mode="rb") as gz:
                    raw = gz.read(max_bytes)
            else:
                raw = fh.read(max_bytes)
    except (OSError, EOFError, gzip.BadGzipFile, ValueError):
        return ""
    return _decode(raw)


def read_lines(path: os.PathLike | str, max_bytes: int = MAX_BYTES) -> list[str]:
    return read_text(path, max_bytes).splitlines()


def file_times(path: os.PathLike | str) -> tuple[datetime | None, datetime | None]:
    """(oluşturma, değiştirilme) zamanlarını yerel saat olarak döndürür."""
    try:
        st = os.stat(path)
    except OSError:
        return None, None
    ctime = getattr(st, "st_birthtime", None) or st.st_ctime
    return datetime.fromtimestamp(ctime), datetime.fromtimestamp(st.st_mtime)


def is_dir(path: os.PathLike | str | None) -> bool:
    if not path:
        return False
    try:
        return Path(path).is_dir()
    except OSError:
        return False


def is_file(path: os.PathLike | str | None) -> bool:
    if not path:
        return False
    try:
        return Path(path).is_file()
    except OSError:
        return False


def safe_glob(directory: os.PathLike | str | None, pattern: str) -> list[Path]:
    if not is_dir(directory):
        return []
    try:
        return sorted(p for p in Path(directory).glob(pattern) if is_file(p))
    except OSError:
        return []


def safe_listdir(directory: os.PathLike | str | None) -> list[Path]:
    if not is_dir(directory):
        return []
    try:
        return sorted(Path(directory).iterdir())
    except OSError:
        return []


def norm_key(path: os.PathLike | str) -> str:
    """Yolları tekilleştirmek için normalize anahtar (Windows'ta büyük/küçük harf duyarsız)."""
    try:
        p = os.path.realpath(str(path))
    except (OSError, ValueError):
        p = str(path)
    return os.path.normcase(os.path.normpath(p))


def unique_paths(paths) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for p in paths:
        if not p:
            continue
        k = norm_key(p)
        if k in seen:
            continue
        seen.add(k)
        out.append(Path(p))
    return out


__all__ = [
    "read_text", "read_lines", "file_times", "is_dir", "is_file",
    "safe_glob", "safe_listdir", "norm_key", "unique_paths",
]
