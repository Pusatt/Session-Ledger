"""Ortak veri modeli."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass
class Session:
    """Tek bir uygulama oturumu. Tüm zamanlar yerel saat (naive datetime)."""

    source: str          # Kaynak etiketi (ör. platform adı)
    app: str             # Uygulama adı
    start: datetime
    end: datetime
    app_key: str = ""    # Kaynak içi tekil anahtar (ör. uygulama kimliği)
    estimated: bool = False  # Kapanış zamanı tahmini mi?
    origin: str = ""     # Hangi günlük dosyasından geldiği (yalnızca dosya adı)
    extra: dict = field(default_factory=dict)

    @property
    def duration(self) -> timedelta:
        d = self.end - self.start
        return d if d.total_seconds() > 0 else timedelta(0)

    @property
    def seconds(self) -> int:
        return int(self.duration.total_seconds())

    @property
    def key(self) -> str:
        ident = self.app_key or self.app
        return f"{self.source}|{ident}|{self.start.strftime('%Y-%m-%dT%H:%M:%S')}"

    def overlap_seconds(self, other: "Session") -> float:
        lo = max(self.start, other.start)
        hi = min(self.end, other.end)
        return max(0.0, (hi - lo).total_seconds())


def merge_sessions(sessions: list[Session], gap_seconds: int = 90) -> list[Session]:
    """Aynı kaynak + uygulamaya ait çakışan veya çok yakın oturumları birleştirir."""
    groups: dict[tuple[str, str], list[Session]] = {}
    for s in sessions:
        groups.setdefault((s.source, s.app_key or s.app), []).append(s)
    out: list[Session] = []
    for items in groups.values():
        items.sort(key=lambda s: (s.start, s.end))
        cur: Session | None = None
        for s in items:
            if cur is None:
                cur = Session(**{**s.__dict__, "extra": dict(s.extra)})
                continue
            if (s.start - cur.end).total_seconds() <= gap_seconds:
                if s.end > cur.end:
                    cur.end = s.end
                    cur.estimated = s.estimated
                # Daha anlamlı adı koru
                if cur.app == cur.app_key and s.app != s.app_key:
                    cur.app = s.app
            else:
                out.append(cur)
                cur = Session(**{**s.__dict__, "extra": dict(s.extra)})
        if cur is not None:
            out.append(cur)
    out.sort(key=lambda s: s.start)
    return out


# Kaynak önceliği: aynı anda açık oturumlardan hangisinin adının gösterileceği
_SOURCE_PRIORITY = {"Steam": 0, "Epic Games": 1, "EA app": 1, "Ubisoft Connect": 1, "Riot Games": 1,
                    "Minecraft": 2, "TLauncher": 2, "Rockstar Games": 3}


def collapse_concurrent(sessions: list[Session], gap_seconds: int = 60) -> list[Session]:
    """Zamanı üst üste binen (eş zamanlı açık) oturumları tek bir kullanım aralığına indirir.

    Böylece aynı anda çalışan birden fazla süreç/başlatıcı kaydı süreyi katlamaz:
    toplam süre, oturumların birleşik (union) zaman aralığına eşit olur.
    Gösterilecek ad/kaynak, kümedeki en uzun (eşitse önceliği yüksek kaynaktaki) oturumdan alınır.
    """
    items = sorted(sessions, key=lambda s: (s.start, s.end))
    clusters: list[list[Session]] = []
    cur_end = None
    for s in items:
        if clusters and cur_end is not None and (s.start - cur_end).total_seconds() <= gap_seconds:
            clusters[-1].append(s)
            if s.end > cur_end:
                cur_end = s.end
        else:
            clusters.append([s])
            cur_end = s.end
    out: list[Session] = []
    for group in clusters:
        if len(group) == 1:
            out.append(group[0])
            continue
        primary = min(group, key=lambda s: (-s.seconds, _SOURCE_PRIORITY.get(s.source, 9), s.start))
        start = min(s.start for s in group)
        end = max(s.end for s in group)
        last = max(group, key=lambda s: s.end)
        others = []
        for s in group:
            label = f"{s.app} ({s.source})"
            if s is not primary and label not in others and label != f"{primary.app} ({primary.source})":
                others.append(label)
        out.append(Session(
            source=primary.source, app=primary.app, app_key=primary.app_key, start=start, end=end,
            estimated=last.estimated, origin=primary.origin,
            extra={"merged": len(group), "concurrent": others},
        ))
    return out
