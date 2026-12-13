"""Kaynak: Minecraft (resmi başlatıcı) ve TLauncher.

Taranan oyun dizinleri:
- %APPDATA%\\.minecraft
- launcher_profiles.json içindeki özel "gameDir" yolları
- %APPDATA%\\.tlauncher\\tlauncher-2.0.properties içindeki minecraft.gamedir
- <oyun dizini>\\versions\\*\\logs alt klasörleri
Hem latest.log hem tarihli YYYY-AA-GG-N.log.gz arşivleri okunur.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .. import winenv
from ..fileio import file_times, is_dir, is_file, read_lines, read_text, safe_glob, safe_listdir, unique_paths
from ..models import Session

SOURCE_VANILLA = "Minecraft"
SOURCE_TL = "TLauncher"

# [18:20:11] / [18:20:11.123] / [13Dec2026 18:20:11.123]
_LINE_TS = re.compile(r"^\[(?:(\d{1,2}[A-Za-z]{3}\d{4})\s+)?(\d{2}):(\d{2}):(\d{2})(?:[.,]\d+)?\]")
_ARCHIVE_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})-\d+\.log(?:\.gz)?$", re.I)
_TL_MARKERS = ("tlauncher", "tlskincape", "org.tlauncher")
_VERSION_PATTERNS = [
    re.compile(r"Loading Minecraft\s+(\d[\w.\-]*)", re.I),
    re.compile(r"for MC\s+(\d[\w.\-]*)", re.I),
    re.compile(r"Minecraft(?: Version)?[:\s]+(1\.\d+(?:\.\d+)?)\b", re.I),
    re.compile(r"--version[,\s]+([\w.\-]+)"),
]
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _forge_date(s: str) -> date | None:
    m = re.match(r"(\d{1,2})([A-Za-z]{3})(\d{4})", s)
    if not m or m.group(2).lower() not in _MONTHS:
        return None
    try:
        return date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
    except ValueError:
        return None


def _timeline(lines: list[str]) -> tuple[list[datetime | timedelta], bool]:
    """Satır zamanlarını döndürür.

    Satırlarda tarih varsa mutlak datetime listesi (True), yoksa ilk satırdan
    itibaren geçen süre (gece yarısı geçişleri hesaba katılarak) timedelta listesi (False).
    """
    abs_points: list[datetime] = []
    rel_points: list[timedelta] = []
    first: time | None = None
    day_offset = 0
    prev_secs = None
    for line in lines:
        m = _LINE_TS.match(line)
        if not m:
            continue
        hh, mi, ss = int(m.group(2)), int(m.group(3)), int(m.group(4))
        if hh > 23 or mi > 59 or ss > 59:
            continue
        if m.group(1):
            d = _forge_date(m.group(1))
            if d:
                abs_points.append(datetime.combine(d, time(hh, mi, ss)))
                continue
        secs = hh * 3600 + mi * 60 + ss
        if first is None:
            first = time(hh, mi, ss)
            first_secs = secs
        if prev_secs is not None and secs + 3600 < prev_secs:  # gece yarısı geçti
            day_offset += 1
        prev_secs = secs
        rel_points.append(timedelta(days=day_offset, seconds=secs - first_secs))
    if abs_points:
        return abs_points, True
    if first is not None:
        # İlk zamanı da taşımak için 0. elemana ilk saat bilgisi ekle
        return [timedelta(hours=first.hour, minutes=first.minute, seconds=first.second)] + rel_points, False
    return [], False


def detect_version(lines: list[str], path: Path | None = None) -> str:
    for line in lines[:4000]:
        for pat in _VERSION_PATTERNS:
            if m := pat.search(line):
                return m.group(1)
    if path is not None:
        parts = [p for p in path.parts]
        low = [p.lower() for p in parts]
        if "versions" in low:
            i = len(low) - 1 - low[::-1].index("versions")
            if i + 1 < len(parts) and parts[i + 1].lower() != "logs":
                return parts[i + 1]
    return ""


def is_tl(lines: list[str], path: Path | None) -> bool:
    if path is not None and any(mk in str(path).lower() for mk in _TL_MARKERS):
        return True
    for line in lines:
        low = line.lower()
        if any(mk in low for mk in _TL_MARKERS):
            return True
    return False


def parse_java_log(lines: list[str], path: Path, mtime: datetime | None = None) -> Session | None:
    """Tek bir günlük dosyasından oturum çıkarır."""
    points, absolute = _timeline(lines)
    if not points:
        return None
    estimated = False
    if absolute:
        start, end = min(points), max(points)
    else:
        first_tod: timedelta = points[0]  # type: ignore[assignment]
        span: timedelta = points[-1]       # type: ignore[assignment]
        m = _ARCHIVE_NAME.match(path.name)
        if m:
            d = datetime.strptime(m.group(1), "%Y-%m-%d")
            start = d + first_tod
            end = start + span
            # Arşiv dosyası oturum bittikten sonra oluşur; tutarsızsa bir gün geri al
            if mtime and end > mtime + timedelta(minutes=5):
                start -= timedelta(days=1)
                end -= timedelta(days=1)
        elif mtime is not None:
            # latest.log: son satır, dosyanın son değiştirilme gününe aittir
            last_tod = (first_tod + span)
            last_tod = timedelta(seconds=last_tod.total_seconds() % 86400)
            end = datetime.combine(mtime.date(), time()) + last_tod
            if end > mtime + timedelta(minutes=5):
                end -= timedelta(days=1)
            start = end - span
        else:
            return None
    if end <= start:
        return None
    version = detect_version(lines, path)
    source = SOURCE_TL if is_tl(lines, path) else SOURCE_VANILLA
    app = f"Minecraft {version}".strip() if version else "Minecraft"
    return Session(source=source, app=app, app_key=app.lower(), start=start, end=end,
                   estimated=estimated, origin=path.name)


# ------------------------------------------------------------------ keşif

def _props_value(text: str, key: str) -> str | None:
    """Java .properties değeri (kaçış karakterleri çözülerek)."""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "!")):
            continue
        m = re.match(r"((?:\\.|[^=:\s\\])+)\s*[=:\s]\s*(.*)$", line)
        if not m:
            continue
        k = re.sub(r"\\(.)", r"\1", m.group(1))
        if k == key:
            v = m.group(2)
            v = re.sub(r"\\u([0-9a-fA-F]{4})", lambda x: chr(int(x.group(1), 16)), v)
            v = re.sub(r"\\(.)", r"\1", v)
            return v.strip()
    return None


def game_dirs() -> list[Path]:
    ad = winenv.appdata()
    cands: list[Path] = []
    if ad:
        base = ad / ".minecraft"
        cands.append(base)
        for prof_file in ("launcher_profiles.json", "launcher_profiles_microsoft_store.json",
                          "TlauncherProfiles.json"):
            pf = base / prof_file
            if is_file(pf):
                try:
                    data = json.loads(read_text(pf, max_bytes=8 * 1024 * 1024) or "{}")
                except (ValueError, TypeError):
                    data = {}
                profiles = data.get("profiles") if isinstance(data, dict) else None
                if isinstance(profiles, dict):
                    for prof in profiles.values():
                        if isinstance(prof, dict) and isinstance(prof.get("gameDir"), str):
                            cands.append(Path(prof["gameDir"]))
        tl = ad / ".tlauncher"
        for props in (tl / "tlauncher-2.0.properties", tl / "legacy" / "Minecraft" / "tlauncher-2.0.properties"):
            if is_file(props):
                v = _props_value(read_text(props, max_bytes=1024 * 1024), "minecraft.gamedir")
                if v:
                    cands.append(Path(v))
        cands.append(tl / "legacy" / "Minecraft" / "game")
    return [p for p in unique_paths(cands) if is_dir(p)]


def log_dirs(dirs: list[Path]) -> list[Path]:
    out: list[Path] = []
    for g in dirs:
        out.append(g / "logs")
        for v in safe_listdir(g / "versions"):
            if is_dir(v):
                out.append(v / "logs")
    return [d for d in unique_paths(out) if is_dir(d)]


def collect() -> tuple[list[Session], int]:
    out: list[Session] = []
    n = 0
    for d in log_dirs(game_dirs()):
        files = [f for f in safe_glob(d, "*.log*")
                 if f.name.lower() == "latest.log" or _ARCHIVE_NAME.match(f.name)]
        for f in files:
            n += 1
            _ct, mt = file_times(f)
            s = parse_java_log(read_lines(f), f, mt)
            if s:
                out.append(s)
    return out, n
