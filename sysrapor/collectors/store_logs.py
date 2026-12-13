"""Kaynaklar: Epic Games Launcher, EA app, Ubisoft Connect.

Hepsi salt okunur ve çevrimdışıdır. Satır biçimleri:

Epic Games Launcher  (%LOCALAPPDATA%\\EpicGamesLauncher\\Saved\\Logs\\EpicGamesLauncher*.log, UTC)
    [2026.10.20-15.42.23:368][414]FCommunityPortalLaunchAppTask: Preparing to launch app 'D:/Games/Epic Games/X/X.exe'
    [2026.10.20-15.43.08:332][289]LogPortalPublishTime: Started tracking playtime for <ad alanı>:<katalog>:<uygulama>
    [2026.10.20-21.10.30:189][307]LogPortalPublishTime: Stopped tracking playtime for <ad alanı>:<katalog>:<uygulama>
  Adlar: %ProgramData%\\Epic\\EpicGamesLauncher\\Data\\Manifests\\*.item ve
         %ProgramData%\\Epic\\UnrealEngineLauncher\\LauncherInstalled.dat

EA app  (%LOCALAPPDATA%\\Electronic Arts\\EA Desktop\\Logs\\EADesktop*.log, %ProgramData%\\EA Desktop\\Logs, UTC)
    [2026-10-16T10:00:01.000Z] ... Got exePath=[E:\\EA Games\\X\\X.exe] cmdArgs=[] from defaultLauncher
    [2026-10-16T10:01:03.000Z] ... Game process terminated
    [2026-10-16T10:01:04.000Z] ... Game process exit code=[0]

Ubisoft Connect  (<kurulum>\\logs\\launcher_log.txt)
    ... Play session (1) started for game 609 (refresh in 330 s)
    ... Game with process id 34464 connected / disconnected.
    ... Game process ended.
  Adlar: HKLM\\SOFTWARE\\WOW6432Node\\Ubisoft\\Launcher\\Installs\\<ürün>\\InstallDir klasör adı.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, time, timedelta, timezone
from pathlib import Path, PureWindowsPath

from .. import winenv
from ..fileio import file_times, is_dir, is_file, read_lines, read_text, safe_glob, unique_paths
from ..models import Session

SRC_EPIC = "Epic Games"
SRC_EA = "EA app"
SRC_UBI = "Ubisoft Connect"


def _utc_to_local(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)


_GENERIC_DIRS = {"bin", "bin32", "bin64", "binaries", "win64", "win32", "x64", "x86", "__installer", "game",
                 "retail", "shipping", "client", "launcher", "common", "epic games", "ea games", "origin games",
                 "games", "program files", "program files (x86)", "ubisoft game launcher", "games installs"}


def name_from_path(path: str) -> str:
    """Çalıştırılan dosya yolundan anlamlı klasör adını çıkarır (bin/x64 gibi ara klasörleri atlar)."""
    if not path:
        return ""
    p = PureWindowsPath(path.strip().strip("'\"").replace("/", "\\"))
    for part in reversed(p.parts[:-1]):
        if part.lower() not in _GENERIC_DIRS and not part.endswith(":\\") and part not in ("\\",):
            return part
    return p.stem


def _close_session(out, source, key, name, start, end, origin, estimated=False):
    if start is None or end is None or end <= start:
        return
    out.append(Session(source=source, app=name or key, app_key=key, start=start, end=end,
                       estimated=estimated, origin=origin))


# ====================================================================== Epic Games
_UE_TS = re.compile(r"^\[(\d{4})\.(\d{2})\.(\d{2})-(\d{2})\.(\d{2})\.(\d{2})(?::\d+)?\]")
_UE_OPEN = re.compile(r"Log file open,\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\s+(\d{1,2}):(\d{2}):(\d{2})")
_EPIC_START = re.compile(r"Started tracking playtime for\s+(\S+)")
_EPIC_STOP = re.compile(r"Stopped tracking playtime for\s+(\S+)")
_EPIC_LAUNCH = re.compile(r"(?:Preparing to launch|Launching) app\s+'([^']+)'")


def _epic_offset(lines: list[str]) -> timedelta | None:
    """Dosyadaki yerel 'Log file open' saati ile ilk UTC satırı arasındaki fark."""
    opened = first = None
    for line in lines[:400]:
        if opened is None and (m := _UE_OPEN.search(line)):
            mo, d, y, hh, mi, ss = (int(x) for x in m.groups())
            try:
                opened = datetime(y + 2000 if y < 100 else y, mo, d, hh, mi, ss)
            except ValueError:
                pass
        elif first is None and (m := _UE_TS.match(line)):
            try:
                first = datetime(*(int(x) for x in m.groups()))
            except ValueError:
                pass
        if opened and first:
            diff = (opened - first).total_seconds()
            q = round(diff / 900) * 900
            if abs(q) <= 14 * 3600 and abs(diff - q) <= 120:
                return timedelta(seconds=q)
            return None
    return None


def parse_epic_log(lines_by_file: list[list[str]], names: dict[str, str] | None = None) -> list[Session]:
    names = names or {}
    events: list[tuple[datetime, int, str]] = []
    seen: set[str] = set()
    order = 0
    for lines in lines_by_file:
        off = _epic_offset(lines)
        for raw in lines:
            line = raw.strip()
            if not line or line in seen:
                continue
            m = _UE_TS.match(line)
            if not m:
                continue
            seen.add(line)
            try:
                t = datetime(*(int(x) for x in m.groups()))
            except ValueError:
                continue
            t = t + off if off is not None else _utc_to_local(t)
            events.append((t, order, line[m.end():]))
            order += 1
    events.sort(key=lambda e: (e[0], e[1]))

    out: list[Session] = []
    running: dict[str, tuple[datetime, str]] = {}
    last_launch = ""
    launch_ts: datetime | None = None
    last_ts = None
    for ts, _o, body in events:
        last_ts = ts
        if m := _EPIC_LAUNCH.search(body):
            last_launch, launch_ts = m.group(1), ts
        elif m := _EPIC_START.search(body):
            ident = m.group(1)
            if ident not in running:
                # Başlatma satırı yalnızca hemen öncesindeyse (15 dk) bu oturuma aittir
                fresh = launch_ts is not None and (ts - launch_ts) <= timedelta(minutes=15)
                running[ident] = (ts, last_launch if fresh else "")
                last_launch, launch_ts = "", None
        elif m := _EPIC_STOP.search(body):
            ident = m.group(1)
            if ident in running:
                start, exe = running.pop(ident)
                _close_session(out, SRC_EPIC, ident, epic_name(ident, names, exe), start, ts, "EpicGamesLauncher.log")
    for ident, (start, exe) in running.items():
        _close_session(out, SRC_EPIC, ident, epic_name(ident, names, exe), start, last_ts,
                       "EpicGamesLauncher.log", estimated=True)
    return out


def epic_name(ident: str, names: dict[str, str], exe: str = "") -> str:
    parts = ident.split(":")
    for key in [ident] + parts[::-1]:
        if key and key.lower() in names:
            return names[key.lower()]
    guess = name_from_path(exe)
    if guess:
        return guess
    return parts[-1] if parts and parts[-1] else ident


def epic_names() -> dict[str, str]:
    """Uygulama adı / katalog kimliği -> görünen ad (küçük harf anahtar)."""
    out: dict[str, str] = {}
    pd = winenv.program_data()
    for item in safe_glob(pd / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests", "*.item"):
        try:
            data = json.loads(read_text(item, max_bytes=4 * 1024 * 1024) or "{}")
        except ValueError:
            continue
        disp = data.get("DisplayName") if isinstance(data, dict) else None
        if not disp:
            continue
        for k in ("AppName", "CatalogItemId", "MainGameAppName"):
            v = data.get(k)
            if isinstance(v, str) and v:
                out.setdefault(v.lower(), disp)
    dat = pd / "Epic" / "UnrealEngineLauncher" / "LauncherInstalled.dat"
    if is_file(dat):
        try:
            data = json.loads(read_text(dat, max_bytes=4 * 1024 * 1024) or "{}")
        except ValueError:
            data = {}
        for inst in (data.get("InstallationList") or []) if isinstance(data, dict) else []:
            if isinstance(inst, dict) and inst.get("AppName") and inst.get("InstallLocation"):
                out.setdefault(str(inst["AppName"]).lower(), PureWindowsPath(inst["InstallLocation"]).name)
    return out


def collect_epic() -> tuple[list[Session], int]:
    la = winenv.local_appdata()
    if not la:
        return [], 0
    d = la / "EpicGamesLauncher" / "Saved" / "Logs"
    files = safe_glob(d, "EpicGamesLauncher*.log")
    if not files:
        return [], 0
    files.sort(key=lambda p: (p.name.lower() == "epicgameslauncher.log", p.name.lower()))
    return parse_epic_log([read_lines(f) for f in files], epic_names()), len(files)


# ====================================================================== EA app
_EA_TS = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:[.,]\d+)?(Z)?")
_EA_START = re.compile(r"Got exePath=\[([^\]]+)\]")
_EA_START_ALT = re.compile(r"pre game launch|Launching game", re.I)
_EA_END = re.compile(r"Game process exit code=\[|Game process terminated", re.I)
_EA_SHORT = re.compile(r"Game session was too short", re.I)


def parse_ea_log(lines_by_file: list[list[str]]) -> list[Session]:
    events: list[tuple[datetime, int, str]] = []
    seen: set[str] = set()
    order = 0
    for lines in lines_by_file:
        for raw in lines:
            line = raw.strip()
            if not line or line in seen:
                continue
            m = _EA_TS.search(line[:64])
            if not m:
                continue
            seen.add(line)
            try:
                t = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
            if m.group(3):  # Z = UTC
                t = _utc_to_local(t)
            events.append((t, order, line))
            order += 1
    events.sort(key=lambda e: (e[0], e[1]))

    out: list[Session] = []
    start: datetime | None = None
    exe = ""
    last_ts = None
    for ts, _o, body in events:
        last_ts = ts
        if m := _EA_START.search(body):
            if start is None:
                start = ts
            exe = m.group(1)
        elif _EA_START_ALT.search(body):
            if start is None:
                start = ts
        elif _EA_END.search(body) or _EA_SHORT.search(body):
            if start is not None:
                name = name_from_path(exe) or "EA oyunu"
                _close_session(out, SRC_EA, name.lower(), name, start, ts, "EADesktop.log")
                start, exe = None, ""
    if start is not None and last_ts is not None and exe:
        name = name_from_path(exe)
        _close_session(out, SRC_EA, name.lower(), name, start, last_ts, "EADesktop.log", estimated=True)
    return out


def collect_ea() -> tuple[list[Session], int]:
    dirs = []
    la = winenv.local_appdata()
    if la:
        dirs.append(la / "Electronic Arts" / "EA Desktop" / "Logs")
    dirs.append(winenv.program_data() / "EA Desktop" / "Logs")
    files: list[Path] = []
    for d in unique_paths(dirs):
        files += [f for f in safe_glob(d, "EADesktop*.log*")
                  if "verbose" not in f.name.lower() and not f.name.lower().endswith((".zip", ".gz"))]
    files = unique_paths(files)
    if not files:
        return [], 0
    files.sort(key=lambda p: (p.name.lower() == "eadesktop.log", p.name.lower()))
    return parse_ea_log([read_lines(f) for f in files]), len(files)


# ====================================================================== Ubisoft Connect
_UBI_FULL_TS = re.compile(r"^\[?(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})")
_UBI_TIME = re.compile(r"^\[?(\d{2}):(\d{2}):(\d{2})")
_UBI_START = re.compile(r"Play session \((\d+)\) started for game (\d+)|started with product id (\d+)", re.I)
_UBI_DISCONNECT = re.compile(r"Game with process id \d+ disconnected", re.I)
_UBI_END = re.compile(r"Game process ended|Play session \(\d+\) (?:ended|stopped|closed)", re.I)


def _ubi_timeline(lines: list[str], mtime: datetime | None) -> list[tuple[datetime, str]]:
    out: list[tuple[datetime, str]] = []
    rel: list[tuple[int, str]] = []
    day = 0
    prev = None
    for raw in lines:
        line = raw.strip()
        if m := _UBI_FULL_TS.match(line):
            try:
                out.append((datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S"), line))
            except ValueError:
                pass
            continue
        if m := _UBI_TIME.match(line):
            secs = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            if prev is not None and secs + 3600 < prev:
                day += 1
            prev = secs
            rel.append((day * 86400 + secs, line))
    if out:
        return out
    if not rel or mtime is None:
        return []
    # Yalnızca saat içeren satırlar: son satır dosyanın son değiştirilme gününe aittir
    last_abs = rel[-1][0]
    end = datetime.combine(mtime.date(), time()) + timedelta(seconds=last_abs % 86400)
    if end > mtime + timedelta(minutes=5):
        end -= timedelta(days=1)
    base = end - timedelta(seconds=last_abs)
    return [(base + timedelta(seconds=s), line) for s, line in rel]


def parse_ubi_log(lines: list[str], mtime: datetime | None = None,
                  names: dict[str, str] | None = None) -> list[Session]:
    names = names or {}
    out: list[Session] = []
    start: datetime | None = None
    product = ""
    pending_end: datetime | None = None
    last_ts = None

    def finish(end: datetime, estimated: bool = False):
        nonlocal start, product, pending_end
        name = names.get(product) or (f"Ubisoft ürünü (ID {product})" if product else "Ubisoft oyunu")
        _close_session(out, SRC_UBI, product or "ubisoft", name, start, end, "launcher_log.txt", estimated)
        start, product, pending_end = None, "", None

    for ts, line in _ubi_timeline(lines, mtime):
        last_ts = ts
        if m := _UBI_START.search(line):
            pid = m.group(2) or m.group(3) or ""
            if start is not None and pending_end is not None:
                finish(pending_end)
            if start is None:
                start, product = ts, pid
            elif not product:
                product = pid
        elif _UBI_END.search(line):
            if start is not None:
                finish(ts)
        elif _UBI_DISCONNECT.search(line):
            if start is not None:
                pending_end = ts
    if start is not None:
        if pending_end is not None:
            finish(pending_end)
        elif last_ts is not None:
            finish(last_ts, estimated=True)
    return out


def ubi_dirs() -> list[Path]:
    cands: list[Path] = []
    for hive, sub in (("HKLM", r"SOFTWARE\WOW6432Node\Ubisoft\Launcher"), ("HKLM", r"SOFTWARE\Ubisoft\Launcher")):
        v = winenv.reg_read(hive, sub, "InstallDir")
        if v:
            cands.append(Path(v))
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = winenv.env_path(env)
        if base:
            cands.append(base / "Ubisoft" / "Ubisoft Game Launcher")
    la = winenv.local_appdata()
    if la:
        cands.append(la / "Ubisoft Game Launcher")
    return [p / "logs" for p in unique_paths(cands) if is_dir(p / "logs")]


def ubi_names(product_ids: set[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for pid in product_ids:
        if not pid.isdigit():
            continue
        for sub in (rf"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs\{pid}", rf"SOFTWARE\Ubisoft\Launcher\Installs\{pid}"):
            v = winenv.reg_read("HKLM", sub, "InstallDir")
            if v:
                n = PureWindowsPath(v.rstrip("\\/").replace("/", "\\")).name
                if n:
                    out[pid] = n
                    break
    return out


def collect_ubi() -> tuple[list[Session], int]:
    out: list[Session] = []
    n = 0
    for d in ubi_dirs():
        for f in safe_glob(d, "launcher_log*.txt"):
            n += 1
            lines = read_lines(f)
            ids = {m.group(2) or m.group(3) for line in lines if (m := _UBI_START.search(line))}
            _ct, mt = file_times(f)
            out += parse_ubi_log(lines, mt, ubi_names({i for i in ids if i}))
    return out, n


def collect() -> tuple[list[Session], int]:
    total: list[Session] = []
    n = 0
    for fn in (collect_epic, collect_ea, collect_ubi):
        try:
            s, k = fn()
        except Exception:
            continue
        total += s
        n += k
    return total, n
