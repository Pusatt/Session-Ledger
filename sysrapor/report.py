"""Rapor hesaplama ve düz metin çıktı."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .models import Session, collapse_concurrent, merge_sessions
from .scanner import clean, dedupe_cross_source

# (kimlik, etiket, süre) - süre None ise "Tümü": arşivdeki en eski kayıttan bugüne
RANGES: list[tuple[str, str, timedelta | None]] = [
    ("24h", "Son 24 Saat", timedelta(hours=24)),
    ("72h", "Son 72 Saat", timedelta(hours=72)),
    ("1w", "Son 1 Hafta", timedelta(days=7)),
    ("1m", "Son 1 Ay", timedelta(days=30)),
    ("1y", "Son 1 Yıl", timedelta(days=365)),
    ("all", "Tümü", None),
]
RANGE_BY_ID = {r[0]: r for r in RANGES}
LONG_RANGES = {"1y", "all"}          # aylık kırılım + veri sınırı notu
TEXT_SESSION_LIMIT = 100             # uzun aralıkta metin rapordaki oturum satırı üst sınırı

DAY_NAMES = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTH_NAMES = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
               "Ekim", "Kasım", "Aralık"]
DATA_LIMIT_NOTE = ("Veri, yerel günlüklerde bulunan ve önceki taramalarda arşive kaydedilen kayıtlarla "
                   "sınırlıdır; günlükleri silinmiş eski dönemler eksik olabilir.")


def month_label(d: date | datetime) -> str:
    return f"{MONTH_NAMES[d.month - 1]} {d.year}"


def day_name(d: date | datetime) -> str:
    return DAY_NAMES[d.weekday()]


def fmt_duration(seconds: float, short: bool = False) -> str:
    s = int(round(seconds))
    if s <= 0:
        return "0 dk"
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h == 0 and m == 0:
        return f"{sec} sn"
    if h == 0:
        return f"{m} dk"
    if short:
        return f"{h} sa {m:02d} dk"
    return f"{h} sa {m} dk"


def fmt_date(d: date | datetime) -> str:
    return d.strftime("%d.%m.%Y")


def fmt_dt(d: datetime) -> str:
    return d.strftime("%d.%m.%Y %H:%M")


@dataclass
class Bucket:
    label: str
    sessions: int = 0
    seconds: float = 0.0
    extra: str = ""


@dataclass
class DayRow:
    day: date              # gün veya ayın ilk günü
    sessions: int = 0
    seconds: float = 0.0
    active_days: int = 0   # aylık kırılımda kullanılır


@dataclass
class Report:
    range_id: str
    range_label: str
    since: datetime
    until: datetime
    sessions: list[Session] = field(default_factory=list)
    days: list[DayRow] = field(default_factory=list)
    by_source: list[Bucket] = field(default_factory=list)
    by_app: list[Bucket] = field(default_factory=list)
    period: str = "day"             # "day" | "month"
    active_day_set: set = field(default_factory=set)
    earliest: datetime | None = None  # arşivdeki en eski kayıt

    @property
    def is_long(self) -> bool:
        return self.range_id in LONG_RANGES

    @property
    def span_days(self) -> int:
        return max(1, (self.until.date() - self.since.date()).days + 1)

    @property
    def total_seconds(self) -> float:
        return sum(s.seconds for s in self.sessions)

    @property
    def count(self) -> int:
        return len(self.sessions)

    @property
    def longest(self) -> Session | None:
        return max(self.sessions, key=lambda s: s.seconds, default=None)

    @property
    def active_days(self) -> int:
        return len(self.active_day_set)


def split_by_day(s: Session) -> list[tuple[date, float]]:
    """Gece yarısını aşan oturum süresini günlere böler."""
    parts: list[tuple[date, float]] = []
    cur = s.start
    while cur < s.end:
        nxt = datetime.combine(cur.date() + timedelta(days=1), time())
        seg_end = min(nxt, s.end)
        parts.append((cur.date(), (seg_end - cur).total_seconds()))
        cur = seg_end
    return parts


def build_report(all_sessions: list[Session], range_id: str, now: datetime | None = None) -> Report:
    now = now or datetime.now()
    rid, label, delta = RANGE_BY_ID.get(range_id, RANGES[2])
    # 1) aynı kaynak+uygulama birleştirme, 2) kaynaklar arası çifte sayım önleme,
    # 3) eş zamanlı açık kalan her şeyi tek kullanım aralığına indirme (süre katlanmaz)
    merged = collapse_concurrent(dedupe_cross_source(merge_sessions(clean(all_sessions))))
    earliest = min((s.start for s in merged), default=None)
    if delta is None:
        since = datetime.combine(earliest.date(), time()) if earliest else now - timedelta(days=30)
    else:
        since = now - delta
    sessions = [s for s in merged if since <= s.start <= now]
    sessions.sort(key=lambda s: s.start, reverse=True)
    rep = Report(rid, label, since, now, sessions, earliest=earliest,
                 period="month" if rid in LONG_RANGES else "day")

    for s in sessions:
        for day, secs in split_by_day(s):
            if secs > 0:
                rep.active_day_set.add(day)

    if rep.period == "day":
        # Günlük kırılım: aralıktaki tüm günler (boş günler dahil), en yeni üstte
        days: dict[date, DayRow] = {}
        d = since.date()
        while d <= now.date():
            days[d] = DayRow(d)
            d += timedelta(days=1)
        for s in sessions:
            days.setdefault(s.start.date(), DayRow(s.start.date())).sessions += 1
            for day, secs in split_by_day(s):
                days.setdefault(day, DayRow(day)).seconds += secs
        rep.days = sorted(days.values(), key=lambda r: r.day, reverse=True)
    else:
        # Aylık kırılım: aralıktaki tüm aylar, en yeni üstte
        months: dict[date, DayRow] = {}
        m = date(since.year, since.month, 1)
        last = date(now.year, now.month, 1)
        while m <= last:
            months[m] = DayRow(m)
            m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
        for s in sessions:
            k = date(s.start.year, s.start.month, 1)
            months.setdefault(k, DayRow(k)).sessions += 1
            for day, secs in split_by_day(s):
                k2 = date(day.year, day.month, 1)
                months.setdefault(k2, DayRow(k2)).seconds += secs
        for day in rep.active_day_set:
            k = date(day.year, day.month, 1)
            if k in months:
                months[k].active_days += 1
        rep.days = sorted(months.values(), key=lambda r: r.day, reverse=True)

    src: dict[str, Bucket] = {}
    app: dict[tuple[str, str], Bucket] = {}
    for s in sessions:
        b = src.setdefault(s.source, Bucket(s.source))
        b.sessions += 1
        b.seconds += s.seconds
        a = app.setdefault((s.app, s.source), Bucket(s.app, extra=s.source))
        a.sessions += 1
        a.seconds += s.seconds
    rep.by_source = sorted(src.values(), key=lambda b: b.seconds, reverse=True)
    rep.by_app = sorted(app.values(), key=lambda b: b.seconds, reverse=True)
    return rep


def text_report(rep: Report) -> str:
    """E-posta gövdesine yapıştırılabilir, sade düz metin rapor."""
    L: list[str] = []
    L.append("SİSTEM GÜNLÜK RAPORU")
    L.append(f"Rapor aralığı: {rep.range_label} ({fmt_dt(rep.since)} - {fmt_dt(rep.until)})")
    L.append(f"Oluşturulma: {fmt_dt(rep.until)}")
    if rep.is_long:
        L.append(f"Not: {DATA_LIMIT_NOTE}")
        if rep.earliest:
            L.append(f"En eski kayıt: {fmt_date(rep.earliest)}")
    L.append("")
    L.append("ÖZET")
    L.append(f"- Toplam süre: {fmt_duration(rep.total_seconds)}")
    L.append(f"- Toplam oturum: {rep.count}")
    if rep.count:
        L.append(f"- Aktif gün: {rep.active_days} / {rep.span_days}")
        lg = rep.longest
        if lg:
            L.append(f"- En uzun oturum: {fmt_duration(lg.seconds)} ({lg.app}, {fmt_date(lg.start)})")
    L.append("")
    if not rep.count:
        L.append("Seçili aralıkta kayıt bulunamadı.")
        return "\n".join(L) + "\n"

    if rep.period == "day":
        L.append("GÜNLÜK KIRILIM")
        for d in rep.days:
            if d.seconds <= 0 and d.sessions == 0:
                L.append(f"- {fmt_date(d.day)} {day_name(d.day)}: kayıt yok")
            else:
                L.append(f"- {fmt_date(d.day)} {day_name(d.day)}: {fmt_duration(d.seconds)} ({d.sessions} oturum)")
    else:
        L.append("AYLIK KIRILIM")
        for d in rep.days:
            if d.seconds > 0 or d.sessions:
                L.append(f"- {month_label(d.day)}: {fmt_duration(d.seconds)} "
                         f"({d.sessions} oturum, {d.active_days} aktif gün)")
    L.append("")
    L.append("KAYNAK BAZLI TOPLAM")
    for b in rep.by_source:
        L.append(f"- {b.label}: {fmt_duration(b.seconds)} ({b.sessions} oturum)")
    L.append("")
    L.append("UYGULAMA BAZLI TOPLAM")
    for b in rep.by_app:
        L.append(f"- {b.label} [{b.extra}]: {fmt_duration(b.seconds)} ({b.sessions} oturum)")
    L.append("")
    listed = rep.sessions[:TEXT_SESSION_LIMIT] if rep.is_long else rep.sessions
    L.append("OTURUM LİSTESİ" + (f" (en yeni {len(listed)} / {rep.count})" if len(listed) < rep.count else ""))
    L.append("Tarih | Gün | Açılış | Kapanış | Süre | Kaynak | Uygulama")
    for s in listed:
        close = s.end.strftime("%H:%M")
        if s.end.date() != s.start.date():
            close += f" ({fmt_date(s.end)})"
        if s.estimated:
            close += " *"
        app = s.app
        if s.extra.get("concurrent"):
            app += " (eş zamanlı: " + ", ".join(s.extra["concurrent"]) + ")"
        L.append(" | ".join([fmt_date(s.start), day_name(s.start), s.start.strftime("%H:%M"), close,
                             fmt_duration(s.seconds), s.source, app]))
    if any(s.estimated for s in rep.sessions):
        L.append("")
        L.append("* Kapanış saati günlükte bulunamadı; dosya zamanından tahmin edildi.")
    if len(listed) < rep.count:
        L.append(f"... {rep.count - len(listed)} eski oturum daha var (tamamı uygulamadaki tabloda).")
    if any(s.extra.get("concurrent") for s in rep.sessions):
        L.append("")
        L.append("Not: Aynı anda açık olan kayıtlar tek oturum olarak sayıldı; süreler çakışmadan hesaplandı.")
    return "\n".join(L) + "\n"
