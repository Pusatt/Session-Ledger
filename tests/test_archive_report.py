from datetime import datetime, timedelta

from sysrapor.archive import Archive
from sysrapor.models import Session
from sysrapor.report import build_report, fmt_duration, split_by_day, text_report

NOW = datetime(2026, 12, 13, 12, 0)


def S(src, app, start, minutes, key=None, est=False):
    return Session(src, app, start, start + timedelta(minutes=minutes), key or app, est)


def test_archive_is_idempotent_and_upgrades_estimates(tmp_path):
    a = Archive(tmp_path / "db.sqlite")
    s1 = S("Steam", "X", datetime(2026, 12, 12, 10), 30, "1", est=True)
    assert a.upsert([s1]) == 1
    assert a.upsert([s1]) == 0
    s1b = S("Steam", "X", datetime(2026, 12, 12, 10), 45, "1", est=False)
    a.upsert([s1b])
    rows = a.load()
    assert len(rows) == 1 and rows[0].seconds == 45 * 60 and not rows[0].estimated
    a.close()
    # Yeniden açınca veri korunur (günlükler silinse bile)
    b = Archive(tmp_path / "db.sqlite")
    assert b.count() == 1


def test_names_table_overrides(tmp_path):
    a = Archive(tmp_path / "db.sqlite")
    a.upsert([S("Steam", "Uygulama 9", datetime(2026, 12, 12, 10), 30, "9")])
    a.save_names("Steam", {"9": "Doğru Ad"})
    assert a.load()[0].app == "Doğru Ad"


def test_report_ranges_and_totals():
    sessions = [
        S("Steam", "A", NOW - timedelta(hours=2), 60, "1"),
        S("Riot Games", "B", NOW - timedelta(hours=30), 90),
        S("Minecraft", "C", NOW - timedelta(days=5), 30),
        S("TLauncher", "C", NOW - timedelta(days=20), 30),
        S("Steam", "A", NOW - timedelta(days=40), 30, "1"),
        S("Steam", "A", NOW - timedelta(hours=1), 0.5, "1"),  # 30 sn: gürültü
    ]
    r24 = build_report(sessions, "24h", NOW)
    assert r24.count == 1 and r24.total_seconds == 3600
    r72 = build_report(sessions, "72h", NOW)
    assert r72.count == 2
    rw = build_report(sessions, "1w", NOW)
    assert rw.count == 3 and {b.label for b in rw.by_source} == {"Steam", "Riot Games", "Minecraft"}
    rm = build_report(sessions, "1m", NOW)
    assert rm.count == 4
    assert sum(d.seconds for d in rm.days) == rm.total_seconds


def test_cross_source_dedupe_in_report():
    sessions = [
        S("Steam", "Grand Theft Auto V", NOW - timedelta(hours=5), 120, "271590"),
        S("Rockstar Games", "Grand Theft Auto V", NOW - timedelta(hours=5) + timedelta(minutes=1), 118, "gta5"),
    ]
    rep = build_report(sessions, "24h", NOW)
    assert rep.count == 1 and rep.sessions[0].source == "Steam"


def test_split_midnight_and_text():
    s = S("Steam", "A", datetime(2026, 12, 12, 23, 0), 120, "1")
    parts = split_by_day(s)
    assert parts == [(datetime(2026, 12, 12).date(), 3600.0), (datetime(2026, 12, 13).date(), 3600.0)]
    rep = build_report([s], "24h", NOW)
    txt = text_report(rep)
    assert "Toplam süre: 2 sa 0 dk" in txt
    assert "12.12.2026 | Cumartesi | 23:00 | 01:00 (13.12.2026) | 2 sa 0 dk | Steam | A" in txt


def test_empty_report_text():
    rep = build_report([], "1w", NOW)
    assert "Seçili aralıkta kayıt bulunamadı." in text_report(rep)


def test_fmt_duration():
    assert fmt_duration(45) == "45 sn"
    assert fmt_duration(600) == "10 dk"
    assert fmt_duration(3600 * 2 + 300) == "2 sa 5 dk"
