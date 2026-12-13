"""Kalıcı yerel SQLite arşivi.

Varsayılan konum uygulamanın yanındaki `sistem_raporu.db`. O dizine yazılamıyorsa
(ör. Program Files) %LOCALAPPDATA%\\SistemRaporu\\sistem_raporu.db kullanılır.
Uygulamanın yazdığı tek dosya budur.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from . import APP_ID
from .models import Session

DB_NAME = "sistem_raporu.db"
_FMT = "%Y-%m-%d %H:%M:%S"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    key        TEXT PRIMARY KEY,
    source     TEXT NOT NULL,
    app_key    TEXT NOT NULL,
    app        TEXT NOT NULL,
    start      TEXT NOT NULL,
    end        TEXT NOT NULL,
    seconds    INTEGER NOT NULL,
    estimated  INTEGER NOT NULL DEFAULT 0,
    origin     TEXT,
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sessions_start ON sessions(start);
CREATE TABLE IF NOT EXISTS app_names (
    source  TEXT NOT NULL,
    app_key TEXT NOT NULL,
    name    TEXT NOT NULL,
    PRIMARY KEY (source, app_key)
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
DROP TABLE IF EXISTS lifetime;
"""


def app_dir() -> Path:
    """Çalıştırılan .exe dosyasının (veya kaynak kodun) bulunduğu klasör."""
    if getattr(sys, "frozen", False):  # PyInstaller
        return Path(sys.executable).resolve().parent
    if "__compiled__" in globals():  # Nuitka (standalone / onefile): asıl exe yolu argv[0]
        return Path(sys.argv[0]).resolve().parent
    return Path(__file__).resolve().parent.parent


def fallback_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_ID
    return Path.home() / ".local" / "share" / APP_ID


def _try_open(path: Path) -> sqlite3.Connection | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=5)
        conn.executescript(_SCHEMA)
        conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('schema', '1')")
        conn.commit()
        return conn
    except (OSError, sqlite3.Error):
        return None


class Archive:
    def __init__(self, path: Path | None = None):
        self.conn: sqlite3.Connection | None = None
        self.path: Path | None = None
        candidates = [path] if path else [app_dir() / DB_NAME, fallback_dir() / DB_NAME]
        for cand in candidates:
            conn = _try_open(cand)
            if conn is not None:
                self.conn, self.path = conn, cand
                break
        if self.conn is None:  # Son çare: yalnızca bellek içi
            self.conn = sqlite3.connect(":memory:")
            self.conn.executescript(_SCHEMA)
            self.path = None

    # ---------------------------------------------------------------- yazma
    def upsert(self, sessions: list[Session]) -> int:
        """Oturumları tekil anahtarla kaydeder; yeni eklenen kayıt sayısını döndürür."""
        assert self.conn is not None
        now = datetime.now().strftime(_FMT)
        added = 0
        cur = self.conn.cursor()
        for s in sessions:
            row = cur.execute("SELECT end, estimated FROM sessions WHERE key=?", (s.key,)).fetchone()
            end = s.end.strftime(_FMT)
            if row is None:
                cur.execute(
                    "INSERT INTO sessions(key, source, app_key, app, start, end, seconds, estimated, origin,"
                    " first_seen, last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (s.key, s.source, s.app_key or s.app, s.app, s.start.strftime(_FMT), end, s.seconds,
                     int(s.estimated), s.origin, now, now))
                added += 1
                continue
            old_end, old_est = row
            replace_end = (old_est and not s.estimated) or (bool(old_est) == s.estimated and end > old_end)
            if replace_end:
                cur.execute("UPDATE sessions SET end=?, seconds=?, estimated=?, app=?, last_seen=? WHERE key=?",
                            (end, s.seconds, int(s.estimated), s.app, now, s.key))
            else:
                cur.execute("UPDATE sessions SET app=?, last_seen=? WHERE key=?", (s.app, now, s.key))
        self.conn.commit()
        return added

    def save_names(self, source: str, names: dict[str, str], overwrite: bool = True) -> None:
        """Ad önbelleğine yazar. overwrite=False ise yalnızca henüz adı olmayan kimlikler eklenir."""
        assert self.conn is not None
        verb = "INSERT OR REPLACE" if overwrite else "INSERT OR IGNORE"
        self.conn.executemany(
            f"{verb} INTO app_names(source, app_key, name) VALUES (?,?,?)",
            [(source, k, v) for k, v in names.items()])
        self.conn.commit()

    def names(self, source: str) -> dict[str, str]:
        assert self.conn is not None
        return dict(self.conn.execute("SELECT app_key, name FROM app_names WHERE source=?", (source,)))

    # ---------------------------------------------------------------- okuma
    def load(self, since: datetime | None = None, until: datetime | None = None) -> list[Session]:
        assert self.conn is not None
        q = "SELECT source, app_key, app, start, end, estimated, origin FROM sessions WHERE 1=1"
        args: list = []
        if since is not None:
            q += " AND end >= ?"
            args.append(since.strftime(_FMT))
        if until is not None:
            q += " AND start <= ?"
            args.append(until.strftime(_FMT))
        q += " ORDER BY start"
        names = {}
        out: list[Session] = []
        for source, app_key, app, start, end, est, origin in self.conn.execute(q, args):
            if source not in names:
                names[source] = self.names(source)
            app = names[source].get(app_key) or app
            if app.startswith("Uygulama ") and app[9:].isdigit():
                app = f"Bilinmeyen uygulama (ID {app[9:]})"
            out.append(Session(source=source, app=app, app_key=app_key,
                               start=datetime.strptime(start, _FMT), end=datetime.strptime(end, _FMT),
                               estimated=bool(est), origin=origin or ""))
        return out

    def count(self) -> int:
        assert self.conn is not None
        return self.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None
