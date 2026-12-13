"""Kaynak: Riot Games istemcileri.

- VALORANT: %LOCALAPPDATA%\\VALORANT\\Saved\\Logs\\ShooterGame*.log
  (Unreal Engine günlüğü: "Log file open/closed" satırları yerel saat,
  köşeli parantezli satır zamanları UTC'dir.)
- League of Legends: <kurulum>\\Logs\\GameLogs\\<tarih>\\*_r3dlog.txt
  (Klasör/dosya adı maç başlangıcını, satır başındaki saniye sayacı geçen süreyi verir.)
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import winenv
from ..fileio import file_times, is_dir, is_file, read_lines, read_text, safe_glob, safe_listdir, unique_paths
from ..models import Session

SOURCE = "Riot Games"
APP_SHOOTER = "VALORANT"
APP_MOBA = "League of Legends"

# ------------------------------------------------------------------ Unreal günlüğü
_UE_OPEN = re.compile(r"Log file open,\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\s+(\d{1,2}):(\d{2}):(\d{2})")
_UE_CLOSE = re.compile(r"Log file closed,\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\s+(\d{1,2}):(\d{2}):(\d{2})")
_UE_LINE = re.compile(r"^\[(\d{4})\.(\d{2})\.(\d{2})-(\d{2})\.(\d{2})\.(\d{2})(?::\d+)?\]")
_UE_BACKUP = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})-(\d{2})\.(\d{2})\.(\d{2})")


def _ue_local(m) -> datetime | None:
    mo, d, y, hh, mi, ss = (int(x) for x in m.groups())
    if y < 100:
        y += 2000
    try:
        return datetime(y, mo, d, hh, mi, ss)
    except ValueError:
        return None


def _utc_to_local(y, mo, d, hh, mi, ss) -> datetime | None:
    try:
        dt = datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss), tzinfo=timezone.utc)
    except ValueError:
        return None
    return dt.astimezone().replace(tzinfo=None)


def _naive(y, mo, d, hh, mi, ss) -> datetime | None:
    try:
        return datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss))
    except ValueError:
        return None


def parse_unreal_log(lines: list[str], name: str = "", ctime: datetime | None = None,
                     mtime: datetime | None = None) -> Session | None:
    start = end = None
    first_utc = last_utc = None
    for line in lines:
        if start is None and (m := _UE_OPEN.search(line)):
            start = _ue_local(m)
            continue
        if m := _UE_CLOSE.search(line):
            end = _ue_local(m)
            continue
        if m := _UE_LINE.match(line):
            t = _naive(*m.groups())
            if t:
                if first_utc is None:
                    first_utc = t
                last_utc = t

    # UTC satır zamanlarını yerel saate çevir: mümkünse dosyanın kendi
    # "Log file open" (yerel) ile ilk UTC satırı arasındaki farkı kullan.
    offset: timedelta | None = None
    if start is not None and first_utc is not None:
        diff = (start - first_utc).total_seconds()
        q = round(diff / 900) * 900
        if abs(q) <= 14 * 3600 and abs(diff - q) <= 120:
            offset = timedelta(seconds=q)

    def to_local(t: datetime | None) -> datetime | None:
        if t is None:
            return None
        if offset is not None:
            return t + offset
        return t.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)

    estimated = False
    if start is None:
        start = to_local(first_utc)
    if start is None and (m := _UE_BACKUP.search(name)):
        start = _utc_to_local(*m.groups())
    if start is None:
        start = ctime
    if end is None or (start and end < start):
        estimated = True
        last_local = to_local(last_utc)
        end = last_local if (last_local and start and last_local >= start) else mtime
    if start is None or end is None or end < start:
        return None
    return Session(source=SOURCE, app=APP_SHOOTER, app_key="valorant", start=start, end=end,
                   estimated=estimated, origin=name)


def shooter_log_dirs() -> list[Path]:
    la = winenv.local_appdata()
    dirs = [la / "VALORANT" / "Saved" / "Logs"] if la else []
    return [d for d in unique_paths(dirs) if is_dir(d)]


def collect_shooter() -> tuple[list[Session], int]:
    out: list[Session] = []
    n = 0
    for d in shooter_log_dirs():
        for f in safe_glob(d, "ShooterGame*.log"):
            n += 1
            ct, mt = file_times(f)
            s = parse_unreal_log(read_lines(f), f.name, ct, mt)
            if s:
                out.append(s)
    return out, n


# ------------------------------------------------------------------ r3d günlüğü
_R3D_ELAPSED = re.compile(r"^\s*(\d{1,7}\.\d+)\s*\|")
_R3D_STARTED = re.compile(r"(?:Logging started at|started at)\s*:?\s*(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})", re.I)
_NAME_TS = re.compile(r"(\d{4}-\d{2}-\d{2})T(\d{2})-(\d{2})-(\d{2})")


def _name_ts(text: str) -> datetime | None:
    m = _NAME_TS.search(text or "")
    if not m:
        return None
    try:
        return datetime.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4)}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def parse_r3d_log(lines: list[str], file_name: str = "", folder_name: str = "",
                  ctime: datetime | None = None, mtime: datetime | None = None) -> Session | None:
    start = None
    max_elapsed = 0.0
    for line in lines:
        if start is None and (m := _R3D_STARTED.search(line)):
            try:
                start = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
        if m := _R3D_ELAPSED.match(line):
            try:
                max_elapsed = max(max_elapsed, float(m.group(1)))
            except ValueError:
                pass
    start = start or _name_ts(file_name) or _name_ts(folder_name) or ctime
    if start is None:
        return None
    estimated = False
    if max_elapsed > 0:
        end = start + timedelta(seconds=max_elapsed)
    elif mtime and mtime > start:
        end, estimated = mtime, True
    else:
        return None
    return Session(source=SOURCE, app=APP_MOBA, app_key="league_of_legends", start=start, end=end,
                   estimated=estimated, origin=file_name)


_YAML_PATH = re.compile(r"product_install_full_path\s*:\s*[\"']?([^\"'\r\n]+)[\"']?")


def moba_install_dirs() -> list[Path]:
    cands: list[Path] = []
    meta = winenv.program_data() / "Riot Games" / "Metadata" / "league_of_legends.live" / \
        "league_of_legends.live.product_settings.yaml"
    if is_file(meta):
        for m in _YAML_PATH.finditer(read_text(meta, max_bytes=1024 * 1024)):
            cands.append(Path(m.group(1).strip()))
    for d in winenv.fixed_drives():
        for rel in ("Riot Games\\League of Legends", "Games\\Riot Games\\League of Legends",
                    "Program Files\\Riot Games\\League of Legends",
                    "Program Files (x86)\\Riot Games\\League of Legends"):
            cands.append(d / rel)
    return [p for p in unique_paths(cands) if is_dir(p)]


def collect_moba() -> tuple[list[Session], int]:
    out: list[Session] = []
    n = 0
    for inst in moba_install_dirs():
        for gl in unique_paths([inst / "Logs" / "GameLogs", inst / "Game" / "Logs" / "GameLogs"]):
            for sub in safe_listdir(gl):
                files = safe_glob(sub, "*_r3dlog.txt") if is_dir(sub) else ([sub] if sub.name.endswith("_r3dlog.txt") else [])
                for f in files:
                    n += 1
                    ct, mt = file_times(f)
                    s = parse_r3d_log(read_lines(f), f.name, sub.name if is_dir(sub) else "", ct, mt)
                    if s:
                        out.append(s)
    return out, n


def collect() -> tuple[list[Session], int]:
    a, n1 = collect_shooter()
    b, n2 = collect_moba()
    return a + b, n1 + n2
