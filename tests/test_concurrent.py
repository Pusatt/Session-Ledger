from datetime import datetime, timedelta

from sysrapor.collectors.launcher_log import parse_launcher_log
from sysrapor.models import Session, collapse_concurrent
from sysrapor.report import build_report, text_report

NOW = datetime(2026, 12, 13, 14, 0)
T0 = datetime(2026, 12, 13, 10, 0)
PLAY = timedelta(hours=1, minutes=47)


def test_three_concurrent_launcher_processes_count_once():
    # Başlatıcı aynı oyun için 3 ayrı (çakışan) kayıt üretmiş
    sessions = [
        Session("Rockstar Games", "Grand Theft Auto V", T0, T0 + PLAY, "gta5"),
        Session("Rockstar Games", "Grand Theft Auto V Enhanced", T0 + timedelta(seconds=5), T0 + PLAY - timedelta(seconds=30), "gta5_enhanced"),
        Session("Rockstar Games", "Social", T0 + timedelta(minutes=1), T0 + PLAY - timedelta(minutes=2), "x"),
    ]
    rep = build_report(sessions, "24h", NOW)
    assert rep.count == 1
    assert rep.total_seconds == PLAY.total_seconds()
    assert rep.sessions[0].app == "Grand Theft Auto V"
    assert sum(d.seconds for d in rep.days) == PLAY.total_seconds()
    assert sum(b.seconds for b in rep.by_source) == PLAY.total_seconds()
    assert sum(b.seconds for b in rep.by_app) == PLAY.total_seconds()
    assert "eş zamanlı" in text_report(rep)


def test_steam_plus_launcher_plus_child_processes():
    sessions = [
        Session("Steam", "Grand Theft Auto V", T0, T0 + PLAY, "271590"),
        Session("Rockstar Games", "Grand Theft Auto V", T0 + timedelta(minutes=10), T0 + PLAY, "gta5"),
        Session("Rockstar Games", "Red Dead Redemption 2", T0 + timedelta(minutes=20), T0 + timedelta(minutes=40), "rdr2"),
    ]
    rep = build_report(sessions, "24h", NOW)
    assert rep.count == 1 and rep.total_seconds == PLAY.total_seconds()
    assert rep.sessions[0].source == "Steam"


def test_partial_overlap_uses_union_and_separate_sessions_stay():
    a = Session("Steam", "A", T0, T0 + timedelta(hours=1), "1")
    b = Session("Riot Games", "B", T0 + timedelta(minutes=30), T0 + timedelta(hours=2), "b")
    c = Session("Minecraft", "C", T0 + timedelta(hours=3), T0 + timedelta(hours=4), "c")
    out = collapse_concurrent([a, b, c])
    assert len(out) == 2
    assert out[0].seconds == 2 * 3600 and out[1].seconds == 3600


def test_launcher_aliases_become_one_session():
    log = [
        "[2026-12-13 10:00:00.000] [DISPLAY] Launching title: gta5",
        "[2026-12-13 10:00:05.000] [DISPLAY] Launching game 'Grand Theft Auto V'",
        "[2026-12-13 10:00:06.000] [DISPLAY] Title gtav is running",
        "[2026-12-13 10:00:07.000] [DISPLAY] Launching title: launcherpatcher",
        "[2026-12-13 11:47:00.000] [DISPLAY] Title gta5 has exited",
    ]
    out = parse_launcher_log([log])
    assert len(out) == 1 and out[0].seconds == int(PLAY.total_seconds())
