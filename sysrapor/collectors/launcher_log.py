"""Kaynak: Rockstar Games Launcher.

Belgeler klasörleri (OneDrive yönlendirmesi dahil) kayıt defterindeki
"User Shell Folders" değerinden bulunur; Rockstar Games\\Launcher\\launcher*.log*
dosyalarındaki başlatma / çıkış olayları ayrıştırılır.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

from .. import winenv
from ..fileio import is_dir, read_lines, safe_glob, unique_paths
from ..models import Session

SOURCE = "Rockstar Games"

TITLES: dict[str, str] = {
    "gta5_enhanced": "Grand Theft Auto V Enhanced",
    "gta5_gen9": "Grand Theft Auto V Enhanced",
    "gta5": "Grand Theft Auto V",
    "gtav": "Grand Theft Auto V",
    "rdr2": "Red Dead Redemption 2",
    "rdr": "Red Dead Redemption",
    "gtaiv": "Grand Theft Auto IV",
    "gta4": "Grand Theft Auto IV",
    "gtasa_unreal": "GTA San Andreas – Definitive Edition",
    "gta3_unreal": "GTA III – Definitive Edition",
    "gtavc_unreal": "GTA Vice City – Definitive Edition",
    "gtasa": "Grand Theft Auto: San Andreas",
    "gtavc": "Grand Theft Auto: Vice City",
    "gta3": "Grand Theft Auto III",
    "lanoire": "L.A. Noire",
    "mp3": "Max Payne 3",
    "bully": "Bully: Scholarship Edition",
}
# Uzun anahtarlar önce eşleşsin
_TITLE_KEYS = sorted(TITLES, key=len, reverse=True)
_TITLE_RE = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(k) for k in _TITLE_KEYS) + r")(?![a-z0-9])", re.I)
_DISPLAY_RE = re.compile(
    "(" + "|".join(re.escape(v) for v in sorted(set(TITLES.values()), key=len, reverse=True)) + ")", re.I)
_GENERIC_TITLE = re.compile(r"\btitle(?:\s*id)?\s*[:=]?\s*['\"]?([a-z][a-z0-9_]{1,24})['\"]?", re.I)

_TS = re.compile(r"^\[(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(?:[.,]\d+)?\]")

_START_WORDS = re.compile(r"\b(launch(?:ing|ed)?|start(?:ing|ed)?|running|game process created|process started)\b", re.I)
_END_WORDS = re.compile(r"\b(exit(?:ed|ing)?|terminat(?:e|ed|ing)|clos(?:e|ed|ing)|stopped|has ended|shut(?:ting)? ?down|quit)\b", re.I)
_GAME_CTX = re.compile(r"\b(game|title|process)\b", re.I)
_LAUNCHER_SHUTDOWN = re.compile(r"\b(launcher|application)\b.*\b(shut(?:ting)? ?down|exit(?:ing)?|quit(?:ting)?)\b"
                                r"|\bshutting down\b", re.I)
_NEGATIVE = re.compile(r"\b(fail(?:ed|ure|s)?|error|unable|cannot|could not|not running)\b", re.I)


def _title_of(body: str) -> tuple[str, str] | None:
    if m := _TITLE_RE.search(body):
        k = m.group(1).lower()
        return k, TITLES[k]
    if m := _DISPLAY_RE.search(body):
        name = m.group(1)
        for k, v in TITLES.items():
            if v.lower() == name.lower():
                return k, v
    if m := _GENERIC_TITLE.search(body):
        k = m.group(1).lower()
        if k in TITLES:
            return k, TITLES[k]
    # Bilinmeyen kimlikler (başlatıcı bileşenleri vb.) oturum sayılmaz
    return None


def _canonical(title: tuple[str, str]) -> tuple[str, str]:
    """Aynı oyunun farklı kimliklerini (gta5 / gtav / görünen ad) tek anahtara indirir."""
    key, name = title
    for k in TITLES:  # sözlükteki ilk anahtar kanoniktir
        if TITLES[k] == name:
            return k, name
    return key, name


def parse_launcher_log(lines_by_file: list[list[str]], origin: str = "launcher.log") -> list[Session]:
    events: list[tuple[datetime, int, str]] = []
    seen: set[str] = set()
    order = 0
    for lines in lines_by_file:
        for raw in lines:
            line = raw.strip()
            if not line or line in seen:
                continue
            seen.add(line)
            m = _TS.match(line)
            if not m:
                continue
            try:
                ts = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
            events.append((ts, order, line[m.end():]))
            order += 1
    events.sort(key=lambda e: (e[0], e[1]))

    running: dict[str, tuple[datetime, str]] = {}
    stack: list[str] = []
    out: list[Session] = []
    last_ts: datetime | None = None

    def close(key: str, ts: datetime, estimated: bool = False):
        if key not in running:
            return
        start, name = running.pop(key)
        if key in stack:
            stack.remove(key)
        out.append(Session(source=SOURCE, app=name, app_key=key, start=start, end=max(ts, start),
                           estimated=estimated, origin=origin))

    for ts, _o, body in events:
        last_ts = ts
        title = _title_of(body)
        if title:
            title = _canonical(title)
        is_end = bool(_END_WORDS.search(body))
        is_start = bool(_START_WORDS.search(body)) and not is_end
        if is_end:
            if title and title[0] in running:
                close(title[0], ts)
            elif _GAME_CTX.search(body) and not _LAUNCHER_SHUTDOWN.search(body) and stack:
                close(stack[-1], ts)
            elif _LAUNCHER_SHUTDOWN.search(body):
                for k in list(running):
                    close(k, ts, estimated=True)
            continue
        if is_start and title and not _NEGATIVE.search(body):
            key, name = title
            if key not in running:
                running[key] = (ts, name)
                stack.append(key)

    for k in list(running):
        if last_ts is not None:
            close(k, last_ts, estimated=True)
    return out


def launcher_dirs() -> list[Path]:
    dirs = [d / "Rockstar Games" / "Launcher" for d in winenv.documents_folders()]
    return [d for d in unique_paths(dirs) if is_dir(d)]


def collect() -> tuple[list[Session], int]:
    out: list[Session] = []
    n = 0
    for d in launcher_dirs():
        files = [f for f in safe_glob(d, "launcher*.log*") if not f.name.lower().endswith((".gz", ".zip"))]
        # eski dosyalar önce
        files.sort(key=lambda p: (p.name.lower() == "launcher.log", p.name.lower()))
        n += len(files)
        out.extend(parse_launcher_log([read_lines(f) for f in files]))
    return out, n


def remove_overlaps_with(sessions: list[Session], others: list[Session],
                         min_ratio: float = 0.5, start_tolerance: timedelta = timedelta(minutes=5)) -> list[Session]:
    """Başka kaynakta (ör. Steam) zaten sayılmış, zamanı çakışan oturumları eler."""
    kept: list[Session] = []
    for s in sessions:
        dup = False
        for o in others:
            if o.end < s.start or o.start > s.end:
                continue
            ov = s.overlap_seconds(o)
            shorter = max(1.0, min(s.duration.total_seconds(), o.duration.total_seconds()))
            if ov / shorter >= min_ratio or abs((s.start - o.start).total_seconds()) <= start_tolerance.total_seconds():
                dup = True
                break
        if not dup:
            kept.append(s)
    return kept
