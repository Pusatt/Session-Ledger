"""Kaynak: Steam istemcisi.

Kaynak dizini kayıt defterinden ve sabit disklerden bulunur. `logs` altındaki
gameprocess_log*.txt dosyaları okunur; uygulama adları libraryfolders.vdf ve
appmanifest_*.acf dosyalarından çözülür.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath

from .. import winenv
from ..fileio import is_dir, is_file, read_lines, read_text, safe_glob, unique_paths
from ..models import Session
from ..appcache import read_app_names
from ..vdf import find_key, parse_vdf

SOURCE = "Steam"

# Oyun dışı araçlar (ör. yeniden dağıtılabilir paket kurulumları)
IGNORED_APPIDS = {"228980", "0"}

_TS = re.compile(r"^\[(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(?:\.\d+)?\]\s*(.*)$")

# --- Başlangıç olayları ---
_NEW_ADD = re.compile(r'AppID\s+(\d+)\s+adding\s+PID\s+(\d+)(?:\s+as a tracked process)?(?:\s+"([^"]*)")?', re.I)
_OLD_ADD = re.compile(r"Adding process\s+(\d+)\s+for game ID\s+(\d+)", re.I)
_GAME_ADDED = re.compile(r'Game(?: process)? added\s*:\s*AppID\s+(\d+)\s+"([^"]*)"\s*,\s*ProcID\s+(\d+)', re.I)
_ADD_RUNNING = re.compile(r"\bAdd\s+(\d+)\s+to running list", re.I)
# --- Bitiş olayları ---
_NEW_REMOVE = re.compile(r"AppID\s+(\d+)\s+no longer tracking PID\s+(\d+)", re.I)
_OLD_REMOVE = re.compile(r"Removing process\s+(\d+)\s+for game ID\s+(\d+)", re.I)
_GAME_REMOVED = re.compile(r"Game(?: process)? removed\s*:\s*AppID\s+(\d+)(?:\s+\"[^\"]*\")?\s*,\s*ProcID\s+(\d+)", re.I)
_REMOVE_RUNNING = re.compile(r"\bRemove\s+(\d+)\s+from running list", re.I)
# --- Durum değişikliği (yedek sinyal) ---
_STATE = re.compile(r"AppID\s+(\d+)\s+state changed\s*:\s*(.*)$", re.I)


@dataclass
class _Open:
    start: datetime
    pids: set = field(default_factory=set)
    exe: str = ""
    hint_name: str = ""
    last: datetime | None = None


def _parse_ts(line: str):
    m = _TS.match(line)
    if not m:
        return None, line
    try:
        ts = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None, line
    return ts, m.group(3)


def name_from_exe(exe: str) -> str:
    """Çalıştırılan dosya yolundan klasör veya exe adını çözer."""
    if not exe:
        return ""
    p = PureWindowsPath(exe.strip().strip('"'))
    parts = [x for x in p.parts]
    low = [x.lower() for x in parts]
    for i, part in enumerate(low):
        if part == "common" and i > 0 and low[i - 1] == "steamapps" and i + 1 < len(parts) - 1:
            return parts[i + 1]
    stem = p.stem
    return stem or ""


def parse_process_log(lines_by_file: list[list[str]], origin: str = "gameprocess_log") -> list[Session]:
    """gameprocess_log satırlarını ayrıştırıp oturumlara dönüştürür.

    Dönen oturumlarda app alanı uygulama kimliğidir; ad çözümlemesi sonra yapılır
    (extra['exe'] ve extra['hint_name'] alanları yedek olarak taşınır).
    """
    events: list[tuple[datetime, int, str]] = []
    seen: set[str] = set()
    order = 0
    for lines in lines_by_file:
        for raw in lines:
            line = raw.strip()
            if not line or line in seen:
                continue
            seen.add(line)
            ts, body = _parse_ts(line)
            if ts is None:
                continue
            events.append((ts, order, body))
            order += 1
    events.sort(key=lambda e: (e[0], e[1]))

    running: dict[str, _Open] = {}
    out: list[Session] = []
    last_ts: datetime | None = None

    def open_(app: str, ts: datetime, pid: str | None = None, exe: str = "", name: str = ""):
        o = running.get(app)
        if o is None:
            o = running[app] = _Open(start=ts)
        if pid:
            o.pids.add(pid)
        if exe and not o.exe:
            o.exe = exe
        if name and not o.hint_name:
            o.hint_name = name
        o.last = ts

    def close(app: str, ts: datetime, estimated: bool = False):
        o = running.pop(app, None)
        if o is None:
            return
        out.append(Session(
            source=SOURCE, app=app, app_key=app, start=o.start, end=max(ts, o.start),
            estimated=estimated, origin=origin,
            extra={"exe": o.exe, "hint_name": o.hint_name},
        ))

    def drop_pid(app: str, pid: str, ts: datetime):
        o = running.get(app)
        if o is None:
            return
        o.pids.discard(pid)
        o.last = ts
        if not o.pids:
            close(app, ts)

    for ts, _o, body in events:
        last_ts = ts
        if m := _NEW_ADD.search(body):
            open_(m.group(1), ts, m.group(2), m.group(3) or "")
        elif m := _GAME_ADDED.search(body):
            open_(m.group(1), ts, m.group(3), name=m.group(2) or "")
        elif m := _OLD_ADD.search(body):
            open_(m.group(2), ts, m.group(1))
        elif m := _NEW_REMOVE.search(body):
            drop_pid(m.group(1), m.group(2), ts)
        elif m := _GAME_REMOVED.search(body):
            drop_pid(m.group(1), m.group(2), ts)
        elif m := _OLD_REMOVE.search(body):
            drop_pid(m.group(2), m.group(1), ts)
        elif m := _REMOVE_RUNNING.search(body):
            close(m.group(1), ts)
        elif m := _ADD_RUNNING.search(body):
            open_(m.group(1), ts)
        elif m := _STATE.search(body):
            app, state = m.group(1), m.group(2).lower()
            if "app running" in state:
                if app not in running:
                    open_(app, ts)
            elif app in running:
                close(app, ts)

    # Kapanışı kaydedilmemiş oturumlar: günlükteki son zaman damgasında tahmini kapat
    for app in list(running):
        if last_ts is not None:
            o = running[app]
            close(app, max(last_ts, o.last or o.start), estimated=True)

    return [s for s in out if s.app_key not in IGNORED_APPIDS]


# ---------------------------------------------------------------- keşif

def candidate_roots() -> list[Path]:
    cands: list[str | Path | None] = [
        winenv.reg_read("HKCU", r"Software\Valve\Steam", "SteamPath"),
        winenv.reg_read("HKCU", r"Software\Valve\Steam", "SteamExe"),
        winenv.reg_read("HKLM", r"SOFTWARE\Valve\Steam", "InstallPath"),
        winenv.reg_read("HKLM", r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
    ]
    fixed: list[Path | None] = []
    for c in cands:
        if c and str(c).lower().endswith(".exe"):
            fixed.append(Path(c).parent)
        elif c:
            fixed.append(Path(c))
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = winenv.env_path(env)
        if base:
            fixed.append(base / "Steam")
    for d in winenv.fixed_drives():
        for rel in ("Program Files (x86)\\Steam", "Program Files\\Steam", "Steam", "Games\\Steam"):
            fixed.append(d / rel)
    return [p for p in unique_paths(fixed) if is_dir(p / "steamapps") or is_dir(p / "logs")]


def library_folders(roots: list[Path]) -> list[Path]:
    libs: list[Path] = []
    for root in roots:
        libs.append(root)
        for vdf_path in (root / "steamapps" / "libraryfolders.vdf", root / "config" / "libraryfolders.vdf"):
            data = parse_vdf(read_text(vdf_path)) if is_file(vdf_path) else {}
            lf = find_key(data, "libraryfolders") or find_key(data, "LibraryFolders") or {}
            if isinstance(lf, dict):
                for _k, v in lf.items():
                    if isinstance(v, dict):
                        path = find_key(v, "path")
                        if path:
                            libs.append(Path(path))
                    elif isinstance(v, str) and (":" in v or "\\" in v):
                        libs.append(Path(v))
    for d in winenv.fixed_drives():
        for rel in ("SteamLibrary", "Games\\SteamLibrary", "Steam", "Program Files (x86)\\Steam",
                    "Program Files\\Steam", "Games\\Steam"):
            libs.append(d / rel)
    return [p for p in unique_paths(libs) if is_dir(p / "steamapps")]


def manifest_names(libraries: list[Path]) -> dict[str, str]:
    names: dict[str, str] = {}
    for lib in libraries:
        for acf in safe_glob(lib / "steamapps", "appmanifest_*.acf"):
            data = parse_vdf(read_text(acf, max_bytes=512 * 1024))
            state = find_key(data, "AppState") or {}
            if not isinstance(state, dict):
                continue
            appid = find_key(state, "appid") or acf.stem.split("_")[-1]
            name = find_key(state, "name")
            if appid and name:
                names[str(appid)] = name
    return names


UNKNOWN_PREFIX = "Bilinmeyen uygulama"


def unknown_label(appid: str) -> str:
    return f"{UNKNOWN_PREFIX} (ID {appid})"


def is_unknown_label(name: str) -> bool:
    return not name or name.startswith(UNKNOWN_PREFIX) or name.startswith("Uygulama ")


def resolve_names(sessions: list[Session], names: dict[str, str],
                  weak: dict[str, str] | None = None) -> None:
    """Ad önceliği: manifest / uygulama önbelleği > günlükteki ad > exe yolu > nötr etiket.

    weak sözlüğüne yalnızca exe yolundan tahmin edilen adlar yazılır.
    """
    for s in sessions:
        appid = s.app_key
        name = names.get(appid) or s.extra.get("hint_name")
        if not name:
            guessed = name_from_exe(s.extra.get("exe", ""))
            if guessed:
                name = guessed
                if weak is not None:
                    weak.setdefault(appid, guessed)
        s.app = name or unknown_label(appid)


def collect() -> tuple[list[Session], dict[str, str], int, dict[str, str]]:
    """(oturumlar, kesin adlar, okunan dosya sayısı, exe yolundan tahmini adlar)"""
    roots = candidate_roots()
    files: list[Path] = []
    for root in roots:
        logs = root / "logs"
        # Yedekler önce, güncel dosya en son
        found = safe_glob(logs, "gameprocess_log*.txt") + safe_glob(logs, "gameprocess_log*.previous*")
        found = unique_paths(found)
        found.sort(key=lambda p: (p.name.lower() == "gameprocess_log.txt", p.name.lower()))
        files.extend(found)
    files = unique_paths(files)
    sessions = parse_process_log([read_lines(f) for f in files]) if files else []
    names = manifest_names(library_folders(roots)) if roots else {}
    # Manifesti olmayan (kaldırılmış) uygulamalar: istemcinin yerel uygulama önbelleği
    missing = {s.app_key for s in sessions if s.app_key not in names}
    for root in roots:
        if not missing:
            break
        cache = root / "appcache" / "appinfo.vdf"
        if is_file(cache):
            found = read_app_names(cache, missing)
            names.update(found)
            missing -= set(found)
    weak: dict[str, str] = {}
    resolve_names(sessions, names, weak)
    return sessions, names, len(files), weak
