"""Tüm kaynakları tarar, oturumları temizler ve arşive ekler."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

from .archive import Archive
from .collectors import client_logs, java_client, launcher_log, proc_log, store_logs
from .models import Session, merge_sessions

log = logging.getLogger(__name__)

MIN_SESSION_SECONDS = 60          # Bundan kısa oturumlar gürültü sayılır
MAX_SESSION_SECONDS = 36 * 3600   # Bundan uzunları bozuk kayıt sayılır


@dataclass
class ScanResult:
    found: int = 0
    added: int = 0
    files: int = 0
    sources_found: int = 0
    errors: list[str] = field(default_factory=list)
    finished_at: datetime = field(default_factory=datetime.now)


def clean(sessions: list[Session]) -> list[Session]:
    sessions = [s for s in sessions if MIN_SESSION_SECONDS <= s.seconds <= MAX_SESSION_SECONDS]
    return merge_sessions(sessions)


def dedupe_cross_source(sessions: list[Session]) -> list[Session]:
    """Steam üzerinden başlatılmış Rockstar oturumlarını çifte saymamak için eler."""
    primary = [s for s in sessions if s.source == proc_log.SOURCE]
    rock = [s for s in sessions if s.source == launcher_log.SOURCE]
    others = [s for s in sessions if s.source not in (proc_log.SOURCE, launcher_log.SOURCE)]
    kept = launcher_log.remove_overlaps_with(rock, primary)
    return sorted(primary + kept + others, key=lambda s: s.start)


def run_scan(archive: Archive) -> ScanResult:
    res = ScanResult()
    collected: list[Session] = []

    def guard(label: str, fn):
        try:
            return fn()
        except Exception as exc:  # Tek kaynaktaki hata taramayı durdurmaz
            log.exception("Tarama hatası: %s", label)
            res.errors.append(f"{label}: {exc.__class__.__name__}")
            return None

    r = guard("Kaynak 1", proc_log.collect)
    if r:
        sessions, names, n, weak = r
        res.files += n
        if names:
            archive.save_names(proc_log.SOURCE, names)
        if weak:
            archive.save_names(proc_log.SOURCE, weak, overwrite=False)
        res.sources_found += 1 if n else 0
        collected += sessions
    for label, mod in (("Kaynak 2", client_logs), ("Kaynak 3", launcher_log), ("Kaynak 4", java_client),
                       ("Kaynak 5", store_logs)):
        r = guard(label, mod.collect)
        if r:
            sessions, n = r
            res.files += n
            res.sources_found += 1 if n else 0
            collected += sessions

    collected = clean(collected)
    # Çakışma kontrolü için arşivdeki önceki oturumlar da dikkate alınır
    if collected:
        lo = min(s.start for s in collected)
        hi = max(s.end for s in collected)
        previous = [s for s in archive.load(lo, hi) if s.source == proc_log.SOURCE]
        steam_all = [s for s in collected if s.source == proc_log.SOURCE] + previous
        rock = [s for s in collected if s.source == launcher_log.SOURCE]
        kept = launcher_log.remove_overlaps_with(rock, steam_all)
        collected = [s for s in collected if s.source != launcher_log.SOURCE] + kept
    res.found = len(collected)
    res.added = archive.upsert(collected)
    res.finished_at = datetime.now()
    return res
